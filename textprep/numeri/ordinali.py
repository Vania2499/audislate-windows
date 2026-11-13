# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Regola `ordinali`: «1°» «1º» «1ª» con il genere, «20esimo/20esima/20esimi/20esime», «n° 5» → «numero 5».

Anche i gradi: «30° nord», «a 45° di latitudine» → «trenta gradi» (il segno ° davanti a una direzione non è un ordinale).
«20°C» non si tocca qui: la «C» attaccata lo esclude.
"""
from __future__ import annotations

import re

from ._base import Contesto
from .lettere import MAX_CARDINALE, cardinale, ordinale

_NUMERO_ABBREVIATO = re.compile(r"(?<![\w])(?P<n>[nN])[°º]\s*(?=\d)")
_CON_SEGNO = re.compile(r"(?<![\w.,])(?P<n>\d{1,3})\s?(?P<m>[°ºª])(?![\w])")
_ESIMO = re.compile(r"(?<![\w.,])(?P<n>\d{1,12})esim(?P<s>[oaie])\b")
_GRADI = {"nord", "sud", "est", "ovest", "latitudine", "longitudine", "celsius", "fahrenheit"}
_GENERE_PLURALE = {"o": ("m", False), "a": ("f", False), "i": ("m", True), "e": ("f", True)}
_DOPO_IL_SEGNO = re.compile(r"\s+(?:di\s+)?([A-Za-zÀ-ÿ]+)")


def _direzione_dopo(testo: str, fine: int) -> bool:
    """Dopo «°» c'è una direzione o «latitudine/longitudine» (eventualmente dopo «di»): sono gradi, non un ordinale."""
    m = _DOPO_IL_SEGNO.match(testo[fine:])
    return bool(m) and m.group(1).lower() in _GRADI


def applica(testo: str, ctx: Contesto) -> str:
    def numero(m: re.Match) -> str:
        return ctx.registra("numero", m.group(), "Numero " if m["n"] == "N" else "numero ")

    def con_segno(m: re.Match) -> str:
        n = int(m["n"])
        if n == 0:
            return m.group()
        if m["m"] == "°" and _direzione_dopo(m.string, m.end()):
            return ctx.registra("gradi", m.group(), f"{cardinale(n)} gradi")
        return ctx.registra("ordinali", m.group(), ordinale(n, "f" if m["m"] == "ª" else "m"))

    def esimo(m: re.Match) -> str:
        n = int(m["n"])
        if not 1 <= n <= MAX_CARDINALE:
            return m.group()
        genere, plurale = _GENERE_PLURALE[m["s"]]
        return ctx.registra("ordinali", m.group(), ordinale(n, genere, plurale))

    testo = _NUMERO_ABBREVIATO.sub(numero, testo)
    testo = _CON_SEGNO.sub(con_segno, testo)
    return _ESIMO.sub(esimo, testo)
