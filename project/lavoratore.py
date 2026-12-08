# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 4c-1: il ciclo di conversione di un lavoro (nel processo che lo esegue).

`esegui_lavoro(progetto, motore, id_lavoro, comandi)` converte i capitoli del lavoro uno dopo l'altro con
`sintetizza_capitolo_su_disco` e porta il lavoro a uno stato finale:
- completato: tutti i capitoli del lavoro sono finiti;
- annullato: l'utente ha annullato; il capitolo in corso è azzerato (spezzoni e file cancellati), i completati restano;
- interrotto: fermato (chiusura dell'app, scelta dell'utente); si tiene tutto, la volta dopo si riprende;
- errore: un capitolo non si è convertito. Il lavoro si ferma al primo errore, con il numero del capitolo e un
  messaggio senza testo del libro; gli spezzoni già fatti restano e si può ritentare.

I comandi (`Comandi`: pausa, riprendi, annulla, ferma) arrivano da un altro thread o, nel 4c-2, da stdin. Pausa e
ferma sono cooperative: si agisce tra uno spezzone e l'altro (la funzione `annulla` di sintesi si consulta a ogni
spezzone), quindi non si perde lavoro. In pausa il sistema può dormire; mentre converte è tenuto sveglio.
Un thread a parte fa il battito nel database, con la propria connessione, anche in pausa.
"""
from __future__ import annotations

import argparse
import importlib
import json
import os
import sys
import threading
import time
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from engines.base import TtsEngine
from engines.capitolo import AvanzamentoSintesi
from engines.errori import ErroreMotore, SintesiAnnullata
from engines.modelli import GOOGLE, KOKORO, PIPER, trova_voce
from engines.scarico import cartella_modello

from . import energia
from .blocco import NOME_FILE, Blocco
from .db import Progetto, RigaLibro
from messaggi import lingua_da_ambiente, t

from .errori import ErroreProgetto, StatoNonValido, nome_stato
from .pulizia import pulisci_dopo_annullamento
from .sintesi import FunzioneAvanzamento, sintetizza_capitolo_su_disco

INTERVALLO_BATTITO_S = 2.0
SOGLIA_PAUSA_S = 120.0  # uno spezzone dura qualche secondo: due minuti senza spezzoni vuol dire che il computer si è fermato


class Comandi:
    """Canale dei comandi verso il ciclo di conversione. Sicuro fra thread: li dà un thread (o stdin), li legge il
    ciclo. «annulla» e «ferma» sono definitivi; «pausa» e «riprendi» si alternano."""

    def __init__(self):
        self._c = threading.Condition()
        self._in_pausa = False
        self._annulla = False
        self._ferma = False

    def pausa(self) -> None:
        with self._c:
            self._in_pausa = True
            self._c.notify_all()

    def riprendi(self) -> None:
        with self._c:
            self._in_pausa = False
            self._c.notify_all()

    def annulla(self) -> None:
        with self._c:
            self._annulla = True
            self._c.notify_all()

    def ferma(self) -> None:
        with self._c:
            self._ferma = True
            self._c.notify_all()

    @property
    def annullato(self) -> bool:
        with self._c:
            return self._annulla

    @property
    def fermato(self) -> bool:
        with self._c:
            return self._ferma and not self._annulla

    @property
    def in_pausa(self) -> bool:
        with self._c:
            return self._in_pausa

    def _da_fermare(self) -> bool:
        return self._annulla or self._ferma

    def da_fermare(self) -> bool:
        with self._c:
            return self._da_fermare()

    def attendi_fine_pausa(self) -> bool:
        """Blocca finché c'è la pausa. Restituisce True se nel frattempo è arrivato annulla o ferma."""
        with self._c:
            self._c.wait_for(lambda: not self._in_pausa or self._da_fermare())
            return self._da_fermare()


@dataclass(frozen=True)
class RisultatoLavoro:
    stato: str  # completato, annullato, interrotto, errore
    completati: list[int] = field(default_factory=list)  # capitoli del lavoro che a fine lavoro sono completati
    errore: str = ""
    capitolo_errore: int | None = None


class _Battito(threading.Thread):
    """Dice al database «sono vivo» a intervalli regolari, con una connessione propria (SQLite non condivide una
    connessione fra thread)."""

    def __init__(self, cartella: Path, id_lavoro: int, intervallo_s: float):
        super().__init__(daemon=True, name="battito")
        self._cartella, self._id, self._intervallo = cartella, id_lavoro, intervallo_s
        self._chiusura = threading.Event()

    def run(self) -> None:
        try:
            with Progetto.apri(self._cartella) as p:
                while not self._chiusura.wait(self._intervallo):
                    p.battito(self._id)
        except Exception:
            pass  # un battito mancato non ferma la conversione: se il processo muore, lo si vede dal battito che manca

    def ferma(self) -> None:
        self._chiusura.set()
        self.join(timeout=5.0)


def _messaggio_errore(e: Exception, ordine: int) -> str:
    if isinstance(e, (ErroreMotore, ErroreProgetto)):
        return t("lav_capitolo_errore", ordine=ordine, dettaglio=e)  # messaggi nostri, senza testo del libro
    return t("lav_capitolo_imprevisto", ordine=ordine, tipo=type(e).__name__)


def esegui_lavoro(progetto: Progetto, motore: TtsEngine, id_lavoro: int, comandi: Comandi, *,
                  intervallo_battito_s: float = INTERVALLO_BATTITO_S,
                  sveglio: energia.TieniSveglio | None = None,
                  leggi_alimentazione: Callable[[], str] = energia.alimentazione,
                  avanzamento: FunzioneAvanzamento | None = None,
                  registra: Callable[[str], None] | None = None,
                  orologio: Callable[[], float] = time.time) -> RisultatoLavoro:
    lavoro = progetto.lavoro(id_lavoro)
    if lavoro.stato != "in_attesa":
        raise StatoNonValido(t("lav_stato_non_attesa", id=id_lavoro, stato=nome_stato(lavoro.stato)))
    sveglio = sveglio or energia.TieniSveglio()
    registra = registra or _scrivi
    ultimo = orologio()  # ora dell'ultimo controllo: con l'orologio di sistema, che conta anche lo standby
    progetto.aggiorna_lavoro(id_lavoro, "in_corso", pid=os.getpid())
    battito = _Battito(progetto.cartella, id_lavoro, intervallo_battito_s)
    battito.start()
    sveglio.attiva()
    risultato: RisultatoLavoro | None = None
    try:
        def controllo() -> bool:
            """Chiamato prima di ogni spezzone: gestisce la pausa e dice se bisogna fermarsi."""
            nonlocal ultimo
            if comandi.da_fermare():
                return True
            adesso = orologio()
            if adesso - ultimo >= SOGLIA_PAUSA_S:  # solo durata e ipotesi, mai testo del libro
                registra(f"Pausa di {round((adesso - ultimo) / 60)} minuti tra due spezzoni: probabile sospensione "
                         "del computer (standby). Il lavoro è ripreso da solo.")
            ultimo = adesso
            if comandi.in_pausa:
                progetto.aggiorna_lavoro(id_lavoro, "in_pausa")
                sveglio.rilascia()  # in pausa il computer può dormire
                comandi.attendi_fine_pausa()
                if comandi.da_fermare():
                    return True
                ultimo = orologio()  # la pausa chiesta dall'utente non è una sospensione
                sveglio.attiva()
                progetto.aggiorna_lavoro(id_lavoro, "in_corso")
            return False

        def al_passo(a: AvanzamentoSintesi) -> None:
            progetto.aggiorna_avanzamento(id_lavoro, alimentazione=leggi_alimentazione())
            if avanzamento is not None:
                avanzamento(a)

        for ordine in lavoro.capitoli:
            if controllo():
                break
            progetto.aggiorna_avanzamento(id_lavoro, ordine, leggi_alimentazione())
            try:
                sintetizza_capitolo_su_disco(progetto, motore, ordine, avanzamento=al_passo, annulla=controllo)
            except SintesiAnnullata:
                break
            except Exception as e:
                risultato = RisultatoLavoro("errore", _completati(progetto, lavoro.capitoli), _messaggio_errore(e, ordine), ordine)
                progetto.aggiorna_lavoro(id_lavoro, "errore", errore=risultato.errore)
                if not isinstance(e, (ErroreMotore, ErroreProgetto)):
                    raise
                return risultato
        if comandi.annullato:
            pulisci_dopo_annullamento(progetto, id_lavoro)
            risultato = RisultatoLavoro("annullato", _completati(progetto, lavoro.capitoli))
        elif comandi.fermato:
            progetto.aggiorna_lavoro(id_lavoro, "interrotto", errore="Fermato: il lavoro fatto è salvato.")
            risultato = RisultatoLavoro("interrotto", _completati(progetto, lavoro.capitoli))
        else:
            progetto.aggiorna_lavoro(id_lavoro, "completato")
            risultato = RisultatoLavoro("completato", _completati(progetto, lavoro.capitoli))
        return risultato
    except BaseException as e:
        if risultato is None:  # uscita imprevista: il lavoro non resta «in corso» per sempre
            try:
                if isinstance(e, KeyboardInterrupt):
                    progetto.aggiorna_lavoro(id_lavoro, "interrotto", errore=t("lav_interrotto_sistema"))
                else:
                    progetto.aggiorna_lavoro(id_lavoro, "errore", errore=t("lav_errore_imprevisto", tipo=type(e).__name__))
            except Exception:
                pass
        raise
    finally:
        battito.ferma()
        sveglio.rilascia()


def _completati(progetto: Progetto, capitoli: tuple[int, ...]) -> list[int]:
    return [o for o in capitoli if progetto.capitolo(o).stato == "completato"]


# ======================================================================== processo separato (4c-2)
# `python -m project.lavoratore CARTELLA ID_LAVORO [--modelli RADICE] [--fabbrica modulo:funzione]`
# Stdout e stderr vanno nel registro del progetto (lo apre il controllore): qui si scrivono solo conteggi, tempi e tipi
# di errore, mai testo del libro. Codici di uscita: 0 lavoro finito in uno stato finale (anche errore), 1 errore
# imprevisto, 3 un altro processo converte già questo progetto, 4 il lavoro non è in attesa.

USCITA_OK, USCITA_IMPREVISTA, USCITA_BLOCCATO, USCITA_NON_IN_ATTESA = 0, 1, 3, 4


def _scrivi(testo: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {testo}", flush=True)


def _riassunto_eccezione(e: BaseException) -> str:
    """Il tipo e i punti del codice, senza il messaggio: un messaggio di terze parti potrebbe contenere testo."""
    punti = "; ".join(f"{Path(f.filename).name}:{f.lineno} {f.name}" for f in traceback.extract_tb(e.__traceback__)[-6:])
    return f"{type(e).__name__} ({punti})"


def crea_motore(libro: RigaLibro, radice_modelli: str | None) -> TtsEngine:
    """Il motore del progetto, con la sua voce e le sue impostazioni, dai modelli scaricati."""
    from engines.base import Impostazioni
    from engines.kokoro import KokoroEngine
    from engines.piper import PiperEngine

    c = libro.configurazione
    definizione, _ = trova_voce(c.voce)
    if definizione.motore == GOOGLE:  # in rete: niente modelli; la chiave la legge carica() dal Credential Manager
        from engines.google import GoogleEngine
        return GoogleEngine(Impostazioni(thread=c.thread, provider=c.provider))
    classe = {PIPER: PiperEngine, KOKORO: KokoroEngine}[definizione.motore]
    return classe(cartella_modello(definizione, radice_modelli), Impostazioni(thread=c.thread, provider=c.provider),
                  modello=definizione)


def _carica_fabbrica(specifica: str):
    modulo, _, funzione = specifica.partition(":")
    return getattr(importlib.import_module(modulo), funzione)


def _leggi_comandi(comandi: Comandi) -> None:
    """Un comando JSON per riga su stdin. Quando stdin si chiude (app chiusa o morta) si ferma tutto, tenendo il fatto."""
    azioni = {"pausa": comandi.pausa, "riprendi": comandi.riprendi, "annulla": comandi.annulla, "ferma": comandi.ferma}
    try:
        for riga in sys.stdin:
            try:
                nome = json.loads(riga)["comando"]
                azioni[nome]()
                _scrivi(f"comando: {nome}")
            except (ValueError, KeyError, TypeError):
                _scrivi("comando non valido (ignorato)")
    except (OSError, ValueError):
        pass
    comandi.ferma()
    _scrivi("stdin chiuso: si ferma dopo lo spezzone in corso" if not comandi.annullato else "stdin chiuso")


def principale(argv: list[str] | None = None) -> int:
    try:
        return _principale(argv)
    except SystemExit:
        raise
    except BaseException as e:  # mai un messaggio di terze parti nel registro: solo tipo e punti del codice
        _scrivi(f"Errore imprevisto: {_riassunto_eccezione(e)}")
        return USCITA_IMPREVISTA


def _principale(argv: list[str] | None) -> int:
    ap = argparse.ArgumentParser(prog="project.lavoratore")
    ap.add_argument("cartella")
    ap.add_argument("id_lavoro", type=int)
    ap.add_argument("--modelli", default=None, help="radice dei modelli (predefinita: la cartella dati dell'utente)")
    ap.add_argument("--fabbrica", default=None, help="modulo:funzione che crea il motore (solo per i test)")
    a = ap.parse_args(argv)
    if not lingua_da_ambiente():
        _scrivi("Lingua dei messaggi non indicata o sconosciuta: uso l'italiano.")
    for flusso in (sys.stdout, sys.stderr, sys.stdin):
        try:
            flusso.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    cartella = Path(a.cartella)

    blocco = Blocco(cartella / NOME_FILE)
    if not blocco.prendi():
        _scrivi("Un altro processo sta già convertendo questo progetto: esco senza toccare niente.")
        return USCITA_BLOCCATO
    try:
        comandi = Comandi()
        threading.Thread(target=_leggi_comandi, args=(comandi,), daemon=True, name="comandi").start()
        with Progetto.apri(cartella) as progetto:
            lavoro = progetto.lavoro(a.id_lavoro)
            if lavoro.stato != "in_attesa":
                _scrivi(f"La conversione {a.id_lavoro} è «{lavoro.stato}»: non si esegue.")
                return USCITA_NON_IN_ATTESA
            _scrivi(f"Avvio: conversione {a.id_lavoro}, capitoli {list(lavoro.capitoli)}")
            motore = None
            try:
                libro = progetto.libro()
                motore = (_carica_fabbrica(a.fabbrica)(libro, a.modelli) if a.fabbrica else crea_motore(libro, a.modelli))
                inizio = time.perf_counter()
                motore.carica()
                _scrivi(f"Motore «{motore.MODELLO.nome}» caricato in {time.perf_counter() - inizio:.1f} s")
            except ErroreMotore as e:  # modello mancante o non caricabile: messaggio nostro, in italiano
                progetto.aggiorna_lavoro(a.id_lavoro, "errore", errore=str(e))
                _scrivi(f"Errore: {e}")
                return USCITA_OK
            except Exception as e:
                progetto.aggiorna_lavoro(a.id_lavoro, "errore", errore=t("lav_non_partito", tipo=type(e).__name__))
                _scrivi(f"Errore imprevisto all'avvio: {_riassunto_eccezione(e)}")
                return USCITA_IMPREVISTA
            try:
                def al_passo(p: AvanzamentoSintesi) -> None:
                    _scrivi(f"spezzone {p.fatti}/{p.totale}, {p.secondi_audio:.0f} s di audio")

                risultato = esegui_lavoro(progetto, motore, a.id_lavoro, comandi, avanzamento=al_passo)
                _scrivi(f"Fine: {risultato.stato}, capitoli completati {risultato.completati}"
                        + (f", {risultato.errore}" if risultato.errore else ""))
                return USCITA_OK
            except Exception as e:  # esegui_lavoro ha già segnato l'errore nel database
                _scrivi(f"Errore imprevisto: {_riassunto_eccezione(e)}")
                return USCITA_IMPREVISTA
            finally:
                motore.chiudi()
    finally:
        blocco.rilascia()


if __name__ == "__main__":
    raise SystemExit(principale())
