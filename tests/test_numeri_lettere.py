# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Numeri in lettere: cardinali, ordinali, cifra per cifra (passo 2d, `textprep.numeri.lettere`)."""
import re

import pytest

from textprep.numeri.lettere import MAX_CARDINALE, cardinale, cifre, ordinale


@pytest.mark.parametrize("n, parole", [
    (0, "zero"), (1, "uno"), (3, "tre"), (11, "undici"), (16, "sedici"), (19, "diciannove"), (20, "venti"),
    (21, "ventuno"), (23, "ventitré"), (28, "ventotto"), (33, "trentatré"), (40, "quaranta"), (81, "ottantuno"),
    (99, "novantanove"), (100, "cento"), (101, "centouno"), (108, "centootto"), (123, "centoventitré"),
    (180, "centottanta"), (181, "centottantuno"), (200, "duecento"), (280, "duecentottanta"),
    (999, "novecentonovantanove"), (1000, "mille"), (1001, "milleuno"), (1100, "millecento"),
    (1861, "milleottocentosessantuno"), (1998, "millenovecentonovantotto"), (2000, "duemila"),
    (2005, "duemilacinque"), (2021, "duemilaventuno"), (2023, "duemilaventitré"), (3003, "tremilatré"),
    (10000, "diecimila"), (21000, "ventunomila"), (23000, "ventitremila"), (100000, "centomila"),
    (100001, "centomilauno"), (1_000_000, "un milione"), (2_000_000, "due milioni"),
    (1_200_000, "un milione duecentomila"), (21_000_000, "ventuno milioni"), (23_000_000, "ventitré milioni"),
    (1_000_000_000, "un miliardo"), (2_000_000_000, "due miliardi"), (1_000_000_001, "un miliardo uno"),
    (1_500_000_000, "un miliardo cinquecento milioni"), (23_000_000_000, "ventitré miliardi"),
    (999_999_999_999, "novecentonovantanove miliardi novecentonovantanove milioni "
                      "novecentonovantanovemilanovecentonovantanove"),
])
def test_cardinali(n, parole):
    assert cardinale(n) == parole


def test_cardinale_fuori_intervallo():
    assert MAX_CARDINALE == 999_999_999_999
    for n in (-1, MAX_CARDINALE + 1):
        with pytest.raises(ValueError):
            cardinale(n)


def test_nessuna_cifra_in_cardinali_da_0_a_5000():
    for n in range(5001):
        assert re.fullmatch(r"[a-zé ]+", cardinale(n)), n


def test_cardinali_distinti_e_senza_spazi_sotto_il_milione():
    viste = set()
    for n in range(0, 1_000_000, 7):
        s = cardinale(n)
        assert " " not in s and s not in viste
        viste.add(s)


@pytest.mark.parametrize("n, m, f", [
    (1, "primo", "prima"), (2, "secondo", "seconda"), (10, "decimo", "decima"), (11, "undicesimo", "undicesima"),
    (14, "quattordicesimo", "quattordicesima"), (20, "ventesimo", "ventesima"), (21, "ventunesimo", "ventunesima"),
    (23, "ventitreesimo", "ventitreesima"), (26, "ventiseiesimo", "ventiseiesima"),
    (28, "ventottesimo", "ventottesima"), (100, "centesimo", "centesima"), (1000, "millesimo", "millesima"),
    (2000, "duemillesimo", "duemillesima"), (1_000_000, "un milionesimo", "un milionesima"),
    (1_000_000_000, "un miliardesimo", "un miliardesima"),
])
def test_ordinali(n, m, f):
    assert ordinale(n) == m and ordinale(n, "f") == f


def test_ordinali_al_plurale():
    assert ordinale(20, "m", True) == "ventesimi" and ordinale(20, "f", True) == "ventesime"
    assert ordinale(1, "m", True) == "primi" and ordinale(3, "f", True) == "terze"


def test_ordinale_fuori_intervallo():
    for n in (0, MAX_CARDINALE + 1):
        with pytest.raises(ValueError):
            ordinale(n)


def test_cifre_una_per_una():
    assert cifre("007") == "zero zero sette" and cifre("3331234567") == "tre tre tre uno due tre quattro cinque sei sette"
    assert cifre("1.5") == "uno cinque" and cifre("") == ""
