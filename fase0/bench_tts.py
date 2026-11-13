# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 0: sintesi del testo di prova con Piper o Kokoro (sherpa-onnx) e misure.

Uso: python bench_tts.py --engine piper|kokoro --provider cpu|directml \
        --modelli <cartella modelli> --testo <file> --out <cartella wav> --json <risultato.json>

Un frammento non sintetizzato solleva un errore: niente cambio di voce silenzioso.
"""
import argparse
import json
import re
import threading
import time
import wave
from pathlib import Path

import numpy as np
import psutil
import sherpa_onnx as so

MAX_CHUNK = 300  # come l'app Android
MAX_CHARS_PER_SEC = 40.0  # sotto questa durata il fonemizzatore ha fallito

VOCI = {
    "piper": [("paola", 0)],
    "kokoro": [("if_sara", 35), ("im_nicola", 36)],
}


def chunk_text(text, limit=MAX_CHUNK):
    """Divide per frasi, poi per virgole/spazi, senza superare il limite."""
    out = []
    for par in re.split(r"\n\s*\n", text):
        par = " ".join(par.split())
        if not par:
            continue
        sentences = re.split(r"(?<=[.!?»])\s+(?=[A-ZÀ-Ý«])", par)
        cur = ""
        for s in sentences:
            if len(s) > limit:
                if cur:
                    out.append(cur)
                    cur = ""
                parts = re.split(r"(?<=[,;:])\s+", s)
                buf = ""
                for p in parts:
                    while len(p) > limit:
                        cut = p.rfind(" ", 0, limit)
                        cut = cut if cut > 0 else limit
                        if buf:
                            out.append(buf)
                            buf = ""
                        out.append(p[:cut])
                        p = p[cut:].strip()
                    if len(buf) + len(p) + 1 <= limit:
                        buf = f"{buf} {p}".strip()
                    else:
                        out.append(buf)
                        buf = p
                if buf:
                    out.append(buf)
            elif len(cur) + len(s) + 1 <= limit:
                cur = f"{cur} {s}".strip()
            else:
                out.append(cur)
                cur = s
        if cur:
            out.append(cur)
    return out


class PeakMemory:
    def __init__(self):
        self.proc = psutil.Process()
        self.peak = 0
        self._stop = False
        self._t = threading.Thread(target=self._run, daemon=True)

    def _run(self):
        while not self._stop:
            self.peak = max(self.peak, self.proc.memory_info().rss)
            time.sleep(0.02)

    def __enter__(self):
        self._t.start()
        return self

    def __exit__(self, *a):
        self._stop = True
        self._t.join()
        # peak_wset è il massimo registrato da Windows
        self.peak = max(self.peak, getattr(self.proc.memory_info(), "peak_wset", 0))


def build_config(engine, provider, root, threads, debug=True):
    root = Path(root)
    if engine == "kokoro":
        d = root / "kokoro" / "kokoro-multi-lang-v1_0"
        kokoro = so.OfflineTtsKokoroModelConfig(
            model=str(d / "model.onnx"),
            voices=str(d / "voices.bin"),
            tokens=str(d / "tokens.txt"),
            data_dir=str(d / "espeak-ng-data"),
            dict_dir=str(d / "dict"),
            lexicon=f"{d / 'lexicon-us-en.txt'},{d / 'lexicon-zh.txt'}",
            lang="it",
        )
        mc = so.OfflineTtsModelConfig(kokoro=kokoro, num_threads=threads, debug=debug, provider=provider)
    else:
        d = root / "piper" / "vits-piper-it_IT-paola-medium-int8"
        vits = so.OfflineTtsVitsModelConfig(
            model=str(d / "it_IT-paola-medium.onnx"),
            tokens=str(d / "tokens.txt"),
            data_dir=str(d / "espeak-ng-data"),
        )
        mc = so.OfflineTtsModelConfig(vits=vits, num_threads=threads, debug=debug, provider=provider)
    return so.OfflineTtsConfig(model=mc)


def write_wav(path, samples, sr):
    pcm = (np.clip(np.asarray(samples, dtype=np.float32), -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", choices=["piper", "kokoro"], required=True)
    ap.add_argument("--provider", default="cpu")
    ap.add_argument("--modelli", required=True)
    ap.add_argument("--testo", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--json", required=True)
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--no-debug", action="store_true")
    a = ap.parse_args()

    text = Path(a.testo).read_text(encoding="utf-8")
    chunks = chunk_text(text)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    print(f"[{a.engine}/{a.provider}] {len(text)} caratteri, {len(chunks)} frammenti", flush=True)

    result = {"engine": a.engine, "provider": a.provider, "chars": len(text),
              "chunks": len(chunks), "threads": a.threads, "debug": not a.no_debug, "voices": []}
    with PeakMemory() as mem:
        t0 = time.perf_counter()
        cfg = build_config(a.engine, a.provider, a.modelli, a.threads, debug=not a.no_debug)
        if not cfg.validate():
            raise RuntimeError("Configurazione non valida (vedi log).")
        tts = so.OfflineTts(cfg)
        result["load_s"] = time.perf_counter() - t0
        sr = tts.sample_rate
        result["sample_rate"] = sr
        result["num_speakers"] = tts.num_speakers

        for name, sid in VOCI[a.engine]:
            parts = []
            t1 = time.perf_counter()
            for i, ch in enumerate(chunks):
                audio = tts.generate(ch, sid=sid, speed=1.0)
                if len(audio.samples) == 0:
                    if any(c.isalnum() for c in ch):
                        raise RuntimeError(f"Frammento {i + 1}/{len(chunks)} non sintetizzato: {ch!r}")
                    continue
                parts.append(np.asarray(audio.samples, dtype=np.float32))
            synth = time.perf_counter() - t1
            samples = np.concatenate(parts)
            dur = len(samples) / sr
            if len(text) >= 200 and dur < len(text) / MAX_CHARS_PER_SEC:
                raise RuntimeError(f"Audio troppo corto ({dur:.1f} s): fonemizzatore guasto?")
            wav = out / f"{a.engine}_{name}_{a.provider}.wav"
            write_wav(wav, samples, sr)
            result["voices"].append({"voice": name, "sid": sid, "synth_s": synth,
                                     "audio_s": dur, "rtf": synth / dur, "wav": wav.name})
            print(f"  {name}: sintesi {synth:.1f}s, audio {dur:.1f}s, RTF {synth / dur:.2f}", flush=True)
    result["peak_mem_mb"] = mem.peak / 1024 / 1024
    Path(a.json).write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"  caricamento {result['load_s']:.1f}s, memoria max {result['peak_mem_mb']:.0f} MB", flush=True)


if __name__ == "__main__":
    main()
