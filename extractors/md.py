# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Estrattore Markdown. Solo estrazione: il testo dei capitoli resta Markdown grezzo (Fase 2)."""
from __future__ import annotations

import re
from pathlib import Path

from markdown_it import MarkdownIt

from .comuni import (
    TitoloRilevato, a_righe, avviso_codifica, costruisci_capitoli, decodifica, leggi_byte,
)
from .modelli import Book, Chapter, ExtractionError

_CHIAVE = re.compile(r"^[\w-]+\s*:")
_CHIAVI = {
    "title": "titolo", "titolo": "titolo",
    "author": "autore", "autore": "autore",
    "lang": "lingua", "language": "lingua", "lingua": "lingua",
}


def _front_matter(righe: list[str]) -> tuple[int, dict[str, str]]:
    """Restituisce (numero di righe occupate, metadati). 0 se non è un vero front matter."""
    if not righe or righe[0].strip() != "---":
        return 0, {}
    for fine in range(1, min(len(righe), 60)):
        if righe[fine].strip() in ("---", "..."):
            interne = [r for r in righe[1:fine] if r.strip()]
            if not interne or not any(_CHIAVE.match(r) for r in interne):
                return 0, {}
            if not all(_CHIAVE.match(r) or r[:1] in " \t" or r.startswith("- ") for r in interne):
                return 0, {}
            meta = {}
            for r in interne:
                if _CHIAVE.match(r):
                    k, _, v = r.partition(":")
                    k = _CHIAVI.get(k.strip().lower())
                    if k and v.strip():
                        meta[k] = v.strip().strip("\"'")
            return fine + 1, meta
    return 0, {}


def _testo_titolo(inline) -> str:
    t = "".join(c.content for c in inline.children or [] if c.type in ("text", "code_inline")).strip()
    return t or "(senza titolo)"


def extract(percorso: str | Path) -> Book:
    percorso = Path(percorso)
    testo, codifica = decodifica(leggi_byte(percorso), percorso.name)
    if not testo.strip():
        raise ExtractionError(f"Il file «{percorso.name}» è vuoto o non contiene testo.")
    righe = a_righe(testo.lstrip("﻿"))

    n_fm, meta = _front_matter(righe)
    for i in range(n_fm):  # le righe restano al loro posto: i numeri di riga non cambiano
        righe[i] = ""

    token = MarkdownIt("commonmark").parse("\n".join(righe))
    titoli = [
        TitoloRilevato(t.map[0], t.map[1], _testo_titolo(token[k + 1]))
        for k, t in enumerate(token)
        if t.type == "heading_open" and t.map
    ]
    livelli = [int(t.tag[1]) for t in token if t.type == "heading_open" and t.map]

    book = Book(
        titolo=meta.get("titolo", percorso.stem), autore=meta.get("autore", ""),
        lingua=meta.get("lingua", ""), avvisi=avviso_codifica(codifica),
    )

    if not titoli:
        book.capitoli = [Chapter(
            "Testo", "\n".join(righe).strip(), 0, f"md:righe 1-{len(righe)}",
            incerto=True, motivo_incerto="Nessun titolo trovato nel file",
        )]
        book.metodo_capitoli = "unico"
        book.avvisi.append("Nessun titolo trovato: il file è un unico capitolo.")
        return book

    livello = min(livelli)
    if livelli.count(livello) == 1 and len(set(livelli)) > 1:
        # Un solo titolo di livello massimo: è il titolo del libro, si divide al livello dopo.
        k = livelli.index(livello)
        if "titolo" not in meta:
            book.titolo = titoli[k].titolo
        for i in range(titoli[k].inizio, titoli[k].fine):
            righe[i] = ""
        livello = min(l for l in livelli if l > livello)
        titoli = [t for t, l in zip(titoli, livelli) if l == livello]
    else:
        titoli = [t for t, l in zip(titoli, livelli) if l == livello]

    book.capitoli = costruisci_capitoli(righe, titoli, "md")
    book.metodo_capitoli = "titoli"
    return book
