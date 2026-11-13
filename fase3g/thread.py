# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 3g: misura dei tempi di sintesi al variare dei thread. Strumento di prova, non prodotto.

Uso (dal .venv del progetto, dalla cartella del progetto):
    .venv\Scripts\python.exe -I fase3g\thread.py FILE.epub --capitolo N [--ripetizioni 3]
        [--piper 1,2,3,4] [--kokoro 1,2,3,4,6,8]

Sintetizza un capitolo vero con ogni numero di thread (CPU, senza debug) e scrive in fase3g/risultati/thread.json solo
numeri: nessun testo del libro. Durante la misura il sistema resta sveglio e si controlla la batteria (2 = rete) prima e
dopo ogni configurazione: una misura a batteria è marcata non valida. Piper non è ripetibile e ha un rumore di circa
±4% tra ripetizioni: differenze più piccole non vanno interpretate.
"""
from __future__ import annotations

import argparse
import ctypes
import json
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RADICE))
sys.path.insert(0, str(RADICE / "tests"))

from conftest import trova_cartella_modello  # noqa: E402
from engines import KOKORO_MULTILINGUA, PIPER_PAOLA  # noqa: E402
from engines.base import Impostazioni  # noqa: E402
from engines.capitolo import sintetizza_capitolo  # noqa: E402
from engines.kokoro import KokoroEngine  # noqa: E402
from engines.piper import PiperEngine  # noqa: E402
from extractor import extract  # noqa: E402
from textprep import prepara_libro  # noqa: E402

USCITA = RADICE / "fase3g" / "risultati" / "thread.json"


def batteria() -> str:
    r = subprocess.run(["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_Battery).BatteryStatus"],
                       capture_output=True, text=True)
    return r.stdout.strip()


def misura(classe, definizione, voce, capitolo, thread: int, ripetizioni: int) -> dict:
    cartella = trova_cartella_modello(definizione)
    if cartella is None:
        raise SystemExit(f"Modello «{definizione.nome}» non trovato.")
    prima = batteria()
    t0 = time.perf_counter()
    with classe(cartella, Impostazioni(thread=thread)) as m:
        caricamento = time.perf_counter() - t0
        v = next((x.id for x in m.voci() if voce in x.id.lower() or voce in x.nome.lower()), None) if voce else None
        rtf, durate, tempi = [], [], []
        for _ in range(ripetizioni):
            t = time.perf_counter()
            audio = sintetizza_capitolo(m, capitolo, v)
            lavoro = time.perf_counter() - t
            tempi.append(round(lavoro, 2))
            durate.append(round(audio.durata, 2))
            rtf.append(lavoro / audio.durata)
    dopo = batteria()
    r = {"motore": definizione.nome, "thread": thread, "caricamento_s": round(caricamento, 2), "lavoro_s": tempi,
         "durata_s": durate, "rtf": [round(x, 3) for x in rtf], "rtf_mediana": round(statistics.median(rtf), 3),
         "batteria_prima": prima, "batteria_dopo": dopo, "valida": prima == "2" and dopo == "2"}
    print(f"{definizione.nome} thread {thread}: RTF mediana {r['rtf_mediana']} (prove {r['rtf']}) "
          f"caricamento {r['caricamento_s']} s, batteria {prima}/{dopo}{'' if r['valida'] else ' NON VALIDA'}", flush=True)
    return r


def elenco(testo: str) -> list[int]:
    return [int(x) for x in testo.split(",") if x]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--capitolo", type=int, required=True)
    ap.add_argument("--ripetizioni", type=int, default=3)
    ap.add_argument("--piper", default="1,2,3,4")
    ap.add_argument("--kokoro", default="1,2,3,4,6,8")
    a = ap.parse_args()
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)  # ES_CONTINUOUS | ES_SYSTEM_REQUIRED
    try:
        libro = prepara_libro(extract(a.file))
        cap = next((c for c in libro.capitoli if c.ordine == a.capitolo and c.letto), None)
        if cap is None:
            raise SystemExit(f"Capitolo {a.capitolo} non trovato o non letto.")
        print(f"capitolo {a.capitolo}: {len(cap.spezzoni)} spezzoni, {sum(len(p) for p in cap.paragrafi)} caratteri", flush=True)
        risultati = {"cpu_logiche": os.cpu_count(), "capitolo_spezzoni": len(cap.spezzoni),
                     "capitolo_caratteri": sum(len(p) for p in cap.paragrafi), "prove": []}
        for n in elenco(a.piper):
            risultati["prove"].append(misura(PiperEngine, PIPER_PAOLA, None, cap, n, a.ripetizioni))
        for n in elenco(a.kokoro):
            risultati["prove"].append(misura(KokoroEngine, KOKORO_MULTILINGUA, "sara", cap, n, a.ripetizioni))
        USCITA.parent.mkdir(parents=True, exist_ok=True)
        USCITA.write_text(json.dumps(risultati, indent=2, ensure_ascii=False), encoding="utf-8")
        print("scritto", USCITA.relative_to(RADICE))
    finally:
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)


if __name__ == "__main__":
    main()
