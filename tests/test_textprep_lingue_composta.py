# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase L5c-1: cardinali della famiglia «composta» (tedesco) dalle tabelle; num2words è solo l'oracolo.

Le tabelle sono provvisorie, qui nel test: si spostano in `de.json` con L5c-2.
"""
import copy
import random
import re

import pytest

from textprep.lingue import PacchettoLinguaError
from textprep.lingue.numeri import NumeroNonSupportatoError, cardinale
from textprep.lingue.validazione import _valida_cardinali

DE = {
    "famiglia": "composta", "meno": "minus",
    "unita": ["null", "eins", "zwei", "drei", "vier", "fünf", "sechs", "sieben", "acht", "neun", "zehn", "elf", "zwölf",
              "dreizehn", "vierzehn", "fünfzehn", "sechzehn", "siebzehn", "achtzehn", "neunzehn"],
    "decine": ["zwanzig", "dreißig", "vierzig", "fünfzig", "sechzig", "siebzig", "achtzig", "neunzig"],
    "und": "und", "ein": "ein", "eine": "eine", "hundert": "hundert", "tausend": "tausend",
    "scale": [
        {"e": 6, "s": "Million", "p": "Millionen"}, {"e": 9, "s": "Milliarde", "p": "Milliarden"},
        {"e": 12, "s": "Billion", "p": "Billionen"}, {"e": 15, "s": "Billiarde", "p": "Billiarden"},
        {"e": 18, "s": "Trillion", "p": "Trillionen"}, {"e": 21, "s": "Trilliarde", "p": "Trilliarden"},
    ],
}


def test_tabelle_valide():
    _valida_cardinali(DE, "de")


@pytest.mark.parametrize("n, atteso", [
    (0, "null"), (1, "eins"), (12, "zwölf"), (16, "sechzehn"), (17, "siebzehn"), (20, "zwanzig"), (21, "einundzwanzig"),
    (30, "dreißig"), (60, "sechzig"), (70, "siebzig"), (99, "neunundneunzig"), (100, "einhundert"), (101, "einhunderteins"),
    (111, "einhundertelf"), (200, "zweihundert"), (321, "dreihunderteinundzwanzig"), (1000, "eintausend"),
    (1001, "eintausendeins"), (2000, "zweitausend"), (21000, "einundzwanzigtausend"), (100_000, "einhunderttausend"),
    (999_999, "neunhundertneunundneunzigtausendneunhundertneunundneunzig"), (1_000_000, "eine Million"),
    (1_000_001, "eine Million eins"), (2_000_000, "zwei Millionen"), (21_000_000, "einundzwanzig Millionen"),
    (1_001_000, "eine Million eintausend"), (1_000_000_000, "eine Milliarde"), (2_000_000_000, "zwei Milliarden"),
    (10 ** 12, "eine Billion"), (-5, "minus fünf"),
])
def test_tedesco(n, atteso):
    assert cardinale(n, DE) == atteso


def test_troppo_grande():
    with pytest.raises(NumeroNonSupportatoError, match="troppo grande"):
        cardinale(10 ** 40, DE)


def test_il_tipo_non_intero_e_rifiutato():
    with pytest.raises(TypeError):
        cardinale(1.5, DE)


def test_tabelle_non_mutate():
    copia = copy.deepcopy(DE)
    cardinale(1_234_567_890, DE)
    assert DE == copia


@pytest.mark.parametrize("modifica", [
    lambda c: c.pop("und"), lambda c: c.pop("eine"), lambda c: c.update(unita=c["unita"][:19]), lambda c: c.update(extra="x"),
    lambda c: c["scale"][0].pop("p"), lambda c: c["scale"][0].update(e=3), lambda c: c["scale"][1].update(e=6),
    lambda c: c["scale"][1].update(e=10), lambda c: c.update(scale=[]), lambda c: c.update(decine=c["decine"][:7]),
])
def test_validatore_rifiuta_tabelle_sbagliate(modifica):
    c = copy.deepcopy(DE)
    modifica(c)
    with pytest.raises(PacchettoLinguaError):
        _valida_cardinali(c, "de")


# ---------- oracolo num2words ----------
n2w = pytest.importorskip("num2words")


def _campioni():
    r = random.Random(7)
    return list(range(0, 10001)) + [r.randrange(10 ** 4, 10 ** 12) for _ in range(400)] + [10 ** k for k in range(3, 13)]


def _normalizza_oracolo(testo):
    """Due errori noti di num2words (la forma giusta è la nostra): «…einstausend» e «…eins Millionen» (le scale sono femminili)."""
    testo = re.sub(r"einstausend", "eintausend", testo)
    return re.sub(r"eins (?=(?:Million|Milliard|Billion|Billiard|Trillion|Trilliard))", "eine ", testo)


def test_oracolo_num2words():
    diversi = [(n, cardinale(n, DE), _normalizza_oracolo(n2w.num2words(n, lang="de"))) for n in _campioni()]
    diversi = [d for d in diversi if d[1].replace(" ", "") != d[2].replace(" ", "")]
    assert diversi[:10] == [], f"{len(diversi)} differenze"


def test_scale_femminili_dopo_un_numero_che_finisce_in_uno():
    assert cardinale(101_000_000, DE) == "einhunderteine Millionen"
    assert cardinale(901_408_323_431, DE).startswith("neunhunderteine Milliarden ")
    assert cardinale(21_000_000, DE) == "einundzwanzig Millionen"
