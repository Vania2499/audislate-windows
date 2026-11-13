# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Test del passo 3e: adattamento del testo per motore. Cambia solo spazi e puntini, mai lettere o cifre."""
import pytest

from engines import KokoroEngine, PiperEngine
from engines.adattamento import REGOLE, adatta_spezzoni, adatta_testo
from engines.modelli import KOKORO, PIPER
from textprep import Opzioni, prepara_capitolo
from textprep.modelli import Spezzone
from extractors.modelli import Chapter

NEUTRO = frozenset(REGOLE)


def senza_spazi_e_puntini(t: str) -> str:
    """Prima i puntini (…/...), poi gli spazi: al contrario «. … .» e «. ... .» si confonderebbero."""
    return "".join(t.replace("...", "…").split())


# ---------- Kokoro: spazi dentro le caporali ----------

@pytest.mark.parametrize("prima, dopo", [
    ("«Ciao»", "« Ciao »"),
    ("«Dove vai?» chiese la donna.", "« Dove vai? » chiese la donna."),
    ("«A casa» rispose lui, «ma tornerò presto».", "« A casa » rispose lui, « ma tornerò presto »."),
    ("Disse: «Vedremo… domani».", "Disse: « Vedremo… domani »."),
    ("Disse «vai “subito” via».", "Disse « vai “subito” via »."),  # le virgolette annidate non si toccano
])
def test_kokoro_spazi_dentro_le_caporali(prima, dopo):
    assert adatta_testo(prima, KOKORO) == dopo


def test_kokoro_non_raddoppia_gli_spazi_e_si_puo_ripetere():
    gia = "« Ciao » disse."
    assert adatta_testo(gia, KOKORO) == gia
    uno = adatta_testo("«Ciao» disse.", KOKORO)
    assert adatta_testo(uno, KOKORO) == uno


def test_kokoro_apertura_o_chiusura_ai_margini_dello_spezzone():
    assert adatta_testo("disse piano «", KOKORO) == "disse piano «"  # citazione tagliata: nessuno spazio inventato
    assert adatta_testo("» e uscì.", KOKORO) == "» e uscì."
    assert adatta_testo("«»", KOKORO) == "« »"  # vuota: due segni accostati, nessuna lettera in mezzo


def test_kokoro_non_tocca_i_puntini_ne_le_altre_virgolette():
    t = "Aspettò… poi “disse” 'sì'."
    assert adatta_testo(t, KOKORO) == t


# ---------- Piper: tre punti ----------

def test_piper_puntini():
    assert adatta_testo("Aspettò… poi disse: «Vedremo…».", PIPER) == "Aspettò... poi disse: «Vedremo...»."
    assert adatta_testo("E tacque…", PIPER) == "E tacque..."


def test_piper_non_tocca_le_virgolette():
    t = "«Dove vai?» chiese."
    assert adatta_testo(t, PIPER) == t


def test_regole_disattivabili():
    assert adatta_testo("«Ciao»", KOKORO, frozenset({"spazi_virgolette"})) == "«Ciao»"
    assert adatta_testo("Beh…", PIPER, frozenset({"puntini"})) == "Beh…"
    assert adatta_testo("«Ciao»… beh", KOKORO, NEUTRO) == "«Ciao»… beh"
    assert adatta_testo("«Ciao»… beh", PIPER, NEUTRO) == "«Ciao»… beh"


def test_motore_sconosciuto_errore_e_non_silenzio():
    with pytest.raises(ValueError, match="sconosciuto"):
        adatta_testo("ciao", "vits")


# ---------- spezzoni ----------

def test_spezzoni_mantengono_paragrafo_e_pausa():
    sp = [Spezzone("«Ciao» disse.", 0, False), Spezzone("Poi tacque…", 0, True), Spezzone("Fine.", 1, True)]
    k = adatta_spezzoni(sp, KOKORO)
    p = adatta_spezzoni(sp, PIPER)
    assert [(s.paragrafo, s.fine_paragrafo) for s in k] == [(0, False), (0, True), (1, True)]
    assert [s.testo for s in k] == ["« Ciao » disse.", "Poi tacque…", "Fine."]
    assert [s.testo for s in p] == ["«Ciao» disse.", "Poi tacque...", "Fine."]
    assert [s.testo for s in sp] == ["«Ciao» disse.", "Poi tacque…", "Fine."]  # l'originale non cambia


def test_puntini_separati_da_spazi_restano_separati():
    # caso trovato su un PDF reale: «. … .» → «. ... .» (lettere e cifre identiche, nessun puntino fuso o perso)
    t = "Beh . … . ok"
    assert adatta_testo(t, PIPER) == "Beh . ... . ok"
    assert senza_spazi_e_puntini(adatta_testo(t, PIPER)) == senza_spazi_e_puntini(t)


def test_crescita_limitata_a_due_caratteri_per_segno():
    t = "«A» «B» «C» … …"
    assert len(adatta_testo(t, KOKORO)) - len(t) == 6  # tre coppie di caporali = 6 spazi
    assert len(adatta_testo(t, PIPER)) - len(t) == 4  # due puntini = 2 + 2


# ---------- garanzia: solo spazi e puntini ----------

CAMPIONE = ("«Dove vai?» chiese la donna. «A casa» rispose lui, «ma tornerò presto…». Aspettò un momento – poi disse "
            "piano: «Vedremo… domani». E tacque… Nel millenovecentonovantotto, il signor Müller (di Zürich) rise.")


@pytest.mark.parametrize("motore", [KOKORO, PIPER])
def test_cambiano_solo_spazi_e_puntini_su_testo_preparato(motore):
    c = Chapter(titolo="Uno", testo=CAMPIONE, ordine=1, origine="txt")
    p = prepara_capitolo(c)
    adattati = adatta_spezzoni(p.spezzoni, motore)
    assert len(adattati) == len(p.spezzoni) and p.spezzoni
    for prima, dopo in zip(p.spezzoni, adattati):
        assert senza_spazi_e_puntini(prima.testo) == senza_spazi_e_puntini(dopo.testo)


# ---------- con il modello vero ----------

@pytest.mark.modelli
def test_kokoro_sintetizza_il_testo_adattato(cartella_kokoro):
    testo = adatta_testo("«Dove vai?» chiese la donna. «A casa» rispose lui.", KOKORO)
    assert "« Dove vai? »" in testo
    with KokoroEngine(cartella_kokoro) as m:
        assert m.sintetizza(testo).durata > 1.5


@pytest.mark.modelli
def test_piper_sintetizza_il_testo_adattato(cartella_piper):
    testo = adatta_testo("Non so, forse hai ragione… ma non ne sono sicuro. E tacque…", PIPER)
    assert "..." in testo and "…" not in testo
    with PiperEngine(cartella_piper) as m:
        assert m.sintetizza(testo).durata > 1.5


def test_google_non_adatta_il_testo():
    t = "«Ciao»… disse."
    assert adatta_testo(t, "google") == t
