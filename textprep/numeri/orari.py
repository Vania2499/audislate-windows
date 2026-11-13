# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Regola `orari`: «10:30» → «dieci e trenta»; «10:00» → «dieci»; «alle 10.30», «ore 8.05» (il punto vale solo dopo
«ore», «alle», «dalle», «fino alle», «verso le»). Un rapporto come «3:2» (minuti a una cifra) non è un orario.
"""
from __future__ import annotations

import re

from ._base import Contesto
from .lettere import cardinale

_ORA = r"(?:[01]?\d|2[0-4])"
_MINUTI = r"[0-5]\d"
_DUE_PUNTI = re.compile(rf"(?<![\w.,:/-])(?P<h>{_ORA}):(?P<m>{_MINUTI})(?![\d:\w])")
_CON_PUNTO = re.compile(rf"(?P<c>\b(?i:ore|alle|dalle|fino alle|verso le)\s+)(?P<h>{_ORA})\.(?P<m>{_MINUTI})(?![\d:\w]|\.\d)")


def _leggi(h: str, m: str) -> str:
    ore = cardinale(int(h))
    return ore if m == "00" else f"{ore} e {cardinale(int(m))}"


def applica(testo: str, ctx: Contesto) -> str:
    def due_punti(m: re.Match) -> str:
        return ctx.registra("orari", m.group(), _leggi(m["h"], m["m"]))

    def con_punto(m: re.Match) -> str:
        return ctx.registra("orari", m.group(), m["c"] + _leggi(m["h"], m["m"]))

    return _CON_PUNTO.sub(con_punto, _DUE_PUNTI.sub(due_punti, testo))
