# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fasi L5b e L5d-1: pacchetti incorporati fr ed es (cardinali, abbreviazioni, romani, decimali, percento); niente ordinali, anni, orari, valute."""
import pytest

from textprep.lingue import carica_incorporato
from textprep.lingue.abbreviazioni import espandi_abbreviazioni_lingua
from textprep.lingue.numeri import anno, espandi_numeri, espandi_numeri_lingua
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


def test_anni_fr_es_sono_cardinali():
    """L5d-5: in fr ed es l'anno si legge come cardinale (stile «cardinale»)."""
    assert num("en 1998", FR) == "en mille neuf cent quatre-vingt-dix-huit"
    assert num("en mai 2021", FR) == "en mai deux mille vingt et un"
    assert num("desde 1998", ES) == "desde mil novecientos noventa y ocho"
    assert num("en marzo 2005", ES) == "en marzo dos mil cinco"
    assert anno(1905, FR) == "mille neuf cent cinq" and anno(1905, ES) == "mil novecientos cinco"


@pytest.mark.parametrize("testo, atteso", [
    ("le 1er mai", "le premier mai"),
    ("la 1re fois", "la première fois"),
    ("la 1ère fois", "la première fois"),
    ("le 2e", "le deuxième"),
    ("le 2nd", "le deuxième"),
    ("la 2nde", "la deuxième"),
    ("le 3ème", "le troisième"),
    ("le 4e", "le quatrième"),
    ("le 5e", "le cinquième"),
    ("le 9e", "le neuvième"),
    ("le 11e", "le onzième"),
    ("le 17e siècle", "le dix-septième siècle"),
    ("le 21e", "le vingt et unième"),
    ("le 80e", "le quatre-vingtième"),
    ("le 100e", "le centième"),
    ("le 200e", "le deux centième"),
    ("le 1000e", "le millième"),
    ("le 2000000e", "le deux millionième"),
])
def test_ordinali_fr(testo, atteso):
    assert num(testo, FR) == atteso


@pytest.mark.parametrize("testo, atteso", [
    ("el 1.º", "el primero"),
    ("el 1º", "el primero"),
    ("la 1.ª", "la primera"),
    ("el 3º", "el tercero"),
    ("el 10.º", "el décimo"),
    ("el 13º", "el decimotercero"),
    ("el 21.º", "el vigésimo primero"),
    ("la 21ª", "la vigésima primera"),
    ("el 99º", "el nonagésimo noveno"),
    ("el 100º", "el centésimo"),
    ("el 345º", "el tricentésimo cuadragésimo quinto"),
    ("el 1000º", "el milésimo"),
])
def test_ordinali_es(testo, atteso):
    assert num(testo, ES) == atteso


def test_ordinale_es_fuori_tabella_resta_com_e():
    assert num("el 1234º", ES) == "el 1234º"
    assert num("el 0º", ES) == "el 0º"


def test_ordinali_fr_oracolo_num2words():
    """Su 1-1000 e alcuni valori grandi coincidono con num2words (solo oracolo), salvo il suo errore noto:
    tiene la «s» del plurale («quatre-vingtsième», «deux centsième»); noi la togliamo, come in francese corretto."""
    num2words = pytest.importorskip("num2words").num2words
    from textprep.lingue.numeri import ordinale
    for n in list(range(2, 1001)) + [2000, 10_000, 1_000_000]:
        atteso = num2words(n, lang="fr", to="ordinal").replace("-", " ").replace("vingtsi", "vingti").replace("centsi", "centi")
        assert ordinale(n, FR).replace("-", " ") == atteso, n


def test_ordinali_pacchetto_incoerente_rifiutato():
    import copy
    from textprep.lingue import PacchettoLinguaError, valida_pacchetto
    from textprep.lingue.caricatore import CARTELLA_INCORPORATI
    import json
    for lingua, modifica in [
        ("fr", lambda o: (o.pop("finale"), o.pop("ultima_parola"))),
        ("fr", lambda o: o.update(finale=[["e"]])),
        ("fr", lambda o: o.update(extra=1)),
        ("fr", lambda o: o["femminile"].update(suffissi=[])),
        ("es", lambda o: o["unita"].pop()),
        ("es", lambda o: o.update(costruzione="altra")),
        ("es", lambda o: o.update(punto_suffisso="si")),
    ]:
        d = json.loads((CARTELLA_INCORPORATI / f"{lingua}.json").read_text(encoding="utf-8"))
        modifica(d["numeri"]["ordinali"])
        with pytest.raises(PacchettoLinguaError, match="numeri.ordinali"):
            valida_pacchetto(copy.deepcopy(d))
