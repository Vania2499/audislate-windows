# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 4b: un capitolo del progetto convertito spezzone per spezzone, con ogni spezzone salvato su disco.

`sintetizza_capitolo_su_disco(progetto, motore, ordine)` legge gli spezzoni dal database (non serve il file sorgente),
sintetizza quelli che mancano e assembla il WAV del capitolo. Chiudendo l'app a metà capitolo, la volta dopo si
riparte dallo spezzone giusto.

Per ogni spezzone, in ordine (titolo parlato compreso):
- si adatta il testo al motore (engines.adattamento, come in engines.capitolo) e si calcola l'impronta: SHA-256 di
  formato, modello, voce, parametri dell'audio e testo adattato. Thread e provider non contano: non cambiano l'audio;
- se è già fatto con la stessa impronta, il suo WAV esiste e si apre con la durata registrata, si salta;
- altrimenti (impronta diversa, file mancante o illeggibile) si invalida e si rifà: mai audio fatto con altre
  impostazioni al posto di quello giusto;
- si sintetizza e si scrive il WAV (16 bit, mono, solo parlato) in un `.parziale`, poi rinomina atomica, e solo dopo si
  registra la riga nel database: dopo un crash non resta mai uno spezzone registrato e mancante.
Un annullamento si ferma tra uno spezzone e l'altro e lascia ciò che è già fatto (cancellarlo è dell'annullamento
vero, `Progetto.azzera_capitolo`). Uno spezzone che fallisce porta il capitolo a «errore» (messaggio senza testo) e
l'errore si rilancia: mai un'altra voce.
A fine capitolo si assembla il WAV (con le pause salvate nel database) in un `.parziale`, rinomina atomica,
`completa_capitolo`, e si cancellano i file degli spezzoni (spazio su disco; restano durata, impronta e tempi).
"""
from __future__ import annotations

import hashlib
import json
import os
import time
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import numpy as np

from engines.adattamento import adatta_testo
from engines.base import TtsEngine
from engines.capitolo import AvanzamentoSintesi, a_int16
from engines.errori import ErroreMotore, SintesiAnnullata, SintesiFallita

from .db import Progetto, RigaSpezzone, percorso_capitolo, percorso_spezzone
from .errori import ImpostazioneProgettoNonValida, StatoNonValido

FORMATO_IMPRONTA = 1
SUFFISSO_TEMPORANEO = ".parziale"

FunzioneAvanzamento = Callable[[AvanzamentoSintesi], None]
FunzioneAnnulla = Callable[[], bool]


@dataclass(frozen=True)
class RisultatoCapitolo:
    ordine: int
    percorso: Path | None  # il WAV del capitolo
    durata_s: float  # durata del file, pause comprese
    spezzoni: int  # titolo compreso
    riusati: int  # già fatti in una esecuzione precedente
    sintetizzati: int  # fatti ora
    secondi_lavoro: float  # tempo di sintesi di questa esecuzione (orologio)
    saltato: bool = False  # il capitolo era già completato: niente da fare


def impronta(motore: TtsEngine, voce_id: str, testo_adattato: str) -> str:
    """Identifica l'audio di uno spezzone: se cambia una di queste cose, l'audio salvato non vale più."""
    dati = json.dumps({"formato": FORMATO_IMPRONTA, "modello": motore.MODELLO.id,
                       "sha256_modello": motore.MODELLO.sha256_archivio, "voce": voce_id,
                       "parametri": motore.PARAMETRI_AUDIO, "testo": testo_adattato},
                      sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(dati.encode("utf-8")).hexdigest()


def _scrivi_wav(percorso: Path, campioni: np.ndarray, frequenza: int) -> None:
    """WAV 16 bit mono in un `.parziale` e rinomina atomica: mai un file a metà."""
    percorso.parent.mkdir(parents=True, exist_ok=True)
    temporaneo = percorso.with_name(percorso.name + SUFFISSO_TEMPORANEO)
    try:
        with wave.open(str(temporaneo), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(frequenza)
            w.writeframes(a_int16(campioni))
        os.replace(temporaneo, percorso)
    except BaseException:
        temporaneo.unlink(missing_ok=True)
        raise


def _wav_valido(percorso: Path, durata_s: float | None) -> bool:
    """Il file si apre come WAV 16 bit mono, dura quanto dice il database (a un campione di tolleranza) e non è troncato."""
    try:
        with wave.open(str(percorso), "rb") as w:
            if w.getnchannels() != 1 or w.getsampwidth() != 2 or w.getframerate() <= 0 or durata_s is None:
                return False
            n = w.getnframes()
            if abs(n / w.getframerate() - durata_s) > 2.0 / w.getframerate() + 1e-9:
                return False
            return len(w.readframes(n)) == 2 * n  # i dati ci sono davvero (l'intestazione sola non basta: file troncato)
    except (wave.Error, EOFError, OSError):
        return False


def pulisci_temporanei(progetto: Progetto, ordine: int) -> int:
    """Cancella i `.parziale` lasciati da un'interruzione brutale per questo capitolo. Restituisce quanti."""
    n = 0
    cartella = progetto.percorso(f"spezzoni/cap_{ordine:04d}")
    candidati = list(cartella.glob("*" + SUFFISSO_TEMPORANEO)) if cartella.is_dir() else []
    candidati.append(progetto.percorso(percorso_capitolo(ordine) + SUFFISSO_TEMPORANEO))
    for f in candidati:
        if f.is_file():
            f.unlink(missing_ok=True)
            n += 1
    return n


def _controlla_motore(progetto: Progetto, motore: TtsEngine) -> str:
    libro = progetto.libro()
    if motore.MODELLO.motore != libro.motore:
        raise ImpostazioneProgettoNonValida(
            f"Il progetto usa il motore «{libro.motore}», ma il motore dato è «{motore.MODELLO.motore}».")
    voce = libro.configurazione.voce
    if voce not in {v.id for v in motore.voci()}:
        raise ImpostazioneProgettoNonValida("La voce del progetto non appartiene al modello del motore dato.")
    if not motore.caricato:
        raise ErroreMotore("Il motore non è caricato: chiama carica() prima di convertire.")
    return voce


def sintetizza_capitolo_su_disco(progetto: Progetto, motore: TtsEngine, ordine: int, *,
                                 avanzamento: FunzioneAvanzamento | None = None,
                                 annulla: FunzioneAnnulla | None = None) -> RisultatoCapitolo:
    progetto.verifica_coerenza()  # un capitolo «completato» senza il suo file, o uno spezzone sparito, tornano da rifare
    cap = progetto.capitolo(ordine)
    if cap.stato == "completato" and cap.file and progetto.percorso(cap.file).is_file():
        return RisultatoCapitolo(ordine, progetto.percorso(cap.file), cap.durata_s or 0.0, cap.spezzoni_totali,
                                 cap.spezzoni_totali, 0, 0.0, saltato=True)
    if cap.stato == "escluso":
        raise StatoNonValido(f"Il capitolo {ordine} è escluso ({cap.motivo}): non si converte.")
    voce = _controlla_motore(progetto, motore)
    disattive = frozenset(progetto.libro().configurazione.disattive_adattamento)
    nome_motore = motore.MODELLO.motore
    pulisci_temporanei(progetto, ordine)
    spezzoni = progetto.spezzoni(ordine)
    totale = len(spezzoni)
    riusati = sintetizzati = 0
    parlato_s = 0.0
    lavoro_s = 0.0
    t_inizio = time.perf_counter()
    try:
        for s in spezzoni:
            if annulla is not None and annulla():
                raise SintesiAnnullata()
            adattato = adatta_testo(s.testo, nome_motore, disattive)
            firma = impronta(motore, voce, adattato)
            if _riusabile(progetto, s, firma):
                riusati += 1
                parlato_s += s.durata_s or 0.0
            else:
                if s.file or s.impronta:
                    progetto.invalida_spezzone(ordine, s.indice)
                t = time.perf_counter()
                audio = motore.sintetizza(adattato, voce, s.indice + 1, totale)
                secondi = time.perf_counter() - t
                lavoro_s += secondi
                rel = percorso_spezzone(ordine, s.indice)
                _scrivi_wav(progetto.percorso(rel), audio.campioni, audio.frequenza)
                durata = len(audio.campioni) / audio.frequenza
                progetto.segna_spezzone(ordine, s.indice, rel, durata, firma, secondi)
                sintetizzati += 1
                parlato_s += durata
            if avanzamento is not None:
                avanzamento(AvanzamentoSintesi(riusati + sintetizzati, totale, parlato_s))
        percorso, durata = _assembla(progetto, ordine)
    except SintesiAnnullata:
        raise  # non è un errore del capitolo: ciò che è fatto resta
    except SintesiFallita as e:
        _registra_errore(progetto, ordine, str(e))
        raise
    except Exception as e:  # disco pieno, file bloccato, motore non pronto...: si registra il tipo, mai il testo
        _registra_errore(progetto, ordine, f"Errore imprevisto durante la conversione ({type(e).__name__}).")
        raise
    progetto.completa_capitolo(ordine, percorso_capitolo(ordine), durata)
    progetto.libera_spezzoni(ordine)
    return RisultatoCapitolo(ordine, percorso, durata, totale, riusati, sintetizzati, time.perf_counter() - t_inizio)


def _registra_errore(progetto: Progetto, ordine: int, messaggio: str) -> None:
    """Segna l'errore nel database senza mai coprire l'errore vero con uno secondario."""
    try:
        progetto.segna_errore(ordine, messaggio)
    except Exception:
        pass


def _riusabile(progetto: Progetto, s: RigaSpezzone, firma: str) -> bool:
    if not progetto.spezzone_valido(s.capitolo, s.indice, firma):
        return False
    return _wav_valido(progetto.percorso(s.file), s.durata_s)


def _assembla(progetto: Progetto, ordine: int) -> tuple[Path, float]:
    """Unisce gli spezzoni e le pause nel WAV del capitolo (a pezzi, senza tenere tutto in memoria)."""
    destinazione = progetto.percorso(percorso_capitolo(ordine))
    destinazione.parent.mkdir(parents=True, exist_ok=True)
    temporaneo = destinazione.with_name(destinazione.name + SUFFISSO_TEMPORANEO)
    frequenza = None
    frame = 0
    try:
        with wave.open(str(temporaneo), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(24000)  # provvisoria: si imposta con la frequenza vera al primo spezzone
            for s in progetto.spezzoni(ordine):
                if not s.file:
                    raise StatoNonValido(f"Lo spezzone {s.indice} del capitolo {ordine} non ha audio.")
                with wave.open(str(progetto.percorso(s.file)), "rb") as r:
                    if frequenza is None:
                        frequenza = r.getframerate()
                        w.setframerate(frequenza)
                    elif r.getframerate() != frequenza:
                        raise StatoNonValido(f"Gli spezzoni del capitolo {ordine} hanno frequenze diverse: non si uniscono.")
                    dati = r.readframes(r.getnframes())
                w.writeframes(dati)
                frame += len(dati) // 2
                pausa = int(round(s.pausa_dopo_s * frequenza))
                if pausa:
                    w.writeframes(bytes(2 * pausa))
                    frame += pausa
        os.replace(temporaneo, destinazione)
    except BaseException:
        temporaneo.unlink(missing_ok=True)
        raise
    return destinazione, frame / frequenza
