# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 4c-2: il controllore, il lato dell'interfaccia. Lancia il processo di conversione (project.lavoratore), gli manda
i comandi e legge lo stato dal database.

- `avvia(capitoli)` crea il lavoro e lancia il processo, senza finestra. Prima controlla il blocco del progetto: se un
  processo di conversione è vivo, LavoroGiaAttivo; se è libero, i lavori rimasti attivi (processo morto, app chiusa)
  diventano «interrotti» e si riparte. Il fatto non si perde: gli spezzoni salvati si riusano.
- pausa, riprendi, ferma: comandi cooperativi (si agisce tra uno spezzone e l'altro).
- annulla: comando, circa 2 secondi di attesa, poi il processo si termina; in ogni caso si pulisce (capitolo in corso
  azzerato, `.parziale` cancellati) e il lavoro diventa «annullato».
- chiudi: chiude stdin; il processo si ferma da solo dopo lo spezzone in corso, tenendo tutto.
- controlla: da richiamare a intervalli. Se il processo è morto e il lavoro risulta ancora attivo, lo chiude (errore
  con il codice di uscita, o interrotto se è uscito con 0).
Lo stato si legge con una connessione aperta a ogni chiamata: si può usare da qualunque thread.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from . import blocco
from .db import STATI_LAVORO_ATTIVI, Progetto, RigaLavoro
from .errori import LavoroGiaAttivo, NienteDaConvertire, StatoNonValido
from .pulizia import pulisci_dopo_annullamento
from .registro import registro as registro_app
from .stima import scegli_prossimi

FILE_REGISTRO = "lavoratore.log"
ATTESA_ANNULLA_S = 2.0
RADICE_APP = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent.parent
OPZIONE_LAVORATORE = "--lavoratore"


def comando_lavoratore() -> list[str]:
    """Come si lancia il processo di lavoro. Nel pacchetto (PyInstaller) `-m` non esiste: lo stesso exe, con
    `--lavoratore`, viene smistato da main.py prima di caricare l'interfaccia."""
    if getattr(sys, "frozen", False):
        return [sys.executable, OPZIONE_LAVORATORE]
    return [sys.executable, "-m", "project.lavoratore"]
CREATE_NO_WINDOW = 0x08000000


def lavoratore_vivo(cartella: str | Path) -> bool:
    """Un processo di conversione sta tenendo il blocco di questo progetto."""
    return blocco.occupato(Path(cartella) / blocco.NOME_FILE)


def prepara_ripresa(cartella: str | Path, n: int | None = None) -> list[int]:
    """Da chiamare all'apertura di un progetto: se nessun processo è vivo, i lavori rimasti attivi diventano
    «interrotti». Restituisce gli ordini dei capitoli ancora da convertire (i primi `n`, se dato)."""
    cartella = Path(cartella)
    with Progetto.apri(cartella) as p:
        if not lavoratore_vivo(cartella):
            p.interrompi_lavori_attivi("Il processo non c'era più (app chiusa o interrotta): il lavoro fatto è salvato.")
        return p.prossimi(n if n is not None else 10 ** 9)


class Conversione:
    def __init__(self, cartella: str | Path, *, modelli: str | Path | None = None, fabbrica: str | None = None,
                 ambiente: dict[str, str] | None = None):
        self.cartella = Path(cartella)
        self._modelli = str(modelli) if modelli else None
        self._fabbrica = fabbrica
        self._ambiente = dict(ambiente or {})
        self.processo: subprocess.Popen | None = None
        self.id_lavoro: int | None = None

    # ---------------------------------------------------------------- avvio

    def avvia(self, capitoli: list[int]) -> int:
        if self.processo is not None and self.processo.poll() is None:
            raise LavoroGiaAttivo()
        with Progetto.apri(self.cartella) as p:
            if lavoratore_vivo(self.cartella):
                raise LavoroGiaAttivo()
            p.interrompi_lavori_attivi("Il processo non c'era più (app chiusa o interrotta): il lavoro fatto è salvato.")
            self.id_lavoro = p.nuovo_lavoro(list(capitoli))
        comando = [*comando_lavoratore(), str(self.cartella), str(self.id_lavoro)]
        if self._modelli:
            comando += ["--modelli", self._modelli]
        if self._fabbrica:
            comando += ["--fabbrica", self._fabbrica]
        ambiente = {**os.environ, "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1", **self._ambiente}
        try:
            with open(self.cartella / FILE_REGISTRO, "wb") as registro:  # il figlio eredita l'handle e lo tiene aperto
                self.processo = subprocess.Popen(
                    comando, stdin=subprocess.PIPE, stdout=registro, stderr=subprocess.STDOUT, cwd=RADICE_APP,
                    env=ambiente, creationflags=CREATE_NO_WINDOW if sys.platform == "win32" else 0)
        except OSError as e:
            with Progetto.apri(self.cartella) as p:
                p.aggiorna_lavoro(self.id_lavoro, "errore", errore=f"Non riesco ad avviare il processo di conversione ({type(e).__name__}).")
            raise
        registro_app().info("Conversione avviata: lavoro %s, %d capitoli", self.id_lavoro, len(capitoli))
        return self.id_lavoro

    def avvia_prossimi(self, n: int | None) -> int:
        """«Converti i prossimi N capitoli»: i primi N ancora da fare, in ordine (N = None: tutti quelli rimasti).
        I completati e gli esclusi non contano. Se non c'è niente da fare: NienteDaConvertire."""
        with Progetto.apri(self.cartella) as p:
            capitoli = scegli_prossimi(p, n)
        if not capitoli:
            raise NienteDaConvertire()
        return self.avvia(capitoli)

    # ---------------------------------------------------------------- comandi

    def _invia(self, comando: str) -> bool:
        if self.processo is None or self.processo.poll() is not None or self.processo.stdin is None:
            return False
        try:
            self.processo.stdin.write((json.dumps({"comando": comando}) + "\n").encode("utf-8"))
            self.processo.stdin.flush()
            return True
        except (BrokenPipeError, OSError, ValueError):
            return False

    def pausa(self) -> bool:
        return self._invia("pausa")

    def riprendi(self) -> bool:
        return self._invia("riprendi")

    def ferma(self) -> bool:
        return self._invia("ferma")

    def annulla(self, attesa_s: float = ATTESA_ANNULLA_S) -> None:
        """Annulla la conversione: comando, attesa, poi il processo si termina. Il capitolo in corso si azzera."""
        if self.id_lavoro is None:
            raise StatoNonValido("Non c'è nessuna conversione da annullare.")
        self._invia("annulla")
        if self.processo is not None:
            try:
                self.processo.wait(timeout=attesa_s)
            except subprocess.TimeoutExpired:
                self.processo.terminate()
                self.processo.wait(timeout=10)
        with Progetto.apri(self.cartella) as p:
            pulisci_dopo_annullamento(p, self.id_lavoro)

    def chiudi(self, attesa_s: float = 30.0) -> bool:
        """Chiude stdin: il processo finisce lo spezzone in corso, salva e si ferma. True se è uscito in tempo."""
        if self.processo is None:
            return True
        try:
            if self.processo.stdin is not None:
                self.processo.stdin.close()
        except OSError:
            pass
        return self.attendi(attesa_s)

    def attendi(self, timeout: float | None = None) -> bool:
        """True se il processo è uscito (entro `timeout` secondi)."""
        if self.processo is None:
            return True
        try:
            self.processo.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            return False
        self._chiudi_stdin()
        return True

    def _chiudi_stdin(self) -> None:
        try:
            if self.processo is not None and self.processo.stdin is not None:
                self.processo.stdin.close()
        except OSError:
            pass

    # ---------------------------------------------------------------- stato

    def stato(self) -> RigaLavoro:
        if self.id_lavoro is None:
            raise StatoNonValido("Non è stata avviata nessuna conversione.")
        with Progetto.apri(self.cartella) as p:
            return p.lavoro(self.id_lavoro)

    def controlla(self) -> RigaLavoro:
        """Lo stato del lavoro; se il processo è morto senza chiudere il lavoro, lo chiude."""
        riga = self.stato()
        if self.processo is None or self.processo.poll() is None or riga.stato not in STATI_LAVORO_ATTIVI:
            return riga
        codice = self.processo.returncode
        registro_app().warning("Il processo di conversione è morto con il lavoro %s ancora attivo (codice %s)", riga.id, codice)
        with Progetto.apri(self.cartella) as p:
            if codice == 0:
                p.aggiorna_lavoro(riga.id, "interrotto", errore="Il processo è terminato: il lavoro fatto è salvato.")
            else:
                p.aggiorna_lavoro(riga.id, "errore", errore=(
                    f"Il processo di conversione si è chiuso (codice {codice}). Vedi il registro del progetto."))
            return p.lavoro(riga.id)
