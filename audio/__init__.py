"""Fase 5: audio. Compressione dei capitoli (AAC, Opus), tag e copertina, M4B con capitoli, normalizzazione. Si appoggia a FFmpeg
(programma esterno lanciato come processo)."""
from .errori import ErroreAudio, FfmpegMancante, FfmpegNonAdatto, FfmpegNonParte
from .ffmpeg import (FFMPEG_9_0_2, DefinizioneStrumento, Ffmpeg, cartella_strumenti, scarica_ffmpeg, trova_ffmpeg,
                     verifica_ffmpeg)

__all__ = ["ErroreAudio", "FfmpegMancante", "FfmpegNonAdatto", "FfmpegNonParte", "FFMPEG_9_0_2", "DefinizioneStrumento", "Ffmpeg",
           "cartella_strumenti", "scarica_ffmpeg", "trova_ffmpeg", "verifica_ffmpeg"]
