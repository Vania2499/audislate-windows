# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Motore Piper (voce Paola, italiano) con sherpa-onnx.

Parametri scelti in Fase 0 e confermati all'ascolto: modello float32 (non l'int8 di Android: circa 4 volte più
veloce), frammenti corti, noise_scale 0,5 e noise_scale_w 0,6, length_scale 1,0 (1,05 allungava l'audio solo dell'1%
senza migliorare l'ascolto), 2 thread, CPU, senza debug. Piper non è ripetibile: lo stesso testo dà audio leggermente
diverso a ogni sintesi.

sherpa-onnx si importa solo al caricamento: importare `engines` non lo richiede.
"""
from __future__ import annotations

import numpy as np

from messaggi import t
from .base import Audio, TtsEngine, Voce
from .errori import CaricamentoFallito
from .modelli import PIPER_PAOLA

NOISE_SCALE = 0.5
NOISE_SCALE_W = 0.6
LENGTH_SCALE = 1.0


class PiperEngine(TtsEngine):
    MODELLO = PIPER_PAOLA
    # Fase 3g (float32, RTF su un capitolo): 1 thread 0,118, 2 0,087, 3 0,078, 4 0,074. Con l'int8 di Fase 0 4 thread erano
    # più lenti (0,80 contro 0,40), ma l'int8 non si usa.
    PARAMETRI_AUDIO = {"noise_scale": NOISE_SCALE, "noise_scale_w": NOISE_SCALE_W, "length_scale": LENGTH_SCALE, "speed": 1.0}
    THREAD_PREDEFINITI = 4

    def _carica(self) -> None:
        import sherpa_onnx as so

        d = self.cartella_modello
        vits = so.OfflineTtsVitsModelConfig(
            model=str(d / self.MODELLO.file_modello), tokens=str(d / "tokens.txt"),
            data_dir=str(d / "espeak-ng-data"),
            noise_scale=NOISE_SCALE, noise_scale_w=NOISE_SCALE_W, length_scale=LENGTH_SCALE)
        modello = so.OfflineTtsModelConfig(vits=vits, num_threads=self.thread, debug=False,
                                           provider=self.impostazioni.provider)
        config = so.OfflineTtsConfig(model=modello)
        if not config.validate():
            raise CaricamentoFallito(self.MODELLO.nome, t("motivo_configurazione"))
        self._tts = so.OfflineTts(config)

    def _sintetizza(self, testo: str, voce: Voce) -> Audio:
        risultato = self._tts.generate(testo, sid=voce.speaker_id, speed=1.0)
        return Audio(np.asarray(risultato.samples, dtype=np.float32), int(self._tts.sample_rate))

    def _chiudi(self) -> None:
        self._tts = None
