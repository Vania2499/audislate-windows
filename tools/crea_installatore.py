# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compila installer/audislate.iss in dist/Audislate-setup.exe con Inno Setup 6. Si lancia a mano dopo aver ricostruito il pacchetto."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
SCRIPT = RADICE / "installer" / "audislate.iss"
NOME_SETUP = "Audislate-setup.exe"


class ErroreInstallatore(Exception):
    """Errore chiaro, in italiano, per chi lancia lo script."""


def trova_iscc() -> Path:
    nel_path = shutil.which("iscc")
    if nel_path:
        return Path(nel_path)
    candidati = []
    for variabile, sotto in (("LOCALAPPDATA", "Programs"), ("ProgramFiles(x86)", ""), ("ProgramFiles", "")):
        base = os.environ.get(variabile)
        if base:
            candidati.append(Path(base) / sotto / "Inno Setup 6" / "ISCC.exe")
    for c in candidati:
        if c.is_file():
            return c
    raise ErroreInstallatore("Inno Setup 6 non trovato: installalo (winget install --id JRSoftware.InnoSetup -e).")


def controlla_pacchetto(cartella_pacchetto: Path) -> None:
    if not (cartella_pacchetto / "Audislate.exe").is_file():
        raise ErroreInstallatore(
            f"Manca Audislate.exe in «{cartella_pacchetto}»: ricostruisci prima il pacchetto con PyInstaller."
        )
    if (cartella_pacchetto / "portable.txt").exists():
        raise ErroreInstallatore("Nella cartella del pacchetto c'è un portable.txt: toglilo prima di creare l'installatore.")
    if (cartella_pacchetto / "dati").exists():
        raise ErroreInstallatore("Nella cartella del pacchetto c'è una cartella «dati» (forse di una prova): toglila prima.")


def main() -> int:
    dist = RADICE / "dist"
    try:
        controlla_pacchetto(dist / "Audislate")
        iscc = trova_iscc()
    except ErroreInstallatore as e:
        print(f"Errore: {e}")
        return 1
    esito = subprocess.run([str(iscc), "/Q", str(SCRIPT)])
    if esito.returncode != 0:
        print(f"Errore: la compilazione di Inno Setup è fallita (codice {esito.returncode}).")
        return 1
    setup = dist / NOME_SETUP
    print(f"Creato {setup}: {setup.stat().st_size / 1_048_576:.1f} MB.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
