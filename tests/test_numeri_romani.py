# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Regola `romani` (passo 2d): solo numeri ben formati e in contesto esplicito."""
import pytest

from textprep import Rapporto
from textprep.numeri import da_romano
from textprep.numeri._base import Contesto
from textprep.numeri.romani import ESCLUSI, applica


def rom(testo, come="ordinale"):
    r = Rapporto()
    return applica(testo, Contesto(r, 0, come)), r


@pytest.mark.parametrize("romano, valore", [("I", 1), ("IV", 4), ("IX", 9), ("XIV", 14), ("XIX", 19), ("XL", 40),
                                              ("MCMXCVIII", 1998), ("MMXXIV", 2024)])
def test_da_romano(romano, valore):
    assert da_romano(romano) == valore


@pytest.mark.parametrize("sbagliato", ["", "IIII", "VX", "IC", "ABC", "iv", "XXXX", "MIM"])
def test_da_romano_rifiuta_numeri_non_validi(sbagliato):
    assert da_romano(sbagliato) is None


# ---------- casi di riferimento di CLAUDE.md e contesti espliciti ----------

@pytest.mark.parametrize("prima, dopo", [
    ("Capitolo XIV", "Capitolo quattordicesimo"),
    ("capitolo IV e capitolo X", "capitolo quarto e capitolo decimo"),
    ("Capitolo I", "Capitolo primo"),
    ("Libro III", "Libro terzo"),
    ("Parte II", "Parte seconda"),                      # femminile
    ("PARTE II", "PARTE seconda"),
    ("Sezione IX e scena III", "Sezione nona e scena terza"),
    ("Volume XXIII", "Volume ventitreesimo"),
    ("Capitolo XCIX", "Capitolo novantanovesimo"),
    ("nel secolo XIX", "nel secolo diciannovesimo"),
    ("nel XIX secolo", "nel diciannovesimo secolo"),
    ("il V secolo e il I millennio", "il quinto secolo e il primo millennio"),
    ("i secoli XV e XVI", "i secoli quindicesimo e sedicesimo"),
    ("i secoli XV-XVI", "i secoli quindicesimo-sedicesimo"),
    ("la II guerra mondiale", "la seconda guerra mondiale"),
    ("la I Guerra mondiale", "la prima Guerra mondiale"),
    ("regnò Luigi XIV.", "regnò Luigi quattordicesimo."),
    ("Vittorio Emanuele II e Giovanni XXIII", "Vittorio Emanuele secondo e Giovanni ventitreesimo"),
    ("Carlo V d'Asburgo", "Carlo quinto d'Asburgo"),
    ("Elisabetta II", "Elisabetta seconda"),            # sovrana: femminile
    ("Pio X", "Pio decimo"),
])
def test_numeri_romani_in_contesti_espliciti(prima, dopo):
    assert rom(prima)[0] == dopo


def test_modo_cardinale_per_capitoli_e_secoli_ma_non_per_sovrani_e_guerre():
    assert rom("Capitolo XIV", "cardinale")[0] == "Capitolo quattordici"
    assert rom("Parte II", "cardinale")[0] == "Parte due"
    assert rom("nel XIX secolo", "cardinale")[0] == "nel diciannove secolo"
    assert rom("secolo XX", "cardinale")[0] == "secolo venti"
    assert rom("Luigi XIV", "cardinale")[0] == "Luigi quattordicesimo"
    assert rom("la II guerra mondiale", "cardinale")[0] == "la seconda guerra mondiale"


# ---------- quello che non è un numero ----------

@pytest.mark.parametrize("titolo", [
    "I PROMESSI SPOSI", "DI NUOVO", "MI PIACE", "LI VIDE ARRIVARE", "CD e DVD", "MD", "MM", "DC", "IL MIO DI",
    "I ragazzi uscirono. I cani no.", "Vicenza VI e Milano MI", "La squadra C e la squadra D",
])
def test_senza_contesto_nessun_romano_si_converte(titolo):
    out, r = rom(titolo)
    assert out == titolo and not r.contatori


@pytest.mark.parametrize("testo", [
    "PARTE DI NUOVO", "CAPITOLO DI NUOVO", "Capitolo MI", "Parte LI", "Libro CD", "Capitolo MD", "Parte MM",
    "Capitolo DC", "Capitolo C", "Libro M", "Parte L", "Carlo C",
])
def test_esclusi_anche_in_contesto(testo):
    assert rom(testo)[0] == testo


@pytest.mark.parametrize("testo", [
    "capitolo di Mario", "Parte iniziale", "volume IIII", "parte VX",
    "Capitolo CI",          # 101: oltre il massimo per un capitolo
    "secolo XXXI",          # 31: oltre il massimo per un secolo
    "il XV Capitolo",       # il numero prima di «capitolo» non è un contesto
])
def test_non_validi_o_fuori_misura_non_si_toccano(testo):
    assert rom(testo)[0] == testo


def test_esclusi_contiene_le_sigle_indicate():
    assert {"I", "DI", "MI", "LI", "CD", "MD", "MM", "DC"} - ESCLUSI == {"I"}  # «I» è ammesso solo in contesto


def test_il_rapporto_conta_ogni_conversione():
    _, r = rom("Capitolo II, Parte I, il XIX secolo e Luigi XIV; I PROMESSI SPOSI")
    assert r.contatori["num_romani"] == 4 and not r.da_rivedere


def test_idempotente():
    una = rom("Capitolo XIV, Luigi XIV e il XIX secolo")[0]
    assert rom(una)[0] == una
