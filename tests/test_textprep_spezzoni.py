# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Test del passo 2f: spezzoni."""
import pytest

from extractors.modelli import Chapter
from textprep import Opzioni, Rapporto, Spezzone, prepara_capitolo
from textprep.spezzoni import LIMITE_MINIMO, _frasi, spezza


def pezzi_di(paragrafi, limite=300, **kw):
    return [s.testo for s in spezza(paragrafi, limite, **kw)]


# ---------- impacchettamento di frasi intere ----------

def test_paragrafo_corto_un_solo_spezzone():
    assert spezza(["Una frase. Un'altra frase."]) == [Spezzone("Una frase. Un'altra frase.", 0, True)]


def test_i_paragrafi_non_si_uniscono():
    assert spezza(["Uno.", "Due."]) == [Spezzone("Uno.", 0, True), Spezzone("Due.", 1, True)]


def test_frasi_intere_fino_al_limite():
    r = spezza(["Prima frase qui. Seconda frase qui. Terza frase qui."], 40)
    assert [s.testo for s in r] == ["Prima frase qui. Seconda frase qui.", "Terza frase qui."]
    assert [s.fine_paragrafo for s in r] == [False, True] and {s.paragrafo for s in r} == {0}


def test_paragrafo_vuoto_nessuno_spezzone():
    assert spezza(["", "   "]) == []


# ---------- frasi più lunghe del limite ----------

FORTE = "uno due tre quattro cinque sei; sette otto nove dieci undici dodici tredici, quattordici quindici sedici"


def test_il_taglio_forte_vince_sulla_virgola():
    pezzi = pezzi_di([FORTE], 90)
    assert pezzi[0] == "uno due tre quattro cinque sei;" and len(pezzi) == 2


def test_senza_segni_forti_si_taglia_dopo_la_virgola():
    pezzi = pezzi_di([FORTE.replace(";", "")], 90)
    assert pezzi[0].endswith("tredici,") and pezzi[1] == "quattordici quindici sedici"


def test_taglio_dopo_il_trattino():
    f = "uno due tre quattro cinque sei – sette otto nove dieci undici dodici tredici quattordici quindici sedici"
    pezzi = pezzi_di([f], 60)
    assert pezzi[0] == "uno due tre quattro cinque sei –" and pezzi[1].startswith("sette")
    assert not any(p.startswith("–") for p in pezzi) and " ".join(pezzi) == f


def test_trattino_attaccato_alle_lettere_non_e_un_taglio():
    f = "uno due tre quattro cinque sei-sette otto nove dieci undici dodici tredici quattordici quindici sedici"
    pezzi = pezzi_di([f], 60)
    assert not pezzi[0].endswith("-") and " ".join(pezzi) == f


def test_taglio_su_spazio_senza_segni():
    f = " ".join(["parola"] * 30)
    pezzi = pezzi_di([f], 50)
    assert len(pezzi) > 1 and all(len(p) <= 50 for p in pezzi) and " ".join(pezzi) == f


def test_taglio_forte_troppo_vicino_all_inizio_si_scarta():
    f = "ab; " + " ".join(["parola"] * 10) + ", " + " ".join(["fine"] * 10)
    pezzi = pezzi_di([f], 60)
    assert not pezzi[0].endswith(";") and 20 <= len(pezzi[0]) <= 60


def test_parola_piu_lunga_del_limite_resta_intera():
    r = Rapporto()
    s = spezza(["x" * 50], 20, rapporto=r)
    assert [x.testo for x in s] == ["x" * 50] and r.contatori["spz_oltre_limite"] == 1


def test_parola_lunga_in_mezzo_alla_frase():
    r = Rapporto()
    s = spezza(["aaa " + "x" * 50 + " bbb"], 20, rapporto=r)
    assert [x.testo for x in s] == ["aaa", "x" * 50, "bbb"] and r.contatori["spz_oltre_limite"] == 1


# ---------- dove una frase non finisce ----------

def test_le_iniziali_non_chiudono_la_frase():
    assert _frasi("Parla K. Rossi. Poi va.", frozenset()) == ["Parla K. Rossi.", "Poi va."]


def test_abbreviazioni_dopo_cui_non_si_taglia():
    assert pezzi_di(["Vedi trad. Mario Rossi."], 20) == ["Vedi trad.", "Mario Rossi."]
    assert pezzi_di(["Vedi trad. Mario Rossi."], 20, non_tagliare_dopo=frozenset({"trad."})) == ["Vedi trad. Mario", "Rossi."]
    assert pezzi_di(["Vedi trad. Mario Rossi."], 20, non_tagliare_dopo=frozenset({"TRAD."})) == ["Vedi trad. Mario", "Rossi."]


@pytest.mark.parametrize("testo, frasi", [
    ("Disse «sì». Poi uscì.", ["Disse «sì».", "Poi uscì."]),
    ("Che?… Poi uscì.", ["Che?…", "Poi uscì."]),
    ("Una frase (con nota). «Poi» uscì.", ["Una frase (con nota).", "«Poi» uscì."]),
    ("Finisce qui. e continua", ["Finisce qui. e continua"]),                  # minuscola: non è una frase nuova
    ("Un'unica frase senza punto", ["Un'unica frase senza punto"]),
])
def test_divisione_in_frasi(testo, frasi):
    assert _frasi(testo, frozenset()) == frasi


# ---------- proprietà ----------

TESTI = [
    " ".join(f"Questa è la frase numero {i}, con una virgola e un'altra parte; poi finisce." for i in range(12)),
    "«Disse – e lo disse piano – che non sarebbe venuto: non voleva», e uscì senza dire altro a nessuno dei presenti "
    "in quella lunga serata di fine estate, mentre fuori cominciava a piovere forte sui tetti della città vecchia.",
    " ".join(["parola"] * 80) + ".",
    "Una. Due. Tre. Quattro. Cinque. Sei. Sette. Otto. Nove. Dieci. Undici. Dodici. Tredici. Quattordici.",
    "Un lungo inciso (che non finisce mai e continua ancora e ancora e ancora e ancora) e poi basta davvero adesso.",
]


@pytest.mark.parametrize("testo", TESTI)
@pytest.mark.parametrize("limite", [20, 40, 100, 300])
def test_nessun_carattere_perso_e_nessuno_spezzone_vuoto(testo, limite):
    s = spezza([testo, "Altro paragrafo."], limite)
    primo = [x.testo for x in s if x.paragrafo == 0]
    assert " ".join(primo) == " ".join(testo.split())
    assert all(x.testo and x.testo == x.testo.strip() for x in s)
    assert all(len(x.testo) <= limite or " " not in x.testo for x in s)
    assert [x.fine_paragrafo for x in s].count(True) == 2 and s[-1].fine_paragrafo


def test_deterministico():
    assert spezza(TESTI, 60) == spezza(TESTI, 60)


def test_limite_troppo_basso():
    with pytest.raises(ValueError, match="limite_spezzone"):
        spezza(["a"], LIMITE_MINIMO - 1)
    assert pezzi_di(["a"], LIMITE_MINIMO) == ["a"]


def test_contatori_del_rapporto():
    r = Rapporto()
    s = spezza([FORTE], 90, rapporto=r)
    c = r.contatori
    assert c["spz_spezzoni"] == len(s) == 2 and c["spz_frasi_lunghe"] == 1 and c["spz_taglio_forte"] == 1
    assert "spz_oltre_limite" not in c


# ---------- nella pipeline ----------

def cap(testo, **kw):
    return Chapter(titolo="Uno", testo=testo, ordine=1, origine="txt", **kw)


def test_spezzoni_nella_pipeline():
    p = prepara_capitolo(cap("Prima frase qui. Seconda frase qui.\n\nTerzo paragrafo."), Opzioni(limite_spezzone=20))
    assert [s.testo for s in p.spezzoni] == ["Prima frase qui.", "Seconda frase qui.", "Terzo paragrafo."]
    assert [s.paragrafo for s in p.spezzoni] == [0, 0, 1]
    assert [s.fine_paragrafo for s in p.spezzoni] == [False, True, True]


def test_spezzoni_di_un_testo_lungo_ricompongono_i_paragrafi():
    testo = " ".join(["Questa è una frase di prova che non finisce mai troppo presto."] * 40)
    p = prepara_capitolo(cap(testo))
    assert len(p.spezzoni) > 5 and all(len(s.testo) <= 300 for s in p.spezzoni)
    assert " ".join(s.testo for s in p.spezzoni) == p.paragrafi[0]


def test_capitolo_che_non_si_legge_non_ha_spezzoni():
    p = prepara_capitolo(cap("Un testo qualsiasi.", tipo="indice"))
    assert not p.letto and p.spezzoni == []


def test_limite_non_valido_nella_pipeline():
    with pytest.raises(ValueError, match="limite_spezzone"):
        prepara_capitolo(cap("Un testo qualsiasi."), Opzioni(limite_spezzone=5))


def test_gli_spezzoni_non_cambiano_i_conti_dei_caratteri():
    testo = "Prima frase qui, con una virgola. Seconda frase qui; con altro. Terza."
    a = prepara_capitolo(cap(testo), Opzioni(limite_spezzone=20)).rapporto
    b = prepara_capitolo(cap(testo)).rapporto
    assert (a.car_tolti, a.car_aggiunti) == (b.car_tolti, b.car_aggiunti)


def test_abbreviazioni_dalle_opzioni():
    p = prepara_capitolo(cap("Vedi trad. Mario Rossi."), Opzioni(limite_spezzone=20, non_tagliare_dopo=frozenset({"trad."})))
    assert [s.testo for s in p.spezzoni] == ["Vedi trad. Mario", "Rossi."]
