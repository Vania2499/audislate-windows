# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Prova di mutazione di 6d (project/azioni.py): ogni mutazione deve far fallire almeno un test di test_project_azioni.py.
Ripristina sempre il file (byte per byte)."""
import subprocess
import sys
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
AZ = RADICE / "project" / "azioni.py"
MUTAZIONI = [
    ('if p.is_dir() or (p.is_file() and p.suffix.lower() == ".zip"):', 'if False:'),
    ('if p.is_dir() or (p.is_file() and p.suffix.lower() == ".zip"):', 'if p.is_dir():'),
    ('if sciolti:', 'if False:'),
    ('if annulla is not None and annulla():', 'if False:'),
    ('except ImportazioneAnnullata:\n            return EsitoImportazione(importati, falliti, annullato=True)', 'except ImportazioneAnnullata:\n            pass'),
    ('annullato=True)\n        libro = None', 'annullato=False)\n        libro = None'),
    ('if libro.id_condivisione and libro.id_condivisione in noti:', 'if False:'),
    ('libro.id_condivisione = str(uuid.uuid4())', 'pass'),
    ('avvisi.append("Hai già', 'avvisi.append("" and "Hai già'),
    ('noti.add(id_nuovo)', 'pass'),
    ('noti = _id_esistenti(radice)', 'noti = set()'),
    ('if not c.exists():\n            return c', 'return c'),
    ('uuid.uuid4().hex[:8]', '"00000000"'),
    ('progetto.chiudi()', 'pass'),
    ('except ErroreProgetto as e:\n            falliti.append', 'except ZeroDivisionError as e:\n            falliti.append'),
    ('except OSError:\n            falliti.append', 'except ZeroDivisionError:\n            falliti.append'),
    ('libro.chiudi()\n    return EsitoImportazione(importati, falliti)', 'pass\n    return EsitoImportazione(importati, falliti)'),
    ('ff = ffmpeg or trova_ffmpeg()', 'ff = ffmpeg'),
    ('if not percorsi:', 'if False:'),
    ('elif p.is_file():\n        comando = ["explorer", f"/select,', 'elif p.is_file():\n        comando = ["explorer", f"'),
    ('if p.is_dir():\n        comando', 'if False:\n        comando'),
    ('raise ErroreProgetto("Il file o la cartella non esiste più.")', 'return'),
    ('except OSError:\n        raise ErroreProgetto("Non riesco ad aprire', 'except ZeroDivisionError:\n        raise ErroreProgetto("Non riesco ad aprire'),
    ('radice.mkdir(parents=True, exist_ok=True)\n            cartella =', 'cartella ='),
]


def main():
    originale = AZ.read_bytes()
    presi = 0
    try:
        for i, (a, b) in enumerate(MUTAZIONI, 1):
            testo = originale.decode("utf-8")
            crlf = "\r\n" in testo
            testo = testo.replace("\r\n", "\n")
            if testo.count(a) != 1:
                print(f"{i:2d}: PUNTO NON TROVATO O NON UNICO ({testo.count(a)}): {a[:50]!r}")
                continue
            nuovo = testo.replace(a, b)
            AZ.write_bytes((nuovo.replace("\n", "\r\n") if crlf else nuovo).encode("utf-8"))
            r = subprocess.run([sys.executable, "-m", "pytest", "tests/test_project_azioni.py", "-q", "-x", "-p", "no:cacheprovider"],
                               cwd=RADICE, capture_output=True, text=True)
            AZ.write_bytes(originale)
            preso = r.returncode != 0
            presi += preso
            print(f"{i:2d}: {'preso' if preso else 'SOPRAVVISSUTA'}  {a[:60]!r}")
    finally:
        AZ.write_bytes(originale)
    print(f"{presi}/{len(MUTAZIONI)} prese")


main()
