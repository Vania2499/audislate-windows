# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Estrattore TXT. Solo estrazione: nessuna pulizia del testo (Fase 2)."""
from __future__ import annotations

import re
from pathlib import Path

from .comuni import (
    DIM_BLOCCO, TitoloRilevato, a_righe, avviso_codifica, capitoli_a_blocchi,
    costruisci_capitoli, decodifica, leggi_byte,
)
from .modelli import Book, ExtractionError

_NUM = (
    r"(?:\d{1,4}|(?-i:[IVXLCDM]{1,8})|uno|due|tre|quattro|cinque|sei|sette|otto|nove|dieci"
    r"|primo|secondo|terzo|quarto|quinto|sesto|settimo|ottavo|nono|decimo)"
)
_SICURO = re.compile(
    rf"^(?:capitolo|cap\.|parte|libro|sezione)\s+{_NUM}\b(?:[\s:.\-–—)].{{0,70}})?$", re.I
)
_PAROLE = re.compile(
    r"^(?:prologo|epilogo|prefazione|introduzione|premessa|conclusione|postfazione)\s*[:.]?$", re.I
)
_ROMANO = re.compile(r"^(?=[IVXLCDM])M{0,3}(CM|CD|D?C{0,3})(XC|XL|L?X{0,3})(IX|IV|V?I{0,3})\.?$")
_MEDIA_MIN_DEBOLI = 500  # caratteri medi per capitolo, sotto i quali i titoli deboli sono scartati


def _vuota(righe: list[str], i: int) -> bool:
    return i < 0 or i >= len(righe) or not righe[i].strip()


def _titoli_sicuri(righe: list[str]) -> list[TitoloRilevato]:
    out = []
    for i, r in enumerate(righe):
        s = r.strip()
        if s and len(s) <= 90 and _vuota(righe, i - 1) and (_SICURO.match(s) or _PAROLE.match(s)):
            out.append(TitoloRilevato(i, i + 1, s))
    return out


def _titoli_deboli(righe: list[str]) -> list[TitoloRilevato]:
    out = []
    for i, r in enumerate(righe):
        s = r.strip()
        if not s or not _vuota(righe, i - 1) or not _vuota(righe, i + 1):
            continue
        if _ROMANO.match(s):
            out.append(TitoloRilevato(i, i + 1, s, True, "Titolo riconosciuto da numero romano"))
        elif 3 <= len(s) <= 60 and s == s.upper() and sum(c.isalpha() for c in s) >= 3:
            out.append(TitoloRilevato(i, i + 1, s, True, "Titolo riconosciuto da riga in maiuscolo"))
    return out


def extract(percorso: str | Path, dimensione_blocco: int = DIM_BLOCCO) -> Book:
    percorso = Path(percorso)
    testo, codifica = decodifica(leggi_byte(percorso), percorso.name)
    if not testo.strip():
        raise ExtractionError(f"Il file «{percorso.name}» è vuoto o non contiene testo.")
    righe = a_righe(testo.lstrip("﻿"))

    book = Book(titolo=percorso.stem, avvisi=avviso_codifica(codifica))

    titoli = _titoli_sicuri(righe)
    metodo = "titoli"
    if not titoli:
        deboli = _titoli_deboli(righe)
        if deboli and sum(len(r) + 1 for r in righe) / len(deboli) >= _MEDIA_MIN_DEBOLI:
            titoli, metodo = deboli, "titoli_incerti"

    if titoli:
        book.capitoli = costruisci_capitoli(righe, titoli, "txt")
        book.metodo_capitoli = metodo
        if metodo == "titoli_incerti":
            book.avvisi.append("Capitoli riconosciuti in modo incerto: controllali prima di convertire.")
    else:
        book.capitoli = capitoli_a_blocchi(righe, "txt", dimensione_blocco)
        if len(book.capitoli) == 1:
            book.metodo_capitoli = "unico"
        else:
            book.metodo_capitoli = "blocchi"
            book.avvisi.append(
                f"Nessun capitolo trovato: il testo è stato diviso in {len(book.capitoli)} blocchi."
            )
    return book
