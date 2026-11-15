# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase L4a: cardinali inglesi dalle tabelle del pacchetto, con num2words come oracolo."""
import copy
import json
import random
import re

import pytest

from textprep.lingue import PacchettoLinguaError, carica_incorporato, valida_pacchetto
from textprep.lingue.caricatore import CARTELLA_INCORPORATI
from textprep.lingue.numeri import NumeroNonSupportatoError, cardinale, cardinale_di_pacchetto, ordinale

EN = carica_incorporato("en")


def en(n):
    return cardinale_di_pacchetto(n, EN)


def test_casi_di_riferimento():
    assert en(0) == "zero"
    assert en(13) == "thirteen"
    assert en(21) == "twenty-one"
    assert en(100) == "one hundred"
    assert en(101) == "one hundred and one"
    assert en(1000) == "one thousand"
    assert en(1001) == "one thousand and one"
    assert en(1998) == "one thousand nine hundred and ninety-eight"
    assert en(2_000_000) == "two million"
    assert en(-5) == "minus five"


def test_numero_troppo_grande_errore_chiaro():
    with pytest.raises(NumeroNonSupportatoError, match="troppo grande"):
        en(10 ** 18)


def test_senza_e_se_il_pacchetto_non_la_vuole():
    t = dict(EN.numeri["cardinali"], e=None)
    assert cardinale(101, t) == "one hundred one"
    assert cardinale(1001, t) == "one thousand one"


def test_famiglia_non_implementata_errore():
    with pytest.raises(NumeroNonSupportatoError):
        cardinale(5, {"famiglia": "romanza"})


def _normalizza(s):
    return re.sub(r"\s+", " ", s.replace(",", "")).strip()


def test_oracolo_num2words_0_20000():
    num2words = pytest.importorskip("num2words").num2words
    diversi = [n for n in range(0, 20001) if en(n) != _normalizza(num2words(n, lang="en"))]
    assert diversi[:10] == []


def test_oracolo_num2words_numeri_grandi():
    num2words = pytest.importorskip("num2words").num2words
    rnd = random.Random(7)
    campione = [rnd.randrange(10 ** rnd.randrange(5, 16)) for _ in range(500)]
    campione += [10 ** k for k in range(3, 16, 3)] + [10 ** k + 1 for k in range(3, 16, 3)]
    diversi = [n for n in campione if en(n) != _normalizza(num2words(n, lang="en"))]
    assert diversi[:10] == []


def test_oracolo_num2words_negativi():
    num2words = pytest.importorskip("num2words").num2words
    for n in (-1, -21, -101, -1001):
        assert en(n) == _normalizza(num2words(n, lang="en"))


# --- L4b passo 1: ordinali ---
def test_ordinali_casi_di_riferimento():
    assert ordinale(0, EN) == "zeroth"
    assert ordinale(1, EN) == "first"
    assert ordinale(2, EN) == "second"
    assert ordinale(12, EN) == "twelfth"
    assert ordinale(20, EN) == "twentieth"
    assert ordinale(21, EN) == "twenty-first"
    assert ordinale(100, EN) == "one hundredth"
    assert ordinale(101, EN) == "one hundred and first"
    assert ordinale(1000, EN) == "one thousandth"
    assert ordinale(2_000_000, EN) == "two millionth"


def test_ordinale_negativo_e_non_intero():
    with pytest.raises(NumeroNonSupportatoError, match="negativo"):
        ordinale(-1, EN)
    with pytest.raises(TypeError):
        ordinale(1.5, EN)


def test_oracolo_num2words_ordinali():
    num2words = pytest.importorskip("num2words").num2words
    diversi = [n for n in range(0, 20001) if ordinale(n, EN) != _normalizza(num2words(n, lang="en", to="ordinal"))]
    assert diversi[:10] == []
    rnd = random.Random(11)
    campione = [rnd.randrange(10 ** rnd.randrange(5, 16)) for _ in range(300)] + [10 ** k for k in range(3, 16, 3)]
    diversi = [n for n in campione if ordinale(n, EN) != _normalizza(num2words(n, lang="en", to="ordinal"))]
    assert diversi[:10] == []


def test_tabella_ordinali_incompleta_rifiutata():
    d = copy.deepcopy(_dati_en())
    del d["numeri"]["ordinali"]["ultima_parola"]["seven"]
    with pytest.raises(PacchettoLinguaError, match="numeri.ordinali"):
        valida_pacchetto(d)


def test_ordinali_campo_sconosciuto_rifiutato():
    d = copy.deepcopy(_dati_en())
    d["numeri"]["ordinali"]["extra"] = 1
    with pytest.raises(PacchettoLinguaError, match="non è previsto"):
        valida_pacchetto(d)


# --- validazione delle tabelle ---
def _dati_en():
    return json.loads((CARTELLA_INCORPORATI / "en.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("campo,valore", [
    ("unita", ["a"] * 19),
    ("decine", ["a"] * 9),
    ("scale", []),
    ("scale", "thousand"),
    ("cento", ""),
    ("meno", 3),
    ("legame_decine", None),
    ("famiglia", "slava"),
])
def test_tabelle_non_valide_rifiutate(campo, valore):
    d = copy.deepcopy(_dati_en())
    d["numeri"]["cardinali"][campo] = valore
    with pytest.raises(PacchettoLinguaError, match="numeri.cardinali"):
        valida_pacchetto(d)


def test_campo_cardinali_sconosciuto_rifiutato():
    d = copy.deepcopy(_dati_en())
    d["numeri"]["cardinali"]["extra"] = 1
    with pytest.raises(PacchettoLinguaError, match="non è previsto"):
        valida_pacchetto(d)
