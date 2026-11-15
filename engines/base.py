# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Classe base dei motori vocali: carica, elenca le voci, sintetizza uno spezzone, chiude.

Regole comuni (le fanno rispettare qui, non le singole implementazioni):
- uno spezzone con lettere o cifre che non produce audio solleva SintesiFallita: mai un'altra voce, mai silenzio;
- un errore del motore sottostante diventa SintesiFallita con indice e lunghezza dello spezzone, senza il suo testo;
- uno spezzone troppo corto per la lunghezza del testo (fonemizzazione fallita) solleva SintesiFallita (soglia presa
  dall'app Android, MAX_PLAUSIBLE_CHARS_PER_SECOND = 40: non misurata qui; in Fase 0 il normale è 0,043-0,055 s/car);
- un provider diverso dalla CPU non disponibile solleva ProviderNonDisponibile: mai il ritorno silenzioso alla CPU.

Un'istanza non è pensata per l'uso da più thread: l'annullamento avviene tra uno spezzone e l'altro (Fase 4: processo
separato).
"""
from __future__ import annotations

import os
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .errori import (CaricamentoFallito, ErroreMotore, ImpostazioneNonValida, ModelloMancante, ProviderNonDisponibile,
                     SintesiFallita)
from .modelli import DefinizioneModello

PROVIDER = ("cpu", "directml")
S_PER_CAR_MINIMO = 0.025  # sotto questo valore (oltre 40 caratteri al secondo) la fonemizzazione è fallita
CARATTERI_MINIMI_PER_CONTROLLO = 20  # sotto, lo spezzone è troppo breve per un controllo sensato
FRASE_ANTEPRIMA = "Buongiorno, questa è la voce che leggerà il tuo libro."


@dataclass(frozen=True)
class Audio:
    campioni: np.ndarray  # float32, mono, valori in [-1, 1]
    frequenza: int  # Hz

    def __post_init__(self):
        if self.campioni.ndim != 1:
            raise ValueError("L'audio deve essere mono (un solo canale).")
        if self.campioni.dtype != np.float32:
            object.__setattr__(self, "campioni", self.campioni.astype(np.float32))

    @property
    def durata(self) -> float:
        """Durata in secondi."""
        return len(self.campioni) / self.frequenza if self.frequenza else 0.0


@dataclass(frozen=True)
class Voce:
    id: str
    nome: str
    genere: str
    modello_id: str
    speaker_id: int
    lingua: str = "it"
    lang_espeak: str = "it"


@dataclass(frozen=True)
class Impostazioni:
    thread: int | None = None  # None = predefinito del motore
    provider: str = "cpu"

    def __post_init__(self):
        if self.thread is not None and self.thread < 1:
            raise ImpostazioneNonValida(f"I thread devono essere almeno 1, non {self.thread}.")
        if self.provider not in PROVIDER:
            raise ImpostazioneNonValida(f"Provider «{self.provider}» sconosciuto: scegli tra {', '.join(PROVIDER)}.")


class TtsEngine(ABC):
    MODELLO: DefinizioneModello  # definito dalle sottoclassi
    # Parametri che cambiano l'audio (entrano nell'impronta degli spezzoni salvati, Fase 4b): le sottoclassi li dichiarano.
    PARAMETRI_AUDIO: dict = {}
    THREAD_PREDEFINITI: int = 2  # le sottoclassi mettono il valore misurato (Fase 0 e 3g)
    RICHIEDE_MODELLO: bool = True  # False per i motori in rete (Google): niente cartella del modello da controllare

    def __init__(self, cartella_modello: str | Path, impostazioni: Impostazioni | None = None,
                 modello: DefinizioneModello | None = None):
        if modello is not None:  # stesso motore, altro modello (es. Piper tedesco)
            self.MODELLO = modello
        self.cartella_modello = Path(cartella_modello)
        self.impostazioni = impostazioni or Impostazioni()
        self._caricato = False

    # ---- da implementare ----

    @abstractmethod
    def _carica(self) -> None:
        """Crea il motore sottostante (modello già controllato)."""

    @abstractmethod
    def _sintetizza(self, testo: str, voce: Voce) -> Audio:
        """Sintetizza uno spezzone. Può sollevare qualunque eccezione: la base la trasforma in SintesiFallita."""

    @abstractmethod
    def _chiudi(self) -> None:
        """Libera il motore sottostante."""

    def _provider_disponibile(self, provider: str) -> None:
        """Solleva ProviderNonDisponibile se il provider non si può usare. Per ora solo la CPU (Fase 0: DirectML non
        è nella wheel pip). Le sottoclassi o il passo 3g possono estenderlo."""
        if provider != "cpu":
            raise ProviderNonDisponibile(provider, "La versione installata di sherpa-onnx non lo include.")

    # ---- interfaccia pubblica ----

    @property
    def thread(self) -> int:
        if self.impostazioni.thread:  # scelta dell'utente: si rispetta
            return self.impostazioni.thread
        return max(1, min(self.THREAD_PREDEFINITI, os.cpu_count() or 1))  # il predefinito non supera le CPU logiche

    @property
    def caricato(self) -> bool:
        return self._caricato

    def voci(self) -> tuple[Voce, ...]:
        m = self.MODELLO
        return tuple(Voce(v.id, v.nome, v.genere, m.id, v.speaker_id, v.lingua, v.lang_espeak) for v in self._definizioni_voci())

    def _definizioni_voci(self):
        return self.MODELLO.voci

    def _voce(self, id_voce: str | None) -> Voce:
        elenco = self.voci()
        if id_voce is None:
            return elenco[0]
        for v in elenco:
            if v.id == id_voce:
                return v
        raise ImpostazioneNonValida(f"La voce «{id_voce}» non appartiene al modello «{self.MODELLO.nome}».")

    def _controlla_modello(self) -> None:
        if not self.RICHIEDE_MODELLO:
            return
        if not self.cartella_modello.is_dir():
            raise ModelloMancante(self.MODELLO.nome)
        mancanti = [f for f in self.MODELLO.file_attesi if not (self.cartella_modello / f).exists()]
        if mancanti:
            raise ModelloMancante(self.MODELLO.nome)

    def carica(self) -> None:
        if self._caricato:
            return
        self._controlla_modello()
        self._provider_disponibile(self.impostazioni.provider)
        try:
            self._carica()
        except ErroreMotore:
            raise
        except Exception as e:  # errore del motore sottostante: si dice il tipo
            raise CaricamentoFallito(self.MODELLO.nome, f"errore del motore ({type(e).__name__})") from None
        self._caricato = True

    def sintetizza(self, testo: str, voce_id: str | None = None, indice: int | None = None,
                   totale: int | None = None) -> Audio:
        """Sintetizza uno spezzone. `indice` e `totale` (1-based) servono solo ai messaggi d'errore."""
        if not self._caricato:
            raise ErroreMotore("Il motore non è caricato: chiama carica() prima di sintetizzare.")
        voce = self._voce(voce_id)
        alfanumerici = sum(1 for c in testo if c.isalnum())
        try:
            audio = self._sintetizza(testo, voce)
        except ErroreMotore:
            raise
        except Exception as e:  # errore del motore sottostante: si dice il tipo, mai il testo
            raise SintesiFallita(f"errore del motore ({type(e).__name__})", indice, totale, len(testo)) from None
        if len(audio.campioni) == 0:
            if alfanumerici:  # solo punteggiatura = nessun audio, ed è lecito
                raise SintesiFallita("il motore non ha prodotto audio", indice, totale, len(testo))
            return audio
        if alfanumerici >= CARATTERI_MINIMI_PER_CONTROLLO and audio.durata < alfanumerici * S_PER_CAR_MINIMO:
            raise SintesiFallita("l'audio è troppo breve per il testo (fonemi non riconosciuti)", indice, totale,
                                 len(testo))
        return audio

    def anteprima(self, voce_id: str | None = None) -> Audio:
        """Una frase fissa con la voce scelta, per sentirla prima di convertire."""
        return self.sintetizza(FRASE_ANTEPRIMA, voce_id)

    def chiudi(self) -> None:
        if self._caricato:
            self._chiudi()
            self._caricato = False

    def __enter__(self) -> "TtsEngine":
        self.carica()
        return self

    def __exit__(self, *exc) -> None:
        self.chiudi()
