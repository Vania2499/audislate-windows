# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Test del passo 4c-2: processo di conversione separato e controllore (processi veri, motore di prova)."""
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from extractors.modelli import Book, Chapter
from fabbrica_prova import SEGRETO_CREAZIONE
from project import (Configurazione, Conversione, ImpostazioneProgettoNonValida, LavoroGiaAttivo, NienteDaConvertire,
                     Progetto, StatoNonValido, calcola_stima, lavoratore_vivo, prepara_ripresa)
from project.blocco import Blocco, occupato
from project.controllore import RADICE_APP
from project.pulizia import pulisci_dopo_annullamento
from project.sintesi import SUFFISSO_TEMPORANEO
from test_project_sintesi import VOCE, paragrafo
from textprep import prepara_libro

SEGRETO = "FRASE-RISERVATA-DEL-LIBRO"
CARTELLA_TEST = str(Path(__file__).resolve().parent)
FABBRICA = "fabbrica_prova:crea"


def libro_con_segreto():
    p1 = [paragrafo(0), f"Questo paragrafo contiene {SEGRETO} e non deve finire mai nel registro, perché è del libro.",
          paragrafo(2), paragrafo(3), paragrafo(4)]
    capitoli = [Chapter("Il vecchio", "Il vecchio\n\n" + "\n\n".join(p1), 1, "epub:a.xhtml"),
                Chapter("Il fiume", f"{paragrafo(9)}\n\n{paragrafo(10)}", 2, "epub:b.xhtml")]
    return prepara_libro(Book("Libro di prova", "Autrice", "it", capitoli=capitoli))


@pytest.fixture
def banco(tmp_path):
    cartella = tmp_path / "p"
    with Progetto.crea(cartella, libro_con_segreto(), Configurazione(VOCE)) as p:
        assert [p.capitolo(o).spezzoni_totali for o in (1, 2)] == [6, 3]
    prova = tmp_path / "prova"
    prova.mkdir()
    avviate = []
    ambiente_base = {"PYTHONPATH": CARTELLA_TEST, "AUDISLATE_PROVA_CARTELLA": str(prova)}

    def crea(fabbrica=FABBRICA, **env):
        c = Conversione(cartella, fabbrica=fabbrica, ambiente={**ambiente_base, **env})
        avviate.append(c)
        return c

    yield SimpleNamespace(cartella=cartella, prova=prova, crea=crea, ambiente=ambiente_base)
    for c in avviate:  # niente processi rimasti in giro, anche se un test fallisce
        if c.processo is not None and c.processo.poll() is None:
            c.processo.kill()
            c.processo.wait(timeout=10)


def aspetta(condizione, timeout=30.0):
    fine = time.time() + timeout
    while time.time() < fine:
        if condizione():
            return True
        time.sleep(0.02)
    raise AssertionError("condizione non raggiunta in tempo")


def aspetta_stato(c, stato, timeout=30.0):
    aspetta(lambda: c.stato().stato == stato, timeout)


def fatti(banco, ordine):
    with Progetto.apri(banco.cartella) as p:
        return p.avanzamento_capitolo(ordine)[0]


def chiamate(banco):
    f = banco.prova / "chiamate.txt"
    return [tuple(map(int, r.split())) for r in f.read_text().splitlines()] if f.exists() else []


def temporanei(banco):
    return list(banco.cartella.rglob("*" + SUFFISSO_TEMPORANEO))


def stati(banco):
    with Progetto.apri(banco.cartella) as p:
        return {o: p.capitolo(o).stato for o in (1, 2)}


def registro(banco):
    return (banco.cartella / "lavoratore.log").read_text(encoding="utf-8", errors="replace")


# ---------- il processo fa il lavoro ----------

def test_conversione_completa_in_un_processo(banco):
    c = banco.crea()
    i = c.avvia([1, 2])
    assert c.attendi(90)
    r = c.controlla()
    # nel lavoro c'è il pid del vero lavoratore: in un venv su Windows il processo lanciato è un lanciatore con il lavoratore figlio
    assert r.stato == "completato" and r.pid is not None and c.processo.returncode == 0
    assert stati(banco) == {1: "completato", 2: "completato"}
    with Progetto.apri(banco.cartella) as p:
        assert all(p.percorso(p.capitolo(o).file).is_file() for o in (1, 2))
    assert len(chiamate(banco)) == 9 and temporanei(banco) == [] and not lavoratore_vivo(banco.cartella)
    log = registro(banco)
    assert f"conversione {i}" in log and "Fine: completato" in log and "caricato" in log
    assert "RISERVATA" not in log                                           # mai testo del libro nel registro


def test_il_processo_e_separato_dal_nostro_e_tiene_il_blocco(banco):
    c = banco.crea(AUDISLATE_PROVA_ATTESA_S="0.2")
    c.avvia([1, 2])
    aspetta_stato(c, "in_corso")
    assert c.stato().pid not in (None, __import__("os").getpid()) and lavoratore_vivo(banco.cartella)
    c.annulla(attesa_s=10)


# ---------- pausa e ripresa ----------

def test_pausa_e_ripresa(banco):
    c = banco.crea(AUDISLATE_PROVA_ATTESA_S="0.3")
    c.avvia([1, 2])
    aspetta(lambda: fatti(banco, 1) >= 1)
    assert c.pausa()
    aspetta_stato(c, "in_pausa")
    prima = len(chiamate(banco))
    time.sleep(1.0)
    assert len(chiamate(banco)) == prima and c.processo.poll() is None      # ferma davvero, ma il processo c'è
    assert c.riprendi()
    assert c.attendi(90) and c.controlla().stato == "completato"
    assert len(chiamate(banco)) == 9                                        # niente rifatto né saltato


# ---------- annullamento ----------

def test_annulla_cooperativo(banco):
    c = banco.crea(AUDISLATE_PROVA_ATTESA_S="0.3")
    c.avvia([1, 2])
    aspetta(lambda: fatti(banco, 1) >= 2)
    c.annulla(attesa_s=15)
    assert c.processo.returncode == 0                                       # è uscito da solo, senza essere terminato
    assert c.stato().stato == "annullato" and stati(banco) == {1: "da_fare", 2: "da_fare"}
    assert not list((banco.cartella / "spezzoni").rglob("*.wav")) and temporanei(banco) == []
    assert "annulla" in registro(banco) and not lavoratore_vivo(banco.cartella)


def test_annulla_con_processo_bloccato_lo_termina_e_pulisce(banco):
    c = banco.crea(AUDISLATE_PROVA_BLOCCA_SU="2")
    c.avvia([1, 2])
    aspetta(lambda: len(chiamate(banco)) == 3)                              # il terzo spezzone si è bloccato
    assert fatti(banco, 1) == 2
    t = time.time()
    c.annulla(attesa_s=0.5)
    assert time.time() - t < 8 and c.processo.returncode != 0               # terminato, non uscito da solo
    assert c.stato().stato == "annullato" and stati(banco) == {1: "da_fare", 2: "da_fare"}
    assert not list((banco.cartella / "spezzoni").rglob("*.wav")) and temporanei(banco) == []
    assert not lavoratore_vivo(banco.cartella)                              # il blocco si è liberato con il processo


def test_annulla_lascia_i_capitoli_completati(banco):
    c = banco.crea(AUDISLATE_PROVA_ATTESA_S="0.2")
    c.avvia([1, 2])
    aspetta(lambda: fatti(banco, 2) >= 1)                                   # il capitolo 1 è finito
    c.annulla(attesa_s=15)
    assert stati(banco) == {1: "completato", 2: "da_fare"}
    with Progetto.apri(banco.cartella) as p:
        assert p.percorso(p.capitolo(1).file).is_file()


def test_annulla_senza_conversione(banco):
    with pytest.raises(StatoNonValido):
        banco.crea().annulla()
    with pytest.raises(StatoNonValido):
        banco.crea().stato()


# ---------- fermata, chiusura, ripresa ----------

def test_ferma_tiene_tutto(banco):
    c = banco.crea(AUDISLATE_PROVA_ATTESA_S="0.3")
    c.avvia([1, 2])
    aspetta(lambda: fatti(banco, 1) >= 2)
    assert c.ferma() and c.attendi(30)
    assert c.processo.returncode == 0 and c.controlla().stato == "interrotto"
    assert fatti(banco, 1) >= 2 and stati(banco)[1] == "in_corso" and temporanei(banco) == []
    assert len(list((banco.cartella / "spezzoni").rglob("*.wav"))) == fatti(banco, 1)


def test_chiudere_l_app_ferma_il_processo_tenendo_il_fatto(banco):
    c = banco.crea(AUDISLATE_PROVA_ATTESA_S="0.3")
    c.avvia([1, 2])
    aspetta(lambda: fatti(banco, 1) >= 2)
    assert c.chiudi(30)                                                     # stdin chiuso = ferma
    assert c.processo.returncode == 0 and c.controlla().stato == "interrotto"
    assert fatti(banco, 1) >= 2 and "stdin chiuso" in registro(banco)
    assert prepara_ripresa(banco.cartella) == [1, 2]                        # si può riprendere


def test_dopo_la_fermata_si_riprende_senza_rifare(banco):
    c = banco.crea(AUDISLATE_PROVA_ATTESA_S="0.2")
    c.avvia([1, 2])
    aspetta(lambda: fatti(banco, 2) >= 1)
    c.ferma()
    assert c.attendi(30)
    gia = fatti(banco, 2)
    prima = len(chiamate(banco))
    d = banco.crea()
    d.avvia(prepara_ripresa(banco.cartella))
    assert d.attendi(60) and d.controlla().stato == "completato"
    nuove = chiamate(banco)[prima:]
    assert len(nuove) == 3 - gia and all(pid == d.stato().pid for pid, _ in nuove)   # solo il resto del capitolo 2
    assert stati(banco) == {1: "completato", 2: "completato"}


def test_processo_ucciso_a_meta_capitolo_si_riprende_senza_rifare(banco):
    c = banco.crea(AUDISLATE_PROVA_ATTESA_S="0.2")
    c.avvia([1, 2])
    aspetta(lambda: fatti(banco, 2) >= 1)
    c.processo.kill()                                                       # come un crollo del computer o dell'app
    c.processo.wait(timeout=10)
    r = c.controlla()
    assert r.stato == "errore" and "codice" in r.errore and "registro" in r.errore
    assert not lavoratore_vivo(banco.cartella)
    gia = fatti(banco, 2)
    assert stati(banco)[1] == "completato" and 1 <= gia < 3
    prima = len(chiamate(banco))
    d = banco.crea()
    d.avvia(prepara_ripresa(banco.cartella))
    assert d.attendi(60) and d.controlla().stato == "completato"
    assert len(chiamate(banco)) - prima == 3 - gia                          # il capitolo 1 e gli spezzoni salvati: intatti
    assert stati(banco) == {1: "completato", 2: "completato"} and temporanei(banco) == []


def test_avvia_dopo_un_processo_morto_senza_controlla(banco):
    c = banco.crea(AUDISLATE_PROVA_ATTESA_S="0.2")
    i = c.avvia([1, 2])
    aspetta(lambda: fatti(banco, 1) >= 1)
    c.processo.kill()
    c.processo.wait(timeout=10)                                             # il database dice ancora «in corso»
    with Progetto.apri(banco.cartella) as p:
        assert p.lavoro(i).stato == "in_corso"
    d = banco.crea()
    j = d.avvia([1, 2])                                                     # il blocco è libero: il vecchio lavoro si chiude
    with Progetto.apri(banco.cartella) as p:
        assert p.lavoro(i).stato == "interrotto" and j != i
    assert d.attendi(60) and d.controlla().stato == "completato"


# ---------- errori ----------

def test_il_processo_che_non_parte_segna_l_errore(banco):
    c = banco.crea(fabbrica="modulo_che_non_esiste:crea")
    c.avvia([1])
    assert c.attendi(60) and c.processo.returncode == 1
    r = c.controlla()
    assert r.stato == "errore" and "non è partito" in r.errore and "ModuleNotFoundError" in r.errore
    assert "registro" in r.errore and "ModuleNotFoundError" in registro(banco)
    assert stati(banco)[1] == "da_fare"                                     # niente è andato perso né toccato


def test_errore_di_creazione_senza_testo_nel_registro(banco):
    c = banco.crea(AUDISLATE_PROVA_ERRORE_CREAZIONE="1")
    c.avvia([1])
    assert c.attendi(60)
    r = c.controlla()
    assert r.stato == "errore" and "RuntimeError" in r.errore
    assert SEGRETO_CREAZIONE not in r.errore and SEGRETO_CREAZIONE not in registro(banco)   # solo il tipo, mai il messaggio


def test_errore_del_motore_su_uno_spezzone_senza_testo_del_libro(banco):
    with Progetto.apri(banco.cartella) as p:
        con_segreto = next(s.indice for s in p.spezzoni(1) if SEGRETO in s.testo)
    c = banco.crea(AUDISLATE_PROVA_FALLISCI_SU=str(con_segreto))
    c.avvia([1, 2])
    assert c.attendi(60) and c.processo.returncode == 0
    r = c.controlla()
    assert r.stato == "errore" and "Capitolo 1" in r.errore and f"spezzone {con_segreto + 1}" in r.errore
    assert "RISERVATA" not in r.errore and "RISERVATA" not in registro(banco)
    assert fatti(banco, 1) == con_segreto and stati(banco) == {1: "errore", 2: "da_fare"}   # si ferma al primo errore


# ---------- un solo processo alla volta ----------

def test_un_solo_processo_per_progetto(banco):
    c = banco.crea(AUDISLATE_PROVA_ATTESA_S="0.3")
    i = c.avvia([1, 2])
    aspetta_stato(c, "in_corso")
    with pytest.raises(LavoroGiaAttivo):
        c.avvia([2])                                                        # stesso controllore
    with pytest.raises(LavoroGiaAttivo):
        banco.crea().avvia([2])                                             # un altro controllore: lo ferma il blocco
    secondo = subprocess.run(
        [sys.executable, "-m", "project.lavoratore", str(banco.cartella), str(i), "--fabbrica", FABBRICA],
        cwd=RADICE_APP, capture_output=True, encoding="utf-8", errors="replace", timeout=60,
        env={**__import__("os").environ, **banco.ambiente, "PYTHONUTF8": "1"})
    assert secondo.returncode == 3 and "già convertendo" in secondo.stdout
    assert c.stato().stato == "in_corso" and prepara_ripresa(banco.cartella) == [1, 2]
    with Progetto.apri(banco.cartella) as p:
        assert p.lavoro(i).stato == "in_corso"                              # un processo vivo non si «interrompe»
    assert c.attendi(90) and c.controlla().stato == "completato"            # il primo non è stato disturbato
    assert len(chiamate(banco)) == 9


def test_lavoro_gia_finito_non_si_riesegue(banco):
    c = banco.crea()
    i = c.avvia([1])
    assert c.attendi(60)
    di_nuovo = subprocess.run(
        [sys.executable, "-m", "project.lavoratore", str(banco.cartella), str(i), "--fabbrica", FABBRICA],
        cwd=RADICE_APP, capture_output=True, encoding="utf-8", errors="replace", timeout=60,
        env={**__import__("os").environ, **banco.ambiente, "PYTHONUTF8": "1"})
    assert di_nuovo.returncode == 4 and "non si esegue" in di_nuovo.stdout


# ---------- il blocco ----------

def test_blocco_preso_rifiutato_e_rilasciato(tmp_path):
    f = tmp_path / "x.lock"
    a, b = Blocco(f), Blocco(f)
    assert a.prendi() and a.preso and a.prendi()                            # ripetere non fa danni
    assert not b.prendi() and occupato(f)
    a.rilascia()
    a.rilascia()
    assert not occupato(f) and b.prendi()
    b.rilascia()


def test_il_blocco_si_libera_quando_il_processo_muore(tmp_path):
    f = tmp_path / "x.lock"
    codice = ("import sys, time; sys.path.insert(0, sys.argv[1]); from project.blocco import Blocco; "
              "b = Blocco(sys.argv[2]); print(b.prendi(), flush=True); time.sleep(600)")
    figlio = subprocess.Popen([sys.executable, "-c", codice, str(RADICE_APP), str(f)], stdout=subprocess.PIPE, text=True)
    try:
        assert figlio.stdout.readline().strip() == "True"
        assert occupato(f)
        figlio.kill()
        figlio.wait(timeout=10)
        aspetta(lambda: not occupato(f), 10)                                # morto: il sistema libera il blocco
    finally:
        figlio.kill()


# ---------- ripresa e pulizia ----------

def test_prepara_ripresa_senza_processo_chiude_i_lavori_attivi(banco):
    with Progetto.apri(banco.cartella) as p:
        i = p.nuovo_lavoro([1, 2])
        p.aggiorna_lavoro(i, "in_corso", pid=1)
    assert prepara_ripresa(banco.cartella) == [1, 2] and prepara_ripresa(banco.cartella, 1) == [1]
    with Progetto.apri(banco.cartella) as p:
        assert p.lavoro(i).stato == "interrotto" and p.lavoro_attivo() is None


def test_pulizia_dopo_annullamento_si_puo_ripetere(banco):
    with Progetto.apri(banco.cartella) as p:
        i = p.nuovo_lavoro([1, 2])
        assert pulisci_dopo_annullamento(p, i) == []                        # niente a metà
        assert p.lavoro(i).stato == "annullato"
        assert pulisci_dopo_annullamento(p, i) == [] and p.lavoro(i).stato == "annullato"   # ripetuto: nessun danno


# ---------- «Converti i prossimi N capitoli» e stima del tempo ----------

def test_converti_i_prossimi_n_capitoli(banco):
    c = banco.crea()
    c.avvia_prossimi(1)
    assert c.attendi(60) and c.controlla().stato == "completato"
    assert stati(banco) == {1: "completato", 2: "da_fare"} and len(chiamate(banco)) == 6    # solo il primo
    prima = len(chiamate(banco))
    d = banco.crea()
    d.avvia_prossimi(5)                                                     # N più grande di quelli rimasti: basta il capitolo 2
    assert d.attendi(60) and d.controlla().stato == "completato"
    assert stati(banco) == {1: "completato", 2: "completato"} and len(chiamate(banco)) - prima == 3
    with Progetto.apri(banco.cartella) as p:
        assert p.lavoro(d.id_lavoro).capitoli == (2,)                       # il completato e l'escluso non contano
    for n in (1, None):
        with pytest.raises(NienteDaConvertire, match="già tutti fatti"):
            banco.crea().avvia_prossimi(n)
    with pytest.raises(ImpostazioneProgettoNonValida, match="almeno 1"):
        banco.crea().avvia_prossimi(0)


def test_converti_tutto_il_resto_dopo_una_fermata(banco):
    c = banco.crea(AUDISLATE_PROVA_ATTESA_S="0.2")
    c.avvia_prossimi(1)
    aspetta(lambda: fatti(banco, 1) >= 2)
    c.ferma()
    assert c.attendi(30)
    gia = fatti(banco, 1)
    prima = len(chiamate(banco))
    d = banco.crea()
    d.avvia_prossimi(None)                                                  # il capitolo in corso è il primo da fare
    assert d.attendi(60) and d.controlla().stato == "completato"
    assert len(chiamate(banco)) - prima == (6 - gia) + 3 and stati(banco) == {1: "completato", 2: "completato"}


def test_stima_durante_e_dopo_la_conversione(banco):
    c = banco.crea(AUDISLATE_PROVA_ATTESA_S="0.15")
    with Progetto.apri(banco.cartella) as p:
        iniziale = calcola_stima(p, alimentazione="rete")
        assert iniziale.livello == "iniziale" and iniziale.capitoli == 2
    c.avvia_prossimi(None)
    aspetta(lambda: fatti(banco, 2) >= 1)                                   # il capitolo 1 è finito: ci sono misure vere
    with Progetto.apri(banco.cartella) as p:
        a_meta = calcola_stima(p)
        assert a_meta.livello == "misurata" and a_meta.capitoli == 1 and a_meta.campioni >= 5
        assert a_meta.secondi_lavoro > 0 and a_meta.secondi_audio > 0 and a_meta.caratteri < iniziale.caratteri
    assert c.attendi(60) and c.controlla().stato == "completato"
    with Progetto.apri(banco.cartella) as p:
        fine = calcola_stima(p)
        assert (fine.livello, fine.secondi_lavoro, fine.secondi_audio, fine.capitoli) == ("nessuna", 0.0, 0.0, 0)


def test_comando_lavoratore_in_sviluppo_e_nel_pacchetto(monkeypatch):
    from project.controllore import comando_lavoratore
    assert comando_lavoratore() == [sys.executable, "-m", "project.lavoratore"]
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert comando_lavoratore() == [sys.executable, "--lavoratore"]


def test_la_lingua_dell_app_arriva_al_processo_e_agli_errori_nel_database(banco, monkeypatch):
    import messaggi
    monkeypatch.setattr(messaggi, "lingua_attiva", "en")
    with Progetto.apri(banco.cartella) as p:
        con_segreto = next(s.indice for s in p.spezzoni(1) if SEGRETO in s.testo)
    c = banco.crea(AUDISLATE_PROVA_FALLISCI_SU=str(con_segreto))
    c.avvia([1, 2])
    assert c.attendi(60) and c.processo.returncode == 0
    r = c.controlla()
    assert r.stato == "errore" and r.errore.startswith("Chapter 1:") and "piece" in r.errore   # scritto dal processo, in inglese
    assert "RISERVATA" not in r.errore


def test_senza_lingua_indicata_il_processo_usa_l_italiano(banco):
    with Progetto.apri(banco.cartella) as p:
        con_segreto = next(s.indice for s in p.spezzoni(1) if SEGRETO in s.testo)
    c = banco.crea(AUDISLATE_LINGUA="xx", AUDISLATE_PROVA_FALLISCI_SU=str(con_segreto))
    c.avvia([1])
    assert c.attendi(60) and c.processo.returncode == 0
    r = c.controlla()
    assert r.stato == "errore" and r.errore.startswith("Capitolo 1:") and "spezzone" in r.errore
    assert "Lingua dei messaggi non indicata o sconosciuta" in registro(banco)


def test_il_processo_che_non_parte_segna_l_errore_in_inglese(banco, monkeypatch):
    import messaggi
    monkeypatch.setattr(messaggi, "lingua_attiva", "en")
    c = banco.crea(fabbrica="modulo_che_non_esiste:crea")
    c.avvia([1])
    assert c.attendi(60)
    r = c.controlla()
    assert r.stato == "errore" and "did not start" in r.errore and "ModuleNotFoundError" in r.errore
