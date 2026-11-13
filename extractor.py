# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Punto d'ingresso dell'estrazione: extract(percorso) sceglie l'estrattore dall'estensione."""
from __future__ import annotations

import importlib
from pathlib import Path

from extractors.modelli import Book, Chapter, ExtractionError

__all__ = ["extract", "Book", "Chapter", "ExtractionError", "FORMATI"]

FORMATI = {
    ".txt": "extractors.txt",
    ".md": "extractors.md",
    ".markdown": "extractors.md",
    ".epub": "extractors.epub",
    ".docx": "extractors.docx",
    ".pdf": "extractors.pdf",
}

# Formati riconosciuti ma non letti: messaggio dedicato, e non figurano tra i formati accettati.
RIFIUTATI = {
    ".doc": "I file .doc (il vecchio formato di Word) non sono supportati. "
            "Aprilo in Word e salvalo come .docx, poi riprova.",
}


def extract(percorso: str | Path) -> Book:
    percorso = Path(percorso)
    if not percorso.is_file():
        raise ExtractionError(f"File non trovato: {percorso.name}")
    estensione = percorso.suffix.lower()
    if estensione in RIFIUTATI:
        raise ExtractionError(RIFIUTATI[estensione])
    modulo = FORMATI.get(estensione)
    if modulo is None:
        accettati = ", ".join(sorted(FORMATI))
        raise ExtractionError(
            f"Formato «{estensione or 'senza estensione'}» non supportato. Formati accettati: {accettati}."
        )
    return importlib.import_module(modulo).extract(percorso)
