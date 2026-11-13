# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Pulizia di base: Unicode, spazi, righe spezzate riunite in paragrafi. Nessuna rimozione di contenuto."""
from __future__ import annotations

import re
import unicodedata

from .modelli import Rapporto

LUNGHEZZA_RIGA_PARAGRAFO = 160  # una riga più lunga non è un "a capo" di impaginazione: è un paragrafo intero
FRAZIONE_RIGA_CORTA = 0.6  # riga che chiude una frase ed è più corta di così (rispetto alla più lunga del blocco)

_LEGATURE = {"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl", "ﬅ": "st", "ﬆ": "st"}
_INVISIBILI = re.compile("[​-‏‪-‮⁠-⁤﻿­]")  # larghezza zero, direzione, trattino morbido
_CONTROLLO = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")  # tutti tranne \t \n \r
_SPAZI_STRANI = re.compile("[   -   　]")  # spazi tipografici
_BLOCCHI = re.compile(r"\n[ \t]*\n[\s]*")
_FINE_FRASE = tuple(".!?…»”\")")
_TRATTINO_A_CAPO = re.compile(r"[^\W\d_]-$")  # una lettera subito prima del trattino: spezzatura di parola
_DIALOGO = re.compile(r"^(?:[—–―]|-(?=\s|[A-ZÀ-Ý«\"“]))")
_INIZIO_FRASE = re.compile(r"^[A-ZÀ-Ý0-9«\"“(]")


def normalizza_unicode(testo: str, rapporto: Rapporto) -> str:
    """NFC, legature sciolte (ﬁ → fi), spazi esotici → spazio, caratteri invisibili e di controllo tolti."""
    testo = (testo.replace("\r\n", "\n").replace("\r", "\n")
             .replace(" ", "\n").replace(" ", "\n"))  # separatori di riga e di paragrafo Unicode
    nfc = unicodedata.normalize("NFC", testo)  # una lettera + accento combinato diventa un solo carattere
    rapporto.misura(testo, nfc)
    testo = nfc
    n = sum(testo.count(k) for k in _LEGATURE)
    sciolto = testo
    for k, v in _LEGATURE.items():
        sciolto = sciolto.replace(k, v)
    rapporto.conta("legature_sciolte", n)
    rapporto.misura(testo, sciolto)
    testo = sciolto
    n = len(_INVISIBILI.findall(testo)) + len(_CONTROLLO.findall(testo))
    pulito = _CONTROLLO.sub("", _INVISIBILI.sub("", testo))
    rapporto.conta("caratteri_invisibili_tolti", n)
    rapporto.misura(testo, pulito)
    return _SPAZI_STRANI.sub(" ", pulito)


def _riunisci(righe: list[str], rapporto: Rapporto) -> list[str]:
    """Righe di un blocco → paragrafi. Un a capo è una semplice impaginazione (si riunisce con uno spazio)
    tranne quando: le righe sono lunghe (ogni riga è un paragrafo), la riga dopo comincia con un trattino di
    dialogo, oppure la riga prima chiude una frase ed è molto più corta delle altre."""
    if len(righe) == 1:
        return righe
    massima = max(len(r) for r in righe)
    if massima > LUNGHEZZA_RIGA_PARAGRAFO:
        rapporto.conta("righe_lunghe_come_paragrafi", len(righe) - 1)
        return righe
    paragrafi = [righe[0]]
    for prec, r in zip(righe, righe[1:]):
        if _DIALOGO.match(r):
            rapporto.conta("a_capo_di_dialogo")
            paragrafi.append(r)
        elif prec.endswith(_FINE_FRASE) and len(prec) < FRAZIONE_RIGA_CORTA * massima and _INIZIO_FRASE.match(r):
            rapporto.conta("a_capo_dopo_riga_corta")
            paragrafi.append(r)
        elif _TRATTINO_A_CAPO.search(paragrafi[-1]):
            if r[:1].islower():  # «paro-\nla» → «parola»
                paragrafi[-1] = paragrafi[-1][:-1] + r
                rapporto.conta("trattini_a_capo_uniti")
            else:  # «Emilia-\nRomagna» → «Emilia-Romagna»
                paragrafi[-1] += r
                rapporto.conta("trattini_composti_mantenuti")
        else:
            paragrafi[-1] += " " + r
            rapporto.conta("righe_riunite")
    return paragrafi


def in_paragrafi(testo: str, rapporto: Rapporto) -> list[str]:
    """Paragrafi separati da righe vuote; a capo di impaginazione riuniti; spazi multipli ridotti a uno."""
    prima = testo
    paragrafi: list[str] = []
    for blocco in _BLOCCHI.split(testo.strip("\n")):
        righe = [" ".join(r.split()) for r in blocco.split("\n")]
        righe = [r for r in righe if r]
        if righe:
            paragrafi += _riunisci(righe, rapporto)
    rapporto.misura(prima, "".join(paragrafi))
    return [p for p in paragrafi if p.strip()]
