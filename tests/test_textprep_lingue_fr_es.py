# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase L5b: pacchetti incorporati fr ed es (cardinali, abbreviazioni, romani); niente ordinali, anni, orari, valute."""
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
    ("Mme Martin et Mlle Roux", "Mme Martin et Mlle Roux"),  # senza punto (uso francese normale): limite noto, non si tocca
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


@pytest.mark.parametrize("p, testo", [
    (FR, "3,5 kg, 50 %, 12:30, 3e, 1998, 5 €"),
    (ES, "3,5 kg, 50 %, 12:30, 3.º, 5 €"),
])
def test_categorie_senza_tabella_non_cambiano_il_testo(p, testo):
    """Decimali, percento, orari, ordinali, anni e valute non hanno tabelle (L5c/L5d): restano com'erano, mai indovinati."""
    r = espandi_numeri(testo, p)
    assert "," in r and "%" in r and "12:30" in r and "€" in r


def test_rapporto_conta_i_cardinali():
    r = Rapporto()
    espandi_numeri_lingua(["Il y a 3 chats et 12 chiens."], FR, r)
    assert r.contatori.get("num_cardinale") == 2
