# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""L3: come Kokoro (en-us, af_heart) legge «Mr», «Mrs», «Dr» senza punto, rispetto alla forma estesa.

Uso: python -I titoli.py <cartella_uscita> <cartella_modelli_app> <cartella_modello_whisper>
Per ogni frase: A = come scritta (senza punto), B = titolo esteso. Frasi inventate. Whisper `base` è debole.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from confronta import crea_kokoro, scrivi_wav  # noqa: E402
from trascrivi import distanza, parole  # noqa: E402

FRASI = [
    ("Mr Darcy walked into the room.", "Mister Darcy walked into the room."),
    ("Mrs Bennet was not pleased with Mr Bingley.", "Missus Bennet was not pleased with Mister Bingley."),
    ("Dr Watson looked at Mr Holmes.", "Doctor Watson looked at Mister Holmes."),
    ("Ms Smith spoke to Dr Jones.", "Miss Smith spoke to Doctor Jones."),
]


def main() -> None:
    uscita, modelli, wdir = (Path(a) for a in sys.argv[1:4])
    uscita.mkdir(parents=True, exist_ok=True)
    tts = crea_kokoro(modelli / "kokoro-multi-lang-v1_0", "en-us")
    from faster_whisper import WhisperModel
    wh = WhisperModel("base", device="cpu", compute_type="int8", download_root=str(wdir))
    for i, (a, b) in enumerate(FRASI, 1):
        for suff, t in (("A", a), ("B", b)):
            r = tts.generate(t, sid=3, speed=1.0)
            camp = np.asarray(r.samples, dtype=np.float32)
            p = uscita / f"{i:02d}_{suff}.wav"
            scrivi_wav(p, camp, int(tts.sample_rate))
            seg, _ = wh.transcribe(str(p), language="en", beam_size=5, temperature=0.0)
            tr = " ".join(s.text.strip() for s in seg)
            print(f"{i:02d} {suff} {len(camp) / tts.sample_rate:.2f}s err={distanza(parole(b), parole(tr))} | {t} -> {tr}")


if __name__ == "__main__":
    main()
