# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Passo 2d, insieme delle regole: residui, ordine, rapporto, opzioni, idempotenza, pipeline."""
import random
import re

import pytest

from extractors.modelli import Chapter
from textprep import Opzioni, Rapporto, prepara_capitolo
from textprep.modelli import non_spazi
from textprep.numeri import REGOLE, espandi_numeri
from textprep.numeri import residui
from textprep.numeri._base import Contesto


def num(testo, **kw):
    r = Rapporto()
    return espandi_numeri([testo], r, **kw)[0], r


# ---------- casi di riferimento di CLAUDE.md e titoli ----------

def test_capitolo_xiv_e_nel_1998():
    assert num("Capitolo XIV")[0] == "Capitolo quattordicesimo"
    assert num("nel 1998")[0] == "nel millenovecentonovantotto"


@pytest.mark.parametrize("titolo", [
    "I PROMESSI SPOSI", "DI NUOVO", "MI PIACE", "LI VIDE ARRIVARE", "CAPITOLO DI NUOVO", "PARTE DI NUOVO",
    "Il Nome della Rosa", "CD e DVD", "I", "MM",
])
def test_nessun_romano_convertito_nei_titoli(titolo):
    out, r = num(titolo)
    assert out == titolo and not r.contatori


def test_titoli_con_romano_in_contesto_si_convertono():
    assert num("PARTE II")[0] == "PARTE seconda" and num("CAPITOLO I")[0] == "CAPITOLO primo"


# ---------- residui: mai saltati in silenzio ----------

@pytest.mark.parametrize("prima, dopo, categoria", [
    ("A4", "A quattro", "cifre_codice"), ("H2O", "H due O", "cifre_codice"), ("mp3", "mp tre", "cifre_codice"),
    ("COVID19", "COVID uno nove", "cifre_codice"),
    ("https://esempio.it/12345", "https://esempio.it/uno due tre quattro cinque", "cifre_indirizzo"),
    ("mario1990@posta.it", "mario uno nove nove zero@posta.it", "cifre_indirizzo"),
    ("www.sito2.it", "www.sito due.it", "cifre_indirizzo"),
])
def test_residui_letti_cifra_per_cifra_e_registrati(prima, dopo, categoria):
    r = Rapporto()
    out = residui.applica(prima, Contesto(r, 3))
    assert out == dopo
    assert r.contatori["num_cifre_a_una_a_una"] == 1
    assert [(n.regola, n.paragrafo, n.testo) for n in r.da_rivedere] == [(categoria, 3, prima)]


def test_nel_testo_completo_i_codici_e_gli_indirizzi_non_restano_con_cifre():
    t = "Il file A4 su https://esempio.it/12345 e COVID19 ma anche 007 e 3331234567."
    out, r = num(t)
    assert not re.search(r"\d", out)
    assert r.contatori["num_cifre_a_una_a_una"] == 5
    assert sorted(n.regola for n in r.da_rivedere) == ["cifre_a_una_a_una"] * 2 + ["cifre_codice"] * 2 + ["cifre_indirizzo"]


def test_senza_la_regola_residui_le_cifre_restano():
    out, _ = num("A4 e H2O", disattive=frozenset({"residui"}))
    assert out == "A4 e H2O"


# ---------- insieme ----------

def test_frase_complessa_e_rapporto():
    t = ("Capitolo XIV: nel 1998, il 1 maggio, il 50% di 3,5 e 2.500 euro alle 10:30, 10-20 anni, il 1° posto, "
         "€5, anni '60, A4 e 007.")
    out, r = num(t)
    assert out == ("Capitolo quattordicesimo: nel millenovecentonovantotto, il primo maggio, il cinquanta per cento "
                   "di tre virgola cinque e duemilacinquecento euro alle dieci e trenta, dieci a venti anni, il primo "
                   "posto, cinque euro, anni sessanta, A quattro e zero zero sette.")
    c = r.contatori
    assert (c["num_romani"], c["num_anni"], c["num_primo"], c["num_percentuali"], c["num_decimali"],
            c["num_interi"], c["num_orari"], c["num_intervalli"], c["num_ordinali"], c["num_valute"],
            c["num_decenni"], c["num_cifre_a_una_a_una"]) == (1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 2)


def test_i_conti_dei_caratteri_quadrano():
    prima = ["Capitolo XIV: nel 1998, il 50% di 3,5 e il 1° maggio 17/03/1861, 2.500 euro, A4, alle 10:30, €5 e 10-20."]
    r = Rapporto()
    dopo = espandi_numeri(prima, r)
    assert non_spazi(prima[0]) - r.car_tolti + r.car_aggiunti == non_spazi(dopo[0])


def test_romani_come_cardinale():
    assert num("Capitolo XIV e nel XIX secolo", romani_come="cardinale")[0] == "Capitolo quattordici e nel diciannove secolo"
    assert num("Luigi XIV", romani_come="cardinale")[0] == "Luigi quattordicesimo"


# ---------- opzioni ----------

@pytest.mark.parametrize("regola, testo", [
    ("romani", "Capitolo XIV"), ("date", "il 17/03/1861"), ("ordinali", "il 2° piano"), ("orari", "alle 10:30"),
    ("valute", "€5"), ("intervalli", "10-20 anni"), ("cardinali", "12 persone"), ("uno", "1 anno"),
    ("residui", "A4"),
])
def test_si_puo_disattivare_ogni_regola(regola, testo):
    assert regola in REGOLE
    attivo, _ = num(testo)
    spento, _ = num(testo, disattive=frozenset({regola}))
    assert spento != attivo


def test_tutte_le_regole_disattivate_il_testo_non_cambia():
    t = "Capitolo XIV, nel 1998, 3,5 e A4 alle 10:30 con €5, 10-20 e 1 anno, il 1° maggio"
    out, r = num(t, disattive=frozenset(REGOLE))
    assert out == t and not r.contatori


def test_le_regole_sono_nove():
    assert set(REGOLE) == {"romani", "date", "ordinali", "orari", "valute", "intervalli", "cardinali", "residui", "uno"}


# ---------- proprietà su casi generati ----------

_FRAMMENTI = [
    "12", "1", "0", "007", "3,5", "1.000", "50%", "10:30", "alle 10.30", "€5", "5,50 €", "$1", "1°", "2ª", "20esimo",
    "XIV", "Capitolo IV", "Parte II", "Luigi XIV", "il XIX secolo", "A4", "H2O", "mp3", "COVID-19", "1998", "nel 1998",
    "17/03/1861", "1 maggio", "anni '60", "nel '68", "10-20", "3.6", "1,2,3", "https://x.it/12", "a@b2.it", "1 ora",
    "1 gatto", "1 su 4", "n° 5", "30° nord", "1.234.567", "3331234567", "1.000.000.000", "999.999.999.999",
    "1.000.000.000.000", "pag. 12", "(3)", "'45", "I PROMESSI SPOSI", "DI NUOVO", "Capitolo DI", "MM", "I",
]
_RIEMPITIVI = ["il", "e", "di", "un", "casa", "Mario", "libro", ".", ",", "che", "ha", "sei"]


def _casi(n, seme=2026):
    rnd = random.Random(seme)
    for _ in range(n):
        parti = []
        for _ in range(rnd.randint(1, 6)):
            parti.append(rnd.choice(_FRAMMENTI) if rnd.random() < 0.6 else rnd.choice(_RIEMPITIVI))
        yield " ".join(parti)


def test_nessuna_cifra_resta_e_ogni_cifra_ha_una_voce_nel_rapporto():
    for testo in _casi(1500):
        out, r = num(testo)
        assert not re.search(r"\d", out), (testo, out)
        if re.search(r"\d", testo):
            assert any(k.startswith("num_") for k in r.contatori), testo
        assert non_spazi(testo) - r.car_tolti + r.car_aggiunti == non_spazi(out), testo


def test_la_preparazione_dei_casi_generati_e_idempotente():
    for testo in _casi(1500, seme=7):
        una, _ = num(testo)
        due, r2 = num(una)
        assert due == una, (testo, una, due)
        assert not r2.contatori, (testo, dict(r2.contatori))


def test_le_cifre_a_una_a_una_hanno_sempre_una_nota_corrispondente():
    for testo in _casi(800, seme=11):
        _, r = num(testo)
        note = [n for n in r.da_rivedere if n.regola.startswith("cifre_")]
        assert len(note) == r.contatori["num_cifre_a_una_a_una"], testo
        assert sum(1 for n in r.da_rivedere if n.regola == "uno_incerto") == r.contatori["num_uno_incerto"], testo


# ---------- pipeline ----------

def test_nella_pipeline_con_abbreviazioni_e_numeri():
    c = Chapter("C", "Il Dott. Rossi lesse cap. 3 e fig. 2.1 a pag. 12, nel 1998, ecc. Poi uscì.", 0, "txt:x")
    p = prepara_capitolo(c)
    assert p.paragrafi == ["Il Dottor Rossi lesse capitolo tre e figura due punto uno a pagina dodici, nel "
                           "millenovecentonovantotto, eccetera. Poi uscì."]
    assert p.rapporto.contatori["num_anni"] == 1 and p.rapporto.contatori["num_versioni"] == 1


def test_nella_pipeline_romani_come_cardinale_e_regole_disattive():
    c = Chapter("C", "Capitolo XIV e A4.", 0, "txt:x")
    assert prepara_capitolo(c).paragrafi == ["Capitolo quattordicesimo e A quattro."]
    assert prepara_capitolo(c, Opzioni(romani_come="cardinale")).paragrafi == ["Capitolo quattordici e A quattro."]
    assert prepara_capitolo(c, Opzioni(regole_disattive=frozenset({"romani", "residui"}))).paragrafi == ["Capitolo XIV e A4."]


def test_il_rapporto_del_capitolo_porta_le_voci_da_rivedere():
    c = Chapter("C", "Il codice A4 e 1 gatto.", 0, "txt:x")
    p = prepara_capitolo(c)
    assert {n.regola for n in p.rapporto.da_rivedere} == {"cifre_codice", "uno_incerto"}
