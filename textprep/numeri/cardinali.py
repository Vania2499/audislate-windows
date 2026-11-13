# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Regola `cardinali`: interi (anche anni), migliaia con il punto, decimali con la virgola, percentuali, versioni.

«1.000» → «mille»; «3,5» → «tre virgola cinque»; «50%» → «cinquanta per cento»; «3.6» → «tre punto sei»; «1,2,3» →
«uno, due, tre». Un numero con zeri iniziali («007») o di 10 cifre senza separatori si legge cifra per cifra (codici,
telefoni) e va in `Rapporto.da_rivedere`. Cifre attaccate a lettere o dentro indirizzi non si toccano qui: le legge
la regola `residui`.
"""
from __future__ import annotations

import re

from ._base import NON_ALFANUMERICO_DOPO, NON_ALFANUMERICO_PRIMA, Contesto, in_indirizzo
from .lettere import MAX_CARDINALE, cardinale, cifre
from .uno import leggi_uno

# Migliaia separate da uno spazio («11 000», «1 234 567»: la tipografia italiana), poi il numero generico.
_TOKEN = re.compile(rf"{NON_ALFANUMERICO_PRIMA}(?P<n>\d{{1,3}}(?: \d{{3}})+(?:,\d+)?|\d(?:[\d.,]*\d)?)(?P<pct>\s?%)?"
                    rf"{NON_ALFANUMERICO_DOPO}")
_MIGLIAIA = re.compile(r"\d{1,3}(?:\.\d{3})+")
_MIGLIAIA_CON_SPAZI = re.compile(r"\d{1,3}(?: \d{3})+(?:,\d+)?")
_DECIMALE = re.compile(r"(\d{1,3}(?:\.\d{3})*|\d+),(\d+)")
_VERSIONE = re.compile(r"\d+(?:\.\d+)+")
_LISTA = re.compile(r"\d+(?:,\d+){2,}")


def _gruppo_punto(g: str) -> str:
    """Un gruppo di «3.6», «1.2.3», «3.1415»: fino a due cifre cardinale, oltre cifra per cifra."""
    return cardinale(int(g)) if len(g) <= 2 and not (len(g) == 2 and g[0] == "0") else cifre(g)


def _decimali(d: str) -> str:
    zeri = len(d) - len(d.lstrip("0"))
    resto = d[zeri:]
    if not resto:
        return " ".join(["zero"] * zeri)
    parte = cardinale(int(resto)) if len(resto) <= (2 if zeri else 3) else cifre(resto)
    return ("zero " * zeri) + parte


def classifica(t: str) -> tuple[str, str] | None:
    """(lettura, categoria) di un token numerico; None se non lo so leggere. Categorie: interi, decimali, versioni,
    liste, cifre (cifra per cifra: zeri iniziali o troppo lungo)."""
    if _MIGLIAIA_CON_SPAZI.fullmatch(t):
        t = t.replace(" ", ".")  # «11 000» → «11.000»
    if t.isdigit():
        if len(t) > 1 and t[0] == "0":
            return cifre(t), "cifre"
        if len(t) >= 10:
            return cifre(t), "cifre"  # telefoni, codici: con 10 cifre o più senza separatori
        return cardinale(int(t)), "interi"
    if _MIGLIAIA.fullmatch(t):
        n = int(t.replace(".", ""))
        return (cardinale(n), "interi") if n <= MAX_CARDINALE else (cifre(t), "cifre")
    m = _DECIMALE.fullmatch(t)
    if m:
        intero = classifica(m.group(1))
        return None if intero is None else (f"{intero[0]} virgola {_decimali(m.group(2))}", "decimali")
    if _VERSIONE.fullmatch(t):
        return " punto ".join(_gruppo_punto(g) for g in t.split(".")), "versioni"
    if _LISTA.fullmatch(t):
        return ", ".join(cardinale(int(g)) if not (len(g) > 1 and g[0] == "0") else cifre(g)
                         for g in t.split(",")), "liste"
    return None


def leggi_numero(t: str) -> str | None:
    c = classifica(t)
    return None if c is None else c[0]


def applica(testo: str, ctx: Contesto, con_uno: bool = True) -> str:
    def sost(m: re.Match) -> str:
        if in_indirizzo(m.string, m.start(), m.end()):
            return m.group()  # le cifre di un indirizzo le legge `residui`
        t = m["n"]
        c = classifica(t)
        if c is None:
            return m.group()
        lettura, categoria = c
        if m["pct"]:
            return ctx.registra("percentuali", m.group(), lettura + " per cento")
        if t == "1" and con_uno:
            return leggi_uno(m.string, m.end(), ctx)  # registra da sé: `uno` o `uno_incerto`
        if categoria == "cifre":
            ctx.nota("cifre_a_una_a_una", t)
            return ctx.registra("cifre_a_una_a_una", m.group(), lettura)
        return ctx.registra(categoria, m.group(), lettura)

    testo = _TOKEN.sub(sost, testo)
    return re.sub(r"\bun' (?=[A-Za-zÀ-ÿ])", "un'", testo)  # «1 ora» → «un' ora» → «un'ora»
