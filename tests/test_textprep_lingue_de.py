# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fasi L5c-2 e L5d-1: pacchetto incorporato de (cardinali, abbreviazioni, romani, decimali, percento); anni."""
import pytest

from textprep.lingue import carica_incorporato
from textprep.lingue.abbreviazioni import espandi_abbreviazioni_lingua
from textprep.lingue.numeri import anno, espandi_numeri, espandi_numeri_lingua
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


def test_ordinali_senza_tabella_non_diventano_ordinali():
    assert "dritte" not in espandi_numeri("3.", DE)


@pytest.mark.parametrize("testo, atteso", [
    ("um 12:30", "um zwölf Uhr dreißig"),
    ("1:00", "ein Uhr"),
    ("1:01", "ein Uhr null eins"),
    ("13:45", "dreizehn Uhr fünfundvierzig"),
    ("21:00", "einundzwanzig Uhr"),
    ("9:05", "neun Uhr null fünf"),
    ("0:00", "Mitternacht"),
    ("12:00", "zwölf Uhr"),
    ("0:30", "null Uhr dreißig"),
])
def test_orari_de(testo, atteso):
    assert num(testo) == atteso


@pytest.mark.parametrize("testo, atteso", [
    ("Es sind 3,14 m.", "Es sind drei Komma eins vier m."),
    ("0,05", "null Komma null fünf"),
    ("-2,5", "-zwei Komma fünf"),
    ("50 %", "fünfzig Prozent"),
    ("Es sind 1.234,5 Fälle", "Es sind eintausendzweihundertvierunddreißig Komma fünf Fälle"),
    ("12 345 %", "zwölftausenddreihundertfünfundvierzig Prozent"),
])
def test_decimali_percento_de(testo, atteso):
    assert num(testo) == atteso


def test_rapporto_conta_i_cardinali():
    r = Rapporto()
    espandi_numeri_lingua(["Es gibt 3 Katzen und 12 Hunde."], DE, r)
    assert r.contatori.get("num_cardinale") == 2


@pytest.mark.parametrize("testo, atteso", [
    ("12,50 €", "zwölf Euro und fünfzig Cent"),
    ("1 €", "ein Euro"),
    ("21 €", "einundzwanzig Euro"),
    ("101 €", "einhundertein Euro"),
    ("1.234,01 €", "eintausendzweihundertvierunddreißig Euro und ein Cent"),
    ("2.000.000 €", "zwei Millionen Euro"),
    ("$5", "fünf Dollar"),
    ("3 £", "drei Pfund"),
    ("0,50 €", "fünfzig Cent"),
])
def test_valute_de(testo, atteso):
    assert num(testo) == atteso


@pytest.mark.parametrize("n, atteso", [
    (1100, "elfhundert"), (1101, "elfhunderteins"), (1905, "neunzehnhundertfünf"), (1998, "neunzehnhundertachtundneunzig"),
    (1999, "neunzehnhundertneunundneunzig"), (1000, "eintausend"), (2000, "zweitausend"), (2005, "zweitausendfünf"),
    (2024, "zweitausendvierundzwanzig"),
])
def test_anno_de(n, atteso):
    assert anno(n, DE) == atteso


@pytest.mark.parametrize("testo, atteso", [
    ("im Jahr 1998", "im Jahr neunzehnhundertachtundneunzig"),
    ("seit 1905 gab es", "seit neunzehnhundertfünf gab es"),
    ("im Mai 1945", "im Mai neunzehnhundertfünfundvierzig"),
    ("im Jahr 2024", "im Jahr zweitausendvierundzwanzig"),
    ("1998 war gut", "eintausendneunhundertachtundneunzig war gut"),  # senza contesto: cardinale
])
def test_anni_de_nel_testo(testo, atteso):
    assert num(testo) == atteso


def test_anni_de_oracolo_num2words():
    num2words = pytest.importorskip("num2words").num2words
    diversi = [y for y in range(1100, 2000) if anno(y, DE) != num2words(y, lang="de", to="year")]
    assert diversi[:10] == []
