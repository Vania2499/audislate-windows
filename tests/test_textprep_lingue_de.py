# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase L5c-2: pacchetto incorporato de (cardinali, abbreviazioni, romani); niente ordinali, anni, orari, valute."""
import pytest

from textprep.lingue import carica_incorporato
from textprep.lingue.abbreviazioni import espandi_abbreviazioni_lingua
from textprep.lingue.numeri import espandi_numeri, espandi_numeri_lingua
from textprep.modelli import Rapporto

DE = carica_incorporato("de")


def abb(testo):
    return espandi_abbreviazioni_lingua([testo], DE, Rapporto())[0]


def num(testo):
    return espandi_numeri_lingua([testo], DE, Rapporto())[0]


def test_pacchetto_sperimentale_solo_piper():
    assert DE.lingua == "de" and DE.stato == "sperimentale"
    assert DE.revisione == {"madrelingua": False, "ascolto": False}
    assert DE.motori == {"piper": {"lang": "de"}}


@pytest.mark.parametrize("testo, atteso", [
    ("Hr. Müller und Dr. Schmidt trafen Prof. Weber.", "Herr Müller und Doktor Schmidt trafen Professor Weber."),
    ("Äpfel, Birnen usw. Dann gingen wir.", "Äpfel, Birnen und so weiter. Dann gingen wir."),
    ("Äpfel, Birnen etc., dann", "Äpfel, Birnen et cetera, dann"),
    ("vgl. Seite 3, ca. 20 Leute, bzw. mehr", "vergleiche Seite 3, circa 20 Leute, beziehungsweise mehr"),
    ("Siehe Nr. 12, Kap. IV, Abb. 3, Bd. 2, Art. 5.", "Siehe Nummer 12, Kapitel IV, Abbildung 3, Band 2, Artikel 5."),
    ("die Nr. der Straße", "die Nr. der Straße"),
    ("S. 12 und Fr. Meier", "S. 12 und Fr. Meier"),  # ambigue: volutamente fuori
    ("der dr. sagte", "der Doktor sagte"),
])
def test_abbreviazioni_de(testo, atteso):
    assert abb(testo) == atteso


@pytest.mark.parametrize("testo, atteso", [
    ("Es gibt 21 Katzen.", "Es gibt einundzwanzig Katzen."),
    ("Kapitel XIV", "Kapitel vierzehn"),
    ("Es gibt 1.234.567 Fälle", "Es gibt eine Million zweihundertvierunddreißigtausendfünfhundertsiebenundsechzig Fälle"),
    ("Ich sah den teil I des Turms.", "Ich sah den teil I des Turms."),
])
def test_numeri_de(testo, atteso):
    assert num(testo) == atteso


def test_categorie_senza_tabella_non_cambiano_il_testo():
    r = espandi_numeri("3,5 kg, 50 %, 12:30, 1998, 5 €", DE)
    assert "," in r and "%" in r and "12:30" in r and "€" in r


def test_rapporto_conta_i_cardinali():
    r = Rapporto()
    espandi_numeri_lingua(["Es gibt 3 Katzen und 12 Hunde."], DE, r)
    assert r.contatori.get("num_cardinale") == 2
