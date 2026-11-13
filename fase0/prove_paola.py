# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Piper Paola: ripetibilità e parametri VITS. 2 thread, senza debug.

Uso: python -I prove_paola.py <cartella fase0>
"""
import hashlib
import json
import sys
import time
from pathlib import Path

import numpy as np

root = Path(sys.argv[1])
sys.path.insert(0, str(root))
import sherpa_onnx as so  # noqa: E402
from bench_tts import chunk_text, write_wav  # noqa: E402

THREADS = 2
D = root / "modelli" / "piper" / "vits-piper-it_IT-paola-medium-int8"
OUT = root / "prove_paola"
(OUT / "wav").mkdir(parents=True, exist_ok=True)
chunks = chunk_text((root / "testo_prova.txt").read_text(encoding="utf-8"))


def load(ns=0.667, nsw=0.8, ls=1.0):
    vits = so.OfflineTtsVitsModelConfig(
        model=str(D / "it_IT-paola-medium.onnx"), tokens=str(D / "tokens.txt"),
        data_dir=str(D / "espeak-ng-data"), noise_scale=ns, noise_scale_w=nsw, length_scale=ls)
    mc = so.OfflineTtsModelConfig(vits=vits, num_threads=THREADS, debug=False, provider="cpu")
    return so.OfflineTts(so.OfflineTtsConfig(model=mc))


def synth(tts):
    t = time.perf_counter()
    parts = []
    for i, ch in enumerate(chunks):
        a = tts.generate(ch, sid=0, speed=1.0)
        if len(a.samples) == 0 and any(c.isalnum() for c in ch):
            raise RuntimeError(f"Frammento {i + 1} non sintetizzato: {ch!r}")
        parts.append(np.asarray(a.samples, dtype=np.float32))
    return np.concatenate(parts), time.perf_counter() - t


def info(x, sr, secs):
    return {"campioni": int(len(x)), "durata_s": round(len(x) / sr, 3),
            "sintesi_s": round(secs, 1), "sha256": hashlib.sha256(x.tobytes()).hexdigest()[:16]}


res = {"threads": THREADS, "frammenti": len(chunks)}

# 1) ripetibilità: stessa istanza 3 volte + istanza nuova
tts = load()
sr = tts.sample_rate
runs = []
for k in range(3):
    x, s = synth(tts)
    runs.append(x)
    write_wav(OUT / "wav" / f"paola_ripetizione_{k + 1}_stessa_istanza.wav", x, sr)
    print(f"ripetizione {k + 1}: {info(x, sr, s)}", flush=True)
res["ripetizioni"] = [info(x, sr, 0) for x in runs]
del tts
tts2 = load()
x, s = synth(tts2)
runs.append(x)
write_wav(OUT / "wav" / "paola_ripetizione_4_istanza_nuova.wav", x, sr)
print(f"istanza nuova: {info(x, sr, s)}", flush=True)
res["istanza_nuova"] = info(x, sr, s)
del tts2


def confronta(a, b):
    n = min(len(a), len(b))
    return {"stessa_lunghezza": len(a) == len(b), "identici": bool(len(a) == len(b) and np.array_equal(a, b)),
            "diff_max_assoluta": float(np.max(np.abs(a[:n] - b[:n]))), "campioni": [len(a), len(b)]}


res["confronti"] = {f"{i + 1}_vs_{j + 1}": confronta(runs[i], runs[j])
                    for i, j in [(0, 1), (0, 2), (1, 2), (0, 3)]}
print(json.dumps(res["confronti"], indent=1), flush=True)

# 3) combinazioni di parametri
combos = [
    ("predefinita", 0.667, 0.8, 1.0),
    ("rumore_ridotto", 0.3, 0.4, 1.0),
    ("piu_lento", 0.667, 0.8, 1.15),
]
res["combinazioni"] = []
for name, ns, nsw, ls in combos:
    t = load(ns, nsw, ls)
    x, s = synth(t)
    wav = f"paola_{name}_ns{ns}_nsw{nsw}_ls{ls}.wav"
    write_wav(OUT / "wav" / wav, x, sr)
    r = {"nome": name, "noise_scale": ns, "noise_scale_w": nsw, "length_scale": ls, "wav": wav,
         **info(x, sr, s)}
    r["rtf"] = round(s / (len(x) / sr), 2)
    res["combinazioni"].append(r)
    print(r, flush=True)
    del t
(OUT / "risultati.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
print("fatto", flush=True)
