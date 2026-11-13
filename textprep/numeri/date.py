# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Regola `date`: giorni, mesi, anni.

- «1 maggio» → «primo maggio»; gli altri giorni (2-31) davanti a un mese in cardinale («17 marzo» → «diciassette marzo»).
- Date numeriche «17/03/1861», «25.12.2020», «3-4-2000» (giorno 1-31, mese 1-12, anno 1000-2099).
- Anni a quattro cifre dopo un mese o dopo «nel», «del», «dal», «al», «fino al», «anno», «dopo il», «prima del»...
  (stesse parole di un cardinale: serve a classificarli come anni nel rapporto).
- Decenni: «anni '60», «anni 60» → «anni sessanta»; anno abbreviato: «nel '68» → «nel sessantotto».
"""
from __future__ import annotations

import re

from ._base import Contesto
from .lettere import cardinale

MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre",
        "novembre", "dicembre"]
_MESE = "(?:" + "|".join(MESI) + ")"
_PRIMA = r"(?<![\w.,/:'’-])"  # non attaccato a un'altra cifra, lettera o separatore
_DATA = re.compile(r"(?<![\w.,/-])(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})(?!\w)")
_DECENNIO = re.compile(r"\b(?P<a>anni)\s+['’]?(?P<d>[1-9]0)\b(?![\d%'’]|[.,]\d)", re.I)
_ANNO_ABBREVIATO = re.compile(r"(?<![\w'’])['’](?P<n>\d{2})\b(?![\d%'’]|[.,]\d)")
_PRIMO = re.compile(_PRIMA + r"1(?![\d.,/%:°ºª\w-])\s+(?P<m>" + _MESE + r")\b", re.I)
_GIORNO = re.compile(_PRIMA + r"(?P<g>\d{1,2})(?![\d.,/%:°ºª\w-])\s+(?P<m>" + _MESE + r")\b", re.I)
_ANNO_DOPO_MESE = re.compile(r"\b(?P<m>" + _MESE + r")\s+(?P<a>[12]\d{3})\b(?![.,/:-]?\d)", re.I)
_CONTESTI_ANNO = (r"nel(?: corso del)?|nell['’]anno|del|dell['’]anno|dal|dall['’]anno|al|all['’]anno|fino al|sino al|"
                  r"dopo il|prima del|entro il|verso il|intorno al|durante il|anno")
_ANNO_IN_CONTESTO = re.compile(r"(?P<c>\b(?:" + _CONTESTI_ANNO + r")\s+)(?P<a>[12]\d{3})\b(?![.,/:-]?\d)", re.I)


def applica(testo: str, ctx: Contesto) -> str:
    def data(m: re.Match) -> str:
        g, mese, anno = int(m[1]), int(m[2]), int(m[3])
        if not (1 <= g <= 31 and 1 <= mese <= 12 and 1000 <= anno <= 2099):
            return m.group()
        giorno = "primo" if g == 1 else cardinale(g)
        return ctx.registra("date", m.group(), f"{giorno} {MESI[mese - 1]} {cardinale(anno)}")

    def decennio(m: re.Match) -> str:
        return ctx.registra("decenni", m.group(), f"{m['a']} {cardinale(int(m['d']))}")

    def abbreviato(m: re.Match) -> str:
        return ctx.registra("anni_abbreviati", m.group(), cardinale(int(m["n"])))

    def primo(m: re.Match) -> str:
        return ctx.registra("primo", m.group(), f"primo {m['m']}")

    def giorno(m: re.Match) -> str:
        g = int(m["g"])
        if not 2 <= g <= 31:
            return m.group()
        return ctx.registra("giorni", m.group(), f"{cardinale(g)} {m['m']}")

    def anno_dopo_mese(m: re.Match) -> str:
        return ctx.registra("anni", m.group(), f"{m['m']} {cardinale(int(m['a']))}")

    def anno_in_contesto(m: re.Match) -> str:
        return ctx.registra("anni", m.group(), f"{m['c']}{cardinale(int(m['a']))}")

    testo = _DATA.sub(data, testo)
    testo = _DECENNIO.sub(decennio, testo)
    testo = _ANNO_ABBREVIATO.sub(abbreviato, testo)
    testo = _PRIMO.sub(primo, testo)
    testo = _GIORNO.sub(giorno, testo)
    testo = _ANNO_DOPO_MESE.sub(anno_dopo_mese, testo)
    return _ANNO_IN_CONTESTO.sub(anno_in_contesto, testo)
