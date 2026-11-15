# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fasi L5b e L5d-1: pacchetti incorporati fr ed es (cardinali, abbreviazioni, romani, decimali, percento); niente ordinali, anni, orari, valute."""
import pytest

from textprep.lingue import carica_incorporato
from textprep.lingue.abbreviazioni import espandi_abbreviazioni_lingua
from textprep.lingue.numeri import espandi_numeri, espandi_numeri_lingua
from textprep.modelli import Rapporto

FR = carica_incorporato("fr")
ES = carica_incorporato("es")


def abb(testo, p):
    return espandi_abbreviazioni_lingua([testo], p, Rapporto())[0]


def num(testo, p):
    return espandi_numeri_lingua([testo], p, Rapporto())[0]


@pytest.mark.parametrize("p, lingua", [(FR, "fr"), (ES, "es")])
def test_pacchetti_sperimentali(p, lingua):
    assert p.lingua == lingua and p.stato == "sperimentale"
    assert p.revisione == {"madrelingua": False, "ascolto": False}
    assert p.motori["kokoro"]["lang"] == lingua


# ---------- abbreviazioni ----------
@pytest.mark.parametrize("testo, atteso", [
    ("M. Dupont et Mme. Martin virent Mlle. Roux.", "Monsieur Dupont et Madame Martin virent Mademoiselle Roux."),
    ("Mme Martin et Mlle Roux", "Madame Martin et Mademoiselle Roux"),  # senza punto: sigla facoltativa
    ("MM. Dupont et Roux", "Messieurs Dupont et Roux"),
    ("Il appela le dr. hier", "Il appela le docteur hier"),
    ("pommes, poires, etc. Puis nous partîmes.", "pommes, poires, et cetera. Puis nous partîmes."),
    ("pommes, etc., puis", "pommes, et cetera, puis"),
    ("Voir p. 12 et pp. 14-20, chap. IV, fig. 3, art. 5.", "Voir page 12 et pages 14-20, chapitre IV, figure 3, article 5."),
    ("la p. de garde", "la p. de garde"),
    ("St. Louis et Ste. Anne", "Saint Louis et Sainte Anne"),
    ("J. Racine et M. Proust", "J. Racine et Monsieur Proust"),
])
def test_abbreviazioni_fr(testo, atteso):
    assert abb(testo, FR) == atteso


@pytest.mark.parametrize("testo, atteso", [
    ("El Sr. López y la Sra. Ruiz vieron a la Dra. Gil.", "El Señor López y la Señora Ruiz vieron a la Doctora Gil."),
    ("Dña. Ana habló con el dr. ayer", "Doña Ana habló con el doctor ayer"),
    ("manzanas, peras, etc. Luego salimos.", "manzanas, peras, etcétera. Luego salimos."),
    ("Véase p. 12, pp. 14-20, cap. IV, pág. 3 y núm. 7.", "Véase página 12, páginas 14-20, capítulo IV, página 3 y número 7."),
    ("hay frutas, p. ej. manzanas", "hay frutas, por ejemplo manzanas"),
    ("Ud. y Uds. lo saben", "Usted y Ustedes lo saben"),
    ("el cap. de la obra", "el cap. de la obra"),
    ("el sr. dijo", "el sr. dijo"),
])
def test_abbreviazioni_es(testo, atteso):
    assert abb(testo, ES) == atteso


# ---------- numeri ----------
@pytest.mark.parametrize("testo, atteso", [
    ("Il y a 71 chats.", "Il y a soixante et onze chats."),
    ("Chapitre XIV", "Chapitre quatorze"),
    ("CHAPITRE XXI", "CHAPITRE vingt et un"),
    ("en 1 234 567 cas", "en un million deux cent trente-quatre mille cinq cent soixante-sept cas"),
    ("en 1.234 cas", "en 1.234 cas"),  # il punto non è separatore delle migliaia in fr: non si indovina
    ("Je vis le chapitre I de la tour.", "Je vis le chapitre I de la tour."),
])
def test_numeri_fr(testo, atteso):
    assert num(testo, FR) == atteso


@pytest.mark.parametrize("testo, atteso", [
    ("Hay 21 gatos y 80 perros.", "Hay veintiuno gatos y ochenta perros."),
    ("Capítulo XIV", "Capítulo catorce"),
    ("Hay 1.234.567 casos", "Hay un millón doscientos treinta y cuatro mil quinientos sesenta y siete casos"),
    ("Hay 21.000 casos", "Hay veintiún mil casos"),
])
def test_numeri_es(testo, atteso):
    assert num(testo, ES) == atteso


def test_ordinali_e_anni_senza_tabella_non_diventano_ordinali():
    """Ordinali e anni non hanno ancora tabelle (L5d-4, L5d-5): mai indovinati (resta il numero letto come cardinale)."""
    assert "troisième" not in num("3e", FR) and "tercer" not in num("3.º", ES)


@pytest.mark.parametrize("testo, atteso", [
    ("à 12:30", "à douze heures trente"),
    ("à 13:45", "à treize heures quarante-cinq"),
    ("1:00", "une heure"),
    ("1:05", "une heure zéro cinq"),
    ("0:00", "minuit"),
    ("12:00", "midi"),
    ("0:15", "zéro heure quinze"),
    ("21:30", "vingt et une heures trente"),
    ("9:05", "neuf heures zéro cinq"),
])
def test_orari_fr(testo, atteso):
    assert num(testo, FR) == atteso


def test_orari_con_am_pm_restano_come_sono():
    assert "10:00 PM" in num("10:00 PM", FR)


@pytest.mark.parametrize("testo, atteso", [
    ("a 12:30", "a las doce treinta"),
    ("1:00", "la una"),
    ("1:30", "la una treinta"),
    ("13:00", "las trece"),
    ("21:15", "las veintiuna quince"),
    ("9:05", "las nueve cero cinco"),
    ("0:00", "medianoche"),
    ("12:00", "mediodía"),
])
def test_orari_es(testo, atteso):
    assert num(testo, ES) == atteso


@pytest.mark.parametrize("testo, atteso", [
    ("Il a 3,14 m.", "Il a trois virgule un quatre m."),
    ("0,05", "zéro virgule zéro cinq"),
    ("-2,5", "-deux virgule cinq"),
    ("50 %", "cinquante pour cent"),
    ("3,5 %", "trois virgule cinq pour cent"),
    ("en 1 234,5 cas", "en mille deux cent trente-quatre virgule cinq cas"),
    ("1 234,5 %", "mille deux cent trente-quatre virgule cinq pour cent"),
    ("la version 1.2.3", "la version 1.2.3"),
])
def test_decimali_percento_fr(testo, atteso):
    assert num(testo, FR) == atteso


@pytest.mark.parametrize("testo, atteso", [
    ("Mide 3,14 m.", "Mide tres coma uno cuatro m."),
    ("0,05", "cero coma cero cinco"),
    ("50 %", "cincuenta por ciento"),
    ("Hay 1.234,5 casos", "Hay mil doscientos treinta y cuatro coma cinco casos"),
    ("2.000 %", "dos mil por ciento"),
])
def test_decimali_percento_es(testo, atteso):
    assert num(testo, ES) == atteso


def test_rapporto_conta_i_cardinali():
    r = Rapporto()
    espandi_numeri_lingua(["Il y a 3 chats et 12 chiens."], FR, r)
    assert r.contatori.get("num_cardinale") == 2


@pytest.mark.parametrize("testo, atteso", [
    ("12,50 €", "douze euros et cinquante centimes"),
    ("1 €", "un euro"),
    ("21 €", "vingt et un euros"),
    ("200 €", "deux cents euros"),
    ("1 234,05 €", "mille deux cent trente-quatre euros et cinq centimes"),
    ("0,01 €", "un centime"),
    ("2 000 000 €", "deux millions d'euros"),
    ("€5", "cinq euros"),
    ("$3,99", "trois dollars et quatre-vingt-dix-neuf cents"),
    ("5 $", "cinq dollars"),
    ("3 £", "trois livres sterling"),
    ("5 euros", "cinq euros"),
    ("en 5€ par mois", "en cinq euros par mois"),
    ("il en a 5 € de moins", "il en a cinq euros de moins"),
])
def test_valute_fr(testo, atteso):
    assert num(testo, FR) == atteso


@pytest.mark.parametrize("testo, atteso", [
    ("12,50 €", "doce euros con cincuenta céntimos"),
    ("1 €", "un euro"),
    ("21 €", "veintiún euros"),
    ("31 €", "treinta y un euros"),
    ("1,21 €", "un euro con veintiún céntimos"),
    ("1.000,01 €", "mil euros con un céntimo"),
    ("3.000.000 €", "tres millones de euros"),
    ("$5", "cinco dólares"),
    ("100 $", "cien dólares"),
    ("101 €", "ciento un euros"),
])
def test_valute_es(testo, atteso):
    assert num(testo, ES) == atteso


def test_valute_es_libra_non_toccata():
    assert "£" in num("5 £", ES)


def test_valute_contate_nel_rapporto():
    r = Rapporto()
    espandi_numeri_lingua(["Costa 5 € e $3."], FR, r)
    assert r.contatori.get("num_valuta") == 2


def test_valuta_prima_con_migliaia_e_decimali():
    """Correzione: il numero dopo il simbolo prendeva i decimali solo se senza migliaia."""
    assert num("€1.234,05", ES) == "mil doscientos treinta y cuatro euros con cinco céntimos"
    assert num("€1 234,05", FR) == "mille deux cent trente-quatre euros et cinq centimes"
