# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Lettura dei pacchetti lingua da file (Fase L1). Le copie aggiornate da rete arrivano con L8."""
from __future__ import annotations

import json
from pathlib import Path

from .validazione import LINGUE_AMMESSE, PacchettoLingua, PacchettoLinguaError, valida_pacchetto

MAX_BYTE = 256 * 1024
CARTELLA_INCORPORATI = Path(__file__).resolve().parent / "dati"


def carica_pacchetto(percorso: Path | str) -> PacchettoLingua:
    """Legge e valida un file «<codice>.json». Solleva PacchettoLinguaError (in italiano, senza testo del libro)."""
    p = Path(percorso)
    try:
        dimensione = p.stat().st_size
    except OSError:
        raise PacchettoLinguaError("Pacchetto lingua non trovato o non leggibile.") from None
    if dimensione > MAX_BYTE:
        raise PacchettoLinguaError("Pacchetto lingua troppo grande: il massimo è 256 KB.")
    try:
        testo = p.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError):
        raise PacchettoLinguaError("Pacchetto lingua non leggibile: il file deve essere UTF-8.") from None
    try:
        dati = json.loads(testo)
    except ValueError:
        raise PacchettoLinguaError("Pacchetto lingua non valido: il file non è JSON.") from None
    pacchetto = valida_pacchetto(dati)
    if p.stem != pacchetto.lingua:
        raise PacchettoLinguaError("Pacchetto lingua non valido: il nome del file non corrisponde alla lingua.")
    return pacchetto


def carica_incorporato(lingua: str) -> PacchettoLingua:
    """Pacchetto incorporato nell'app. Lingua senza pacchetto: errore, mai un'altra lingua al suo posto."""
    if lingua not in LINGUE_AMMESSE:
        raise PacchettoLinguaError("Nessun pacchetto lingua per questa lingua.")
    percorso = CARTELLA_INCORPORATI / f"{lingua}.json"
    if not percorso.is_file():
        raise PacchettoLinguaError("Nessun pacchetto lingua incorporato per questa lingua.")
    return carica_pacchetto(percorso)
