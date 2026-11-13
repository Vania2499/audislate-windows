# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Errori del pacchetto audio: sempre in italiano e mai con testo del libro né percorsi personali. Un errore grezzo di FFmpeg
non si mostra mai: contiene percorsi e titoli. Lo scarico di FFmpeg usa gli errori di engines.errori (ErroreScarico,
StrumentoCorrotto, ScaricoAnnullato)."""
from __future__ import annotations


class ErroreAudio(Exception):
    """Base degli errori di audio."""


class FfmpegMancante(ErroreAudio):
    def __init__(self):
        super().__init__("FFmpeg non è stato trovato. Scaricalo dalle impostazioni oppure indica dove si trova.")


class FfmpegNonAdatto(ErroreAudio):
    def __init__(self, motivo: str):
        self.motivo = motivo
        super().__init__(f"Questo FFmpeg non va bene: {motivo}.")


class FfmpegNonParte(ErroreAudio):
    def __init__(self, motivo: str):
        super().__init__(f"FFmpeg non si avvia o non risponde ({motivo}).")


class ImpostazioneAudioNonValida(ErroreAudio):
    pass


class WavNonValido(ErroreAudio):
    def __init__(self, motivo: str):
        super().__init__(f"Il file audio del capitolo non è valido: {motivo}.")


class CodificaFallita(ErroreAudio):
    """La compressione non è riuscita. Il motivo è sempre scritto da noi: l'errore grezzo di FFmpeg contiene percorsi e titoli."""

    def __init__(self, motivo: str):
        self.motivo = motivo
        super().__init__(f"Compressione non riuscita: {motivo}.")


class CodificaAnnullata(ErroreAudio):
    def __init__(self):
        super().__init__("Compressione annullata: nessun file è stato creato.")


class CopertinaNonValida(ErroreAudio):
    def __init__(self, motivo: str):
        self.motivo = motivo
        super().__init__(f"La copertina non si può usare: {motivo}.")
