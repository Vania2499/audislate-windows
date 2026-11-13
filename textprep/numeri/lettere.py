# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Numeri in lettere: cardinali, ordinali, cifra per cifra. Nessuna dipendenza esterna."""
from __future__ import annotations

import re

_UNITA = ["zero", "uno", "due", "tre", "quattro", "cinque", "sei", "sette", "otto", "nove", "dieci", "undici",
          "dodici", "tredici", "quattordici", "quindici", "sedici", "diciassette", "diciotto", "diciannove"]
_DECINE = ["", "", "venti", "trenta", "quaranta", "cinquanta", "sessanta", "settanta", "ottanta", "novanta"]
_ORDINALI = {1: "primo", 2: "secondo", 3: "terzo", 4: "quarto", 5: "quinto", 6: "sesto", 7: "settimo", 8: "ottavo",
             9: "nono", 10: "decimo"}
MAX_CARDINALE = 999_999_999_999  # novecentonovantanove miliardi...; oltre si legge cifra per cifra


def _sotto_mille(n: int) -> str:
    c, r = divmod(n, 100)
    s = ""
    if c:
        s = "cento" if c == 1 else _UNITA[c] + "cento"
    if r:
        if r < 20:
            s += _UNITA[r]
        else:
            d, u = divmod(r, 10)
            dec = _DECINE[d]
            if c and d == 8:
                s = s[:-1]  # cento + ottanta = centottanta
            if u in (1, 8):
                dec = dec[:-1]  # ventuno, ventotto
            s += dec + (_UNITA[u] if u else "")
    return s


def _senza_accento(n: int) -> str:
    if n == 0:
        return "zero"
    miliardi, resto = divmod(n, 1_000_000_000)
    milioni, resto = divmod(resto, 1_000_000)
    migliaia, unita = divmod(resto, 1000)
    parti = []
    if miliardi:
        parti.append("un miliardo" if miliardi == 1 else _sotto_mille(miliardi) + " miliardi")
    if milioni:
        parti.append("un milione" if milioni == 1 else _sotto_mille(milioni) + " milioni")
    sotto = ""
    if migliaia:
        sotto += "mille" if migliaia == 1 else _sotto_mille(migliaia) + "mila"
    if unita:
        sotto += _sotto_mille(unita)
    if sotto:
        parti.append(sotto)
    return " ".join(parti)


def _accenti(s: str) -> str:
    """«ventitre» → «ventitré» a fine parola (non «tre» da solo, non «ventitremila»)."""
    return re.sub(r"\b(\w+)tre\b", lambda m: m.group(0)[:-3] + "tré", s)


def cardinale(n: int) -> str:
    if not 0 <= n <= MAX_CARDINALE:
        raise ValueError(n)
    return _accenti(_senza_accento(n))


def ordinale(n: int, genere: str = "m", plurale: bool = False) -> str:
    """Ordinale: «quattordicesimo»; genere "f": «quattordicesima»; plurale: «quattordicesimi»/«quattordicesime»."""
    if not 1 <= n <= MAX_CARDINALE:
        raise ValueError(n)
    if n in _ORDINALI:
        s = _ORDINALI[n]
    else:
        c = _senza_accento(n)
        if c.endswith(("tre", "sei")):
            s = c + "esimo"
        elif c.endswith("mila"):
            s = c[:-4] + "millesimo"
        else:
            s = c[:-1] + "esimo"  # undici → undicesimo, cento → centesimo, milione → milionesimo
    if genere == "f":
        s = s[:-1] + "a"
    if plurale:
        s = s[:-1] + ("e" if genere == "f" else "i")
    return s


def cifre(t: str) -> str:
    """Cifra per cifra: «007» → «zero zero sette». Ignora ciò che non è una cifra."""
    return " ".join(_UNITA[int(c)] for c in t if c.isdigit())
