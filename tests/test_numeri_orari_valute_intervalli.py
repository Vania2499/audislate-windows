# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Regole `orari`, `valute`, `intervalli` (passo 2d)."""
import pytest

from textprep import Rapporto
from textprep.numeri import intervalli, orari, valute
from textprep.numeri._base import Contesto


def esegui(modulo, testo):
    r = Rapporto()
    return modulo.applica(testo, Contesto(r, 0)), r


# ---------- orari ----------

@pytest.mark.parametrize("prima, dopo", [
    ("alle 10:30", "alle dieci e trenta"),
    ("alle 10:00", "alle dieci"),
    ("ore 8:05", "ore otto e cinque"),
    ("0:30", "zero e trenta"),
    ("24:00", "ventiquattro"),
    ("alle 10.30", "alle dieci e trenta"),
    ("ore 8.05", "ore otto e cinque"),
    ("dalle 9.00 alle 17.30", "dalle nove alle diciassette e trenta"),
    ("verso le 20.15", "verso le venti e quindici"),
])
def test_orari(prima, dopo):
    out, r = esegui(orari, prima)
    assert out == dopo and r.contatori["num_orari"] >= 1


@pytest.mark.parametrize("testo", ["3:2", "25:00", "12:60", "10.30", "versione 3.60", "10:30:15", "A10:30", "1:123"])
def test_non_sono_orari(testo):
    assert esegui(orari, testo)[0] == testo


# ---------- valute ----------

@pytest.mark.parametrize("prima, dopo", [
    ("€5", "cinque euro"), ("5 €", "cinque euro"), ("€ 5", "cinque euro"), ("5€", "cinque euro"),
    ("$5", "cinque dollari"), ("£5", "cinque sterline"), ("2 £", "due sterline"),
    ("1 €", "un euro"), ("$1", "un dollaro"), ("£1", "una sterlina"),
    ("5,50 €", "cinque euro e cinquanta"), ("5,5 €", "cinque euro e cinquanta"),
    ("1,50 €", "un euro e cinquanta"), ("$5.50", "cinque dollari e cinquanta"),
    ("0,50 €", "cinquanta centesimi"), ("0,01 €", "un centesimo"),
    ("1.000 €", "mille euro"), ("€ 1.234,50", "milleduecentotrentaquattro euro e cinquanta"),
    ("1 000 €", "mille euro"), ("€ 12 500,50", "dodicimilacinquecento euro e cinquanta"),
    ("costa 12 € al kg", "costa dodici euro al kg"),
])
def test_valute(prima, dopo):
    out, r = esegui(valute, prima)
    assert out == dopo and r.contatori["num_valute"] == 1


@pytest.mark.parametrize("testo", ["007 €", "€uro", "il simbolo € da solo", "A5€", "1.234,567 €"])
def test_non_sono_importi(testo):
    assert esegui(valute, testo)[0] == testo


# ---------- intervalli ----------

@pytest.mark.parametrize("prima, dopo", [
    ("10-20 anni", "dieci a venti anni"),
    ("pagine 12-14", "pagine dodici a quattordici"),
    ("5-30", "cinque a trenta"),
    ("1861-1870", "milleottocentosessantuno a milleottocentosettanta"),
    ("tra 10-20", "tra dieci e venti"),
    ("fra 3-5 giorni", "fra tre e cinque giorni"),
    ("da 10-20", "da dieci a venti"),
    ("dal 1861-1870", "dal milleottocentosessantuno a milleottocentosettanta"),
    ("10-20%", "dieci a venti per cento"),
    ("3,5-4,5", "tre virgola cinque a quattro virgola cinque"),
    ("10–20 e 3—4", "dieci a venti e tre a quattro"),
])
def test_intervalli(prima, dopo):
    out, r = esegui(intervalli, prima)
    assert out == dopo and r.contatori["num_intervalli"] >= 1


@pytest.mark.parametrize("testo", [
    "10-5", "5-5", "02-1234567", "5-100", "COVID-19", "Boeing-747", "12-345678", "1-2-3x", "1-2-3", "10-20-30",
])
def test_non_sono_intervalli(testo):
    assert esegui(intervalli, testo)[0] == testo


def test_la_forma_predefinita_si_puo_cambiare(monkeypatch):
    monkeypatch.setattr(intervalli, "FORMA_PREDEFINITA", "da {a} a {b}")
    assert esegui(intervalli, "pagine 12-14")[0] == "pagine da dodici a quattordici"


def test_idempotenti():
    for modulo, testo in ((orari, "alle 10:30"), (valute, "5,50 € e $1"), (intervalli, "10-20 e tra 3-5")):
        una = esegui(modulo, testo)[0]
        assert esegui(modulo, una)[0] == una
