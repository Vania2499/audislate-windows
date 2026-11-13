# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Regola `date` (passo 2d): giorni, mesi, anni, decenni."""
import pytest

from textprep import Rapporto
from textprep.numeri._base import Contesto
from textprep.numeri.date import applica


def dat(testo):
    r = Rapporto()
    return applica(testo, Contesto(r, 0)), r


@pytest.mark.parametrize("prima, dopo", [
    ("il 1 maggio", "il primo maggio"),
    ("il 1 Maggio", "il primo Maggio"),
    ("il 17 marzo", "il diciassette marzo"),
    ("il 31 dicembre", "il trentuno dicembre"),
    ("il 2 giugno 1946", "il due giugno millenovecentoquarantasei"),
    ("il 1 gennaio 2020", "il primo gennaio duemilaventi"),
    ("a marzo 1861", "a marzo milleottocentosessantuno"),
])
def test_giorni_e_mesi(prima, dopo):
    assert dat(prima)[0] == dopo


@pytest.mark.parametrize("testo", ["il 32 maggio", "il 0 maggio", "11 maggioranza", "il 1,5 maggio", "A1 maggio"])
def test_giorni_non_validi_non_si_toccano(testo):
    assert dat(testo)[0] == testo


@pytest.mark.parametrize("prima, dopo", [
    ("nel 1998", "nel millenovecentonovantotto"),
    ("nel 1998.", "nel millenovecentonovantotto."),
    ("del 1861", "del milleottocentosessantuno"),
    ("dal 1861 al 1870", "dal milleottocentosessantuno al milleottocentosettanta"),
    ("fino al 1900", "fino al millenovecento"),
    ("anno 2000", "anno duemila"),
    ("dopo il 1945 e prima del 1989", "dopo il millenovecentoquarantacinque e prima del millenovecentottantanove"),
    ("entro il 2030", "entro il duemilatrenta"),
    ("nell'anno 1990", "nell'anno millenovecentonovanta"),
    ("nel corso del 1943", "nel corso del millenovecentoquarantatré"),
])
def test_anni_nei_contesti_espliciti(prima, dopo):
    out, r = dat(prima)
    assert out == dopo and r.contatori["num_anni"] >= 1


@pytest.mark.parametrize("testo", ["con 1998 euro", "il numero 1998", "nel 1998-1999", "nel 1.998", "nel 19980"])
def test_quattro_cifre_senza_contesto_o_con_altro_attaccato_non_sono_anni_qui(testo):
    assert dat(testo)[0] == testo  # i numeri generici li legge la regola `cardinali`


@pytest.mark.parametrize("prima, dopo", [
    ("anni '60", "anni sessanta"),
    ("negli anni 80", "negli anni ottanta"),
    ("gli anni ’90", "gli anni novanta"),
    ("Anni '20 e anni '30", "Anni venti e anni trenta"),
    ("negli anni '60.", "negli anni sessanta."),          # a fine frase
    ("erano gli anni 70, poi", "erano gli anni settanta, poi"),
])
def test_decenni(prima, dopo):
    out, r = dat(prima)
    assert out == dopo and r.contatori["num_decenni"] >= 1


@pytest.mark.parametrize("testo", ["anni 65", "per anni 100", "tre anni 5 mesi", "anni '60.5"])
def test_non_decenni(testo):
    assert dat(testo)[0] == testo


def test_un_anno_abbreviato_dopo_anni_non_e_un_decennio_ma_si_legge_come_anno():
    assert dat("anni '65")[0] == "anni sessantacinque"  # non è un multiplo di dieci: vale la regola dell'anno abbreviato


@pytest.mark.parametrize("prima, dopo", [
    ("nel '68", "nel sessantotto"), ("il ’99", "il novantanove"), ("fu il '45.", "fu il quarantacinque."),
])
def test_anno_abbreviato(prima, dopo):
    assert dat(prima)[0] == dopo


@pytest.mark.parametrize("testo", ["l'80 per cento", "disse '50' ma", "dell'80", "rock 'n' roll"])
def test_apostrofi_che_non_sono_anni(testo):
    assert dat(testo)[0] == testo


@pytest.mark.parametrize("prima, dopo", [
    ("il 17/03/1861", "il diciassette marzo milleottocentosessantuno"),
    ("il 1/5/1990", "il primo maggio millenovecentonovanta"),
    ("il 25.12.2020", "il venticinque dicembre duemilaventi"),
    ("il 3-4-2000", "il tre aprile duemila"),
    ("(17/03/1861)", "(diciassette marzo milleottocentosessantuno)"),
])
def test_date_numeriche(prima, dopo):
    out, r = dat(prima)
    assert out == dopo and r.contatori["num_date"] == 1


@pytest.mark.parametrize("testo", ["il 32/13/1990", "versione 3.6.12", "il 1/5/90", "il 31/02/3000", "x17/03/1861"])
def test_non_sono_date(testo):
    assert dat(testo)[0] == testo


def test_idempotente():
    una = dat("Il 1 maggio 1861, nel 1998, anni '60 e il 17/03/1861 nel '68")[0]
    assert dat(una)[0] == una
