# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase L3: motore delle abbreviazioni dei pacchetti lingua e pacchetto en."""
import copy

import pytest

from textprep.lingue import PacchettoLinguaError, carica_incorporato, valida_pacchetto
from textprep.lingue.abbreviazioni import espandi_abbreviazioni_lingua
from textprep.modelli import Rapporto

EN = carica_incorporato("en")


def espandi(testo, pacchetto=EN, disattive=frozenset()):
    r = Rapporto()
    return espandi_abbreviazioni_lingua([testo], pacchetto, r, disattive)[0], r


def en(testo):
    return espandi(testo)[0]


def pacchetto_con(*abbr):
    d = {"schema": 1, "lingua": "en", "versione": "0.1.0", "stato": "sperimentale",
         "revisione": {"madrelingua": False, "ascolto": False}, "abbreviazioni": list(abbr)}
    return valida_pacchetto(d)


# --- pacchetto en: casi di riferimento ---
def test_etc_chiude_la_frase_senza_fondere():
    assert en("apples, pears, etc. Then we left.") == "apples, pears, et cetera. Then we left."


def test_etc_in_mezzo_non_tiene_il_punto():
    assert en("apples, etc., and pears") == "apples, et cetera, and pears"


def test_etc_a_fine_paragrafo_tiene_il_punto():
    assert en("and so on, etc.") == "and so on, et cetera."


def test_titolo_davanti_a_un_nome():
    assert en("Mr. Darcy and Mrs. Bennet met Dr. Jones.") == "Mister Darcy and Missus Bennet met Doctor Jones."


def test_titolo_senza_nome_si_espande_solo_se_c_e_la_forma_sola():
    assert en("he called the dr. yesterday") == "he called the doctor yesterday"
    assert en("he said mr. yesterday") == "he said mr. yesterday"


def test_santo_e_gradi():
    assert en("St. John spoke to Capt. Wentworth.") == "Saint John spoke to Captain Wentworth."


def test_riferimenti_solo_con_numero():
    assert en("See p. 12 and pp. 14-20.") == "See page 12 and pages 14-20."
    assert en("the p. of the book") == "the p. of the book"
    assert en("Ch. IV, ch. 3, and ch. of") == "Chapter IV, chapter 3, and ch. of"
    assert en("Fig. 3 and figs. 4") == "Figure 3 and figures 4"


def test_numero():
    assert en("No. 5 Main Street") == "Number 5 Main Street"
    assert en("No. Thank you.") == "No. Thank you."


def test_e_g_i_e_caso_a_parte():
    assert en("a pet, e.g. a dog") == "a pet, for example a dog"
    assert en("a pet (e.g., a dog)") == "a pet (for example, a dog)"
    assert en("E.g. Paris is big") == "For example Paris is big"
    assert en("the end, i.e. the last") == "the end, that is the last"
    assert en("e. g. a dog") == "for example a dog"


def test_non_tocca_iniziali_e_parole_simili():
    for s in ("J. Austen wrote it.", "Mr Darcy", "the Drive and Dry", "S.p.A. and U.S. army", "tech. support", "He ate. Then"):
        assert en(s) == s


def test_sigla_dentro_un_altra_non_scatta():
    assert en("x.e.g. y") == "x.e.g. y"


def test_conta_le_espansioni():
    testo, r = espandi("Mr. Darcy, e.g. a dog, etc.")
    assert testo == "Mister Darcy, for example a dog, et cetera."
    assert r.contatori == {"abb_titolo": 1, "abb_fissa": 1, "abb_chiude_frase": 1}
    assert r.car_aggiunti > 0 and r.car_tolti >= 0


def test_tipo_disattivato():
    assert espandi("Mr. Darcy, etc.", disattive=frozenset({"titolo"}))[0] == "Mr. Darcy, et cetera."


# --- tipi, con un pacchetto sintetico ---
def test_solo_prima_di_minuscola_o_cifra():
    p = pacchetto_con({"sigla": "ex", "tipo": "solo_prima_di_minuscola_o_cifra", "espansione": "example"})
    assert espandi("ex. a dog; ex. 3; Ex. Paris", p)[0] == "example a dog; example 3; Ex. Paris"


def test_maiuscole_sensibili():
    p = pacchetto_con({"sigla": "M", "tipo": "titolo", "davanti_nome": "Monsieur", "sola": None, "maiuscole": True})
    assert espandi("M. Dupont et m. Dupont", p)[0] == "Monsieur Dupont et m. Dupont"


def test_sigla_con_caratteri_speciali_e_letterale():
    # nessuna regex dal file: una sigla con simboli è rifiutata dal validatore
    with pytest.raises(PacchettoLinguaError):
        pacchetto_con({"sigla": "a.*", "tipo": "fissa", "espansione": "x"})


# --- validatore: novità di L3 ---
def test_sigle_duplicate_rifiutate():
    with pytest.raises(PacchettoLinguaError) as e:
        pacchetto_con({"sigla": "Mr", "tipo": "fissa", "espansione": "a"}, {"sigla": "mr", "tipo": "fissa", "espansione": "b"})
    assert "abbreviazioni[1].sigla" in str(e.value)


def test_sigla_duplicata_nel_plurale_rifiutata():
    with pytest.raises(PacchettoLinguaError):
        pacchetto_con({"sigla": "p", "tipo": "riferimento", "indizio": "numero", "espansione": "page",
                       "plurale": {"sigla": "p", "espansione": "pages"}})


@pytest.mark.parametrize("sigla", ["Mr.", ".Mr", "e..g", "e g", "N1", ""])
def test_sigle_malformate_rifiutate(sigla):
    with pytest.raises(PacchettoLinguaError):
        pacchetto_con({"sigla": sigla, "tipo": "fissa", "espansione": "x"})


def test_punti_interni_solo_in_fissa():
    with pytest.raises(PacchettoLinguaError):
        pacchetto_con({"sigla": "e.g", "tipo": "chiude_frase", "espansione": "x"})
    pacchetto_con({"sigla": "e.g", "tipo": "fissa", "espansione": "x"})


def test_pacchetto_en_non_mutato():
    assert copy.deepcopy(EN.abbreviazioni) == EN.abbreviazioni and EN.versione == "0.2.0"
