# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Passo 1 della valutazione delle altre lingue: per ogni frase, audio A (testo grezzo) e B (num2words).

Uso: python -I confronta.py <cartella_uscita> <cartella_modelli_app> <cartella_piper_de>
Scrive i WAV in <uscita>/<lingua>/ e il file risultati.tsv. Misurare con il PC a corrente.
"""
from __future__ import annotations

import sys
import time
import wave
from pathlib import Path

import numpy as np
import sherpa_onnx as so

sys.path.insert(0, str(Path(__file__).parent))
from convertitore import Registro, converti  # noqa: E402
from frasi import FRASI  # noqa: E402

# Voci Kokoro (id verificati nei metadati del modello): af_heart=3, ef_dora=28, ff_siwis=30. Il tedesco è Piper.
KOKORO = {"en": (3, "en-us"), "fr": (30, "fr"), "es": (28, "es")}


def crea_kokoro(cartella: Path, lang: str):
    k = so.OfflineTtsKokoroModelConfig(
        model=str(cartella / "model.onnx"), voices=str(cartella / "voices.bin"), tokens=str(cartella / "tokens.txt"),
        data_dir=str(cartella / "espeak-ng-data"), dict_dir=str(cartella / "dict"),
        lexicon=f"{cartella / 'lexicon-us-en.txt'},{cartella / 'lexicon-zh.txt'}", lang=lang)
    cfg = so.OfflineTtsConfig(model=so.OfflineTtsModelConfig(kokoro=k, num_threads=4, debug=False, provider="cpu"))
    assert cfg.validate()
    return so.OfflineTts(cfg)


def crea_piper(cartella: Path, nome: str):
    v = so.OfflineTtsVitsModelConfig(
        model=str(cartella / f"{nome}.onnx"), tokens=str(cartella / "tokens.txt"),
        data_dir=str(cartella / "espeak-ng-data"), noise_scale=0.5, noise_scale_w=0.6, length_scale=1.0)
    cfg = so.OfflineTtsConfig(model=so.OfflineTtsModelConfig(vits=v, num_threads=4, debug=False, provider="cpu"))
    assert cfg.validate()
    return so.OfflineTts(cfg)


def scrivi_wav(percorso: Path, campioni: np.ndarray, sr: int) -> None:
    pcm = (np.clip(campioni, -1, 1) * 32767).astype("<i2")
    with wave.open(str(percorso), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())


def main() -> None:
    uscita, modelli, piper_de = (Path(a) for a in sys.argv[1:4])
    righe = ["lingua\tid\tcategoria\tcambiato\tdurata_A_s\tdurata_B_s\tlavoro_s\tA\tB\terrori"]
    for lingua, frasi in FRASI.items():
        cart = uscita / lingua
        cart.mkdir(parents=True, exist_ok=True)
        if lingua == "de":
            tts, sid = crea_piper(piper_de, "de_DE-thorsten-medium"), 0
            gen = lambda t: tts.generate(t, sid=0, speed=1.0)  # noqa: E731
        else:
            sid, lang = KOKORO[lingua]
            tts = crea_kokoro(modelli / "kokoro-multi-lang-v1_0", lang)
            gen = lambda t, s=sid: tts.generate(t, sid=s, speed=1.0)  # noqa: E731
        n_ok = n_err = 0
        for i, (cat, a) in enumerate(frasi, 1):
            reg = Registro()
            b = converti(a, lingua, reg)
            durate, lavoro = [], 0.0
            for suff, testo in (("A", a), ("B", b)):
                if suff == "B" and b == a:
                    durate.append(durate[0])
                    (cart / f"{i:02d}_{cat}_B.wav").write_bytes((cart / f"{i:02d}_{cat}_A.wav").read_bytes())
                    continue
                t0 = time.perf_counter()
                r = gen(testo)
                lavoro += time.perf_counter() - t0
                camp = np.asarray(r.samples, dtype=np.float32)
                scrivi_wav(cart / f"{i:02d}_{cat}_{suff}.wav", camp, int(tts.sample_rate))
                durate.append(len(camp) / tts.sample_rate)
            righe.append("\t".join([lingua, f"{i:02d}", cat, "sì" if a != b else "no", f"{durate[0]:.2f}",
                                    f"{durate[1]:.2f}", f"{lavoro:.1f}", a, b, ";".join(reg.errori)]))
            n_ok += a != b
            n_err += len(reg.errori)
        print(f"{lingua}: {len(frasi)} frasi, {n_ok} cambiate da num2words, {n_err} errori di num2words")
    (uscita / "risultati.tsv").write_text("\n".join(righe) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
