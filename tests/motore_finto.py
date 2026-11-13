# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Motore finto per i test dei motori e, più avanti, dell'interfaccia: nessun modello, nessun sherpa-onnx.

Produce audio di silenzio con una durata decisa dal test (predefinita 0,05 s per carattere, sopra la soglia di
plausibilità). Si può far fallire, o dare audio vuoto, su testi precisi.
"""
from __future__ import annotations

import numpy as np

from engines import Audio, KOKORO_MULTILINGUA, TtsEngine, Voce

FREQUENZA = 22050


def crea_cartella_modello(radice, definizione=KOKORO_MULTILINGUA):
    """Crea una cartella con i file attesi dal catalogo (vuoti): il modello 'è scaricato'."""
    cartella = radice / definizione.cartella
    cartella.mkdir(parents=True, exist_ok=True)
    for f in definizione.file_attesi:
        p = cartella / f
        if "." in f:
            p.write_bytes(b"x")
        else:
            p.mkdir(exist_ok=True)
    return cartella


class MotoreFinto(TtsEngine):
    MODELLO = KOKORO_MULTILINGUA
    THREAD_PREDEFINITI = 3

    def __init__(self, cartella_modello, impostazioni=None, s_per_car=0.05, fallisci_su=(), vuoto_su=()):
        super().__init__(cartella_modello, impostazioni)
        self.s_per_car, self.fallisci_su, self.vuoto_su = s_per_car, set(fallisci_su), set(vuoto_su)
        self.chiamate: list[tuple[str, str]] = []  # (testo, id voce)
        self.caricamenti = self.chiusure = 0

    def _carica(self):
        self.caricamenti += 1

    def _sintetizza(self, testo: str, voce: Voce) -> Audio:
        self.chiamate.append((testo, voce.id))
        if testo in self.fallisci_su:
            raise RuntimeError("guasto del motore finto con testo riservato del libro")
        if testo in self.vuoto_su:
            return Audio(np.zeros(0, dtype=np.float32), FREQUENZA)
        n = int(self.s_per_car * len(testo) * FREQUENZA)
        return Audio(np.zeros(n, dtype=np.float32), FREQUENZA)

    def _chiudi(self):
        self.chiusure += 1
