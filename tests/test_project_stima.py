# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Test del passo 4d: stima del tempo restante e piano di «Converti i prossimi N capitoli» (numeri controllati nel DB)."""
import pytest

from project import (Configurazione, ImpostazioneProgettoNonValida, Progetto, calcola_stima, formatta_durata,
                     formatta_stima, percorso_capitolo, percorso_spezzone, piano_prossimi)
from project.stima import (FATTORE_BATTERIA, FINESTRA, INIZIALE, MIN_CAMPIONI, Stima)
from test_project_db import orologio, scrivi
from test_project_sintesi import VOCE, libro_preparato


def nuovo(tmp_path, n_paragrafi=8, voce=VOCE):
    return Progetto.crea(tmp_path / "p", libro_preparato(n_paragrafi), Configurazione(voce), ora=orologio())


def segna(p, ordine, indice, rate_lavoro=0.02, rate_audio=0.05, lavoro=None, durata=None):
    """Registra lo spezzone come sintetizzato con una velocità decisa (secondi per carattere)."""
    car = len(p.spezzoni(ordine)[indice].testo)
    rel = percorso_spezzone(ordine, indice)
    scrivi(p, rel)
    p.segna_spezzone(ordine, indice, rel, car * rate_audio if durata is None else durata, "aa",
                     car * rate_lavoro if lavoro is None else lavoro)


def completa(p, ordine, **kw):
    for s in p.spezzoni(ordine):
        segna(p, ordine, s.indice, **kw)
    scrivi(p, percorso_capitolo(ordine))
    p.completa_capitolo(ordine, percorso_capitolo(ordine), 10.0)
    p.libera_spezzoni(ordine)


@pytest.fixture
def p(tmp_path):
    with nuovo(tmp_path) as progetto:
        yield progetto


# ---------- niente da fare ----------

def test_niente_da_fare(p):
    completa(p, 1)
    completa(p, 2)
    s = calcola_stima(p)
    assert (s.livello, s.capitoli, s.spezzoni, s.caratteri, s.secondi_lavoro, s.secondi_audio) == ("nessuna", 0, 0, 0, 0.0, 0.0)
    assert formatta_stima(s) == ""
    piano = piano_prossimi(p, 3)
    assert piano.capitoli == [] and piano.stima.livello == "nessuna"


# ---------- stima iniziale ----------

def test_iniziale_con_i_valori_misurati_per_il_motore(p):
    n_cap, spezzoni, caratteri, pausa = p.da_fare()
    assert n_cap == 2                                                 # il capitolo 3 è escluso
    s = calcola_stima(p, alimentazione="rete")
    lavoro, audio = INIZIALE["kokoro"]
    assert (s.livello, s.campioni, s.a_batteria) == ("iniziale", 0, False)
    assert (s.capitoli, s.spezzoni, s.caratteri) == (2, spezzoni, caratteri)
    assert s.secondi_lavoro == pytest.approx(caratteri * lavoro) and s.secondi_per_carattere == lavoro
    assert s.secondi_audio == pytest.approx(caratteri * audio + pausa) and pausa > 0


def test_iniziale_a_batteria_raddoppia_il_lavoro_ma_non_l_audio(p):
    rete = calcola_stima(p, alimentazione="rete")
    batteria = calcola_stima(p, alimentazione="batteria")
    ignota = calcola_stima(p, alimentazione="sconosciuta")
    assert batteria.secondi_lavoro == pytest.approx(rete.secondi_lavoro * FATTORE_BATTERIA) and batteria.a_batteria
    assert batteria.secondi_audio == rete.secondi_audio                # l'audio che si ottiene non dipende dalla batteria
    assert ignota.secondi_lavoro == rete.secondi_lavoro and not ignota.a_batteria


def test_iniziale_per_piper(tmp_path):
    with nuovo(tmp_path, voce="piper_paola") as piper:
        s = calcola_stima(piper, alimentazione="rete")
        assert s.secondi_per_carattere == INIZIALE["piper"][0] and s.livello == "iniziale"
        assert s.secondi_lavoro < calcola_stima(piper, alimentazione="batteria").secondi_lavoro


def test_iniziale_se_gli_spezzoni_misurati_sono_pochi(p):
    for i in range(1, MIN_CAMPIONI):                                   # uno meno del minimo
        segna(p, 1, i)
    s = calcola_stima(p, alimentazione="rete")
    assert s.livello == "iniziale" and s.campioni == MIN_CAMPIONI - 1


# ---------- stima misurata ----------

def test_misurata_dalla_velocita_di_questo_computer(p):
    for i in range(1, MIN_CAMPIONI + 1):
        segna(p, 1, i, rate_lavoro=0.02, rate_audio=0.05)
    segna(p, 1, 0, lavoro=50.0)                                        # il titolo è corto: non entra nella misura
    _, _, caratteri, pausa = p.da_fare()
    s = calcola_stima(p, alimentazione="batteria")                     # l'alimentazione non conta se c'è la misura
    assert s.livello == "misurata" and s.campioni == MIN_CAMPIONI and not s.a_batteria
    assert s.secondi_per_carattere == pytest.approx(0.02)
    assert s.secondi_lavoro == pytest.approx(caratteri * 0.02)
    assert s.secondi_audio == pytest.approx(caratteri * 0.05 + pausa)  # audio misurato più le pause note


def test_la_mediana_ignora_uno_spezzone_anomalo(p):
    for i in range(1, 8):
        segna(p, 1, i, rate_lavoro=0.02)
    segna(p, 1, 8, rate_lavoro=1.0)                                    # per esempio il computer è andato in sospensione
    assert calcola_stima(p).secondi_per_carattere == pytest.approx(0.02)


def test_conta_solo_la_finestra_dei_piu_recenti(tmp_path):
    with nuovo(tmp_path, n_paragrafi=50) as g:
        for i in range(1, 26):
            segna(g, 1, i, rate_lavoro=0.01)                           # vecchi: il computer era a corrente
        for i in range(26, 26 + FINESTRA):
            segna(g, 1, i, rate_lavoro=0.03)                           # recenti: a batteria
        s = calcola_stima(g)
        assert s.campioni == FINESTRA and s.secondi_per_carattere == pytest.approx(0.03)


def test_spezzoni_senza_audio_o_senza_tempo_non_entrano_nella_misura(p):
    segna(p, 1, 1, durata=0.0)                                         # sola punteggiatura: audio vuoto
    segna(p, 1, 2, lavoro=0.0)
    assert p.velocita_recente(FINESTRA, 40) == []
    segna(p, 1, 3)
    assert len(p.velocita_recente(FINESTRA, 40)) == 1


def test_velocita_recente_dal_piu_recente_e_si_azzera_con_il_capitolo(p):
    segna(p, 1, 1, rate_lavoro=0.01)
    segna(p, 1, 2, rate_lavoro=0.05)
    car2 = len(p.spezzoni(1)[2].testo)
    assert p.velocita_recente(5, 40)[0] == (car2, pytest.approx(car2 * 0.05), pytest.approx(car2 * 0.05))
    assert len(p.velocita_recente(1, 40)) == 1 and p.velocita_recente(5, 10 ** 6) == []
    p.azzera_capitolo(1)
    assert p.velocita_recente(5, 40) == []                             # un capitolo azzerato non lascia misure vecchie


# ---------- che cosa resta da fare ----------

def test_gli_spezzoni_di_capitoli_finiti_contano_come_misura_e_non_come_lavoro_da_fare(p):
    completa(p, 1)
    s = calcola_stima(p, alimentazione="rete")
    assert s.capitoli == 1 and s.livello == "misurata" and s.campioni >= MIN_CAMPIONI    # i dati restano dopo la liberazione
    _, _, car_cap2, _ = p.da_fare([2])
    assert s.caratteri == car_cap2 and calcola_stima(p, [1]).livello == "nessuna"


def test_il_perimetro_e_l_elenco_dei_capitoli(p):
    tutto = calcola_stima(p, alimentazione="rete")
    solo1, solo2 = calcola_stima(p, [1], alimentazione="rete"), calcola_stima(p, [2], alimentazione="rete")
    assert solo1.caratteri + solo2.caratteri == tutto.caratteri and solo1.capitoli == solo2.capitoli == 1
    assert calcola_stima(p, []).livello == "nessuna"
    assert calcola_stima(p, [3]).livello == "nessuna"                  # escluso: niente da convertire


def test_in_corso_e_in_errore_contano_per_il_resto(p):
    segna(p, 2, 0)
    segna(p, 2, 1)
    p.segna_errore(2, "guasto")
    car_prima = calcola_stima(p, [2]).caratteri
    assert car_prima == len(p.spezzoni(2)[2].testo)                    # solo lo spezzone che manca
    assert calcola_stima(p, [2]).capitoli == 1


# ---------- durate in italiano ----------

@pytest.mark.parametrize("secondi, atteso", [
    (0, "meno di un minuto"), (59.9, "meno di un minuto"), (60, "circa 1 minuto"), (89, "circa 1 minuto"),
    (90, "circa 2 minuti"), (750, "circa 13 minuti"), (3569, "circa 59 minuti"), (3570, "circa 1 ora"),
    (3600, "circa 1 ora"), (7200, "circa 2 ore"), (7380, "circa 2 ore e 5 minuti"),
    (7800, "circa 2 ore e 10 minuti"), (36000, "circa 10 ore"), (90061, "circa 25 ore"),
])
def test_durata_in_italiano(secondi, atteso):
    assert formatta_durata(secondi) == atteso


@pytest.mark.parametrize("brutto", [-1, float("nan"), float("inf")])
def test_durata_non_valida(brutto):
    with pytest.raises(ValueError):
        formatta_durata(brutto)


def test_testo_della_stima_per_l_utente():
    base = dict(capitoli=1, spezzoni=1, caratteri=1, secondi_audio=1.0)
    assert formatta_stima(Stima("nessuna", 0, 0, 0, 0.0, 0.0)) == ""
    assert formatta_stima(Stima("misurata", secondi_lavoro=750.0, **base)) == "circa 13 minuti"
    iniziale = formatta_stima(Stima("iniziale", secondi_lavoro=750.0, **base))
    assert iniziale == "circa 13 minuti (stima non ancora misurata su questo computer)"
    assert formatta_stima(Stima("iniziale", secondi_lavoro=750.0, a_batteria=True, **base)).endswith(
        "su questo computer, a batteria)")


# ---------- il piano dei prossimi N ----------

def test_piano_prossimi(p):
    uno = piano_prossimi(p, 1, alimentazione="rete")
    assert [c.ordine for c in uno.capitoli] == [1] and uno.stima.capitoli == 1
    due = piano_prossimi(p, 2, alimentazione="rete")
    assert [c.ordine for c in due.capitoli] == [1, 2] and due.stima.caratteri > uno.stima.caratteri
    assert [c.ordine for c in piano_prossimi(p, 99).capitoli] == [1, 2] and [c.ordine for c in piano_prossimi(p, None).capitoli] == [1, 2]
    assert piano_prossimi(p, 99).stima.secondi_lavoro == piano_prossimi(p, None).stima.secondi_lavoro
    for brutto in (0, -3):
        with pytest.raises(ImpostazioneProgettoNonValida, match="almeno 1"):
            piano_prossimi(p, brutto)


def test_piano_prossimi_salta_completati_ed_esclusi_e_non_cambia_niente(p):
    completa(p, 1)
    prima = [(c.ordine, c.stato) for c in p.capitoli()]
    piano = piano_prossimi(p, 5)
    assert [c.ordine for c in piano.capitoli] == [2]                    # il 1 è finito, il 3 escluso
    assert [(c.ordine, c.stato) for c in p.capitoli()] == prima and p.lavoro_attivo() is None
    segna(p, 2, 0)
    assert [c.ordine for c in piano_prossimi(p, 1).capitoli] == [2]    # un capitolo in corso è il primo da fare


# ---------- Google (9e-1) ----------

def test_stima_iniziale_con_voce_google(tmp_path):
    with nuovo(tmp_path, voce="it-IT-Neural2-A") as p:
        s = calcola_stima(p, alimentazione="rete")
        assert s.livello == "iniziale" and s.secondi_per_carattere == INIZIALE["google"][0]


def test_controlla_quota_basta_e_non_basta(tmp_path):
    from project import quote
    from project.stima import controlla_quota
    percorso = tmp_path / "q.json"
    uso = quote.aggiungi_caratteri(quote.NEURAL, 900_000, "2026-11", percorso)
    e = controlla_quota(50_000, "it-IT-Neural2-A", uso)
    assert (e.famiglia, e.residuo, e.limite, e.eccedenza, e.basta) == ("neural", 100_000, 1_000_000, 0, True)
    e = controlla_quota(130_000, "it-IT-Wavenet-C", uso)
    assert (e.residuo, e.eccedenza, e.basta) == (100_000, 30_000, False)
    assert controlla_quota(1, "it-IT-Studio-B", uso).residuo == quote.LIMITI_GRATUITI[quote.STUDIO]  # un'altra famiglia


def test_controlla_quota_rifiuta_voci_non_google_e_numeri_non_validi():
    from project import quote
    from project.stima import controlla_quota
    with pytest.raises(quote.ErroreQuota):
        controlla_quota(10, "kokoro_if_sara")
    with pytest.raises(ValueError):
        controlla_quota(-1, "it-IT-Neural2-A")
