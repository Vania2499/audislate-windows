"""Fase 5: audio. Compressione dei capitoli (AAC, Opus), tag e copertina, M4B con capitoli, normalizzazione. Si appoggia a FFmpeg
(programma esterno lanciato come processo)."""
from .codifica import FORMATI, Opzioni, RisultatoCodifica, comprimi_wav
from .errori import (CodificaAnnullata, CodificaFallita, ErroreAudio, FfmpegMancante, FfmpegNonAdatto, FfmpegNonParte,
                     ImpostazioneAudioNonValida, WavNonValido)
from .ffmpeg import (FFMPEG_9_0_2, DefinizioneStrumento, Ffmpeg, cartella_strumenti, scarica_ffmpeg, trova_ffmpeg,
                     verifica_ffmpeg)

__all__ = ["FORMATI", "Opzioni", "RisultatoCodifica", "comprimi_wav", "CodificaAnnullata", "CodificaFallita", "ImpostazioneAudioNonValida",
           "WavNonValido", "ErroreAudio", "FfmpegMancante", "FfmpegNonAdatto", "FfmpegNonParte", "FFMPEG_9_0_2", "DefinizioneStrumento", "Ffmpeg",
           "cartella_strumenti", "scarica_ffmpeg", "trova_ffmpeg", "verifica_ffmpeg"]
