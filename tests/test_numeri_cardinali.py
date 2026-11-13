# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Regole `cardinali` e `uno` (passo 2d): interi, anni, migliaia, decimali, percentuali, versioni, «un/uno/una»."""
import pytest

from textprep import Rapporto
from textprep.numeri._base import Contesto
from textprep.numeri.cardinali import applica, leggi_numero


def car(testo, **kw):
    r = Rapporto()
    return applica(testo, Contesto(r, 0), **kw), r


# ---------- casi di riferimento di CLAUDE.md ----------

def test_nel_1998_in_lettere():
    assert car("nel 1998")[0] == "nel millenovecentonovantotto"


@pytest.mark.parametrize("prima, dopo", [
    ("0", "zero"), ("21", "ventuno"), ("28", "ventotto"), ("100", "cento"), ("101", "centouno"),
    ("1000", "mille"), ("1001", "milleuno"), ("1100", "millecento"), ("2000", "duemila"), ("2021", "duemilaventuno"),
    ("1.000.000", "un milione"), ("1.000.000.000", "un miliardo"), ("2.000.000.000", "due miliardi"),
])
def test_valori_richiesti(prima, dopo):
    assert car(prima)[0] == dopo


@pytest.mark.parametrize("prima, dopo", [
    ("nel 1861", "nel milleottocentosessantuno"),
    ("tra il 1998 e il 2005", "tra il millenovecentonovantotto e il duemilacinque"),
    ("3 persone", "tre persone"),
    ("1.000 euro", "mille euro"),
    ("12.500 abitanti", "dodicimilacinquecento abitanti"),
    ("1.234.567 copie", "un milione duecentotrentaquattromilacinquecentosessantasette copie"),
    ("3,5 metri", "tre virgola cinque metri"),
    ("0,25", "zero virgola venticinque"),
    ("0,05", "zero virgola zero cinque"),
    ("2,50", "due virgola cinquanta"),
    ("3,14159", "tre virgola uno quattro uno cinque nove"),
    ("1.234,56", "milleduecentotrentaquattro virgola cinquantasei"),
    ("versione 3.6", "versione tre punto sei"),
    ("figura 1.2.3", "figura uno punto due punto tre"),
    ("pi 3.1415", "pi tre punto uno quattro uno cinque"),
    ("i numeri 12,13,14", "i numeri dodici, tredici, quattordici"),
    ("il 5.", "il cinque."),
    ("(12)", "(dodici)"),
    ("COVID-19", "COVID-diciannove"),
    ("Boeing-747", "Boeing-settecentoquarantasette"),
    ("20°C", "venti°C"),
])
def test_interi_decimali_versioni_liste(prima, dopo):
    assert car(prima)[0] == dopo


@pytest.mark.parametrize("prima, dopo, categoria", [
    ("12", "dodici", "num_interi"), ("1.000", "mille", "num_interi"), ("3,5", "tre virgola cinque", "num_decimali"),
    ("3.6", "tre punto sei", "num_versioni"), ("1,2,3", "uno, due, tre", "num_liste"),
    ("50%", "cinquanta per cento", "num_percentuali"),
])
def test_il_rapporto_registra_la_categoria(prima, dopo, categoria):
    out, r = car(prima)
    assert out == dopo and r.contatori[categoria] == 1 and sum(r.contatori.values()) == 1


@pytest.mark.parametrize("prima, dopo", [
    ("il 50% dei casi", "il cinquanta per cento dei casi"),
    ("il 50 % dei casi", "il cinquanta per cento dei casi"),
    ("il 3,5%", "il tre virgola cinque per cento"),
    ("il 100%.", "il cento per cento."),
    ("1%", "uno per cento"),
    ("0,5%", "zero virgola cinque per cento"),
])
def test_percentuali(prima, dopo):
    assert car(prima)[0] == dopo


@pytest.mark.parametrize("prima, dopo", [
    ("11 000 anni", "undicimila anni"),
    ("1 234 567 copie", "un milione duecentotrentaquattromilacinquecentosessantasette copie"),
    ("1 000,5 metri", "mille virgola cinque metri"),
    ("circa 12 500 persone", "circa dodicimilacinquecento persone"),
    ("12 34 56", "dodici trentaquattro cinquantasei"),          # gruppi che non sono di tre cifre: numeri distinti
    ("3 1000", "tre mille"),                                     # il secondo gruppo ha quattro cifre
    ("1998 2005", "millenovecentonovantotto duemilacinque"),
])
def test_migliaia_separate_da_uno_spazio(prima, dopo):
    out, r = car(prima)
    assert out == dopo and not r.da_rivedere  # niente «zero zero zero»


# ---------- cifre per cifra (codici, numeri troppo lunghi, zeri iniziali) con voce da rivedere ----------

@pytest.mark.parametrize("prima, dopo", [
    ("007", "zero zero sette"),
    ("3331234567", "tre tre tre uno due tre quattro cinque sei sette"),   # 10 cifre senza separatori: telefono/codice
    ("1000000000", "uno zero zero zero zero zero zero zero zero zero"),
    ("1.000.000.000.000", "uno zero zero zero zero zero zero zero zero zero zero zero zero"),  # oltre i miliardi
])
def test_cifre_a_una_a_una_registrate(prima, dopo):
    out, r = car(prima)
    assert out == dopo
    assert r.contatori["num_cifre_a_una_a_una"] == 1
    assert [(n.regola, n.testo) for n in r.da_rivedere] == [("cifre_a_una_a_una", prima)]


def test_999_miliardi_si_legge_in_lettere():
    out, r = car("999.999.999.999")
    assert out.startswith("novecentonovantanove miliardi") and not r.da_rivedere


# ---------- cifre che questa regola non tocca (le legge `residui`) ----------

@pytest.mark.parametrize("testo", [
    "formato A4 e H2O", "file mp3 e COVID19", "il modello F5", "5g e 10km", "3a classe",
    "www.sito2.it/pagina10", "scrivi a mario1990@posta.it", "https://esempio.it/12345",
])
def test_cifre_attaccate_a_lettere_e_indirizzi_non_si_toccano_qui(testo):
    out, r = car(testo)
    assert out == testo and not r.contatori


@pytest.mark.parametrize("t", ["1.234,56.7", "1,", ".5", "1..2", "12,"])
def test_leggi_numero_none_se_non_sa(t):
    assert leggi_numero(t) is None


# ---------- uno / un / una ----------

@pytest.mark.parametrize("prima, dopo", [
    ("1 anno e 1 giorno", "un anno e un giorno"),
    ("1 volta e 1 persona", "una volta e una persona"),
    ("1 ora fa", "un'ora fa"),
    ("1 libro", "un libro"),
    ("il numero 1.", "il numero uno."),
    ("1 su 4 e 1 e 2", "uno su quattro e uno e due"),
    ("il 1 maggio", "il primo maggio"),
    ("il 21 maggio e 31 giorni", "il ventuno maggio e trentuno giorni"),
])
def test_uno_dove_il_contesto_e_chiaro(prima, dopo):
    out, r = car(prima)
    assert out == dopo and not r.contatori["num_uno_incerto"] and not r.da_rivedere


def test_uno_incerto_ha_una_voce_nel_rapporto():
    out, r = car("1 gatto e 1 zaino")
    assert out == "uno gatto e uno zaino"  # genere ignoto: nel dubbio «uno»
    assert r.contatori["num_uno_incerto"] == 2 and r.contatori["num_uno"] == 0
    assert [(n.regola, n.testo) for n in r.da_rivedere] == [("uno_incerto", "1 gatto"), ("uno_incerto", "1 zaino")]


def test_uno_chiaro_e_contato_a_parte():
    _, r = car("1 anno, 1 su 4 e il numero 1")
    assert r.contatori["num_uno"] == 3 and not r.contatori["num_uno_incerto"]


def test_senza_la_sottoregola_uno_il_1_e_un_intero_qualunque():
    out, r = car("1 anno e 1 gatto", con_uno=False)
    assert out == "uno anno e uno gatto" and r.contatori["num_interi"] == 2 and not r.da_rivedere


def test_idempotente():
    una = car("Nel 1998, 3,5 metri, 50%, 1.000, 007 e 1 anno")[0]
    assert car(una)[0] == una
