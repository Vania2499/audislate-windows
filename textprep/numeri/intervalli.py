# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Regola `intervalli`: «10-20» → «dieci a venti»; «tra 10-20» → «tra dieci e venti»; «da 10-20» → «da dieci a venti».

Solo se entrambi i lati sono numeri veri e il secondo è maggiore del primo e non ha più di una cifra in più
(«02-1234567» è un telefono, «COVID-19» non è un intervallo). Con «%» in fondo: «10-20%» → «dieci a venti per cento».
La forma predefinita è «X a Y»; per «da X a Y» cambiare FORMA_PREDEFINITA.
"""
from __future__ import annotations

import re

from ._base import Contesto
from .cardinali import leggi_numero

FORMA_PREDEFINITA = "{a} a {b}"
_NUMERO = r"\d+(?:,\d+)?"
_INTERVALLO = re.compile(
    rf"(?<![\w.,/:-])(?:(?P<pre>(?i:tra|fra|da|dal|dai|dallo|dalla|dalle|dagli))\s+)?"
    rf"(?P<a>{_NUMERO})\s?[-–—]\s?(?P<b>{_NUMERO})(?P<pct>\s?%)?(?![\w]|[.,]\d|[-–—]\d)")  # una catena «1-2-3» non è un intervallo


def _valore(t: str) -> float:
    return float(t.replace(",", "."))


def applica(testo: str, ctx: Contesto) -> str:
    def sost(m: re.Match) -> str:
        a, b = m["a"], m["b"]
        if (len(a) > 1 and a[0] == "0" and not a.startswith("0,")) or _valore(a) >= _valore(b):
            return m.group()
        if len(b.split(",")[0]) > len(a.split(",")[0]) + 1:
            return m.group()
        la, lb = leggi_numero(a), leggi_numero(b)
        if la is None or lb is None:
            return m.group()
        pre = m["pre"]
        if pre and pre.lower() in ("tra", "fra"):
            lettura = f"{pre} {la} e {lb}"
        elif pre:
            lettura = f"{pre} {la} a {lb}"
        else:
            lettura = FORMA_PREDEFINITA.format(a=la, b=lb)
        if m["pct"]:
            lettura += " per cento"
        return ctx.registra("intervalli", m.group(), lettura)

    return _INTERVALLO.sub(sost, testo)
