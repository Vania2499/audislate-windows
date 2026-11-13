# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 5f, punto 4: genera i file da provare a mano (lettore di Windows, VLC, app Android). Strumento di prova, non prodotto.

Uso (dal .venv del progetto, dalla cartella del progetto):
    .venv\\Scripts\\python.exe -I fase5\\prova_5f.py FILE.epub [--capitoli 6] [--min 1500] [--max 3500]

Prende dal libro i primi N capitoli letti di 1.500-3.500 caratteri, li converte con Piper (processo separato, come nell'app),
poi crea con la normalizzazione a -18 LUFS: un M4A per capitolo, un Opus per capitolo e il M4B del libro, con tag e copertina.
Il progetto sta in %LOCALAPPDATA%\\Audislate\\progetti\\prova_5f_<ora>; i file da provare sono nella sua cartella `audio/`.
Stampa SOLO conteggi, dimensioni e il percorso della cartella: niente testo del libro, nemmeno i titoli (che però stanno nei
nomi dei file: sono del libro dell'utente, sul suo computer).
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RADICE))
sys.path.insert(0, str(RADICE / "tests"))

from audio import Normalizzazione, trova_ffmpeg  # noqa: E402
from conftest import CARTELLE_FASE0  # noqa: E402
from engines import PIPER_PAOLA  # noqa: E402
from engines.scarico import modello_presente  # noqa: E402
from extractor import extract  # noqa: E402
from project import (Configurazione, Conversione, OpzioniCompressione, OpzioniM4b, Progetto, cartella_progetti, comprimi_libro,  # noqa: E402
                     crea_m4b_libro)
from textprep import prepara_libro  # noqa: E402
from textprep.modelli import PreparedBook  # noqa: E402


def radice_modelli():
    if modello_presente(PIPER_PAOLA):
        return None
    r = CARTELLE_FASE0[PIPER_PAOLA.id]
    if modello_presente(PIPER_PAOLA, r):
        return r
    raise SystemExit("Modello Piper non trovato.")


def sonda(ff, file):
    r = subprocess.run([str(ff.ffprobe), "-v", "error", "-show_entries", "stream=codec_name,codec_type,sample_rate,channels:"
                        "format=duration,size", "-show_chapters", "-of", "csv=p=0", str(file)], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return r.stdout


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--capitoli", type=int, default=6)
    ap.add_argument("--min", type=int, default=1500)
    ap.add_argument("--max", type=int, default=3500)
    a = ap.parse_args()

    ff = trova_ffmpeg()
    libro = extract(a.file)
    pb = prepara_libro(libro)
    scelti = [c for c in pb.capitoli if c.letto and c.spezzoni and a.min <= sum(len(x) for x in c.paragrafi) <= a.max][:a.capitoli]
    if len(scelti) < a.capitoli:
        raise SystemExit(f"Nel libro ci sono solo {len(scelti)} capitoli adatti.")
    pb = PreparedBook(pb.titolo, pb.autore, pb.lingua, scelti, [])
    cartella = cartella_progetti() / time.strftime("prova_5f_%Y%m%d_%H%M%S")
    with Progetto.crea(cartella, pb, Configurazione("piper_paola"), copertina=libro.copertina) as p:
        print(f"Progetto creato: {len(scelti)} capitoli, {sum(c.caratteri_totali for c in p.capitoli())} caratteri, "
              f"copertina {'sì' if p.copertina() else 'no'}; avvisi: {len(p.avvisi)}", flush=True)

    t0 = time.perf_counter()
    c = Conversione(cartella, modelli=radice_modelli())
    c.avvia_prossimi(None)
    c.attendi(900)
    stato = c.controlla().stato
    print(f"Conversione: {stato} in {time.perf_counter() - t0:.0f} s", flush=True)
    if stato != "completato":
        raise SystemExit("La conversione non è finita: niente compressione.")

    norm = Normalizzazione()  # -18 LUFS, scelta dell'utente
    with Progetto.apri(cartella) as p:
        for formato in ("m4a", "opus"):
            t = time.perf_counter()
            r = comprimi_libro(p, ff, OpzioniCompressione(formato, None, norm))
            norm_ok = sum(1 for x in p.compressi(formato) if x.normalizzato)
            print(f"{formato}: fatti {len(r.fatti)}, obsoleti {len(r.obsoleti)}, avvisi {len(r.avvisi)}, normalizzati {norm_ok}, "
                  f"{sum(x.byte for x in p.compressi(formato)) / 1e6:.2f} MB in {time.perf_counter() - t:.0f} s", flush=True)
        t = time.perf_counter()
        m = crea_m4b_libro(p, ff, OpzioniM4b(None, norm))
        n = m.normalizzazione
        print(f"m4b: {m.capitoli} capitoli, {m.durata_s:.0f} s, {m.byte / 1e6:.2f} MB in {time.perf_counter() - t:.0f} s; "
              f"normalizzato {n.normalizzato if n else None}, dopo {n.dopo_lufs if n else None} LUFS", flush=True)
        print(f"Da rifare: {len(p.verifica_compressi())}")
        for f in sorted((cartella / 'audio').iterdir()):
            flussi = sonda(ff, f).strip().splitlines()
            print(f"  {f.suffix}: {f.stat().st_size / 1e6:.2f} MB, righe ffprobe {len(flussi)}")
    print(f"\nCartella da provare a mano:\n{cartella / 'audio'}")


if __name__ == "__main__":
    main()
