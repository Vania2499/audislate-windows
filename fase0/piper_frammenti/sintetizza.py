# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Piper Paola: una sintesi = un processo = un WAV. 2 thread, CPU, senza debug.

Uso: python -I sintetizza.py <int8|fp32> <lunghi|corti> <noise_scale> <noise_scale_w> <length_scale> <nome>
Scrive wav/<nome>.wav, json/<nome>.json, tabelle/<nome>.md
"""
import hashlib
import json
import sys
import time
from pathlib import Path

import numpy as np

QUI = Path(__file__).resolve().parent
sys.path.insert(0, str(QUI))
from frammenti import FASE0, serie  # noqa: E402
import sherpa_onnx as so  # noqa: E402
from bench_tts import PeakMemory, write_wav  # noqa: E402

variante, nome_serie = sys.argv[1], sys.argv[2]
ns, nsw, ls = float(sys.argv[3]), float(sys.argv[4]), float(sys.argv[5])
nome = sys.argv[6]
DIRS = {
    "int8": FASE0 / "modelli/piper/vits-piper-it_IT-paola-medium-int8",
    "fp32": FASE0 / "modelli/piper_fp32/vits-piper-it_IT-paola-medium",
}
d = DIRS[variante]
onnx = next(d.glob("*.onnx"))
testo = (FASE0 / "testo_prova.txt").read_text(encoding="utf-8")
chunks = serie(nome_serie, testo)

with PeakMemory() as mem:
    t0 = time.perf_counter()
    vits = so.OfflineTtsVitsModelConfig(model=str(onnx), tokens=str(d / "tokens.txt"),
                                        data_dir=str(d / "espeak-ng-data"),
                                        noise_scale=ns, noise_scale_w=nsw, length_scale=ls)
    mc = so.OfflineTtsModelConfig(vits=vits, num_threads=2, debug=False, provider="cpu")
    tts = so.OfflineTts(so.OfflineTtsConfig(model=mc))
    load = time.perf_counter() - t0
    sr = tts.sample_rate
    t1 = time.perf_counter()
    parts = []
    for i, ch in enumerate(chunks):
        a = tts.generate(ch, sid=0, speed=1.0)
        if len(a.samples) == 0 and any(c.isalnum() for c in ch):
            raise RuntimeError(f"Frammento {i + 1} non sintetizzato: {ch!r}")
        parts.append(np.asarray(a.samples, dtype=np.float32))
    synth = time.perf_counter() - t1

x = np.concatenate(parts)
dur = len(x) / sr
write_wav(QUI / "wav" / f"{nome}.wav", x, sr)

righe, pos = [], 0
for i, (ch, p) in enumerate(zip(chunks, parts), 1):
    inizio, fine = pos / sr, (pos + len(p)) / sr
    righe.append({"i": i, "car": len(ch), "inizio": round(inizio, 2), "fine": round(fine, 2), "testo": ch})
    pos += len(p)

r = {"nome": nome, "variante": variante, "serie": nome_serie, "noise_scale": ns, "noise_scale_w": nsw,
     "length_scale": ls, "n_frammenti": len(chunks), "sample_rate": sr, "load_s": round(load, 1),
     "synth_s": round(synth, 1), "audio_s": round(dur, 1), "rtf": round(synth / dur, 3),
     "peak_mem_mb": round(mem.peak / 1048576), "sha256_campioni": hashlib.sha256(x.tobytes()).hexdigest()[:16],
     "frammenti": righe}
(QUI / "json" / f"{nome}.json").write_text(json.dumps(r, indent=2, ensure_ascii=False), encoding="utf-8")

md = [f"# {nome}", "",
      f"Variante {variante}, frammenti {nome_serie}, noise_scale {ns}, noise_scale_w {nsw}, length_scale {ls}. "
      "Inizio e fine in secondi nel WAV (senza pause aggiunte tra frammenti); s/car = durata audio / caratteri.", "",
      "| # | car. | inizio (s) | fine (s) | s/car | testo |", "|---|---|---|---|---|---|"]
for q in righe:
    sc = (q["fine"] - q["inizio"]) / max(q["car"], 1)
    md.append(f"| {q['i']} | {q['car']} | {q['inizio']:.2f} | {q['fine']:.2f} | {sc:.3f} | {q['testo'].replace('|', '/')} |")
(QUI / "tabelle" / f"{nome}.md").write_text("\n".join(md) + "\n", encoding="utf-8")
print({k: v for k, v in r.items() if k != "frammenti"}, flush=True)
