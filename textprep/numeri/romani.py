# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Regola `romani`: numeri romani solo ben formati e in contesto esplicito.

Contesti: dopo «capitolo», «parte», «libro», «volume», «secolo»...; prima di «secolo», «millennio»; «II guerra mondiale»;
un nome di sovrano o papa seguito da un romano («Vittorio Emanuele II», «Luigi XIV»). Da soli («I», «DI», «MI»...) non
sono numeri: «I PROMESSI SPOSI» e «DI NUOVO» non cambiano. Anche nei contesti, «DI», «MI», «LI», «CD», «MD», «MM», «DC»
e le lettere L, C, D, M da sole non si convertono mai (sono parole, sigle o numeri implausibili).
Capitolo/parte/libro/secolo: ordinale o cardinale (`Contesto.romani_come`); sovrani e guerre sempre ordinale.
"""
from __future__ import annotations

import re
from collections.abc import Callable

from ._base import Contesto
from .lettere import cardinale, ordinale

ESCLUSI = frozenset({"DI", "MI", "LI", "CD", "MD", "MM", "DC", "L", "C", "D", "M"})
_ROMANO = re.compile(r"M{0,3}(?:CM|CD|D?C{0,3})(?:XC|XL|L?X{0,3})(?:IX|IV|V?I{0,3})")
_VALORI = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
_R = r"[IVXLCDM]{1,8}"
_NON_ALFANUMERICO = r"(?![\w'’])"
_FEMMINILI = {"parte", "sezione", "scena", "lezione"}
_NOMI_REGALI = ("Carlo|Luigi|Enrico|Federico|Filippo|Giovanni|Paolo|Pio|Leone|Benedetto|Gregorio|Clemente|Urbano|"
                "Innocenzo|Alessandro|Umberto|Emanuele|Napoleone|Ferdinando|Francesco|Giuseppe|Guglielmo|Edoardo|"
                "Alfonso|Pietro|Nicola|Ludovico|Giulio|Sisto|Bonifacio|Adriano|Eugenio|Callisto|Celestino|Martino|"
                "Teodoro|Giorgio|Ruggero|Massimiliano|Rodolfo|Ottone|Elisabetta|Maria|Vittoria|Caterina|Isabella")
_NOMI_FEMMINILI = {"Elisabetta", "Maria", "Vittoria", "Caterina", "Isabella"}


def da_romano(s: str) -> int | None:
    """Valore di un numero romano scritto correttamente, altrimenti None."""
    if not s or not _ROMANO.fullmatch(s):
        return None
    tot = 0
    for i, c in enumerate(s):
        v = _VALORI[c]
        tot += -v if i + 1 < len(s) and _VALORI[s[i + 1]] > v else v
    return tot


def _valore(r: str, massimo: int) -> int | None:
    if r in ESCLUSI:
        return None
    v = da_romano(r)
    return v if v is not None and 1 <= v <= massimo else None


def _lettura(v: int, ctx: Contesto, genere: str = "m", sempre_ordinale: bool = False) -> str:
    if sempre_ordinale or ctx.romani_come != "cardinale":
        return ordinale(v, genere)
    return cardinale(v)


def _regole() -> list[tuple[re.Pattern, Callable[[re.Match, Contesto], str | None]]]:
    r: list[tuple[re.Pattern, Callable[[re.Match, Contesto], str | None]]] = []

    def dopo_parola(m: re.Match, ctx: Contesto) -> str | None:
        parola = m["w"].lower()
        v = _valore(m["r"], 30 if parola == "secolo" else 99)
        if v is None:
            return None
        return f"{m['w']} {_lettura(v, ctx, 'f' if parola in _FEMMINILI else 'm')}"
    r.append((re.compile(rf"(?P<w>\b(?i:capitolo|libro|volume|tomo|canto|atto|parte|sezione|scena|lezione|secolo)\b)"
                         rf"\s+(?P<r>{_R})\b{_NON_ALFANUMERICO}"), dopo_parola))

    def secoli_coppia(m: re.Match, ctx: Contesto) -> str | None:
        a, b = _valore(m["r"], 30), _valore(m["r2"], 30)
        if a is None or b is None:
            return None
        return f"{m['w']} {_lettura(a, ctx)}{m['sep']}{_lettura(b, ctx)}"
    r.append((re.compile(rf"(?P<w>\b(?i:secoli)\b)\s+(?P<r>{_R})(?P<sep>\s*(?:e|-|–)\s*)(?P<r2>{_R})\b{_NON_ALFANUMERICO}"),
              secoli_coppia))

    def prima_di(m: re.Match, ctx: Contesto) -> str | None:
        v = _valore(m["r"], 9 if m["w"].lower().startswith("mill") else 30)
        return None if v is None else f"{_lettura(v, ctx)} {m['w']}"
    r.append((re.compile(rf"(?<![\w'’])(?P<r>{_R})\s+(?P<w>(?i:secolo|secoli|millennio|millenni))\b"), prima_di))

    def guerra(m: re.Match, ctx: Contesto) -> str | None:
        v = _valore(m["r"], 4)
        return None if v is None else f"{ordinale(v, 'f')} {m['w']}"
    r.append((re.compile(r"(?<![\w'’])(?P<r>[IVX]{1,4})\s+(?P<w>(?i:guerra\s+mondiale))\b"), guerra))

    def regnale(m: re.Match, ctx: Contesto) -> str | None:
        v = _valore(m["r"], 30)
        if v is None or (len(m["r"]) == 1 and m["r"] not in "IVX"):
            return None
        return f"{m['n']} {ordinale(v, 'f' if m['n'] in _NOMI_FEMMINILI else 'm')}"
    r.append((re.compile(rf"(?P<n>\b(?:{_NOMI_REGALI}))\s+(?P<r>{_R})\b{_NON_ALFANUMERICO}"), regnale))
    return r


_REGOLE = _regole()


def applica(testo: str, ctx: Contesto) -> str:
    def sost(m: re.Match, f: Callable[[re.Match, Contesto], str | None]) -> str:
        nuovo = f(m, ctx)
        return m.group() if nuovo is None else ctx.registra("romani", m.group(), nuovo)

    for rx, f in _REGOLE:
        testo = rx.sub(lambda m, f=f: sost(m, f), testo)
    return testo
