# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Radice dei dati dell'app: normale (%LOCALAPPDATA%\\Audislate) o portable (cartella `dati` accanto all'exe)."""
import os
import sys
from pathlib import Path

NOME_MARCATORE = "portable.txt"
NOME_CARTELLA_PORTABLE = "dati"


def cartella_app() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def file_licenze() -> Path:
    """File delle licenze di terze parti: in _internal nel pacchetto, nella radice del progetto altrimenti."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / "LICENZE_TERZE_PARTI.txt"


def e_portable(cartella: Path | None = None) -> bool:
    return ((cartella or cartella_app()) / NOME_MARCATORE).is_file()


def radice_dati() -> Path:
    """Portable: <cartella app>\\dati. Altrimenti %LOCALAPPDATA%\\Audislate (nessun percorso personale nel codice)."""
    if e_portable():
        return cartella_app() / NOME_CARTELLA_PORTABLE
    base = os.environ.get("LOCALAPPDATA")
    return (Path(base) if base else Path.home() / "AppData" / "Local") / "Audislate"
