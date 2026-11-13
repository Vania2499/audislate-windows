# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Prova di mutazione di 6c-2 (copia_audio, durata_ms_file, Progetto.crea_importato): ogni mutazione deve far fallire almeno un test.
Ripristina sempre i file (byte per byte)."""
import subprocess
import sys
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
IMP = RADICE / "project" / "importazione.py"
DB = RADICE / "project" / "db.py"
MUTAZIONI = [
    (IMP, 'if annulla and annulla():', 'if False:'),
    (IMP, 'if totale > limite:', 'if False:'),
    (IMP, 'if totale != attesi:', 'if False:'),
    (IMP, 'totale, limite = 0, min(attesi, residuo)', 'totale, limite = 0, attesi'),
    (IMP, 'parziale.unlink(missing_ok=True)\n    return totale', 'pass\n    return totale'),
    (IMP, 'if codice != 0 or ms <= 0:', 'if False:'),
    (IMP, 'if codice != 0 or ms <= 0:', 'if ms <= 0:'),
    (DB, 'durata = c.durata_ms if c.durata_ms and c.durata_ms > 0 else sondata', 'durata = sondata'),
    (DB, 'durata = c.durata_ms if c.durata_ms and c.durata_ms > 0 else sondata', 'durata = c.durata_ms or 0'),
    (DB, 'sondata = durata_ms_file(ffmpeg, cartella / rel)', 'sondata = 1'),
    (DB, 'residuo -= byte', 'pass'),
    (DB, 'creata = not cartella.exists()', 'creata = True'),
    (DB, 'if creata:\n                shutil.rmtree(cartella, ignore_errors=True)', 'if False:\n                shutil.rmtree(cartella, ignore_errors=True)'),
    (DB, '                for f in scritti:\n                    f.unlink(missing_ok=True)', '                pass'),
    (DB, '                for suffisso in ("", "-wal", "-shm"):\n                    (cartella / (FILE_STATO + suffisso)).unlink(missing_ok=True)\n                for f in scritti:',
         '                for f in scritti:'),
    (DB, 'if con is not None:\n                con.close()\n            if creata', 'if creata'),
    (DB, 'libro.id_condivisione or str(uuid.uuid4())', 'str(uuid.uuid4())'),
    (DB, 'p.avvisi = list(libro.avvisi)', 'pass'),
    (DB, "?, ?, ?, ?, 'importato')", "?, ?, ?, ?, 'creato')"),
    (DB, '(cartella / file_copertina).write_bytes(libro.copertina)', 'pass'),
    (DB, 'if c.testo is not None:', 'if False:'),
    (DB, 'rel = f"audio/{ordine:02d}{c.estensione}"', 'rel = f"audio/{ordine:02d}.wav"'),
    (DB, 'if self.libro().origine == "importato":', 'if False:'),
    (DB, "con.executemany(\"INSERT INTO audio_importato", "con.executemany(\"INSERT OR IGNORE INTO audio_importato"),
]


def main():
    originali = {f: f.read_bytes() for f in (IMP, DB)}
    presi = 0
    try:
        for i, (f, a, b) in enumerate(MUTAZIONI, 1):
            testo = originali[f].decode("utf-8")
            crlf = "\r\n" in testo
            testo = testo.replace("\r\n", "\n")
            if testo.count(a) != 1:
                print(f"{i:2d}: PUNTO NON TROVATO O NON UNICO ({testo.count(a)}): {a[:50]!r}")
                continue
            nuovo = testo.replace(a, b)
            f.write_bytes((nuovo.replace("\n", "\r\n") if crlf else nuovo).encode("utf-8"))
            r = subprocess.run([sys.executable, "-m", "pytest", "tests/test_project_importato.py", "-q", "-x", "-p", "no:cacheprovider"],
                               cwd=RADICE, capture_output=True, text=True)
            f.write_bytes(originali[f])
            preso = r.returncode != 0
            presi += preso
            print(f"{i:2d}: {'preso' if preso else 'SOPRAVVISSUTA'}  {f.name}: {a[:60]!r}")
    finally:
        for f, dati in originali.items():
            f.write_bytes(dati)
    print(f"{presi}/{len(MUTAZIONI)} prese")


main()
