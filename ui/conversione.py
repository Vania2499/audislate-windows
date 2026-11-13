# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 7d: avanzamento della conversione (parte senza Qt). Legge il database del progetto: nessun testo del libro,
solo conteggi, stati e titoli dei capitoli."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from project import Progetto
from project.db import STATI_LAVORO_ATTIVI
from project.errori import ErroreProgetto
from project.stima import MISURATA, NESSUNA, calcola_stima, formatta_durata, formatta_stima

from . import testi


@dataclass(frozen=True)
class Avanzamento:
    id_lavoro: int
    stato: str  # uno di STATI_LAVORO
    attivo: bool
    errore: str
    capitoli_totali: int
    capitoli_fatti: int
    capitolo_corrente: int | None  # ordine
    titolo_corrente: str
    spezzoni_totali: int
    spezzoni_fatti: int
    secondi_restanti: float | None  # None se non c'è niente da stimare
    tempo_restante: str  # testo italiano; vuoto se non c'è niente da stimare
    stima_misurata: bool
    alimentazione: str

    @property
    def frazione(self) -> float:
        """Da 0 a 1; un lavoro senza spezzoni conta 0."""
        return self.spezzoni_fatti / self.spezzoni_totali if self.spezzoni_totali else 0.0


def leggi_avanzamento(cartella: str | Path, id_lavoro: int | None = None) -> Avanzamento | None:
    """Stato della conversione `id_lavoro` (se manca, quella attiva). None se non c'è nessuna conversione attiva da
    mostrare. Alza ErroreProgetto (in italiano) se il progetto non si apre."""
    try:
        with Progetto.apri(cartella) as p:
            lavoro = p.lavoro(id_lavoro) if id_lavoro is not None else p.lavoro_attivo()
            if lavoro is None:
                return None
            fatti_cap = sum(1 for o in lavoro.capitoli if p.capitolo(o).stato == "completato")
            fatti = totale = 0
            for o in lavoro.capitoli:
                f, t = p.avanzamento_capitolo(o)
                fatti, totale = fatti + f, totale + t
            titolo = p.capitolo(lavoro.capitolo_corrente).titolo if lavoro.capitolo_corrente is not None else ""
            attivo = lavoro.stato in STATI_LAVORO_ATTIVI
            secondi, testo, misurata = None, "", False
            if attivo:
                stima = calcola_stima(p, list(lavoro.capitoli), alimentazione=lavoro.alimentazione or None)
                if stima.livello != NESSUNA:
                    secondi, misurata = stima.secondi_lavoro, stima.livello == MISURATA
                    testo = formatta_durata(secondi) if misurata else formatta_stima(stima)
            return Avanzamento(lavoro.id, lavoro.stato, attivo, lavoro.errore, len(lavoro.capitoli), fatti_cap,
                               lavoro.capitolo_corrente, titolo, totale, fatti, secondi, testo, misurata,
                               lavoro.alimentazione)
    except OSError as e:
        raise ErroreProgetto(testi.DETTAGLIO_ILLEGGIBILE) from e
