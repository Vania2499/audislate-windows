# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 7h-1: logica della procedura guidata Voce → Documento → Testo e capitoli → Conversione (senza Qt).

Ordine dei passi come nell'app Android (voce prima del libro). Il progetto si crea al passo Documento, con la voce scelta per
quel libro (non quella delle Impostazioni). Alla fine di una conversione completata la compressione parte da sola (AAC, e
M4B solo se la casella è accesa e il libro è finito): decisione dell'utente, 2026-11-09. Se la conversione non è completata
non si comprime. Se la compressione fallisce i WAV restano e l'errore è in italiano, senza testo del libro.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from audio.errori import ErroreAudio
from audio.ffmpeg import Ffmpeg, trova_ffmpeg
from engines.modelli import GOOGLE, lingua_della_voce, trova_voce
from engines.scarico import modello_presente

from . import chiave_google, quote
from .azioni import (EsitoCompressione, LibroImportato, attiva_capitoli_azione, caratteri_titoli_esclusi,
                     comprimi_libro_azione, crea_libri_da_testo)
from .chiave_google import ErroreChiave
from .controllore import Conversione
from .db import Configurazione, Progetto, RigaCapitolo
from .errori import ErroreProgetto
from .stima import EsitoQuota, controlla_quota


_SPERIMENTALE = "Lingua sperimentale: la preparazione del testo ({lingua}) non è stata controllata da un madrelingua e la voce non è stata ascoltata a lungo."
AVVISI_LINGUA = {"fr": _SPERIMENTALE.format(lingua="francese"), "es": _SPERIMENTALE.format(lingua="spagnolo"),
                 "de": _SPERIMENTALE.format(lingua="tedesco")}


@dataclass(frozen=True)
class EsitoProcedura:
    stato: str  # stato finale del lavoro di conversione (uno di STATI_LAVORO)
    compressione: EsitoCompressione | None = None  # None se non è partita o è fallita
    errore_compressione: str = ""  # in italiano; vuoto se la compressione non è fallita


class Procedura:
    def __init__(self, *, radice: str | Path | None = None, modelli: str | Path | None = None,
                 cerca_ffmpeg: Callable[[], Ffmpeg] = trova_ffmpeg,
                 fabbrica: Callable[..., Conversione] = Conversione,
                 ha_chiave: Callable[[], bool] = chiave_google.ha_chiave,
                 leggi_uso: Callable[[], quote.UsoMese] = quote.leggi_uso) -> None:
        self._radice = Path(radice) if radice is not None else None
        self._modelli = Path(modelli) if modelli is not None else None
        self._cerca_ffmpeg = cerca_ffmpeg
        self._fabbrica = fabbrica
        self._ha_chiave = ha_chiave
        self._leggi_uso = leggi_uso
        self.voce: str | None = None
        self.m4b = False
        self.cartella: Path | None = None
        self.conversione: Conversione | None = None

    # 1. Voce
    def chiave_google_salvata(self) -> bool:
        """Le voci Google si offrono solo con la chiave salvata. Se il deposito non risponde vale «no» (la ragione
        compare in Impostazioni)."""
        try:
            return bool(self._ha_chiave())
        except ErroreChiave:
            return False

    def scegli_voce(self, id_voce: str) -> None:
        """Salva la voce. Il modello deve essere già scaricato (per Google serve la chiave salvata): mai passare in
        silenzio a un'altra voce."""
        modello, _ = trova_voce(id_voce)
        if modello.motore == GOOGLE:
            if not self.chiave_google_salvata():
                raise ErroreProgetto("Manca la chiave Google: salvala da Impostazioni prima di continuare.")
        elif not modello_presente(modello, self._modelli):
            raise ErroreProgetto("Il modello di questa voce non è ancora scaricato: scaricalo prima di continuare.")
        self.voce = id_voce

    @staticmethod
    def avviso_lingua(id_voce: str) -> str | None:
        """Avviso in italiano per le lingue sperimentali (fr, es, de: nessun madrelingua, nessun ascolto umano); None per
        italiano e inglese."""
        return AVVISI_LINGUA.get(lingua_della_voce(id_voce))

    # 2. Documento
    def apri_documento(self, percorso: str | Path) -> LibroImportato:
        """Crea il progetto dal documento con la voce scelta. Controlla FFmpeg subito (la compressione è automatica):
        se manca solleva `FfmpegMancante` (già in italiano) prima di fare qualsiasi cosa."""
        if self.voce is None:
            raise ErroreProgetto("Scegli prima la voce.")
        self._cerca_ffmpeg()
        esito = crea_libri_da_testo([percorso], radice=self._radice, configurazione=Configurazione(self.voce))
        if esito.annullato or not esito.importati:
            raise ErroreProgetto(esito.falliti[0].messaggio if esito.falliti else "Non ho potuto leggere il documento.")
        libro = esito.importati[0]
        self.cartella = libro.cartella
        return libro

    # 3. Testo e capitoli
    def capitoli(self) -> list[RigaCapitolo]:
        if self.cartella is None:
            raise ErroreProgetto("Scegli prima il documento.")
        with Progetto.apri(self.cartella) as p:
            return p.capitoli()

    def quota_prevista(self, ordini: list[int]) -> EsitoQuota | None:
        """Caratteri da inviare a Google per i capitoli scelti contro la quota gratuita residua del mese. None se la
        voce non è Google. Di sola lettura: non conta e non blocca."""
        if self.voce is None or trova_voce(self.voce)[0].motore != GOOGLE:
            return None
        if self.cartella is None:
            raise ErroreProgetto("Scegli prima il documento.")
        with Progetto.apri(self.cartella) as p:
            caratteri = p.da_fare(list(ordini))[2]
        caratteri += caratteri_titoli_esclusi(self.cartella, ordini)  # titoli dei capitoli senza testo
        return controlla_quota(caratteri, self.voce, self._leggi_uso())

    # 4. Conversione, poi compressione automatica
    def avvia(self, ordini: list[int]) -> Conversione:
        if self.cartella is None:
            raise ErroreProgetto("Scegli prima il documento.")
        if not ordini:
            raise ErroreProgetto("Scegli almeno un capitolo da convertire.")
        attiva_capitoli_azione(self.cartella, ordini)  # i capitoli senza testo scelti leggono il titolo
        self.conversione = self._fabbrica(self.cartella, modelli=self._modelli)
        self.conversione.avvia(list(ordini))
        return self.conversione

    def riprendi(self, cartella: str | Path, ordini: list[int]) -> Conversione:
        """Converte i capitoli rimasti di un progetto già creato (dal Dettaglio): salta Voce e Documento.
        Controlla FFmpeg subito, come `apri_documento`, perché la compressione è automatica."""
        self._cerca_ffmpeg()
        self.cartella = Path(cartella)
        return self.avvia(ordini)

    def concludi(self, stato: str, *, annulla: Callable[[], bool] | None = None,
                 avanzamento: Callable[[int, int], None] | None = None) -> EsitoProcedura:
        """Da chiamare a conversione finita, con lo stato del lavoro. Comprime solo se è «completato»."""
        if stato != "completato" or self.cartella is None:
            return EsitoProcedura(stato)
        try:
            esito = comprimi_libro_azione(self.cartella, m4b=self.m4b, ffmpeg=self._cerca_ffmpeg(), annulla=annulla,
                                          avanzamento=avanzamento)
        except (ErroreProgetto, ErroreAudio) as e:
            return EsitoProcedura(stato, None, str(e))
        except OSError:
            return EsitoProcedura(stato, None, "Non riesco a scrivere i file compressi (disco pieno o file non accessibile).")
        return EsitoProcedura(stato, esito)
