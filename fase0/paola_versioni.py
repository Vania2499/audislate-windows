# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Paola in una versione (int8/fp16/fp32), 2 thread, senza debug, con parametri VITS dati.
Un processo per esecuzione: la memoria massima è quella del solo processo.

Uso: python -I paola_versioni.py <fase0> <int8|fp16|fp32> <noise_scale> <noise_scale_w> <nome_wav> <json>
"""
import json
import sys
import time
from pathlib import Path

import numpy as np

root = Path(sys.argv[1])
sys.path.insert(0, str(root))
import sherpa_onnx as so  # noqa: E402
from bench_tts import PeakMemory, chunk_text, write_wav  # noqa: E402

variant, ns, nsw = sys.argv[2], float(sys.argv[3]), float(sys.argv[4])
wav_name, json_path = sys.argv[5], Path(sys.argv[6])
DIRS = {
    "int8": root / "modelli/piper/vits-piper-it_IT-paola-medium-int8",
    "fp16": root / "modelli/piper_fp16/vits-piper-it_IT-paola-medium-fp16",
    "fp32": root / "modelli/piper_fp32/vits-piper-it_IT-paola-medium",
}
d = DIRS[variant]
onnx = next(d.glob("*.onnx"))
chunks = chunk_text((root / "testo_prova.txt").read_text(encoding="utf-8"))
out = root / "prove_versioni" / "wav"
out.mkdir(parents=True, exist_ok=True)

with PeakMemory() as mem:
    t0 = time.perf_counter()
    vits = so.OfflineTtsVitsModelConfig(model=str(onnx), tokens=str(d / "tokens.txt"),
                                        data_dir=str(d / "espeak-ng-data"),
                                        noise_scale=ns, noise_scale_w=nsw, length_scale=1.0)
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
write_wav(out / wav_name, x, sr)
r = {"variante": variant, "modello_mb": round(onnx.stat().st_size / 1048576, 1), "noise_scale": ns,
     "noise_scale_w": nsw, "sample_rate": sr, "load_s": round(load, 1), "synth_s": round(synth, 1),
     "audio_s": round(dur, 1), "rtf": round(synth / dur, 3), "peak_mem_mb": round(mem.peak / 1048576),
     "wav": wav_name}
json_path.parent.mkdir(parents=True, exist_ok=True)
json_path.write_text(json.dumps(r, indent=2), encoding="utf-8")
print(r, flush=True)
