# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Punto d'ingresso dell'estrazione: extract(percorso) sceglie l'estrattore dall'estensione."""
from __future__ import annotations

import importlib
from pathlib import Path

from messaggi import t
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
RIFIUTATI = {".doc": "extr_doc_rifiutato"}  # estensione -> chiave del messaggio (messaggi/)


def extract(percorso: str | Path) -> Book:
    percorso = Path(percorso)
    if not percorso.is_file():
        raise ExtractionError(t("extr_file_non_trovato", nome=percorso.name))
    estensione = percorso.suffix.lower()
    if estensione in RIFIUTATI:
        raise ExtractionError(t(RIFIUTATI[estensione]))
    modulo = FORMATI.get(estensione)
    if modulo is None:
        accettati = ", ".join(sorted(FORMATI))
        raise ExtractionError(t("extr_formato_non_supportato", estensione=estensione or t("extr_senza_estensione"), accettati=accettati))
    return importlib.import_module(modulo).extract(percorso)
