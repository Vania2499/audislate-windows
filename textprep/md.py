# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Da Markdown grezzo a testo semplice (l'estrattore MD lascia il Markdown com'è)."""
from __future__ import annotations

from markdown_it import MarkdownIt

from .modelli import Rapporto

_MD = MarkdownIt("commonmark").enable("table").enable("strikethrough")


def _testo_inline(inline, rapporto: Rapporto) -> str:
    parti: list[str] = []
    for t in inline.children or []:
        if t.type in ("text", "text_special", "code_inline"):
            parti.append(t.content)
        elif t.type in ("softbreak", "hardbreak"):
            parti.append(" ")
        elif t.type == "image":
            rapporto.conta("md_immagini")  # niente da leggere (il testo alternativo non si legge)
        elif t.type == "html_inline":
            rapporto.conta("md_html")
        elif t.type == "link_open":
            rapporto.conta("md_link")
        elif t.type in ("em_open", "strong_open", "s_open"):
            rapporto.conta("md_enfasi")
    return "".join(parti)


def md_a_testo(testo: str, rapporto: Rapporto) -> str:
    """Un paragrafo per ogni blocco di testo (titoli, voci di elenco, celle di tabella, citazioni); i
    simboli Markdown spariscono, il testo no. I blocchi di codice restano come testo. Separatori e blocchi HTML
    si tolgono (contati)."""
    paragrafi: list[str] = []
    for t in _MD.parse(testo):
        if t.type == "inline":
            p = _testo_inline(t, rapporto).strip()
            if p:
                paragrafi.append(p)
        elif t.type in ("fence", "code_block"):
            rapporto.conta("md_codice")
            paragrafi += [r.strip() for r in t.content.split("\n\n") if r.strip()]
        elif t.type == "html_block":
            rapporto.conta("md_html")
        elif t.type == "hr":
            rapporto.conta("md_separatori")
        elif t.type == "heading_open":
            rapporto.conta("md_titoli")
        elif t.type == "list_item_open":
            rapporto.conta("md_elenchi")
    return "\n\n".join(paragrafi)
