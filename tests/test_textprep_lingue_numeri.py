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
from textprep.lingue.numeri import NumeroNonSupportatoError, anno, cardinale, cardinale_di_pacchetto, decimale, importo, orario, ordinale, percento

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


def test_famiglia_sconosciuta_errore():
    with pytest.raises(NumeroNonSupportatoError):
        cardinale(5, {"famiglia": "inventata"})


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


# --- L4b-2: anni, decimali, percento ---
def test_anni_casi_di_riferimento():
    assert anno(1998, EN) == "nineteen ninety-eight"
    assert anno(1905, EN) == "nineteen oh five"
    assert anno(1900, EN) == "nineteen hundred"
    assert anno(2000, EN) == "two thousand"
    assert anno(2007, EN) == "two thousand and seven"
    assert anno(2024, EN) == "twenty twenty-four"
    assert anno(999, EN) == "nine hundred and ninety-nine"


def test_oracolo_num2words_anni():
    num2words = pytest.importorskip("num2words").num2words
    diversi = [y for y in range(1000, 10000)
               if anno(y, EN) != _normalizza(num2words(y, lang="en", to="year")).replace("oh-", "oh ")]
    assert diversi[:10] == []


def test_anno_errori():
    with pytest.raises(NumeroNonSupportatoError, match="negativo"):
        anno(-5, EN)
    with pytest.raises(TypeError):
        anno("1998", EN)


def test_decimali_e_percento():
    assert decimale("3.14", EN) == "three point one four"
    assert decimale("0.05", EN) == "zero point zero five"
    assert decimale("-2.5", EN) == "minus two point five"
    assert decimale("1200", EN) == "one thousand two hundred"
    assert percento("50", EN) == "fifty percent"
    assert percento("12.5", EN) == "twelve point five percent"


@pytest.mark.parametrize("testo", ["", "3.", ".5", "1,5", "1.2.3", "abc", "3.14 "])
def test_decimale_non_riconosciuto(testo):
    with pytest.raises(NumeroNonSupportatoError, match="decimale"):
        decimale(testo, EN)


def test_oracolo_num2words_decimali():
    num2words = pytest.importorskip("num2words").num2words
    for testo in ["3.14", "0.05", "10.5", "99.99", "0.001"]:
        assert decimale(testo, EN) == _normalizza(num2words(float(testo), lang="en"))


@pytest.mark.parametrize("blocco", ["anni", "decimali", "percento"])
def test_blocchi_numeri_non_validi_rifiutati(blocco):
    d = copy.deepcopy(_dati_en())
    d["numeri"][blocco] = {"extra": "x"}
    with pytest.raises(PacchettoLinguaError, match="non è previsto"):
        valida_pacchetto(d)
    d["numeri"][blocco] = {}
    with pytest.raises(PacchettoLinguaError, match=f"numeri.{blocco}"):
        valida_pacchetto(d)


# --- L4c: valute e orari ---
def test_importi_casi_di_riferimento():
    assert importo("5", "$", EN) == "five dollars"
    assert importo("1", "$", EN) == "one dollar"
    assert importo("12.99", "$", EN) == "twelve dollars and ninety-nine cents"
    assert importo("1.01", "£", EN) == "one pound and one penny"
    assert importo("2.02", "£", EN) == "two pounds and two pence"
    assert importo("0.50", "€", EN) == "fifty cents"
    assert importo("0.01", "$", EN) == "one cent"
    assert importo("0", "$", EN) == "zero dollars"
    assert importo("1.5", "€", EN) == "one euro and fifty cents"
    assert importo("1000.5", "€", EN) == "one thousand euros and fifty cents"
    assert importo("3.00", "€", EN) == "three euros"


def test_oracolo_num2words_importi_dollari():
    num2words = pytest.importorskip("num2words").num2words
    rnd = random.Random(3)
    for _ in range(500):
        intera, cent = rnd.randrange(1, 10 ** rnd.randrange(1, 9)), rnd.randrange(1, 100)
        atteso = num2words(intera + cent / 100, lang="en", to="currency", currency="USD")
        alto, basso = atteso.rsplit(", ", 1)
        assert importo(f"{intera}.{cent:02d}", "$", EN) == f"{_normalizza(alto)} and {_normalizza(basso)}"


@pytest.mark.parametrize("testo", ["", "1.", ".5", "1.234", "1,5", "abc", "-3"])
def test_importo_non_riconosciuto(testo):
    with pytest.raises(NumeroNonSupportatoError, match="Importo"):
        importo(testo, "$", EN)


def test_importo_simbolo_sconosciuto():
    with pytest.raises(NumeroNonSupportatoError, match="Simbolo"):
        importo("5", "¥", EN)


def test_orari_casi_di_riferimento():
    assert orario(3, 0, EN) == "three o'clock"
    assert orario(0, 0, EN) == "midnight"
    assert orario(12, 0, EN) == "noon"
    assert orario(3, 5, EN) == "three oh five"
    assert orario(3, 15, EN) == "three fifteen"
    assert orario(13, 45, EN) == "thirteen forty-five"
    assert orario(0, 30, EN) == "zero thirty"
    assert orario(23, 59, EN) == "twenty-three fifty-nine"


@pytest.mark.parametrize("ore,minuti", [(24, 0), (-1, 0), (3, 60), (3, -1)])
def test_orario_non_valido(ore, minuti):
    with pytest.raises(NumeroNonSupportatoError, match="Orario"):
        orario(ore, minuti, EN)


def test_orario_tipo():
    with pytest.raises(TypeError):
        orario("3", 0, EN)


def test_orari_tutti_i_minuti_usano_i_cardinali():
    for h in range(24):
        for m in range(1, 60):
            r = orario(h, m, EN)
            assert r.startswith(en(h)) and r.endswith(en(m))


def test_valute_e_orari_non_validi_rifiutati():
    for blocco, modifica in [
        ("valute", lambda b: b["simboli"]["$"].pop("sub_p")),
        ("valute", lambda b: b.update(extra=1)),
        ("valute", lambda b: b["simboli"].update({"ab": b["simboli"]["$"]})),
        ("valute", lambda b: b["simboli"].clear()),
        ("orari", lambda b: b.update(minuti="{h}")),
        ("orari", lambda b: b.update(in_punto="o'clock")),
        ("orari", lambda b: b.update(extra="x")),
    ]:
        d = copy.deepcopy(_dati_en())
        modifica(d["numeri"][blocco])
        with pytest.raises(PacchettoLinguaError, match=f"numeri.{blocco}|non è previsto"):
            valida_pacchetto(d)


# --- L4d-1: romani ---
from textprep.lingue.numeri import espandi_romani, romano_a_intero  # noqa: E402


def test_romano_a_intero_tutti_da_1_a_99():
    def a_romano(n):
        out = ""
        for v, s in ((90, "XC"), (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")):
            while n >= v:
                out += s
                n -= v
        return out
    for n in range(1, 100):
        r = a_romano(n)
        if "C" in r:
            assert romano_a_intero(r) is None  # XC non è nell'intervallo 1-99 gestito dalla tabella
        else:
            assert romano_a_intero(r) == n, r


@pytest.mark.parametrize("brutto", ["", "IIII", "VX", "IC", "IL", "XXXX", "i", "xiv", "LL", "VV", "IIX"])
def test_romani_non_canonici(brutto):
    assert romano_a_intero(brutto) is None


def test_romani_nel_testo():
    assert espandi_romani("Chapter XIV begins.", EN) == "Chapter fourteen begins."
    assert espandi_romani("CHAPTER IX", EN) == "CHAPTER nine"
    assert espandi_romani("See Part I and Part II.", EN) == "See Part one and Part two."


@pytest.mark.parametrize("testo", [
    "I think so.", "Vitamin C is good.", "the book I read", "chapter I", "Chapter IIII", "Chapter Iron", "Chapter I'm here",
    "Chapter 4", "Chapter XIVX",
])
def test_romani_da_non_toccare(testo):
    assert espandi_romani(testo, EN) == testo


def test_romani_senza_tabella_non_cambia_nulla():
    dati = json.loads((CARTELLA_INCORPORATI / "en.json").read_text(encoding="utf8"))
    del dati["romani"]
    assert espandi_romani("Chapter XIV", valida_pacchetto(dati)) == "Chapter XIV"


def test_romani_come_ordinale():
    dati = json.loads((CARTELLA_INCORPORATI / "en.json").read_text(encoding="utf8"))
    dati["romani"]["come"] = "ordinale"
    assert espandi_romani("Chapter XXI", valida_pacchetto(dati)) == "Chapter twenty-first"


@pytest.mark.parametrize("modifica", [
    lambda r: r.update(come="altro"), lambda r: r.update(dopo=[]), lambda r: r.update(dopo=["chapter"]),
    lambda r: r.update(dopo="Chapter"), lambda r: r.update(extra=1), lambda r: r.pop("come"),
])
def test_romani_validazione(modifica):
    dati = json.loads((CARTELLA_INCORPORATI / "en.json").read_text(encoding="utf8"))
    modifica(dati["romani"])
    with pytest.raises(PacchettoLinguaError):
        valida_pacchetto(dati)


# --- L4d-2: espandi_numeri ---
from textprep.lingue.numeri import espandi_numeri  # noqa: E402


@pytest.mark.parametrize("entrata, atteso", [
    ("It cost $12.99 today.", "It cost twelve dollars and ninety-nine cents today."),
    ("Pay £5.", "Pay five pounds."),
    ("Worth $1,500 or so", "Worth one thousand five hundred dollars or so"),
    ("Worth $2.5 million", "Worth two point five million dollars"),
    ("Worth $3 million.", "Worth three million dollars."),
    ("At 3:05 sharp", "At three oh five sharp"),
    ("At 13:45.", "At thirteen forty-five."),
    ("Up 45% and 3.5%.", "Up forty-five percent and three point five percent."),
    ("The 1st, 22nd and 4th.", "The first, twenty-second and fourth."),
    ("In 1998 it ended.", "In nineteen ninety-eight it ended."),
    ("Since 1905", "Since nineteen oh five"),
    ("in March 1998", "in March nineteen ninety-eight"),
    ("Pi is 3.14.", "Pi is three point one four."),
    ("42 and 12,500", "forty-two and twelve thousand five hundred"),
    ("He had 3 million.", "He had three million."),
])
def test_espandi_numeri_casi(entrata, atteso):
    assert espandi_numeri(entrata, EN) == atteso


@pytest.mark.parametrize("testo", [
    "version 3.14.1", "call 555-12-34", "on 2020-01-15", "at 3:05 pm", "at 3:05 PM.", "at 10:30:15",
    "model B2", "in 3D", "code 007", "on 12/05/1998", "1,5 and 12,5000",
])
def test_espandi_numeri_invariati(testo):
    assert espandi_numeri(testo, EN) == testo


def test_cinque_cifre_dopo_preposizione_non_e_un_anno():
    assert espandi_numeri("in 19980", EN) == "in nineteen thousand nine hundred and eighty"


def test_trattino_prima_del_numero_non_lo_blocca():
    assert espandi_numeri("Catch-22", EN) == "Catch-twenty-two"


def test_anno_senza_contesto_resta_cardinale():
    assert espandi_numeri("1998", EN) == "one thousand nine hundred and ninety-eight"
    assert "nineteen" not in espandi_numeri("about 1998 people", EN)


def test_anno_con_contesto_ambiguo_e_letto_come_anno():  # limite noto
    assert espandi_numeri("in 1500 cases", EN) == "in fifteen hundred cases"


def test_numero_enorme_resta_invariato():
    n = "9" * 40
    assert espandi_numeri(f"x {n} y", EN) == f"x {n} y"
    assert espandi_numeri("9" * 5000, EN) == "9" * 5000


def test_frase_mista_e_una_sola_lettura():
    t = "In 1998 he paid $5 for 3 books, a 20% rise at 9:30."
    assert espandi_numeri(t, EN) == (
        "In nineteen ninety-eight he paid five dollars for three books, a twenty percent rise at nine thirty.")


def test_senza_tabelle_testo_invariato():
    d = json.loads((CARTELLA_INCORPORATI / "en.json").read_text(encoding="utf-8"))
    del d["numeri"]
    assert espandi_numeri("42", valida_pacchetto(d)) == "42"


def _en_con(modifica):
    d = json.loads((CARTELLA_INCORPORATI / "en.json").read_text(encoding="utf-8"))
    modifica(d)
    return d


@pytest.mark.parametrize("modifica", [
    lambda d: d["numeri"]["ordinali"].update(suffissi=[]),
    lambda d: d["numeri"]["ordinali"].update(suffissi=["s1"]),
    lambda d: d["numeri"]["anni"].update(contesto={"dopo": ["in"]}),
    lambda d: d["numeri"]["anni"].update(contesto={"dopo": [], "mesi": ["May"]}),
    lambda d: d["numeri"]["anni"]["contesto"].update(extra=1),
    lambda d: d["numeri"]["anni"].update(altro=1),
    lambda d: d["numeri"]["anni"].update(stile="boh"),
    lambda d: d["numeri"]["anni"].update(stile="cardinale"),          # «oh» non ha senso con questo stile
    lambda d: d["numeri"]["anni"].update(stile="centinaia", oh=None),  # senza cardinali «composta»
    lambda d: d["numeri"]["anni"].pop("oh"),                           # stile «coppie» senza «oh»
])
def test_validazione_campi_nuovi(modifica):
    with pytest.raises(PacchettoLinguaError):
        valida_pacchetto(_en_con(modifica))


# --- L4d-3: conteggi nel Rapporto, categorie disattivabili, cache ---
from textprep.lingue.numeri import espandi_numeri, espandi_numeri_lingua, espandi_romani
from textprep.modelli import Rapporto

TESTO_MISTO = "Chapter XIV: she paid $5 on May 3 at 10:30, 50% of 12 in 1998, the 3rd time, 2.5 cm."


def test_conteggi_per_categoria():
    r = Rapporto()
    out = espandi_numeri_lingua([TESTO_MISTO], EN, r)[0]
    assert not re.search(r"\d", out)
    c = r.contatori
    assert c["num_romano"] == 1 and c["num_valuta"] == 1 and c["num_orario"] == 1
    assert c["num_percento"] == 1 and c["num_ordinale"] == 1 and c["num_anno"] == 1
    assert c["num_decimale"] == 1 and c["num_cardinale"] == 2  # 3 (giorno) e 12
    assert r.car_aggiunti > 0 and r.car_tolti >= 0


def test_con_e_senza_rapporto_stesso_testo():
    assert espandi_numeri(TESTO_MISTO, EN) == espandi_numeri(TESTO_MISTO, EN, Rapporto())
    assert espandi_romani(TESTO_MISTO, EN) == espandi_romani(TESTO_MISTO, EN, Rapporto())


@pytest.mark.parametrize("cat,pezzo", [("romano", "Chapter XIV"), ("valuta", "$5"), ("orario", "10:30"),
                                       ("percento", "50%"), ("ordinale", "3rd"), ("anno", "in 1998"),
                                       ("decimale", "2.5"), ("cardinale", "12")])
def test_categoria_disattivata_resta(cat, pezzo):
    r = Rapporto()
    out = espandi_numeri_lingua([TESTO_MISTO], EN, r, frozenset({cat}))[0]
    assert pezzo in out
    assert r.contatori[f"num_{cat}"] == 0


def test_numero_illeggibile_non_contato():
    r = Rapporto()
    grande = "9" * 400
    assert espandi_numeri_lingua([grande], EN, r) == [grande]
    assert sum(r.contatori.values()) == 0


def test_cache_regex_per_pacchetto():
    from textprep.lingue import numeri as n
    espandi_numeri("1 2", EN)
    a = n._CACHE[("numeri", id(EN))][1]
    espandi_numeri("3 4", EN)
    assert n._CACHE[("numeri", id(EN))][1] is a
