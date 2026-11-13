# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Regola `valute`: «€5», «5 €», «$5», «£5», «5,50 €» → «cinque euro», «cinque euro e cinquanta».

Singolare per 1 («un euro», «un dollaro», «una sterlina»); i centesimi dopo l'euro («e cinquanta»); se l'intero è zero
solo i centesimi («cinquanta centesimi»). Il separatore dei decimali è la virgola, oppure il punto con una o due cifre.
"""
from __future__ import annotations

import re

from ._base import Contesto
from .lettere import MAX_CARDINALE, cardinale

_UNITA = {"€": ("un euro", "euro"), "$": ("un dollaro", "dollari"), "£": ("una sterlina", "sterline")}
_IMPORTO = r"\d{1,3}(?: \d{3})+(?:,\d{1,2})?|\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?|\d+(?:[.,]\d{1,2})?"
_PRIMA = re.compile(rf"(?P<s>[€$£])\s?(?P<n>{_IMPORTO})(?![\w]|[.,]\d)")
_DOPO = re.compile(rf"(?<![\w.,/:-])(?P<n>{_IMPORTO})\s?(?P<s>[€$£])")


def _importo(t: str) -> tuple[int, int] | None:
    """(intero, centesimi) da «1.234,50», «1 234,50», «5,5», «5.50», «1000»; None se non è un importo leggibile."""
    if re.fullmatch(r"\d{1,3}(?: \d{3})+(?:,\d{1,2})?", t):
        t = t.replace(" ", ".")  # migliaia con lo spazio
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", t):
        intero, cent = t.replace(".", ""), ""
    elif m := re.fullmatch(r"(\d{1,3}(?:\.\d{3})*|\d+)[,.](\d{1,2})", t):
        intero, cent = m.group(1).replace(".", ""), m.group(2)
    elif re.fullmatch(r"\d+", t):
        intero, cent = t, ""
    else:
        return None
    if not 0 <= int(intero) <= MAX_CARDINALE or (len(intero) > 1 and intero[0] == "0"):
        return None
    return int(intero), int(cent.ljust(2, "0")) if cent else 0


def _leggi(t: str, simbolo: str) -> str | None:
    v = _importo(t)
    if v is None:
        return None
    intero, cent = v
    singolare, plurale = _UNITA[simbolo]
    centesimi = "" if not cent else ("un centesimo" if cent == 1 else f"{cardinale(cent)} centesimi")
    if intero == 0 and cent:
        return centesimi
    base = singolare if intero == 1 else f"{cardinale(intero)} {plurale}"
    return f"{base} e {cardinale(cent)}" if cent else base


def applica(testo: str, ctx: Contesto) -> str:
    def sost(m: re.Match) -> str:
        lettura = _leggi(m["n"], m["s"])
        return m.group() if lettura is None else ctx.registra("valute", m.group(), lettura)

    return _DOPO.sub(sost, _PRIMA.sub(sost, testo))
