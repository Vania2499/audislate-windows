# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Versione B della prova: numeri, ordinali, anni e valute scritti in lettere con num2words.

Solo per la misura del passo 1, non è codice dell'app. Dove num2words non arriva (orari, percentuali, decimali,
numeri romani, date) ci sono regole minime scritte qui: nel resoconto si distingue «num2words» da «regola a mano».
Le abbreviazioni NON si toccano: num2words non le tratta.
"""
from __future__ import annotations

import re

from num2words import num2words

SEPARATORI_MIGLIAIA = {"en": ",", "fr": "   ", "es": ".", "de": "."}
SEPARATORE_DECIMALI = {"en": ".", "fr": ",", "es": ",", "de": ","}
PAROLA_DECIMALE = {"en": "point", "fr": "virgule", "es": "coma", "de": "Komma"}
PAROLA_PERCENTO = {"en": "percent", "fr": "pour cent", "es": "por ciento", "de": "Prozent"}
VALUTE = {"€": "EUR", "$": "USD", "£": "GBP"}
ROMANI_DOPO = {"en": "Chapter", "fr": "Chapitre", "es": "Capítulo", "de": "Kapitel"}
MESI_DE = "Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember"
ORDINALE_SUFFISSO = {
    "en": r"(?:st|nd|rd|th)",
    "fr": r"(?:er|ère|e|ème)",
    "es": r"(?:\.?º|\.?ª)",
}
NOME_VALUTA = {
    "en": {"EUR": "euros", "USD": "dollars", "GBP": "pounds"},
    "fr": {"EUR": "euros", "USD": "dollars", "GBP": "livres"},
    "es": {"EUR": "euros", "USD": "dólares", "GBP": "libras"},
    "de": {"EUR": "Euro", "USD": "Dollar", "GBP": "Pfund"},
}
VALORI_ROMANI = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}


def _romano(s: str) -> int:
    tot = 0
    for i, c in enumerate(s):
        v = VALORI_ROMANI[c]
        tot += -v if i + 1 < len(s) and VALORI_ROMANI[s[i + 1]] > v else v
    return tot


class Registro:
    """Conta cosa ha fatto num2words e cosa è fallito, per categoria."""

    def __init__(self) -> None:
        self.ok: dict[str, int] = {}
        self.errori: list[str] = []

    def segna(self, chiave: str) -> None:
        self.ok[chiave] = self.ok.get(chiave, 0) + 1


def _n2w(valore, lingua: str, reg: Registro, chiave: str, **kw) -> str | None:
    try:
        r = num2words(valore, lang=lingua, **kw)
    except Exception as e:  # noqa: BLE001 - serve il tipo dell'errore nel resoconto
        reg.errori.append(f"{chiave}: {type(e).__name__}")
        return None
    reg.segna(chiave)
    return r


def converti(testo: str, lingua: str, reg: Registro) -> str:
    sep_m = SEPARATORI_MIGLIAIA[lingua]
    sep_d = SEPARATORE_DECIMALI[lingua]

    def pulisci_numero(s: str) -> float | int:
        s = re.sub(f"[{re.escape(sep_m)}]", "", s)
        s = s.replace(sep_d, ".")
        return float(s) if "." in s else int(s)

    num = rf"\d{{1,3}}(?:[{re.escape(sep_m)}]\d{{3}})+(?:{re.escape(sep_d)}\d+)?|\d+(?:{re.escape(sep_d)}\d+)?"

    # Valute (num2words, to="currency")
    def valuta(m: re.Match) -> str:
        n, sym = (m.group("n1"), m.group("s1")) if m.group("n1") else (m.group("n2"), m.group("s2"))
        v = pulisci_numero(n)
        if isinstance(v, int):  # num2words legge un intero come centesimi: cardinale + nome della valuta (regola a mano)
            r = _n2w(v, lingua, reg, "valuta_intera")
            return f"{r} {NOME_VALUTA[lingua][VALUTE[sym]]}" if r else m.group(0)
        r = _n2w(v, lingua, reg, "valuta", to="currency", currency=VALUTE[sym])
        return r if r is not None else m.group(0)

    testo = re.sub(rf"(?P<n1>{num})\s?(?P<s1>[€$£])|(?P<s2>[€$£])\s?(?P<n2>{num})", valuta, testo)

    # Percentuali (num2words per il numero, parola a mano)
    def perc(m: re.Match) -> str:
        r = _n2w(pulisci_numero(m.group(1)), lingua, reg, "perc")
        return f"{r} {PAROLA_PERCENTO[lingua]}" if r else m.group(0)

    testo = re.sub(rf"({num})\s?%", perc, testo)

    # Orari (regola a mano, numeri con num2words)
    def ora(m: re.Match) -> str:
        h, mi = int(m.group(1)), int(m.group(2))
        sh, sm = _n2w(h, lingua, reg, "ora"), _n2w(mi, lingua, reg, "ora") if mi else ""
        if lingua == "en" and sm and mi < 10:
            sm = "oh " + sm
        if sh is None or sm is None:
            return m.group(0)
        if lingua == "fr":
            return f"{sh} heures {sm}".strip()
        if lingua == "de":
            return f"{sh} Uhr {sm}".strip()
        if lingua == "es":
            return f"{sh} y {sm}" if mi else sh
        return f"{sh} {sm}".strip()

    testo = re.sub(r"\b(\d{1,2}):(\d{2})\b", ora, testo)

    # Numeri romani dopo «Capitolo» (regola a mano)
    def romano(m: re.Match) -> str:
        r = _n2w(_romano(m.group(2)), lingua, reg, "romano")
        return f"{m.group(1)} {r}" if r else m.group(0)

    testo = re.sub(rf"\b({ROMANI_DOPO[lingua]})\s+([IVXLC]+)\b", romano, testo)

    # Ordinali
    if lingua in ORDINALE_SUFFISSO:
        def ordinale(m: re.Match) -> str:
            r = _n2w(int(m.group(1)), lingua, reg, "ord", to="ordinal")
            return r if r else m.group(0)

        testo = re.sub(rf"\b(\d+){ORDINALE_SUFFISSO[lingua]}(?!\w)", ordinale, testo)
    else:  # tedesco: «3.» seguito da mese o sostantivo noto, o in fine di gruppo («dem 2.»)
        def ordinale_de(m: re.Match) -> str:
            r = _n2w(int(m.group(1)), lingua, reg, "ord", to="ordinal")
            if not r:
                return m.group(1) + "." + m.group(2)
            return r + ("." if m.end() == len(m.string) else "") + m.group(2)

        testo = re.sub(rf"\b(\d{{1,2}})\.((?=\s+(?:{MESI_DE}|Stock|Platz|Mal|Jahrhundert)\b)|(?=\s+im\b)|(?=[ ,]|$))",
                       lambda m: ordinale_de(m), testo)

    # Anni: 4 cifre isolate tra 1100 e 2099
    def anno(m: re.Match) -> str:
        n = int(m.group(0))
        r = _n2w(n, lingua, reg, "anno", to="year") if lingua in ("en", "de") else None
        if r is None:
            r = _n2w(n, lingua, reg, "anno_cardinale")
        return r if r else m.group(0)

    testo = re.sub(r"(?<![\d.,])(?:1[1-9]\d\d|20\d\d)(?![\d.,]\d)", anno, testo)

    # Decimali e interi
    def decimale(m: re.Match) -> str:
        v = pulisci_numero(m.group(0))
        if isinstance(v, int):
            r = _n2w(v, lingua, reg, "card")
            return r if r else m.group(0)
        intero, frac = m.group(0).replace(sep_m, "").split(sep_d)
        a = _n2w(int(intero), lingua, reg, "dec")
        b = " ".join(_n2w(int(c), lingua, reg, "dec") or c for c in frac) if frac.startswith("0") else _n2w(int(frac), lingua, reg, "dec")
        return f"{a} {PAROLA_DECIMALE[lingua]} {b}" if a and b else m.group(0)

    testo = re.sub(num, decimale, testo)
    return testo
