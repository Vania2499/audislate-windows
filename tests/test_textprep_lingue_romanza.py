# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase L5a: cardinali della famiglia «romanza» (fr, es) dalle tabelle; num2words è solo l'oracolo.

Le tabelle sono qui perché i pacchetti `fr` ed `es` arrivano con L5b e L5d; poi si spostano nei JSON.
"""
import copy
import random

import pytest

from textprep.lingue import PacchettoLinguaError
from textprep.lingue.numeri import NumeroNonSupportatoError, cardinale
from textprep.lingue.validazione import _valida_cardinali

FR = {
    "famiglia": "romanza", "meno": "moins",
    "unita": ["zéro", "un", "deux", "trois", "quatre", "cinq", "six", "sept", "huit", "neuf", "dix", "onze", "douze", "treize",
              "quatorze", "quinze", "seize", "dix-sept", "dix-huit", "dix-neuf"],
    "decine": ["vingt", "trente", "quarante", "cinquante", "soixante", "soixante", "quatre-vingt", "quatre-vingt"],
    "legame_decine": "-", "vigesimale": True, "et": "et", "plurale_ottanta": "quatre-vingts",
    "cento": "cent", "cento_plurale": "cents",
    "scale": [{"e": 3, "s": "mille", "uno_omesso": True}, {"e": 6, "s": "million", "p": "millions"},
              {"e": 9, "s": "milliard", "p": "milliards"}, {"e": 12, "s": "billion", "p": "billions"}],
}
ES = {
    "famiglia": "romanza", "meno": "menos",
    "unita": ["cero", "uno", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve", "diez", "once", "doce", "trece",
              "catorce", "quince", "dieciséis", "diecisiete", "dieciocho", "diecinueve", "veinte", "veintiuno", "veintidós",
              "veintitrés", "veinticuatro", "veinticinco", "veintiséis", "veintisiete", "veintiocho", "veintinueve"],
    "decine": ["veinte", "treinta", "cuarenta", "cincuenta", "sesenta", "setenta", "ochenta", "noventa"],
    "legame_decine": " y ",
    "centinaia": ["ciento", "doscientos", "trescientos", "cuatrocientos", "quinientos", "seiscientos", "setecientos",
                  "ochocientos", "novecientos"],
    "cento_esatto": "cien",
    "apocope": {"uno": "un", "veintiuno": "veintiún"},
    "scale": [{"e": 3, "s": "mil", "uno_omesso": True}, {"e": 6, "s": "millón", "p": "millones"},
              {"e": 12, "s": "billón", "p": "billones"}, {"e": 18, "s": "trillón", "p": "trillones"}],
}


def test_tabelle_valide():
    _valida_cardinali(FR, "fr")
    _valida_cardinali(ES, "es")


@pytest.mark.parametrize("n, atteso", [
    (0, "zéro"), (1, "un"), (16, "seize"), (21, "vingt et un"), (22, "vingt-deux"), (70, "soixante-dix"),
    (71, "soixante et onze"), (77, "soixante-dix-sept"), (80, "quatre-vingts"), (81, "quatre-vingt-un"),
    (91, "quatre-vingt-onze"), (99, "quatre-vingt-dix-neuf"), (100, "cent"), (101, "cent un"), (200, "deux cents"),
    (280, "deux cent quatre-vingts"), (1000, "mille"), (1001, "mille un"), (2000, "deux mille"), (80000, "quatre-vingt mille"),
    (200000, "deux cent mille"), (1_000_000, "un million"), (2_000_000, "deux millions"), (80_000_000, "quatre-vingts millions"),
    (200_000_000, "deux cents millions"), (1_000_000_000, "un milliard"), (-5, "moins cinq"),
])
def test_francese(n, atteso):
    assert cardinale(n, FR) == atteso


@pytest.mark.parametrize("n, atteso", [
    (0, "cero"), (1, "uno"), (16, "dieciséis"), (21, "veintiuno"), (30, "treinta"), (31, "treinta y uno"),
    (99, "noventa y nueve"), (100, "cien"), (101, "ciento uno"), (200, "doscientos"), (555, "quinientos cincuenta y cinco"),
    (1000, "mil"), (1001, "mil uno"), (2000, "dos mil"), (21000, "veintiún mil"), (31000, "treinta y un mil"),
    (100_000, "cien mil"), (101_000, "ciento un mil"), (1_000_000, "un millón"), (2_000_000, "dos millones"),
    (1_000_000_000, "mil millones"), (2_500_000_000, "dos mil quinientos millones"), (10 ** 12, "un billón"), (-5, "menos cinco"),
])
def test_spagnolo(n, atteso):
    assert cardinale(n, ES) == atteso


def test_troppo_grande():
    with pytest.raises(NumeroNonSupportatoError, match="troppo grande"):
        cardinale(10 ** 40, FR)


# ---------- oracolo num2words ----------
n2w = pytest.importorskip("num2words")


def _campioni():
    r = random.Random(7)
    return list(range(0, 10001)) + [r.randrange(10 ** 4, 10 ** 12) for _ in range(400)] + [10 ** k for k in range(3, 13)]


def _norma(testo: str) -> str:
    return testo.replace("-", " ").replace(",", "")


def test_oracolo_francese():
    diff = [n for n in _campioni() if _norma(cardinale(n, FR)) != _norma(n2w.num2words(n, lang="fr"))]
    assert diff == []


def test_oracolo_spagnolo():
    # num2words scrive «uno» davanti a «mil»/«millón» (veintiuno mil, un millón uno): la RAE vuole l'apocope, quindi lì differiamo.
    def senza_apocope(testo):
        return testo.replace("veintiún ", "veintiuno ").replace(" un mil", " uno mil").replace("ún mil", "uno mil")

    diff = []
    for n in _campioni():
        nostro, loro = cardinale(n, ES), n2w.num2words(n, lang="es")
        if nostro != loro and senza_apocope(nostro) != loro:
            diff.append((n, nostro, loro))
    assert diff == [], diff[:10]


# ---------- validatore ----------
@pytest.mark.parametrize("modifica, frammento", [
    (lambda c: c.pop("scale"), "scale"),
    (lambda c: c.update(unita=c["unita"][:19]), "20 o 30"),
    (lambda c: c.update(centinaia=["a"] * 9), "non entrambi"),
    (lambda c: c.update(scale=[{"e": 4, "s": "x"}]), "multiplo di 3"),
    (lambda c: c.update(scale=[{"e": 6, "s": "a"}, {"e": 3, "s": "b"}]), "crescente"),
    (lambda c: c.update(vigesimale="sì"), "vero o falso"),
    (lambda c: c.update(sorpresa=1), "sorpresa"),
])
def test_validatore_rifiuta(modifica, frammento):
    t = copy.deepcopy(FR)
    modifica(t)
    with pytest.raises(PacchettoLinguaError, match=frammento):
        _valida_cardinali(t, "fr")
