# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Test del passo 4a: stato del libro in SQLite (nessun processo, nessun motore)."""
import sqlite3

import pytest

from extractors.modelli import Book, Chapter
from project import (Configurazione, LavoroGiaAttivo, Progetto, ProgettoCorrotto, ProgettoGiaEsistente,
                     ProgettoNonTrovato, StatoNonValido, VersioneNonSupportata, CapitoloSconosciuto,
                     ImpostazioneProgettoNonValida, percorso_capitolo, percorso_spezzone)
from project.db import MAX_MESSAGGIO, VERSIONE_FORMATO
from textprep import prepara_libro

PAR1 = "Era una sera d'autunno e la città dormiva già. Lui camminava lungo il fiume."
PAR2 = "Pensava a ciò che era accaduto molti anni prima, e non riusciva a prendere sonno."
SEGRETO = "FRASE-RISERVATA-DEL-LIBRO"  # non deve mai comparire nei messaggi d'errore


def libro_preparato():
    capitoli = [
        Chapter("Copertina", "Immagine", 0, "epub:c.xhtml", tipo="copertina"),
        Chapter("Il vecchio", f"Il vecchio\n\n{PAR1}\n\n{PAR2}", 1, "epub:a.xhtml"),
        Chapter("Il fiume", f"{PAR2}\n\n{PAR1}", 2, "epub:b.xhtml"),
        Chapter("Vuoto", "", 3, "epub:v.xhtml"),
        Chapter("La fine", f"{PAR1}", 4, "epub:f.xhtml"),
    ]
    return prepara_libro(Book("Libro di prova", "Autrice", "it", capitoli=capitoli))


@pytest.fixture
def progetto(tmp_path):
    p = Progetto.crea(tmp_path / "p", libro_preparato(), Configurazione("kokoro_if_sara"), ora=orologio())
    yield p
    p.chiudi()


def orologio(inizio=1000.0):
    stato = {"t": inizio}

    def ora():
        stato["t"] += 1.0
        return stato["t"]

    ora.stato = stato
    return ora


def scrivi(p, rel, contenuto=b"RIFF"):
    f = p.percorso(rel)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(contenuto)


def fai_spezzone(p, ordine, indice, durata=1.5, impronta="aa", lavoro=0.8):
    rel = percorso_spezzone(ordine, indice)
    scrivi(p, rel)
    p.segna_spezzone(ordine, indice, rel, durata, impronta, lavoro)


def fai_tutto(p, ordine, impronta="aa"):
    for s in p.spezzoni(ordine):
        fai_spezzone(p, ordine, s.indice, impronta=impronta)


# ---------- creazione ----------

def test_crea_salva_libro_capitoli_e_spezzoni(progetto):
    lib = progetto.libro()
    assert (lib.titolo, lib.autore, lib.lingua, lib.motore) == ("Libro di prova", "Autrice", "it", "kokoro")
    assert lib.configurazione == Configurazione("kokoro_if_sara")
    stati = {c.ordine: (c.stato, c.motivo) for c in progetto.capitoli()}
    assert stati[0][0] == "escluso" and "copertina" in stati[0][1]
    assert stati[3] == ("escluso", "Capitolo senza testo")
    assert [stati[i][0] for i in (1, 2, 4)] == ["da_fare"] * 3
    s = progetto.spezzoni(1)
    assert s[0].ruolo == "titolo" and s[0].indice == 0 and s[0].paragrafo == -1
    assert [x.indice for x in s] == list(range(len(s))) and all(x.ruolo == "testo" for x in s[1:])
    assert progetto.capitolo(1).spezzoni_totali == len(s)
    assert progetto.capitolo(1).caratteri_totali == sum(len(x.testo) for x in s)
    assert s[-1].pausa_dopo_s == 0.0 and s[0].pausa_dopo_s == 1.0


def test_pause_calcolate_come_nel_motore(progetto):
    s = progetto.spezzoni(1)
    for x in s[1:-1]:
        assert x.pausa_dopo_s == (0.70 if x.fine_paragrafo else 0.25)
    assert progetto.spezzoni(4)[-1].pausa_dopo_s == 0.0


def test_senza_titolo_parlato_non_si_inserisce_il_titolo(tmp_path):
    p = Progetto.crea(tmp_path / "p", libro_preparato(), Configurazione("kokoro_if_sara", leggi_titolo=False))
    with p:
        assert all(x.ruolo == "testo" for x in p.spezzoni(1)) and p.spezzoni(1)[0].indice == 0


def test_voce_sconosciuta_e_cartella_occupata(tmp_path):
    with pytest.raises(ImpostazioneProgettoNonValida, match="Voce sconosciuta"):
        Progetto.crea(tmp_path / "p", libro_preparato(), Configurazione("non_esiste"))
    assert not (tmp_path / "p" / "stato.sqlite").exists()
    Progetto.crea(tmp_path / "q", libro_preparato(), Configurazione("piper_paola")).chiudi()
    with pytest.raises(ProgettoGiaEsistente):
        Progetto.crea(tmp_path / "q", libro_preparato(), Configurazione("piper_paola"))


def test_motore_deriva_dalla_voce(tmp_path):
    with Progetto.crea(tmp_path / "p", libro_preparato(), Configurazione("piper_paola")) as p:
        assert p.libro().motore == "piper"


def test_riapri_ritrova_tutto(tmp_path):
    p = Progetto.crea(tmp_path / "p", libro_preparato(), Configurazione("kokoro_if_sara", disattive_adattamento=("puntini",), thread=3))
    fai_spezzone(p, 1, 0)
    p.chiudi()
    with Progetto.apri(tmp_path / "p") as q:
        assert q.libro().configurazione == Configurazione("kokoro_if_sara", disattive_adattamento=("puntini",), thread=3)
        assert q.capitolo(1).stato == "in_corso" and q.spezzoni(1)[0].file == percorso_spezzone(1, 0)


def test_apri_errori_chiari(tmp_path):
    with pytest.raises(ProgettoNonTrovato):
        Progetto.apri(tmp_path / "nulla")
    Progetto.crea(tmp_path / "p", libro_preparato(), Configurazione("kokoro_if_sara")).chiudi()
    con = sqlite3.connect(tmp_path / "p" / "stato.sqlite")
    con.execute(f"PRAGMA user_version = {VERSIONE_FORMATO + 1}")
    con.close()
    with pytest.raises(VersioneNonSupportata, match="più nuova"):
        Progetto.apri(tmp_path / "p")
    (tmp_path / "x").mkdir()
    (tmp_path / "x" / "stato.sqlite").write_bytes(b"questo non e un database sqlite" * 20)
    with pytest.raises(ProgettoCorrotto):
        Progetto.apri(tmp_path / "x")


# ---------- spezzoni e capitoli ----------

def test_segna_spezzone_porta_il_capitolo_in_corso_e_si_riconosce(progetto):
    fai_spezzone(progetto, 1, 0, impronta="abc")
    assert progetto.capitolo(1).stato == "in_corso"
    assert progetto.spezzone_valido(1, 0, "abc")
    assert not progetto.spezzone_valido(1, 0, "diversa")          # impronta cambiata: non si riusa
    assert not progetto.spezzone_valido(1, 1, "abc")              # non ancora fatto
    progetto.percorso(percorso_spezzone(1, 0)).unlink()
    assert not progetto.spezzone_valido(1, 0, "abc")              # file sparito: non si riusa


def test_segna_spezzone_rifiuta_dati_sbagliati(progetto):
    with pytest.raises(StatoNonValido, match="non esiste"):
        progetto.segna_spezzone(1, 0, percorso_spezzone(1, 0), 1.0, "a", 0.5)   # il file non c'è
    scrivi(progetto, percorso_spezzone(1, 0))
    with pytest.raises(StatoNonValido):
        progetto.segna_spezzone(1, 99, percorso_spezzone(1, 0), 1.0, "a", 0.5)  # indice inesistente
    with pytest.raises(ImpostazioneProgettoNonValida):
        progetto.segna_spezzone(1, 0, percorso_spezzone(1, 0), -1.0, "a", 0.5)
    with pytest.raises(StatoNonValido, match="escluso"):
        progetto.segna_spezzone(0, 0, percorso_spezzone(1, 0), 1.0, "a", 0.5)
    with pytest.raises(CapitoloSconosciuto):
        progetto.segna_spezzone(77, 0, percorso_spezzone(1, 0), 1.0, "a", 0.5)
    assert progetto.capitolo(1).stato == "da_fare"                              # niente è cambiato


@pytest.mark.parametrize("percorso", ["../fuori.wav", "/assoluto.wav", "C:/x/y.wav", "a/../../b.wav", "\\unc\\x", ""])
def test_percorsi_fuori_dal_progetto_rifiutati(progetto, percorso):
    with pytest.raises(ImpostazioneProgettoNonValida, match="relativo"):
        progetto.segna_spezzone(1, 0, percorso, 1.0, "a", 0.5)
    with pytest.raises(ImpostazioneProgettoNonValida, match="relativo"):
        progetto.completa_capitolo(1, percorso, 1.0)


def test_completa_capitolo_solo_con_tutti_gli_spezzoni(progetto):
    fai_spezzone(progetto, 1, 0)
    scrivi(progetto, percorso_capitolo(1))
    with pytest.raises(StatoNonValido, match="mancano"):
        progetto.completa_capitolo(1, percorso_capitolo(1), 10.0)
    assert progetto.capitolo(1).stato == "in_corso"
    fai_tutto(progetto, 1)
    progetto.completa_capitolo(1, percorso_capitolo(1), 12.5)
    c = progetto.capitolo(1)
    assert (c.stato, c.file, c.durata_s) == ("completato", percorso_capitolo(1), 12.5)
    assert c.lavoro_s == pytest.approx(0.8 * c.spezzoni_totali)
    with pytest.raises(StatoNonValido, match="completato"):
        progetto.completa_capitolo(1, percorso_capitolo(1), 12.5)
    with pytest.raises(StatoNonValido, match="completato"):
        fai_spezzone(progetto, 1, 0)


def test_completa_capitolo_senza_file(progetto):
    fai_tutto(progetto, 4)
    with pytest.raises(StatoNonValido, match="non esiste"):
        progetto.completa_capitolo(4, percorso_capitolo(4), 5.0)


def test_errore_resta_con_gli_spezzoni_gia_fatti_e_si_ritenta(progetto):
    fai_spezzone(progetto, 1, 0)
    progetto.segna_errore(1, f"Lo spezzone 3 di 9 ({SEGRETO}) non è stato sintetizzato. " + "x" * 400)
    c = progetto.capitolo(1)
    assert c.stato == "errore" and len(c.errore) <= MAX_MESSAGGIO
    assert progetto.spezzone_valido(1, 0, "aa")                      # il lavoro fatto non si perde
    assert 1 in progetto.prossimi(5)                                   # un capitolo in errore si ritenta
    fai_spezzone(progetto, 1, 1)                                       # registrare uno spezzone toglie l'errore
    assert progetto.capitolo(1).stato == "in_corso" and progetto.capitolo(1).errore == ""
    with pytest.raises(StatoNonValido):
        progetto.segna_errore(0, "no")


def test_invalida_spezzone_cancella_il_file(progetto):
    fai_spezzone(progetto, 1, 0)
    progetto.invalida_spezzone(1, 0)
    s = progetto.spezzoni(1)[0]
    assert s.file is None and s.impronta is None and not progetto.percorso(percorso_spezzone(1, 0)).exists()
    with pytest.raises(StatoNonValido):
        progetto.invalida_spezzone(1, 99)


def test_azzera_capitolo_cancella_audio_e_riporta_a_da_fare(progetto):
    fai_tutto(progetto, 1)
    scrivi(progetto, percorso_capitolo(1))
    progetto.completa_capitolo(1, percorso_capitolo(1), 9.0)
    fai_spezzone(progetto, 2, 0)
    progetto.azzera_capitolo(1)
    c = progetto.capitolo(1)
    assert (c.stato, c.file, c.durata_s, c.lavoro_s) == ("da_fare", None, None, None)
    assert all(s.file is None for s in progetto.spezzoni(1))
    assert not progetto.percorso(percorso_capitolo(1)).exists() and not progetto.percorso("spezzoni/cap_0001").exists()
    assert progetto.capitolo(2).stato == "in_corso" and progetto.percorso(percorso_spezzone(2, 0)).exists()  # gli altri no
    with pytest.raises(StatoNonValido, match="escluso"):
        progetto.azzera_capitolo(0)


def test_prossimi_salta_completati_ed_esclusi(progetto):
    assert progetto.prossimi(2) == [1, 2] and progetto.prossimi(10) == [1, 2, 4] and progetto.prossimi(0) == []
    fai_tutto(progetto, 1)
    scrivi(progetto, percorso_capitolo(1))
    progetto.completa_capitolo(1, percorso_capitolo(1), 9.0)
    assert progetto.prossimi(2) == [2, 4]
    fai_spezzone(progetto, 2, 0)                                   # in_corso conta come da convertire
    assert progetto.prossimi(1) == [2]
    with pytest.raises(ImpostazioneProgettoNonValida):
        progetto.prossimi(-1)


# ---------- coerenza all'apertura ----------

def test_verifica_coerenza_rifa_cio_che_manca(progetto):
    fai_tutto(progetto, 1)
    scrivi(progetto, percorso_capitolo(1))
    progetto.completa_capitolo(1, percorso_capitolo(1), 9.0)
    fai_spezzone(progetto, 2, 0)
    fai_spezzone(progetto, 2, 1)
    assert progetto.verifica_coerenza() == []                       # tutto in ordine: non cambia niente
    progetto.percorso(percorso_capitolo(1)).unlink()                # capitolo finito sparito
    progetto.percorso(percorso_spezzone(2, 1)).unlink()             # uno spezzone sparito
    assert progetto.verifica_coerenza() == [1, 2]
    assert progetto.capitolo(1).stato == "in_corso" and progetto.capitolo(1).file is None  # gli spezzoni ci sono ancora
    assert progetto.capitolo(2).stato == "in_corso"                 # lo spezzone 0 c'è
    assert progetto.spezzone_valido(2, 0, "aa") and not progetto.spezzone_valido(2, 1, "aa")
    progetto.percorso(percorso_spezzone(2, 0)).unlink()
    assert progetto.verifica_coerenza() == [2] and progetto.capitolo(2).stato == "da_fare"


# ---------- lavori ----------

def test_un_solo_lavoro_attivo(progetto):
    i = progetto.nuovo_lavoro([1, 2])
    assert progetto.lavoro(i).capitoli == (1, 2) and progetto.lavoro(i).stato == "in_attesa"
    assert progetto.lavoro_attivo().id == i
    with pytest.raises(LavoroGiaAttivo):
        progetto.nuovo_lavoro([4])
    progetto.aggiorna_lavoro(i, "in_corso", pid=4242)
    progetto.aggiorna_lavoro(i, "in_pausa")
    progetto.aggiorna_lavoro(i, "in_corso")
    assert progetto.lavoro(i).pid == 4242 and progetto.lavoro(i).battito is not None
    progetto.aggiorna_lavoro(i, "completato")
    assert progetto.lavoro_attivo() is None
    with pytest.raises(StatoNonValido, match="non cambia più"):
        progetto.aggiorna_lavoro(i, "in_corso")
    j = progetto.nuovo_lavoro([4])                                   # finito il primo, se ne può fare un altro
    assert j != i


def test_lavoro_rifiuta_elenchi_e_stati_sbagliati(progetto):
    for brutto in ([], [1, 1]):
        with pytest.raises(ImpostazioneProgettoNonValida):
            progetto.nuovo_lavoro(brutto)
    with pytest.raises(StatoNonValido, match="escluso"):
        progetto.nuovo_lavoro([1, 3])
    with pytest.raises(CapitoloSconosciuto):
        progetto.nuovo_lavoro([55])
    assert progetto.lavoro_attivo() is None                          # nessun lavoro a metà
    i = progetto.nuovo_lavoro([1])
    with pytest.raises(ImpostazioneProgettoNonValida):
        progetto.aggiorna_lavoro(i, "boh")
    with pytest.raises(StatoNonValido):
        progetto.lavoro(999)


def test_lavoro_con_capitolo_completato_rifiutato(progetto):
    fai_tutto(progetto, 1)
    scrivi(progetto, percorso_capitolo(1))
    progetto.completa_capitolo(1, percorso_capitolo(1), 9.0)
    with pytest.raises(StatoNonValido, match="completato"):
        progetto.nuovo_lavoro([1])


def test_interrompi_orfani_solo_senza_battito_recente(tmp_path):
    ora = orologio()
    with Progetto.crea(tmp_path / "p", libro_preparato(), Configurazione("kokoro_if_sara"), ora=ora) as p:
        i = p.nuovo_lavoro([1])
        p.aggiorna_lavoro(i, "in_corso", pid=1)
        ora.stato["t"] += 5
        assert p.interrompi_orfani(30) == [] and p.lavoro(i).stato == "in_corso"   # battito recente
        p.battito(i)
        ora.stato["t"] += 100
        assert p.interrompi_orfani(30) == [i]
        assert p.lavoro(i).stato == "interrotto" and p.lavoro_attivo() is None
        p.nuovo_lavoro([1])                                            # dopo un'interruzione si riparte
        p.battito(i)                                                   # il battito di un lavoro finito non fa niente
        assert p.lavoro(i).stato == "interrotto"


def test_lavoro_in_attesa_senza_battito_si_misura_dalla_creazione(tmp_path):
    ora = orologio()
    with Progetto.crea(tmp_path / "p", libro_preparato(), Configurazione("kokoro_if_sara"), ora=ora) as p:
        i = p.nuovo_lavoro([1])
        ora.stato["t"] += 100
        assert p.interrompi_orfani(30) == [i]


# ---------- sicurezza dei dati ----------

def test_due_connessioni_leggono_e_scrivono_insieme(tmp_path):
    a = Progetto.crea(tmp_path / "p", libro_preparato(), Configurazione("kokoro_if_sara"))
    b = Progetto.apri(tmp_path / "p")
    try:
        fai_spezzone(a, 1, 0)
        assert b.capitolo(1).stato == "in_corso"                       # l'interfaccia vede subito ciò che scrive il processo
        i = b.nuovo_lavoro([1])
        with pytest.raises(LavoroGiaAttivo):
            a.nuovo_lavoro([2])
        a.aggiorna_lavoro(i, "annullato")
        assert b.lavoro_attivo() is None
    finally:
        a.chiudi()
        b.chiudi()


def test_errori_senza_testo_del_libro(tmp_path):
    capitoli = [Chapter("Uno", f"{SEGRETO} è una frase abbastanza lunga per un capitolo vero.", 1, "txt:1")]
    p = Progetto.crea(tmp_path / "p", prepara_libro(Book("T", capitoli=capitoli)), Configurazione("kokoro_if_sara"))
    with p:
        fai_spezzone(p, 1, 0)
        messaggi = []
        for chiamata in (lambda: p.capitolo(99), lambda: p.segna_spezzone(1, 77, percorso_spezzone(1, 0), 1.0, "a", 0.5),
                         lambda: p.completa_capitolo(1, percorso_capitolo(1), 1.0), lambda: p.azzera_capitolo(99),
                         lambda: p.nuovo_lavoro([99]), lambda: p.segna_spezzone(1, 0, "../x", 1.0, "a", 0.5)):
            with pytest.raises(Exception) as e:
                chiamata()
            messaggi.append(str(e.value))
        assert messaggi and not any(SEGRETO in m for m in messaggi)


def test_crea_fallita_non_lascia_un_progetto_a_meta(tmp_path, monkeypatch):
    def rotto(self, c, configurazione, t):
        raise RuntimeError("guasto")
    monkeypatch.setattr(Progetto, "_inserisci_capitolo", rotto)
    with pytest.raises(RuntimeError):
        Progetto.crea(tmp_path / "p", libro_preparato(), Configurazione("kokoro_if_sara"))
    assert not list((tmp_path / "p").glob("stato.sqlite*"))
    monkeypatch.undo()
    Progetto.crea(tmp_path / "p", libro_preparato(), Configurazione("kokoro_if_sara")).chiudi()  # e si può riprovare


# ---------- passo 4b: spezzoni liberati e audio vuoto ----------

def test_libera_spezzoni_solo_a_capitolo_completato_e_tiene_i_dati(progetto):
    fai_tutto(progetto, 1, impronta="firma")
    with pytest.raises(StatoNonValido, match="completato"):
        progetto.libera_spezzoni(1)
    scrivi(progetto, percorso_capitolo(1))
    progetto.completa_capitolo(1, percorso_capitolo(1), 9.0)
    progetto.libera_spezzoni(1)
    assert not progetto.percorso("spezzoni/cap_0001").exists() and progetto.percorso(percorso_capitolo(1)).exists()
    s = progetto.spezzoni(1)
    assert all(x.file is None and x.impronta == "firma" and x.durata_s == 1.5 and x.lavoro_s == 0.8 for x in s)
    assert progetto.verifica_coerenza() == [] and progetto.capitolo(1).stato == "completato"
    progetto.libera_spezzoni(1)                                      # ripetuto: non fa danni
    with pytest.raises(StatoNonValido):
        progetto.libera_spezzoni(2)


def test_capitolo_liberato_con_file_sparito_torna_da_fare(progetto):
    fai_tutto(progetto, 1)
    scrivi(progetto, percorso_capitolo(1))
    progetto.completa_capitolo(1, percorso_capitolo(1), 9.0)
    progetto.libera_spezzoni(1)
    progetto.percorso(percorso_capitolo(1)).unlink()
    assert progetto.verifica_coerenza() == [1]
    assert progetto.capitolo(1).stato == "da_fare" and not progetto.spezzone_valido(1, 0, "aa")


def test_spezzone_con_audio_vuoto_ha_durata_zero(progetto):
    rel = percorso_spezzone(1, 1)
    scrivi(progetto, rel)
    progetto.segna_spezzone(1, 1, rel, 0.0, "firma", 0.01)           # sola punteggiatura: audio vuoto lecito
    assert progetto.spezzoni(1)[1].durata_s == 0.0 and progetto.spezzone_valido(1, 1, "firma")


# ---------- passo 4c: avanzamento del lavoro ----------

def test_aggiorna_avanzamento_e_battito(tmp_path):
    ora = orologio()
    with Progetto.crea(tmp_path / "p", libro_preparato(), Configurazione("kokoro_if_sara"), ora=ora) as p:
        i = p.nuovo_lavoro([1, 2])
        assert p.lavoro(i).capitolo_corrente is None and p.lavoro(i).alimentazione == ""
        p.aggiorna_lavoro(i, "in_corso", pid=7)
        b0 = p.lavoro(i).battito
        p.aggiorna_avanzamento(i, capitolo_corrente=2, alimentazione="batteria")
        r = p.lavoro(i)
        assert (r.capitolo_corrente, r.alimentazione) == (2, "batteria") and r.battito > b0
        p.aggiorna_avanzamento(i, alimentazione="rete")                      # il capitolo non cambia se non lo si dice
        assert (p.lavoro(i).capitolo_corrente, p.lavoro(i).alimentazione) == (2, "rete")
        p.aggiorna_lavoro(i, "completato")
        p.aggiorna_avanzamento(i, 1, "batteria")                             # un lavoro finito non si tocca
        assert (p.lavoro(i).capitolo_corrente, p.lavoro(i).alimentazione) == (2, "rete")


def test_avanzamento_capitolo_conta_l_impronta_anche_dopo_la_liberazione(progetto):
    assert progetto.avanzamento_capitolo(1) == (0, progetto.capitolo(1).spezzoni_totali)
    fai_spezzone(progetto, 1, 0)
    fai_spezzone(progetto, 1, 1)
    assert progetto.avanzamento_capitolo(1)[0] == 2
    fai_tutto(progetto, 1)
    scrivi(progetto, percorso_capitolo(1))
    progetto.completa_capitolo(1, percorso_capitolo(1), 9.0)
    progetto.libera_spezzoni(1)
    totale = progetto.capitolo(1).spezzoni_totali
    assert progetto.avanzamento_capitolo(1) == (totale, totale)              # file liberati, ma il lavoro fatto si vede
    with pytest.raises(CapitoloSconosciuto):
        progetto.avanzamento_capitolo(99)


def test_interrompi_lavori_attivi_tocca_solo_quelli_attivi(progetto):
    assert progetto.interrompi_lavori_attivi("niente") == []
    i = progetto.nuovo_lavoro([1])
    progetto.aggiorna_lavoro(i, "in_pausa", pid=3)
    assert progetto.interrompi_lavori_attivi("Il processo non c'era più. " + "x" * 400) == [i]
    r = progetto.lavoro(i)
    assert r.stato == "interrotto" and 0 < len(r.errore) <= MAX_MESSAGGIO and progetto.lavoro_attivo() is None
    j = progetto.nuovo_lavoro([1])
    progetto.aggiorna_lavoro(j, "completato")
    assert progetto.interrompi_lavori_attivi("x") == [] and progetto.lavoro(j).stato == "completato"


# ---------- passo 5c: copertina del libro ----------

def _png_di_prova():
    from test_audio_copertina import png
    return png(40, 30)


def _jpeg_di_prova():
    from test_audio_copertina import jpeg_finto
    return jpeg_finto(640, 480)


def test_copertina_si_salva_com_e_e_si_ritrova(tmp_path):
    dati = _png_di_prova()
    with Progetto.crea(tmp_path / "p", libro_preparato(), Configurazione("kokoro_if_sara"), copertina=dati) as p:
        assert p.avvisi == [] and p.copertina() == tmp_path / "p" / "copertina_originale.png"
        assert p.copertina().read_bytes() == dati
    with Progetto.apri(tmp_path / "p") as q:
        assert q.copertina().read_bytes() == dati and q.avvisi == []              # gli avvisi nascono alla creazione, non si salvano
    with Progetto.crea(tmp_path / "j", libro_preparato(), Configurazione("kokoro_if_sara"), copertina=_jpeg_di_prova()) as j:
        assert j.copertina().name == "copertina_originale.jpg"


def test_senza_copertina(tmp_path):
    with Progetto.crea(tmp_path / "p", libro_preparato(), Configurazione("kokoro_if_sara")) as p:
        assert p.copertina() is None and p.avvisi == []
        assert not list((tmp_path / "p").glob("copertina*"))


@pytest.mark.parametrize("dati", [b"GIF89a" + b"\x00" * 50, b"", b"testo qualunque" * 20, None])
def test_copertina_non_valida_non_blocca_il_libro(tmp_path, dati):
    with Progetto.crea(tmp_path / "p", libro_preparato(), Configurazione("kokoro_if_sara"), copertina=dati) as p:
        assert p.copertina() is None and len(p.capitoli()) == 5                  # il libro c'è lo stesso
        assert (len(p.avvisi) == 1) == (dati is not None)
        if p.avvisi:
            assert "senza copertina" in p.avvisi[0] and "testo qualunque" not in p.avvisi[0]
        assert not list((tmp_path / "p").glob("copertina*"))


def test_copertina_sparita_dal_disco(tmp_path):
    with Progetto.crea(tmp_path / "p", libro_preparato(), Configurazione("kokoro_if_sara"), copertina=_png_di_prova()) as p:
        p.copertina().unlink()
        assert p.copertina() is None


def test_creazione_fallita_non_lascia_la_copertina(tmp_path, monkeypatch):
    def rotto(self, c, configurazione, t):
        raise RuntimeError("guasto")
    monkeypatch.setattr(Progetto, "_inserisci_capitolo", rotto)
    with pytest.raises(RuntimeError):
        Progetto.crea(tmp_path / "p", libro_preparato(), Configurazione("kokoro_if_sara"), copertina=_png_di_prova())
    assert not list((tmp_path / "p").glob("copertina*")) and not list((tmp_path / "p").glob("stato.sqlite*"))


# ---------- file compressi (5f) ----------

def completa(p, ordine):
    fai_tutto(p, ordine)
    rel = percorso_capitolo(ordine)
    scrivi(p, rel)
    p.completa_capitolo(ordine, rel, 10.0)


def comprimi(p, ordine, formato="m4a", impronta="i1", **kw):
    rel = f"audio/{ordine:02d}.{formato}"
    scrivi(p, rel, b"AUDIO")
    p.segna_compresso(ordine, formato, rel, bitrate_kbps=64, byte=5, durata_s=10.0, impronta=impronta, **kw)
    return rel


def completa_libro(p):
    for o in (1, 2, 4):
        completa(p, o)


def crea_m4b(p, impronta="m1"):
    scrivi(p, "audio/libro.m4b", b"M4B")
    p.segna_m4b("audio/libro.m4b", bitrate_kbps=64, byte=3, durata_s=30.0, capitoli=3, impronta=impronta)


def test_compresso_si_registra_e_si_rilegge(progetto):
    completa(progetto, 1)
    comprimi(progetto, 1, normalizzato=True, lufs_dopo=-18.0)
    r = progetto.compresso(1, "m4a")
    assert (r.file, r.bitrate_kbps, r.byte, r.durata_s, r.impronta) == ("audio/01.m4a", 64, 5, 10.0, "i1")
    assert r.normalizzato is True and r.lufs_dopo == -18.0
    assert progetto.compresso(1, "opus") is None
    comprimi(progetto, 1, "opus")
    assert [(x.capitolo, x.formato) for x in progetto.compressi()] == [(1, "m4a"), (1, "opus")]
    assert [x.formato for x in progetto.compressi("opus")] == ["opus"]


def test_compresso_solo_per_capitolo_completato(progetto):
    scrivi(progetto, "audio/01.m4a")
    for ordine in (1, 0):  # da_fare, escluso
        with pytest.raises(StatoNonValido):
            progetto.segna_compresso(ordine, "m4a", "audio/01.m4a", bitrate_kbps=64, byte=1, durata_s=1.0, impronta="x")
    assert progetto.compressi() == []


def test_compresso_rifiuta_formato_percorso_e_file_mancante(progetto):
    completa(progetto, 1)
    scrivi(progetto, "audio/01.mp3")
    with pytest.raises(ImpostazioneProgettoNonValida):
        progetto.segna_compresso(1, "mp3", "audio/01.mp3", bitrate_kbps=64, byte=1, durata_s=1.0, impronta="x")
    for percorso in ("../fuori.m4a", "C:/fuori.m4a", "/fuori.m4a"):
        with pytest.raises(ImpostazioneProgettoNonValida):
            progetto.segna_compresso(1, "m4a", percorso, bitrate_kbps=64, byte=1, durata_s=1.0, impronta="x")
    with pytest.raises(StatoNonValido):
        progetto.segna_compresso(1, "m4a", "audio/non_esiste.m4a", bitrate_kbps=64, byte=1, durata_s=1.0, impronta="x")
    assert progetto.compressi() == []


def test_compresso_valido_controlla_impronta_e_file(progetto):
    completa(progetto, 1)
    rel = comprimi(progetto, 1)
    assert progetto.compresso_valido(1, "m4a", "i1")
    assert not progetto.compresso_valido(1, "m4a", "altra")
    assert not progetto.compresso_valido(1, "opus", "i1")
    progetto.percorso(rel).unlink()
    assert not progetto.compresso_valido(1, "m4a", "i1")


def test_compresso_registrato_di_nuovo_sostituisce(progetto):
    completa(progetto, 1)
    comprimi(progetto, 1, impronta="i1")
    comprimi(progetto, 1, impronta="i2")
    assert len(progetto.compressi()) == 1 and progetto.compresso(1, "m4a").impronta == "i2"


def test_elimina_compresso_toglie_riga_e_file(progetto):
    completa(progetto, 1)
    rel = comprimi(progetto, 1)
    progetto.elimina_compresso(1, "m4a")
    assert progetto.compresso(1, "m4a") is None and not progetto.percorso(rel).exists()
    progetto.elimina_compresso(1, "m4a")  # già assente: nessun errore


def test_azzera_capitolo_cancella_i_suoi_compressi(progetto):
    completa(progetto, 1)
    completa(progetto, 2)
    r1, r2 = comprimi(progetto, 1), comprimi(progetto, 2)
    progetto.azzera_capitolo(1)
    assert progetto.compresso(1, "m4a") is None and not progetto.percorso(r1).exists()
    assert progetto.compresso(2, "m4a") is not None and progetto.percorso(r2).exists()


def test_m4b_solo_a_libro_completo(progetto):
    scrivi(progetto, "audio/libro.m4b")
    completa(progetto, 1)
    completa(progetto, 2)  # manca il 4
    with pytest.raises(StatoNonValido) as e:
        progetto.segna_m4b("audio/libro.m4b", bitrate_kbps=64, byte=1, durata_s=1.0, capitoli=2, impronta="x")
    assert "1" in str(e.value) and progetto.m4b() is None
    completa(progetto, 4)  # gli esclusi (0 e 3) non contano
    crea_m4b(progetto)
    r = progetto.m4b()
    assert (r.file, r.capitoli, r.durata_s, r.impronta, r.normalizzato) == ("audio/libro.m4b", 3, 30.0, "m1", False)


def test_m4b_senza_capitoli_letti_non_si_registra(tmp_path):
    p = Progetto.crea(tmp_path / "v", prepara_libro(Book("Vuoto", "A", "it", capitoli=[Chapter("Copertina", "x", 0, "o", tipo="copertina")])),
                      Configurazione("kokoro_if_sara"))
    scrivi(p, "audio/libro.m4b")
    with pytest.raises(StatoNonValido):
        p.segna_m4b("audio/libro.m4b", bitrate_kbps=64, byte=1, durata_s=1.0, capitoli=0, impronta="x")
    p.chiudi()


def test_m4b_valido_ed_elimina(progetto):
    completa_libro(progetto)
    crea_m4b(progetto)
    assert progetto.m4b_valido("m1") and not progetto.m4b_valido("altra")
    progetto.elimina_m4b()
    assert progetto.m4b() is None and not progetto.percorso("audio/libro.m4b").exists()
    assert not progetto.m4b_valido("m1")


def test_verifica_compressi_non_segnala_niente_se_tutto_va(progetto):
    completa_libro(progetto)
    comprimi(progetto, 1)
    crea_m4b(progetto)
    assert progetto.verifica_compressi() == []


def test_verifica_compressi_segnala_file_spariti_senza_toccare(progetto):
    completa_libro(progetto)
    rel = comprimi(progetto, 1)
    crea_m4b(progetto)
    progetto.percorso(rel).unlink()
    progetto.percorso("audio/libro.m4b").unlink()
    assert [(o.capitolo, o.formato) for o in progetto.verifica_compressi()] == [(1, "m4a"), (None, "m4b")]
    assert progetto.compresso(1, "m4a") is not None and progetto.m4b() is not None  # segnala, non cancella


def test_verifica_compressi_capitolo_rifatto_rende_obsoleto_il_m4b(progetto):
    completa_libro(progetto)
    crea_m4b(progetto)
    progetto.azzera_capitolo(2)
    o = progetto.verifica_compressi()
    assert [(x.capitolo, x.formato) for x in o] == [(None, "m4b")] and "rifatto" in o[0].motivo
    assert progetto.percorso("audio/libro.m4b").exists()


def test_verifica_compressi_capitolo_non_piu_completato(progetto):
    completa_libro(progetto)
    comprimi(progetto, 1)
    progetto.percorso(percorso_capitolo(1)).unlink()
    progetto.verifica_coerenza()  # il capitolo torna a da_fare
    o = progetto.verifica_compressi()
    assert [(x.capitolo, x.formato) for x in o] == [(1, "m4a")]



# ---------- formato 2 (Fase 6a): id di condivisione, origine, audio importato, migrazione da 1 ----------

import threading
import uuid as _uuid

import project.db as _db


def porta_a_formato_1(cartella, senza_tabelle_5f=False):
    """Trasforma un progetto appena creato nel database che faceva il formato 1: libro senza le due colonne nuove, niente
    audio_importato (e, per i progetti nati prima della 5f, nemmeno compresso e m4b). Solo per le prove."""
    con = sqlite3.connect(cartella / "stato.sqlite", isolation_level=None)
    con.executescript("""
        CREATE TABLE libro_v1 (id INTEGER PRIMARY KEY CHECK (id = 1), titolo TEXT NOT NULL, autore TEXT NOT NULL,
            lingua TEXT NOT NULL, motore TEXT NOT NULL, voce TEXT NOT NULL, configurazione TEXT NOT NULL,
            creato_il REAL NOT NULL, copertina TEXT);
        INSERT INTO libro_v1 SELECT id, titolo, autore, lingua, motore, voce, configurazione, creato_il, copertina FROM libro;
        DROP TABLE libro;
        ALTER TABLE libro_v1 RENAME TO libro;
        DROP TABLE audio_importato;""")
    if senza_tabelle_5f:
        con.executescript("DROP TABLE compresso; DROP TABLE m4b;")
    con.execute("PRAGMA user_version = 1")
    con.close()


def tabelle(cartella):
    con = sqlite3.connect(cartella / "stato.sqlite")
    try:
        return {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    finally:
        con.close()


def versione(cartella):
    con = sqlite3.connect(cartella / "stato.sqlite")
    try:
        return con.execute("PRAGMA user_version").fetchone()[0]
    finally:
        con.close()


def test_progetto_nuovo_e_formato_2_con_id_e_origine(tmp_path):
    assert VERSIONE_FORMATO == 2
    p = Progetto.crea(tmp_path / "a", libro_preparato(), Configurazione("kokoro_if_sara"))
    q = Progetto.crea(tmp_path / "b", libro_preparato(), Configurazione("kokoro_if_sara"))
    la, lb = p.libro(), q.libro()
    assert str(_uuid.UUID(la.id_condivisione)) == la.id_condivisione and la.origine == "creato"
    assert la.id_condivisione != lb.id_condivisione  # ogni libro ha il suo
    p.chiudi(); q.chiudi()
    with Progetto.apri(tmp_path / "a") as r:
        assert r.libro().id_condivisione == la.id_condivisione  # stabile alla riapertura
    assert "audio_importato" in tabelle(tmp_path / "a") and versione(tmp_path / "a") == 2


def test_origine_ammette_solo_creato_e_importato(progetto):
    with pytest.raises(sqlite3.IntegrityError):
        progetto._con.execute("UPDATE libro SET origine = 'altro'")
    progetto._con.execute("UPDATE libro SET origine = 'importato'")
    assert progetto.libro().origine == "importato"


@pytest.mark.parametrize("senza_5f", [False, True], ids=["formato1_con_5f", "formato1_prima_della_5f"])
def test_migrazione_da_1_conserva_tutto_e_non_si_ripete(tmp_path, senza_5f):
    cartella = tmp_path / "p"
    p = Progetto.crea(cartella, libro_preparato(), Configurazione("kokoro_if_sara"), ora=orologio())
    fai_tutto(p, 1)
    scrivi(p, percorso_capitolo(1))
    p.completa_capitolo(1, percorso_capitolo(1), 10.0)
    prima = (p.libro().titolo, p.libro().autore, p.libro().lingua, p.libro().configurazione,
             p.capitoli(), [p.spezzoni(o.ordine) for o in p.capitoli()])
    p.chiudi()
    porta_a_formato_1(cartella, senza_5f)
    assert versione(cartella) == 1 and "audio_importato" not in tabelle(cartella)

    with Progetto.apri(cartella) as q:
        dopo = q.libro()
        assert versione(cartella) == 2
        assert (dopo.titolo, dopo.autore, dopo.lingua, dopo.configurazione, q.capitoli(),
                [q.spezzoni(o.ordine) for o in q.capitoli()]) == prima  # niente perso, niente cambiato
        assert str(_uuid.UUID(dopo.id_condivisione)) == dopo.id_condivisione and dopo.origine == "creato"
        assert {"compresso", "m4b", "audio_importato"} <= tabelle(cartella)
        scrivi(q, "audio/02_x.m4a", b"AUDIO")  # le tabelle della 5f funzionano anche per i progetti più vecchi
        q.segna_compresso(1, "m4a", "audio/02_x.m4a", bitrate_kbps=64, byte=5, durata_s=10.0, impronta="i")
        assert q.compresso(1, "m4a").impronta == "i"
    with Progetto.apri(cartella) as r:  # la seconda apertura non migra di nuovo: stesso id
        assert r.libro().id_condivisione == dopo.id_condivisione


def test_migrazione_fallita_a_meta_non_cambia_niente(tmp_path, monkeypatch):
    cartella = tmp_path / "p"
    Progetto.crea(cartella, libro_preparato(), Configurazione("kokoro_if_sara")).chiudi()
    porta_a_formato_1(cartella)

    def guasto():
        raise RuntimeError("guasto di prova")

    monkeypatch.setattr(_db.uuid, "uuid4", guasto)  # le colonne sono già aggiunte quando si arriva qui
    with pytest.raises(RuntimeError):
        Progetto.apri(cartella)
    assert versione(cartella) == 1 and "audio_importato" not in tabelle(cartella)  # tutto annullato
    con = sqlite3.connect(cartella / "stato.sqlite")
    assert [r[1] for r in con.execute("PRAGMA table_info(libro)")] == [
        "id", "titolo", "autore", "lingua", "motore", "voce", "configurazione", "creato_il", "copertina"]
    con.close()
    monkeypatch.undo()
    with Progetto.apri(cartella) as p:  # e un nuovo tentativo riesce
        assert p.libro().id_condivisione and versione(cartella) == 2


def test_migrazione_con_due_aperture_insieme(tmp_path):
    cartella = tmp_path / "p"
    Progetto.crea(cartella, libro_preparato(), Configurazione("kokoro_if_sara")).chiudi()
    porta_a_formato_1(cartella)
    barriera = threading.Barrier(2)
    esiti = []

    def apri():
        try:
            barriera.wait(timeout=10)
            with Progetto.apri(cartella) as p:
                esiti.append(("ok", p.libro().id_condivisione))
        except BaseException as e:  # noqa: BLE001
            esiti.append(("errore", type(e).__name__))

    fili = [threading.Thread(target=apri) for _ in range(2)]
    for f in fili:
        f.start()
    for f in fili:
        f.join(30)
    assert [e[0] for e in esiti] == ["ok", "ok"], esiti
    assert esiti[0][1] == esiti[1][1] and versione(cartella) == 2  # una sola migrazione, un solo id
