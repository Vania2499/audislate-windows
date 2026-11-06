"""Fase 3: motori vocali (Piper, Kokoro). Se uno spezzone non viene sintetizzato si solleva un errore chiaro: mai
un'altra voce al suo posto."""
from .base import Audio, Impostazioni, TtsEngine, Voce
from .errori import (ErroreMotore, ImpostazioneNonValida, ModelloCorrotto, ModelloMancante, ProviderNonDisponibile,
                     SintesiFallita)
from .modelli import CATALOGO, KOKORO_MULTILINGUA, PIPER_PAOLA, DefinizioneModello, DefinizioneVoce, trova_modello, trova_voce

__all__ = [
    "Audio", "Impostazioni", "TtsEngine", "Voce", "ErroreMotore", "ImpostazioneNonValida", "ModelloCorrotto",
    "ModelloMancante", "ProviderNonDisponibile", "SintesiFallita", "CATALOGO", "KOKORO_MULTILINGUA", "PIPER_PAOLA",
    "DefinizioneModello", "DefinizioneVoce", "trova_modello", "trova_voce",
]
