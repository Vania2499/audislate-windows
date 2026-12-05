# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 5: audio. Compressione dei capitoli (AAC, Opus), tag e copertina, M4B con capitoli, normalizzazione. Si appoggia a FFmpeg
(programma esterno lanciato come processo)."""
from .codifica import FORMATI, Opzioni, RisultatoCodifica, comprimi_wav
from .copertina import InfoCopertina, normalizza_copertina, valida_copertina
from .copertina_file import RisultatoCopertina, riscrivi_copertina
from .m4b import CapitoloM4b, RisultatoM4b, TagLibro, crea_m4b
from .normalizzazione import EsitoNormalizzazione, Normalizzazione
from .errori import (CodificaAnnullata, CodificaFallita, CopertinaNonValida, ErroreAudio, FfmpegMancante, FfmpegNonAdatto, FfmpegNonParte,
                     ImpostazioneAudioNonValida, WavNonValido)
from .tag import Tag
from .ffmpeg import (FFMPEG_9_0_2, DefinizioneStrumento, Ffmpeg, cartella_strumenti, scarica_ffmpeg, trova_ffmpeg,
                     verifica_ffmpeg)

__all__ = ["RisultatoCopertina", "riscrivi_copertina", "EsitoNormalizzazione", "Normalizzazione",
           "CapitoloM4b", "RisultatoM4b", "TagLibro", "crea_m4b",
           "InfoCopertina", "normalizza_copertina", "valida_copertina", "CopertinaNonValida", "Tag",
           "FORMATI", "Opzioni", "RisultatoCodifica", "comprimi_wav", "CodificaAnnullata", "CodificaFallita", "ImpostazioneAudioNonValida",
           "WavNonValido", "ErroreAudio", "FfmpegMancante", "FfmpegNonAdatto", "FfmpegNonParte", "FFMPEG_9_0_2", "DefinizioneStrumento", "Ffmpeg",
           "cartella_strumenti", "scarica_ffmpeg", "trova_ffmpeg", "verifica_ffmpeg"]
