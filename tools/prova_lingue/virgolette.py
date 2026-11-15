# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""L3c: come Kokoro (inglese, af_heart, eSpeak en-us) legge le virgolette « » rispetto a “ ” e " ".

Uso: python -I virgolette.py <cartella_uscita> <cartella_modelli_app> <cartella_modello_whisper>
Frasi inventate (nessun testo di libri). Per ogni frase 5 varianti; WAV in <uscita>/NN_<variante>.wav, risultati.tsv.
Riferimento per l'errore = frase senza virgolette. Whisper `base` è debole e i motori non sono ripetibili: indicativo.
"""
from __future__ import annotations

import re
import sys
import time
import unicodedata
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from confronta import crea_kokoro, scrivi_wav  # noqa: E402
from trascrivi import distanza, parole  # noqa: E402

# Ogni frase è scritta con segnaposto: [ apre, ] chiude, { apre interna, } chiude interna.
FRASI = [
    "He looked up and said, [I will go home now.] Then he left.",
    "[Well,] said she, [I do not think so.]",
    "She asked, [Did he say {no} to you?] and waited.",
    "The sign read [Keep out] in large red letters.",
    "[We don't know yet,] he said. [It's not up to us.]",
    "The old man whispered, [Remember what I told you,] and closed the door.",
]
VARIANTI = {
    "curve": ("“", "”", "‘", "’"),
    "dritte": ('"', '"', "'", "'"),
    "caporali": ("«", "»", "‹", "›"),
    "caporali_spazi": ("« ", " »", "‹ ", " ›"),
    "nessuna": ("", "", "", ""),
}


def costruisci(frase: str, v: tuple[str, str, str, str]) -> str:
    t = frase.replace("[", v[0]).replace("]", v[1]).replace("{", v[2]).replace("}", v[3])
    return re.sub(r"  +", " ", t)


def main() -> None:
    uscita, modelli, whisper_dir = (Path(a) for a in sys.argv[1:4])
    uscita.mkdir(parents=True, exist_ok=True)
    tts = crea_kokoro(modelli / "kokoro-multi-lang-v1_0", "en-us")
    from faster_whisper import WhisperModel

    wh = WhisperModel("base", device="cpu", compute_type="int8", download_root=str(whisper_dir))
    righe = ["id\tvariante\tdurata_s\tlavoro_s\terrore_parole\ttesto\ttrascrizione"]
    for i, f in enumerate(FRASI, 1):
        rif = parole(costruisci(f, VARIANTI["nessuna"]))
        for nome, v in VARIANTI.items():
            testo = costruisci(f, v)
            t0 = time.perf_counter()
            r = tts.generate(testo, sid=3, speed=1.0)
            lav = time.perf_counter() - t0
            camp = np.asarray(r.samples, dtype=np.float32)
            p = uscita / f"{i:02d}_{nome}.wav"
            scrivi_wav(p, camp, int(tts.sample_rate))
            seg, _ = wh.transcribe(str(p), language="en", beam_size=5, temperature=0.0)
            tr = " ".join(s.text.strip() for s in seg)
            righe.append("\t".join([f"{i:02d}", nome, f"{len(camp) / tts.sample_rate:.2f}", f"{lav:.1f}",
                                    str(distanza(rif, parole(tr))), unicodedata.normalize("NFC", testo), tr]))
    (uscita / "risultati.tsv").write_text("\n".join(righe) + "\n", encoding="utf-8")
    print("scritto risultati.tsv:", len(righe) - 1, "righe")


if __name__ == "__main__":
    main()
