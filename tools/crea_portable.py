# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Crea dist/Audislate-portable.zip da dist/Audislate (più portable.txt). Si lancia a mano dopo aver ricostruito il pacchetto."""
import os
import sys
import zipfile
from pathlib import Path

NOME_EXE = "Audislate.exe"
NOME_ZIP = "Audislate-portable.zip"
RADICE_ZIP = "Audislate"

TESTO_PORTABLE = (
    "Questo file attiva la versione portable di Audislate.\n"
    "I dati (modelli, progetti, strumenti, impostazioni, registri) stanno nella cartella «dati» accanto a Audislate.exe.\n"
    "Non sono condivisi con la versione installata. Per tornare alla versione normale, cancella questo file.\n"
)


class ErrorePortable(Exception):
    """Errore chiaro, in italiano, per chi lancia lo script."""


def crea_portable(cartella_pacchetto: Path, percorso_zip: Path) -> tuple[int, int]:
    """Crea lo zip portable. Restituisce (numero di file, dimensione dello zip in byte)."""
    cartella_pacchetto = Path(cartella_pacchetto)
    percorso_zip = Path(percorso_zip)
    if not (cartella_pacchetto / NOME_EXE).is_file():
        raise ErrorePortable(
            f"Manca {NOME_EXE} in «{cartella_pacchetto}»: ricostruisci prima il pacchetto con PyInstaller."
        )
    if (cartella_pacchetto / "portable.txt").exists():
        raise ErrorePortable("Nella cartella del pacchetto c'è già un portable.txt: toglilo prima di creare lo zip.")
    if (cartella_pacchetto / "dati").exists():
        raise ErrorePortable("Nella cartella del pacchetto c'è già una cartella «dati» (forse di una prova): toglila prima.")

    temporaneo = percorso_zip.with_name(percorso_zip.name + ".tmp")
    conteggio = 0
    try:
        with zipfile.ZipFile(temporaneo, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(f"{RADICE_ZIP}/portable.txt", TESTO_PORTABLE)
            conteggio += 1
            for file in sorted(p for p in cartella_pacchetto.rglob("*") if p.is_file()):
                relativo = file.relative_to(cartella_pacchetto).as_posix()
                zf.write(file, f"{RADICE_ZIP}/{relativo}")
                conteggio += 1
        os.replace(temporaneo, percorso_zip)
    except BaseException:
        temporaneo.unlink(missing_ok=True)
        raise
    return conteggio, percorso_zip.stat().st_size


def main() -> int:
    dist = Path(__file__).resolve().parent.parent / "dist"
    try:
        n, byte = crea_portable(dist / "Audislate", dist / NOME_ZIP)
    except ErrorePortable as e:
        print(f"Errore: {e}")
        return 1
    print(f"Creato {dist / NOME_ZIP}: {n} file, {byte / 1_048_576:.1f} MB.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
