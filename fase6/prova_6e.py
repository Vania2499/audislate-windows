# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 6e: prepara i file da provare sul telefono (app Android). Strumento di prova, non prodotto.

Uso (dal .venv del progetto, dalla cartella del progetto):
    .venv\\Scripts\\python.exe -I fase6\\prova_6e.py [CARTELLA_PROGETTO]

Senza argomento usa il progetto `prova_5f_*` più recente (già convertito e compresso dalla 5f); non converte nulla.
Crea %LOCALAPPDATA%\Audislate\prove_6e\ con (l'Android importa SOLO zip e legge la copertina solo da cover.jpg/png/jpeg nello zip):
  A_libro_m4a.zip              esportazione Android con i M4A (già provata: importato)
  B_libro_opus.zip             la stessa con gli Opus (già provata: importato)
  C_m4b_rinominato.zip         zip senza metadata.json con il M4B del libro rinominato .m4a (un solo capitolo)
  D1_cover_387x599.zip         come A, con cover.jpg 387x599
  D2_cover_lato300.zip         come A, con cover.jpg di lato massimo 300
  D3_cover_quadrata_bordi.zip  come A, con cover.jpg quadrata con bordi neri
  LEGGIMI.txt                  passi da fare e tabella degli esiti
Poi prova il verso inverso: importa nel PC lo zip esportato dall'Android (tests/dati_privati/DOC-*.zip) in una cartella
temporanea, che si cancella. Stampa SOLO conteggi e dimensioni, mai testo del libro.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RADICE))

from audio import trova_ffmpeg  # noqa: E402
from project import Progetto, cartella_progetti  # noqa: E402
from project.azioni import importa_percorsi  # noqa: E402
from project.condivisione import esporta_zip  # noqa: E402

COPERTINE = {
    "1_cover_387x599": "scale=387:599,format=yuvj420p",
    "2_cover_lato300": "scale='min(300,iw)':'min(300,ih)':force_original_aspect_ratio=decrease,format=yuvj420p",
    "3_cover_quadrata_bordi": "scale=600:600:force_original_aspect_ratio=decrease,pad=600:600:(ow-iw)/2:(oh-ih)/2:black,format=yuvj420p",
}

LEGGIMI = """PROVA 6e - app Android (secondo giro)
======================================
L'Android importa solo zip: per ogni zip usa «Import (.zip)» nella Libreria e annota l'esito.
(A e B sono già provati: importati.)

File                          Esito (importato? capitoli? si ascolta? copertina nella Libreria e nel Player?)
C_m4b_rinominato.zip          (un solo capitolo: si ascolta? la durata è giusta?)
D1_cover_387x599.zip          
D2_cover_lato300.zip          
D3_cover_quadrata_bordi.zip   (guarda come esce la copertina nella cornice)

Poi dimmi gli esiti e li scrivo in docs/storico/fase6e.md.
"""


def trova_progetto(argomento: str | None) -> Path:
    if argomento:
        return Path(argomento)
    candidati = sorted(cartella_progetti().glob("prova_5f_*"))
    if not candidati:
        raise SystemExit("Nessun progetto prova_5f_* trovato: indica la cartella di un progetto già compresso.")
    return candidati[-1]


def mb(n: int) -> str:
    return f"{n / 1e6:.2f} MB"


def _zip_con_copertina(zip_base: Path, jpg: Path, destinazione: Path) -> None:
    """Copia lo zip togliendo la copertina e mettendo `jpg` come cover.jpg (le altre voci restano com'erano)."""
    with zipfile.ZipFile(zip_base) as src, zipfile.ZipFile(destinazione, "w", zipfile.ZIP_DEFLATED) as dst:
        for voce in src.infolist():
            if voce.filename.lower() in ("cover.jpg", "cover.png", "cover.jpeg"):
                continue
            dst.writestr(voce, src.read(voce.filename))
        dst.write(jpg, "cover.jpg")


def zip_copertine(ff, p: Progetto, zip_base: Path, uscita: Path) -> None:
    origine = p.copertina()
    if origine is None:
        print("Copertine: salto (il libro non ha la copertina).")
        return
    with tempfile.TemporaryDirectory() as t:
        for nome, filtro in COPERTINE.items():
            jpg = Path(t) / f"{nome}.jpg"
            r = subprocess.run([str(ff.ffmpeg), "-hide_banner", "-nostdin", "-loglevel", "error", "-y", "-i", str(origine), "-vf", filtro,
                                "-frames:v", "1", "-c:v", "mjpeg", "-q:v", "3", "-f", "mjpeg", str(jpg)], capture_output=True)
            if r.returncode != 0:
                raise SystemExit(f"Copertina {nome}: FFmpeg ha fallito.")
            destinazione = uscita / f"D{nome}.zip"
            _zip_con_copertina(zip_base, jpg, destinazione)
            print(f"  {destinazione.name}: {mb(destinazione.stat().st_size)}")


def zip_m4b_rinominato(p: Progetto, uscita: Path) -> None:
    riga = p.m4b()
    if riga is None:
        print("C: salto (il M4B non è stato creato).")
        return
    destinazione = uscita / "C_m4b_rinominato.zip"
    with zipfile.ZipFile(destinazione, "w", zipfile.ZIP_STORED) as z:
        z.write(p.percorso(riga.file), "01_libro.m4a")
    print(f"C_m4b_rinominato.zip: {mb(destinazione.stat().st_size)}")


def verso_inverso() -> None:
    zips = sorted((RADICE / "tests" / "dati_privati").glob("DOC-*.zip"))
    if not zips:
        print("Android -> PC: nessuno zip dell'Android in tests/dati_privati, salto.")
        return
    with tempfile.TemporaryDirectory() as t:
        esito = importa_percorsi([zips[0]], radice=t)
        print(f"Android -> PC: importati {len(esito.importati)}, falliti {len(esito.falliti)}")
        for libro in esito.importati:
            with Progetto.apri(libro.cartella) as p:
                print(f"  capitoli {libro.capitoli}, copertina {'sì' if p.copertina() else 'no'}, avvisi {len(libro.avvisi)}")
        for f in esito.falliti:
            print(f"  fallito: {f.messaggio}")


def main() -> None:
    ff = trova_ffmpeg()
    cartella = trova_progetto(sys.argv[1] if len(sys.argv) > 1 else None)
    uscita = cartella_progetti().parent / "prove_6e"
    if uscita.exists():
        shutil.rmtree(uscita)
    uscita.mkdir(parents=True)
    with Progetto.apri(cartella) as p:
        for formato, nome in (("m4a", "A_libro_m4a.zip"), ("opus", "B_libro_opus.zip")):
            e = esporta_zip(p, uscita / nome, formato=formato)
            print(f"{nome}: {e.capitoli} capitoli, saltati {len(e.saltati)}, {mb(e.byte)}, avvisi {len(e.avvisi)}")
        zip_m4b_rinominato(p, uscita)
        zip_copertine(ff, p, uscita / "A_libro_m4a.zip", uscita)
    (uscita / "LEGGIMI.txt").write_text(LEGGIMI, encoding="utf-8")
    verso_inverso()
    print(f"\nCartella da portare sul telefono:\n{uscita}")


if __name__ == "__main__":
    main()
