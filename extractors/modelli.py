# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Dati comuni a tutti gli estrattori."""
from __future__ import annotations

from dataclasses import dataclass, field


class ExtractionError(Exception):
    """Errore di estrazione. Il messaggio è sempre in italiano, pronto per l'utente."""


@dataclass
class Chapter:
    titolo: str
    testo: str
    ordine: int  # 0, 1, 2...
    origine: str  # es. "txt:righe 40-210", "epub:OEBPS/cap03.xhtml", "pdf:pp.12-31"
    tipo: str = "capitolo"  # capitolo | copertina | indice | note | frontespizio | altro
    incerto: bool = False
    motivo_incerto: str = ""


@dataclass
class Book:
    titolo: str
    autore: str = ""
    lingua: str = ""  # vuota se non nota
    copertina: bytes | None = None
    capitoli: list[Chapter] = field(default_factory=list)
    avvisi: list[str] = field(default_factory=list)  # messaggi in italiano per l'utente
    metodo_capitoli: str = ""  # txt/md: titoli | titoli_incerti | blocchi | unico; epub: indice | file_interni
