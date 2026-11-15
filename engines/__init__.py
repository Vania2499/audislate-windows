# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 3: motori vocali (Piper, Kokoro). Se uno spezzone non viene sintetizzato si solleva un errore chiaro: mai
un'altra voce al suo posto."""
from .base import Audio, Impostazioni, TtsEngine, Voce
from .errori import (CapitoloNonLetto, CaricamentoFallito, ErroreMotore, ErroreScarico, ImpostazioneNonValida, ModelloCorrotto, ModelloMancante,
                     ProviderNonDisponibile, ScaricoAnnullato, SintesiAnnullata, SintesiFallita)
from .google import GoogleEngine
from .kokoro import KokoroEngine
from .piper import PiperEngine
from .modelli import (CATALOGO, CATALOGO_ALTRE_LINGUE, KOKORO_MULTILINGUA, PIPER_PAOLA, PIPER_THORSTEN, VOCI_KOKORO_ALTRE_LINGUE,
                      DefinizioneModello, DefinizioneVoce, lingua_della_voce, trova_modello, trova_voce)

__all__ = [
    "CapitoloNonLetto", "SintesiAnnullata", "Audio", "Impostazioni", "TtsEngine", "Voce", "GoogleEngine", "KokoroEngine", "PiperEngine", "CaricamentoFallito", "ErroreMotore", "ErroreScarico", "ScaricoAnnullato", "ImpostazioneNonValida", "ModelloCorrotto",
    "ModelloMancante", "ProviderNonDisponibile", "SintesiFallita", "CATALOGO", "KOKORO_MULTILINGUA", "PIPER_PAOLA",
    "DefinizioneModello", "DefinizioneVoce", "trova_modello", "trova_voce", "lingua_della_voce", "CATALOGO_ALTRE_LINGUE",
    "PIPER_THORSTEN", "VOCI_KOKORO_ALTRE_LINGUE",
]
