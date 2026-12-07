# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 2: preparazione del testo per la sintesi vocale (italiano)."""
from .modelli import Opzioni, PreparedBook, PreparedChapter, Rapporto, Rimozione, Spezzone, TIPI_ESCLUSI
from .pipeline import prepara_capitolo, prepara_libro, titolo_parlato

__all__ = [
    "Opzioni", "PreparedBook", "PreparedChapter", "Rapporto", "Rimozione", "Spezzone", "TIPI_ESCLUSI", "prepara_capitolo",
    "prepara_libro", "titolo_parlato",
]
