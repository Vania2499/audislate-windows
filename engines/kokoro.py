# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Motore Kokoro (voci Sara e Nicola, italiano) con sherpa-onnx 1.13.8.

Configurazione come nell'app Android (LocalOnnxTtsEngine.kt) e come provata in Fase 0 e 2g: modello multilingua,
`lang="it"` (con sherpa-onnx 2.x l'italiano veniva ignorato; con 1.13.8, che include eSpeak-ng, funziona), dizionario e
lexicon inglese/cinese, 4 thread, CPU, senza debug (con il debug acceso l'RTF raddoppia).

Ripetibilità (misurata sul PC, 4 chiamate dello stesso testo, 2 istanze): ogni chiamata dà un audio leggermente diverso
(lunghezza entro lo 0,3%, circa 0,01 s su 4,5 s), perché lo stato interno avanza a ogni sintesi; la stessa sequenza di
chiamate in un'istanza nuova dà gli stessi risultati. Quindi non si può confrontare l'audio campione per campione.

Nessun troncamento osservato con testi lunghi (misurato: 0,052-0,053 s/car da 150 a 1.198 caratteri, quindi anche
oltre i circa 510 fonemi che Android indica come limite per chiamata): non è una garanzia per ogni testo.

sherpa-onnx stampa un avviso su `dict_dir` («non serve più dalla 1.12.15»): è rumore su stderr, la configurazione
funziona. sherpa-onnx si importa solo al caricamento.
"""
from __future__ import annotations

import numpy as np

from messaggi import t
from .base import Audio, TtsEngine, Voce
from .errori import CaricamentoFallito
from .modelli import KOKORO_MULTILINGUA, VOCI_KOKORO_ALTRE_LINGUE


class KokoroEngine(TtsEngine):
    MODELLO = KOKORO_MULTILINGUA
    # Fase 0: RTF 0,60 con 4 thread, 0,83 con 2, 0,97 con 1. Fase 3g: 4 0,559, 6 0,511, 8 0,480; si resta a 4 per lasciare
    # CPU a interfaccia e FFmpeg (non misurato).
    PARAMETRI_AUDIO = {"lang": "it", "speed": 1.0}
    THREAD_PREDEFINITI = 4
    LANG_PREDEFINITA = "it"

    _lang = LANG_PREDEFINITA  # `lang` di eSpeak con cui è caricato il modello: sherpa-onnx lo fissa alla creazione

    def _definizioni_voci(self):
        return (*self.MODELLO.voci, *VOCI_KOKORO_ALTRE_LINGUE)

    def _carica(self) -> None:
        self._crea(self.LANG_PREDEFINITA)

    def _crea(self, lang: str) -> None:
        import sherpa_onnx as so

        d = self.cartella_modello
        kokoro = so.OfflineTtsKokoroModelConfig(
            model=str(d / self.MODELLO.file_modello), voices=str(d / "voices.bin"), tokens=str(d / "tokens.txt"),
            data_dir=str(d / "espeak-ng-data"), dict_dir=str(d / "dict"),
            lexicon=f"{d / 'lexicon-us-en.txt'},{d / 'lexicon-zh.txt'}", lang=lang)
        modello = so.OfflineTtsModelConfig(kokoro=kokoro, num_threads=self.thread, debug=False,
                                           provider=self.impostazioni.provider)
        config = so.OfflineTtsConfig(model=modello)
        if not config.validate():
            raise CaricamentoFallito(self.MODELLO.nome, t("motivo_configurazione"))
        self._tts = so.OfflineTts(config)
        self._lang = lang

    def _sintetizza(self, testo: str, voce: Voce) -> Audio:
        if voce.lang_espeak != self._lang:  # voce di un'altra lingua: si ricrea il modello con la lingua giusta
            self._tts = None
            self._crea(voce.lang_espeak)
        risultato = self._tts.generate(testo, sid=voce.speaker_id, speed=1.0)
        return Audio(np.asarray(risultato.samples, dtype=np.float32), int(self._tts.sample_rate))

    def _chiudi(self) -> None:
        self._tts = None
