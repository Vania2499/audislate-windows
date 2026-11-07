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

import os
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from engines.base import TtsEngine
from engines.capitolo import AvanzamentoSintesi
from engines.errori import ErroreMotore, SintesiAnnullata

from . import energia
from .db import Progetto
from .errori import ErroreProgetto, StatoNonValido
from .sintesi import FunzioneAvanzamento, pulisci_temporanei, sintetizza_capitolo_su_disco

INTERVALLO_BATTITO_S = 2.0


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
        return f"Capitolo {ordine}: {e}"  # messaggi nostri, in italiano e senza testo del libro
    return f"Capitolo {ordine}: errore imprevisto ({type(e).__name__})."


def esegui_lavoro(progetto: Progetto, motore: TtsEngine, id_lavoro: int, comandi: Comandi, *,
                  intervallo_battito_s: float = INTERVALLO_BATTITO_S,
                  sveglio: energia.TieniSveglio | None = None,
                  leggi_alimentazione: Callable[[], str] = energia.alimentazione,
                  avanzamento: FunzioneAvanzamento | None = None) -> RisultatoLavoro:
    lavoro = progetto.lavoro(id_lavoro)
    if lavoro.stato != "in_attesa":
        raise StatoNonValido(f"La conversione {id_lavoro} è «{lavoro.stato}»: si esegue solo se è in attesa.")
    sveglio = sveglio or energia.TieniSveglio()
    progetto.aggiorna_lavoro(id_lavoro, "in_corso", pid=os.getpid())
    battito = _Battito(progetto.cartella, id_lavoro, intervallo_battito_s)
    battito.start()
    sveglio.attiva()
    risultato: RisultatoLavoro | None = None
    try:
        def controllo() -> bool:
            """Chiamato prima di ogni spezzone: gestisce la pausa e dice se bisogna fermarsi."""
            if comandi.da_fermare():
                return True
            if comandi.in_pausa:
                progetto.aggiorna_lavoro(id_lavoro, "in_pausa")
                sveglio.rilascia()  # in pausa il computer può dormire
                comandi.attendi_fine_pausa()
                if comandi.da_fermare():
                    return True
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
            for ordine in lavoro.capitoli:
                if progetto.capitolo(ordine).stato == "in_corso":
                    progetto.azzera_capitolo(ordine)
                pulisci_temporanei(progetto, ordine)
            progetto.aggiorna_lavoro(id_lavoro, "annullato")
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
                    progetto.aggiorna_lavoro(id_lavoro, "interrotto", errore="Interrotto dal sistema.")
                else:
                    progetto.aggiorna_lavoro(id_lavoro, "errore", errore=f"Errore imprevisto ({type(e).__name__}).")
            except Exception:
                pass
        raise
    finally:
        battito.ferma()
        sveglio.rilascia()


def _completati(progetto: Progetto, capitoli: tuple[int, ...]) -> list[int]:
    return [o for o in capitoli if progetto.capitolo(o).stato == "completato"]
