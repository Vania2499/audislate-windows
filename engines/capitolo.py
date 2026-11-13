# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Passo 3f: dal capitolo preparato all'audio.

`sintetizza_capitolo(motore, capitolo)` restituisce l'audio in memoria (capitoli brevi, test, anteprime);
`sintetizza_capitolo_in_wav(motore, capitolo, percorso)` lo scrive man mano su un file WAV (16 bit, mono) in un file
temporaneo, poi lo rinomina: un annullamento o un errore non lasciano mai un file a metà e non toccano un file già
esistente. La compressione (AAC, Opus, M4B) è della Fase 5; pausa e ripresa vere della Fase 4.

Per ogni spezzone: adattamento al motore (engines.adattamento), sintesi, pausa. Il titolo parlato si legge per primo
(disattivabile), seguito da una pausa. Pause: 0,25 s tra spezzoni dello stesso paragrafo, 0,70 s a fine paragrafo,
1,0 s dopo il titolo: valori scelti in Fase 2g e per il titolo qui, non misurati; li decide l'ascolto.
Se uno spezzone non si sintetizza si solleva SintesiFallita con indice e totale e ci si ferma: mai un'altra voce.
"""
from __future__ import annotations

import os
import time
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterator

import numpy as np
from textprep.modelli import PreparedChapter

from .adattamento import adatta_testo
from .base import Audio, TtsEngine
from .errori import CapitoloNonLetto, SintesiAnnullata

PAUSA_SPEZZONE_S = 0.25
PAUSA_PARAGRAFO_S = 0.70
PAUSA_TITOLO_S = 1.0


@dataclass(frozen=True)
class AvanzamentoSintesi:
    fatti: int  # spezzoni sintetizzati (titolo compreso)
    totale: int
    secondi_audio: float  # parlato finora, senza le pause


@dataclass(frozen=True)
class RisultatoWav:
    percorso: Path
    durata_s: float  # durata del file, pause comprese
    spezzoni: int  # titolo compreso
    secondi_sintesi: float  # tempo di lavoro (orologio)


FunzioneAvanzamento = Callable[[AvanzamentoSintesi], None]
FunzioneAnnulla = Callable[[], bool]


def _silenzio(secondi: float, frequenza: int) -> np.ndarray:
    return np.zeros(int(round(secondi * frequenza)), dtype=np.float32)


def _blocchi(motore: TtsEngine, capitolo: PreparedChapter, voce_id: str | None, leggi_titolo: bool,
             disattive_adattamento: frozenset[str], avanzamento: FunzioneAvanzamento | None,
             annulla: FunzioneAnnulla | None) -> Iterator[tuple[np.ndarray, int]]:
    """Pezzi di audio nell'ordine di lettura: (campioni, frequenza). Parlato e pause alternati."""
    if not capitolo.letto:
        raise CapitoloNonLetto(capitolo.motivo_esclusione)
    if not capitolo.spezzoni:
        raise CapitoloNonLetto("senza testo")
    nome_motore = motore.MODELLO.motore
    con_titolo = bool(leggi_titolo and capitolo.titolo_parlato.strip())
    elementi: list[tuple[str, float]] = []  # (testo, pausa dopo in secondi)
    if con_titolo:
        elementi.append((capitolo.titolo_parlato, PAUSA_TITOLO_S))
    n = len(capitolo.spezzoni)
    for i, s in enumerate(capitolo.spezzoni):
        pausa = 0.0 if i == n - 1 else (PAUSA_PARAGRAFO_S if s.fine_paragrafo else PAUSA_SPEZZONE_S)
        elementi.append((s.testo, pausa))
    totale, parlato = len(elementi), 0
    for indice, (testo, pausa) in enumerate(elementi, 1):
        if annulla is not None and annulla():
            raise SintesiAnnullata()
        audio = motore.sintetizza(adatta_testo(testo, nome_motore, disattive_adattamento), voce_id, indice, totale)
        parlato += len(audio.campioni)
        yield audio.campioni, audio.frequenza
        if indice < totale and pausa:
            yield _silenzio(pausa, audio.frequenza), audio.frequenza
        if avanzamento is not None:
            avanzamento(AvanzamentoSintesi(indice, totale, parlato / audio.frequenza))


def sintetizza_capitolo(motore: TtsEngine, capitolo: PreparedChapter, voce_id: str | None = None, *,
                        leggi_titolo: bool = True, disattive_adattamento: frozenset[str] = frozenset(),
                        avanzamento: FunzioneAvanzamento | None = None,
                        annulla: FunzioneAnnulla | None = None) -> Audio:
    """L'audio del capitolo in memoria. Per capitoli lunghi usare `sintetizza_capitolo_in_wav`."""
    pezzi, frequenza = [], None
    for campioni, f in _blocchi(motore, capitolo, voce_id, leggi_titolo, disattive_adattamento, avanzamento, annulla):
        pezzi.append(campioni)
        frequenza = f
    return Audio(np.concatenate(pezzi), frequenza)


def a_int16(campioni: np.ndarray) -> bytes:
    return (np.clip(campioni, -1.0, 1.0) * 32767.0).astype("<i2").tobytes()


def sintetizza_capitolo_in_wav(motore: TtsEngine, capitolo: PreparedChapter, percorso: str | Path,
                               voce_id: str | None = None, *, leggi_titolo: bool = True,
                               disattive_adattamento: frozenset[str] = frozenset(),
                               avanzamento: FunzioneAvanzamento | None = None,
                               annulla: FunzioneAnnulla | None = None) -> RisultatoWav:
    """Scrive il capitolo su un WAV (16 bit, mono) in un file temporaneo e poi lo rinomina. Se qualcosa va storto il
    temporaneo si cancella e un file già presente nel percorso resta com'è."""
    percorso = Path(percorso)
    percorso.parent.mkdir(parents=True, exist_ok=True)
    temporaneo = percorso.with_name(percorso.name + ".parziale")
    t0 = time.perf_counter()
    frame, frequenza, spezzoni = 0, None, 0

    def conta(a: AvanzamentoSintesi) -> None:
        nonlocal spezzoni
        spezzoni = a.fatti
        if avanzamento is not None:
            avanzamento(a)

    try:
        with wave.open(str(temporaneo), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(24000)  # provvisoria: la chiusura del file non deve mascherare l'errore vero
            for campioni, f in _blocchi(motore, capitolo, voce_id, leggi_titolo, disattive_adattamento, conta, annulla):
                if frequenza is None:
                    frequenza = f
                    w.setframerate(f)
                w.writeframes(a_int16(campioni))
                frame += len(campioni)
        os.replace(temporaneo, percorso)
    except BaseException:
        temporaneo.unlink(missing_ok=True)
        raise
    return RisultatoWav(percorso, frame / frequenza, spezzoni, time.perf_counter() - t0)
