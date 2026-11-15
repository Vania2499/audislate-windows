# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""L6a: la pipeline sceglie abbreviazioni e numeri dalla lingua delle opzioni."""
import pytest

from extractors.modelli import Book, Chapter
from textprep import Opzioni, prepara_capitolo, prepara_libro
from textprep.lingue import PacchettoLinguaError


def _cap(testo: str, titolo: str = "Capitolo") -> Chapter:
    return Chapter(titolo=titolo, testo=testo, ordine=1, origine="txt:prova")


def test_italiano_predefinito_invariato():
    p = prepara_capitolo(_cap("Ecc. Poi arrivò. Nel 1998 lesse il Capitolo XIV."))
    assert p.letto
    assert "ecc" not in p.testo.lower().replace("eccetera", "")
    assert "Poi" in p.testo
    assert "millenovecentonovantotto" in p.testo
    assert "quattordicesimo" in p.testo
    assert p.paragrafi == prepara_capitolo(_cap("Ecc. Poi arrivò. Nel 1998 lesse il Capitolo XIV."), Opzioni(lingua="it")).paragrafi


def test_inglese_usa_il_pacchetto():
    p = prepara_capitolo(_cap("In 1998 he read Chapter XIV and Dr. Smith agreed."), Opzioni(lingua="en"))
    assert "nineteen ninety-eight" in p.testo
    assert "Doctor Smith" in p.testo
    assert "millenove" not in p.testo and "quattordic" not in p.testo and "dottor" not in p.testo.lower()
    assert p.rapporto.contatori["num_romano"] == 1


def test_titolo_parlato_nella_lingua():
    p = prepara_capitolo(_cap("Some text here.", titolo="Chapter 12"), Opzioni(lingua="en"))
    assert "twelve" in p.titolo_parlato
    assert "dodici" not in p.titolo_parlato


@pytest.mark.parametrize("lingua", ["fr", "es", "de"])
def test_altre_lingue_non_leggono_in_italiano(lingua):
    p = prepara_capitolo(_cap("Text 1998 und 25 Euro."), Opzioni(lingua=lingua))
    assert p.letto and "novecento" not in p.testo and "venticinque" not in p.testo


def test_lingua_senza_pacchetto_errore_chiaro():
    with pytest.raises(PacchettoLinguaError):
        prepara_capitolo(_cap("Hola 1998."), Opzioni(lingua="pt"))
    with pytest.raises(PacchettoLinguaError):
        prepara_libro(Book(titolo="x", autore="", lingua="", capitoli=[]), Opzioni(lingua="pt"))
