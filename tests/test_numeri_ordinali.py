# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Regola `ordinali` (passo 2d): «1°», «1ª», «20esimo», «n° 5», gradi."""
import pytest

from textprep import Rapporto
from textprep.numeri._base import Contesto
from textprep.numeri.ordinali import applica


def ord_(testo):
    r = Rapporto()
    return applica(testo, Contesto(r, 0)), r


@pytest.mark.parametrize("prima, dopo", [
    ("il 1° maggio", "il primo maggio"),
    ("il 2° piano", "il secondo piano"),
    ("la 3ª volta", "la terza volta"),
    ("il 21º anno", "il ventunesimo anno"),
    ("la 10ª edizione", "la decima edizione"),
    ("il 100° anniversario", "il centesimo anniversario"),
    ("1 ° posto", "primo posto"),
])
def test_ordinali_con_il_segno_e_genere(prima, dopo):
    out, r = ord_(prima)
    assert out == dopo and r.contatori["num_ordinali"] == 1


@pytest.mark.parametrize("prima, dopo", [
    ("il 20esimo anno", "il ventesimo anno"),
    ("la 20esima volta", "la ventesima volta"),
    ("i 20esimi", "i ventesimi"),
    ("le 20esime", "le ventesime"),
    ("il 100esimo", "il centesimo"),
    ("il 1000esimo", "il millesimo"),
])
def test_ordinali_con_esimo(prima, dopo):
    assert ord_(prima)[0] == dopo


@pytest.mark.parametrize("prima, dopo", [
    ("n° 5 e N° 7", "numero 5 e Numero 7"),
    ("il nº12", "il numero 12"),
])
def test_numero_abbreviato(prima, dopo):
    out, r = ord_(prima)
    assert out == dopo and r.contatori["num_numero"] == 2 - (1 if "nº" in prima else 0)


@pytest.mark.parametrize("prima, dopo", [
    ("a 30° nord", "a trenta gradi nord"),
    ("a 45° di latitudine, ovvero 45° sud", "a quarantacinque gradi di latitudine, ovvero quarantacinque gradi sud"),
    ("a 12° di longitudine", "a dodici gradi di longitudine"),
])
def test_gradi_davanti_a_una_direzione(prima, dopo):
    out, r = ord_(prima)
    assert out == dopo and r.contatori["num_gradi"] >= 1 and not r.contatori["num_ordinali"]


@pytest.mark.parametrize("testo", ["20°C", "il 0° piano", "12345° posto", "3,5° posto", "A1° posto", "a3esimo", "20esimoo"])
def test_non_si_toccano(testo):
    assert ord_(testo)[0] == testo


def test_idempotente():
    una = ord_("il 1° maggio, la 3ª volta, il 20esimo e n° 5")[0]
    assert ord_(una)[0] == una
