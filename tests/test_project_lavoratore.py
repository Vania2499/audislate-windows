# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Test del passo 4c-1: ciclo di conversione di un lavoro (pausa, ripresa, annullamento, fermata, errori, battito)."""
import threading
import time

import pytest

from engines.adattamento import adatta_testo
from motore_finto import crea_cartella_modello
from project import Configurazione, Progetto, StatoNonValido
from project.lavoratore import Comandi, esegui_lavoro
from project.sintesi import SUFFISSO_TEMPORANEO
from test_project_sintesi import MotoreSuono, libro_preparato, VOCE

SEGRETO = "FRASE-RISERVATA-DEL-LIBRO"


class MotoreGancio(MotoreSuono):
    """Chiama `gancio(n, testo)` quando comincia lo spezzone numero n (0-based, contando tutti i capitoli)."""

    def __init__(self, *a, gancio=None, **k):
        super().__init__(*a, **k)
        self.gancio = gancio

    def _sintetizza(self, testo, voce):
        if self.gancio:
            self.gancio(len(self.chiamate), testo)
        return super()._sintetizza(testo, voce)


class Sveglio:
    """Registra le chiamate al posto di SetThreadExecutionState."""

    def __init__(self):
        self.chiamate = []

    def imposta(self, flag):
        self.chiamate.append(flag)
        return 0


ATTIVA = 0x80000001
RILASCIA = 0x80000000


class Esecuzione:
    """Esegue `esegui_lavoro` in un thread, con la sua connessione (SQLite non si condivide fra thread)."""

    def __init__(self, cartella, cartella_motore, id_lavoro, comandi, gancio=None, motore_kw=None, **kw):
        from project.energia import TieniSveglio
        self.sveglio = Sveglio()
        self.comandi = comandi
        self.risultato = self.eccezione = None
        self.motore = None
        kw.setdefault("intervallo_battito_s", 0.02)
        kw.setdefault("leggi_alimentazione", lambda: "rete")

        def corpo():
            with Progetto.apri(cartella) as p:
                self.motore = MotoreGancio(cartella_motore, gancio=gancio, **(motore_kw or {}))
                self.motore.carica()
                try:
                    self.risultato = esegui_lavoro(p, self.motore, id_lavoro, comandi,
                                                   sveglio=TieniSveglio(self.sveglio.imposta), **kw)
                except BaseException as e:
                    self.eccezione = e
                finally:
                    self.motore.chiudi()

        self.thread = threading.Thread(target=corpo, name="prova-lavoratore")
        self.thread.start()

    def attendi(self, timeout=30):
        self.thread.join(timeout)
        assert not self.thread.is_alive(), "il ciclo di conversione non è finito"
        return self


def aspetta(condizione, timeout=10.0):
    fine = time.time() + timeout
    while time.time() < fine:
        if condizione():
            return True
        time.sleep(0.01)
    raise AssertionError("condizione non raggiunta in tempo")


@pytest.fixture
def prova(tmp_path):
    """Un progetto con i capitoli 1 (6 spezzoni) e 2 (3 spezzoni) e una connessione per leggere lo stato."""
    cartella = tmp_path / "p"
    Progetto.crea(cartella, libro_preparato(5), Configurazione(VOCE)).chiudi()
    cartella_motore = crea_cartella_modello(tmp_path / "modello")
    with Progetto.apri(cartella) as p:
        assert [p.capitolo(o).spezzoni_totali for o in (1, 2)] == [6, 3]
        yield cartella, cartella_motore, p


def lavoro(p, capitoli=(1, 2)):
    return p.nuovo_lavoro(list(capitoli))


def chunk_su_disco(p, ordine):
    cartella = p.percorso(f"spezzoni/cap_{ordine:04d}")
    return sorted(cartella.glob("*.wav")) if cartella.is_dir() else []


def temporanei(p):
    return list(p.cartella.rglob("*" + SUFFISSO_TEMPORANEO))


def thread_battito():
    return [t for t in threading.enumerate() if t.name == "battito"]


# ---------- percorso normale ----------

def test_lavoro_completo(prova):
    cartella, cm, p = prova
    i = lavoro(p)
    e = Esecuzione(cartella, cm, i, Comandi(), leggi_alimentazione=lambda: "batteria").attendi()
    assert e.eccezione is None and e.risultato.stato == "completato" and e.risultato.completati == [1, 2]
    assert [p.capitolo(o).stato for o in (1, 2)] == ["completato", "completato"]
    r = p.lavoro(i)
    assert r.stato == "completato" and r.pid is not None and r.battito is not None
    assert r.capitolo_corrente == 2 and r.alimentazione == "batteria"
    assert p.lavoro_attivo() is None and temporanei(p) == [] and thread_battito() == []
    assert e.sveglio.chiamate == [ATTIVA, RILASCIA]                       # sveglio mentre converte, rilasciato alla fine


class OrologioFinto:
    """Un secondo a ogni lettura; dalla lettura `dopo` in poi un salto di `salto` secondi (il computer in standby)."""

    def __init__(self, dopo=None, salto=0):
        self.n, self.dopo, self.salto, self.t = 0, dopo, salto, 1000.0

    def __call__(self):
        self.n += 1
        self.t += 1 + (self.salto if self.n == self.dopo else 0)
        return self.t


def test_una_pausa_lunga_tra_spezzoni_si_registra(prova):
    cartella, cm, p = prova
    messaggi = []
    e = Esecuzione(cartella, cm, lavoro(p), Comandi(), registra=messaggi.append,
                   orologio=OrologioFinto(dopo=4, salto=600)).attendi()
    assert e.eccezione is None and e.risultato.stato == "completato"
    assert len(messaggi) == 1 and "10 minuti" in messaggi[0] and "standby" in messaggi[0]


def test_senza_pause_lunghe_il_registro_resta_zitto(prova):
    cartella, cm, p = prova
    messaggi = []
    e = Esecuzione(cartella, cm, lavoro(p), Comandi(), registra=messaggi.append, orologio=OrologioFinto()).attendi()
    assert e.risultato.stato == "completato" and messaggi == []


def test_la_pausa_dell_utente_non_e_una_sospensione(prova):
    cartella, cm, p = prova
    messaggi = []
    c = Comandi()
    c.pausa()
    e = Esecuzione(cartella, cm, lavoro(p), c, registra=messaggi.append, orologio=OrologioFinto(dopo=3, salto=600))
    time.sleep(0.3)
    c.riprendi()
    e.attendi()
    assert e.risultato.stato == "completato" and messaggi == []


def test_capitoli_gia_completati_non_si_rifanno(prova):
    cartella, cm, p = prova
    Esecuzione(cartella, cm, lavoro(p, (1,)), Comandi()).attendi()
    e = Esecuzione(cartella, cm, lavoro(p, (2,)), Comandi()).attendi()
    assert e.risultato.stato == "completato" and len(e.motore.chiamate) == 3     # solo il capitolo 2


# ---------- pausa e ripresa ----------

def test_pausa_e_ripresa(prova):
    cartella, cm, p = prova
    i = lavoro(p)
    comandi = Comandi()
    e = Esecuzione(cartella, cm, i, comandi, gancio=lambda n, t: comandi.pausa() if n == 2 else None)
    aspetta(lambda: p.lavoro(i).stato == "in_pausa")
    fatti = len(e.motore.chiamate)
    assert fatti == 3                                                       # lo spezzone in volo è finito, il resto aspetta
    b0 = p.lavoro(i).battito
    time.sleep(0.3)
    assert len(e.motore.chiamate) == fatti and p.lavoro(i).stato == "in_pausa"   # ferma davvero
    assert p.lavoro(i).battito > b0                                         # ma il battito continua
    assert e.sveglio.chiamate == [ATTIVA, RILASCIA]                         # in pausa il computer può dormire
    assert p.capitolo(1).stato == "in_corso"
    comandi.riprendi()
    e.attendi()
    assert e.risultato.stato == "completato" and len(e.motore.chiamate) == 9
    assert e.sveglio.chiamate == [ATTIVA, RILASCIA, ATTIVA, RILASCIA]


def test_pausa_richiesta_prima_di_cominciare(prova):
    cartella, cm, p = prova
    i = lavoro(p)
    comandi = Comandi()
    comandi.pausa()
    e = Esecuzione(cartella, cm, i, comandi)
    aspetta(lambda: p.lavoro(i).stato == "in_pausa")
    assert e.motore.chiamate == []
    comandi.riprendi()
    e.attendi()
    assert e.risultato.stato == "completato"


# ---------- annullamento ----------

def test_annulla_azzera_solo_il_capitolo_in_corso(prova):
    cartella, cm, p = prova
    i = lavoro(p)
    comandi = Comandi()
    e = Esecuzione(cartella, cm, i, comandi, gancio=lambda n, t: comandi.annulla() if n == 7 else None).attendi()
    assert e.risultato.stato == "annullato" and e.risultato.completati == [1]
    assert p.capitolo(1).stato == "completato" and p.percorso(p.capitolo(1).file).is_file()   # il finito resta
    c2 = p.capitolo(2)
    assert (c2.stato, c2.file) == ("da_fare", None) and chunk_su_disco(p, 2) == []
    assert all(s.file is None and s.impronta is None for s in p.spezzoni(2))
    assert temporanei(p) == [] and p.lavoro(i).stato == "annullato" and p.lavoro_attivo() is None
    assert e.sveglio.chiamate == [ATTIVA, RILASCIA] and thread_battito() == []
    lavoro(p, (2,))                                                         # dopo un annullamento se ne può fare un altro


def test_annulla_durante_la_pausa(prova):
    cartella, cm, p = prova
    i = lavoro(p)
    comandi = Comandi()
    e = Esecuzione(cartella, cm, i, comandi, gancio=lambda n, t: comandi.pausa() if n == 7 else None)
    aspetta(lambda: p.lavoro(i).stato == "in_pausa")
    comandi.annulla()
    e.attendi()
    assert e.risultato.stato == "annullato" and p.capitolo(2).stato == "da_fare" and chunk_su_disco(p, 2) == []
    assert p.capitolo(1).stato == "completato"


def test_annulla_prima_di_cominciare(prova):
    cartella, cm, p = prova
    i = lavoro(p)
    comandi = Comandi()
    comandi.annulla()
    e = Esecuzione(cartella, cm, i, comandi).attendi()
    assert e.risultato.stato == "annullato" and e.motore.chiamate == []
    assert [p.capitolo(o).stato for o in (1, 2)] == ["da_fare", "da_fare"] and p.lavoro(i).stato == "annullato"


def test_annulla_dopo_pausa_e_ripresa_non_lascia_temporanei(prova):
    cartella, cm, p = prova
    i = lavoro(p)
    comandi = Comandi()

    def gancio(n, t):
        if n == 1:
            comandi.pausa()
        if n == 4:
            comandi.annulla()
    e = Esecuzione(cartella, cm, i, comandi, gancio=gancio)
    aspetta(lambda: p.lavoro(i).stato == "in_pausa")
    comandi.riprendi()
    e.attendi()
    assert e.risultato.stato == "annullato" and chunk_su_disco(p, 1) == [] and temporanei(p) == []
    assert p.capitolo(1).stato == "da_fare"


# ---------- fermata e ripresa dopo ----------

def test_ferma_tiene_tutto_e_la_ripresa_non_rifa_niente(prova):
    cartella, cm, p = prova
    i = lavoro(p)
    comandi = Comandi()
    e = Esecuzione(cartella, cm, i, comandi, gancio=lambda n, t: comandi.ferma() if n == 7 else None).attendi()
    assert e.risultato.stato == "interrotto" and e.risultato.completati == [1]
    r = p.lavoro(i)
    assert r.stato == "interrotto" and "salvato" in r.errore and p.lavoro_attivo() is None
    assert p.capitolo(1).stato == "completato" and p.capitolo(2).stato == "in_corso"
    fatti = len(chunk_su_disco(p, 2))
    assert fatti == 2                                                       # lo spezzone in volo è stato finito e salvato
    assert p.prossimi(5) == [2]                                             # il 3 è escluso, l'1 è finito
    e2 = Esecuzione(cartella, cm, lavoro(p, (2,)), Comandi()).attendi()
    assert e2.risultato.stato == "completato" and len(e2.motore.chiamate) == 3 - fatti   # riparte dal punto giusto
    assert p.capitolo(2).stato == "completato" and temporanei(p) == []


# ---------- errori ----------

def test_errore_su_un_capitolo_ferma_il_lavoro(prova):
    cartella, cm, p = prova
    i = lavoro(p)
    cattivo = adatta_testo(p.spezzoni(2)[1].testo, "kokoro")
    e = Esecuzione(cartella, cm, i, Comandi(), motore_kw={"fallisci_su": {cattivo}}).attendi()
    assert e.eccezione is None and e.risultato.stato == "errore" and e.risultato.capitolo_errore == 2
    assert "Capitolo 2" in e.risultato.errore and "spezzone 2" in e.risultato.errore
    assert p.spezzoni(2)[1].testo[:30] not in e.risultato.errore and "testo riservato" not in e.risultato.errore
    r = p.lavoro(i)
    assert r.stato == "errore" and r.errore == e.risultato.errore and p.lavoro_attivo() is None
    assert p.capitolo(1).stato == "completato" and p.capitolo(2).stato == "errore"
    assert e.risultato.completati == [1] and len(chunk_su_disco(p, 2)) == 1  # il fatto resta: si ritenta
    assert e.sveglio.chiamate == [ATTIVA, RILASCIA] and thread_battito() == []
    e2 = Esecuzione(cartella, cm, lavoro(p, (2,)), Comandi()).attendi()     # ritento con il motore sano
    assert e2.risultato.stato == "completato" and len(e2.motore.chiamate) == 2


def test_errore_imprevisto_si_registra_e_si_rilancia(prova, monkeypatch):
    cartella, cm, p = prova
    i = lavoro(p)

    def rotto(*a, **k):
        raise RuntimeError(f"guasto {SEGRETO}")
    monkeypatch.setattr("project.lavoratore.sintetizza_capitolo_su_disco", rotto)
    e = Esecuzione(cartella, cm, i, Comandi()).attendi()
    assert isinstance(e.eccezione, RuntimeError)                            # non si inghiotte
    r = p.lavoro(i)
    assert r.stato == "errore" and "Capitolo 1" in r.errore and "RuntimeError" in r.errore and SEGRETO not in r.errore
    assert e.sveglio.chiamate == [ATTIVA, RILASCIA] and thread_battito() == [] and p.lavoro_attivo() is None


def test_interruzione_da_tastiera_lascia_il_lavoro_interrotto(prova, monkeypatch):
    cartella, cm, p = prova
    i = lavoro(p)

    def ctrl_c(*a, **k):
        raise KeyboardInterrupt()
    monkeypatch.setattr("project.lavoratore.sintetizza_capitolo_su_disco", ctrl_c)
    e = Esecuzione(cartella, cm, i, Comandi()).attendi()
    assert isinstance(e.eccezione, KeyboardInterrupt) and p.lavoro(i).stato == "interrotto"


def test_lavoro_non_in_attesa_non_si_esegue(prova):
    cartella, cm, p = prova
    i = lavoro(p)
    p.aggiorna_lavoro(i, "in_corso", pid=1)
    e = Esecuzione(cartella, cm, i, Comandi()).attendi()
    assert isinstance(e.eccezione, StatoNonValido) and e.motore.chiamate == []
    assert p.lavoro(i).stato == "in_corso" and thread_battito() == [] and e.sveglio.chiamate == []


# ---------- il battito ----------

def test_il_battito_dice_che_il_processo_e_vivo(prova):
    cartella, cm, p = prova
    i = lavoro(p)
    comandi = Comandi()
    e = Esecuzione(cartella, cm, i, comandi, gancio=lambda n, t: comandi.pausa() if n == 1 else None)
    aspetta(lambda: p.lavoro(i).stato == "in_pausa")
    letture = []
    for _ in range(3):
        time.sleep(0.1)
        letture.append(p.lavoro(i).battito)
    assert letture == sorted(letture) and letture[-1] > letture[0]
    assert p.interrompi_orfani(5.0) == []                                   # un processo che batte non è orfano
    comandi.annulla()
    e.attendi()


def test_un_processo_senza_battito_si_riconosce(prova):
    cartella, cm, p = prova
    i = lavoro(p)
    p.aggiorna_lavoro(i, "in_corso", pid=999999)                            # nessun thread di battito dietro
    time.sleep(0.15)
    assert p.interrompi_orfani(0.1) == [i] and p.lavoro(i).stato == "interrotto"


def test_crea_motore_google_senza_modelli(tmp_path):
    from engines.google import GoogleEngine
    from project import Configurazione, Progetto
    from project.lavoratore import crea_motore
    from test_project_db import orologio
    from test_project_sintesi import libro_preparato
    with Progetto.crea(tmp_path / "g", libro_preparato(2), Configurazione("it-IT-Neural2-A"), ora=orologio()) as p:
        assert p.libro().motore == "google"
        m = crea_motore(p.libro(), str(tmp_path / "nessun_modello"))
        assert isinstance(m, GoogleEngine) and not m.caricato
