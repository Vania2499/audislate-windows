# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 7e-1: impostazioni dell'utente (valori predefiniti per i libri nuovi, formato audio, cartelle). Senza Qt.

File: %LOCALAPPDATA%\\Audislate\\impostazioni.json. La voce vale solo per i libri NUOVI: quella di un libro già creato
sta nella sua Configurazione e non cambia (serve per riprendere). Valori mancanti o rovinati: tornano al predefinito e
`leggi` lo dice negli avvisi (in italiano, senza contenuto del file). Un valore non valido passato a `Impostazioni`
alza ImpostazioneProgettoNonValida."""
from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, dataclass, fields, replace
from pathlib import Path

from audio.normalizzazione import Normalizzazione
from engines.errori import ImpostazioneNonValida
from engines.modelli import trova_voce
from percorsi import radice_dati
from ui.lingue import lingua_di_sistema, lingue_disponibili  # solo elenco, senza Qt

from .compressione import OpzioniCompressione
from .db import Configurazione
from .errori import ImpostazioneProgettoNonValida

NOME_FILE = "impostazioni.json"
VOCE_PREDEFINITA = "kokoro_if_sara"
FORMATI = ("m4a", "opus")
THREAD_PREDEFINITI = 4  # per entrambi i motori (Fase 3g)


def cartella_impostazioni() -> Path:
    """La radice dei dati (%LOCALAPPDATA%\\Audislate o, se portable, `dati` accanto all'exe)."""
    return radice_dati()


def percorso_impostazioni() -> Path:
    return cartella_impostazioni() / NOME_FILE


@dataclass(frozen=True)
class Impostazioni:
    voce: str = VOCE_PREDEFINITA
    formato: str = "m4a"
    normalizza: bool = False  # bersaglio -18 LUFS quando è accesa
    cartella_progetti: str = ""  # vuoto = quella predefinita
    cartella_modelli: str = ""  # vuoto = quella predefinita
    lingua: str = ""  # lingua dell'interfaccia; vuoto = quella di Windows (vale dal prossimo avvio)

    def __post_init__(self) -> None:
        try:
            trova_voce(self.voce)
        except ImpostazioneNonValida as e:
            raise ImpostazioneProgettoNonValida(str(e)) from e
        if self.formato not in FORMATI:
            raise ImpostazioneProgettoNonValida(f"Formato audio non valido: scegli tra {', '.join(FORMATI)}.")
        if not isinstance(self.normalizza, bool):
            raise ImpostazioneProgettoNonValida("La normalizzazione deve essere accesa o spenta.")
        if not isinstance(self.lingua, str) or (self.lingua and self.lingua not in lingue_disponibili()):
            raise ImpostazioneProgettoNonValida("Lingua dell'interfaccia non disponibile.")
        for nome, valore in (("dei progetti", self.cartella_progetti), ("dei modelli", self.cartella_modelli)):
            if not isinstance(valore, str) or (valore and not Path(valore).is_absolute()):
                raise ImpostazioneProgettoNonValida(f"La cartella {nome} deve essere un percorso completo.")

    def configurazione_nuovo_libro(self) -> Configurazione:
        """Configurazione per un libro nuovo: voce scelta, 4 thread, solo CPU."""
        return Configurazione(self.voce, thread=THREAD_PREDEFINITI, provider="cpu")

    def opzioni_compressione(self) -> OpzioniCompressione:
        return OpzioniCompressione(self.formato, None, Normalizzazione() if self.normalizza else None)

    def lingua_effettiva(self) -> str:
        """La lingua scelta, o quella di Windows se non ne è stata scelta una."""
        return self.lingua or lingua_di_sistema()

    def con(self, **modifiche) -> "Impostazioni":
        return replace(self, **modifiche)


@dataclass(frozen=True)
class EsitoLettura:
    impostazioni: Impostazioni
    avvisi: tuple[str, ...] = ()


def leggi(percorso: str | Path | None = None) -> EsitoLettura:
    """Legge il file. Se non c'è: predefiniti, senza avvisi. Se è rovinato o ha valori non validi: predefiniti
    (per intero o per il solo campo) con un avviso."""
    percorso = Path(percorso) if percorso else percorso_impostazioni()
    if not percorso.exists():
        return EsitoLettura(Impostazioni())
    try:
        dati = json.loads(percorso.read_text(encoding="utf-8"))
        if not isinstance(dati, dict):
            raise ValueError
    except (OSError, ValueError):
        return EsitoLettura(Impostazioni(), ("Il file delle impostazioni non è leggibile: uso i valori predefiniti.",))
    valori: dict = {}
    avvisi: list[str] = []
    for campo in fields(Impostazioni):
        if campo.name not in dati:
            continue
        try:
            Impostazioni(**{campo.name: dati[campo.name]})
        except ImpostazioneProgettoNonValida:
            avvisi.append(f"Impostazione «{campo.name}» non valida: uso il valore predefinito.")
        else:
            valori[campo.name] = dati[campo.name]
    return EsitoLettura(Impostazioni(**valori), tuple(avvisi))


def salva(impostazioni: Impostazioni, percorso: str | Path | None = None) -> None:
    """Scrittura atomica (file temporaneo e sostituzione): un arresto a metà non rovina il file."""
    percorso = Path(percorso) if percorso else percorso_impostazioni()
    try:
        percorso.parent.mkdir(parents=True, exist_ok=True)
        fd, nome = tempfile.mkstemp(dir=percorso.parent, prefix=".impostazioni_", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(asdict(impostazioni), f, indent=2, ensure_ascii=False)
            os.replace(nome, percorso)
        except BaseException:
            Path(nome).unlink(missing_ok=True)
            raise
    except OSError as e:
        raise ImpostazioneProgettoNonValida("Non riesco a salvare le impostazioni.") from e
