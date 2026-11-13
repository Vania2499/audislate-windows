# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 4c: alimentazione del computer e sistema tenuto sveglio durante la conversione (solo libreria standard).

A batteria Windows rallenta la CPU e i tempi raddoppiano (misurato in Fase 2g: Kokoro circa 1,2 contro 0,6 minuti di
lavoro per minuto di audio): l'interfaccia lo dice all'utente e consiglia il caricabatterie. Durante la conversione il
computer non deve andare in sospensione: un'attesa di quindici minuti conta come tempo di lavoro e rovina la stima.
"""
from __future__ import annotations

import ctypes
import sys
from typing import Callable

RETE = "rete"
BATTERIA = "batteria"
SCONOSCIUTA = "sconosciuta"

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001


class _StatoEnergia(ctypes.Structure):
    _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte),
                ("BatteryLifePercent", ctypes.c_ubyte), ("SystemStatusFlag", ctypes.c_ubyte),
                ("BatteryLifeTime", ctypes.c_ulong), ("BatteryFullLifeTime", ctypes.c_ulong)]


def alimentazione() -> str:
    """«rete» (anche un fisso senza batteria), «batteria» o «sconosciuta» (altro sistema o lettura non riuscita)."""
    if sys.platform != "win32":
        return SCONOSCIUTA
    stato = _StatoEnergia()
    try:
        if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(stato)):
            return SCONOSCIUTA
    except (AttributeError, OSError):
        return SCONOSCIUTA
    return {0: BATTERIA, 1: RETE}.get(stato.ACLineStatus, SCONOSCIUTA)


def _imposta_stato_esecuzione(flag: int) -> int:
    if sys.platform != "win32":
        return 0
    return ctypes.windll.kernel32.SetThreadExecutionState(ctypes.c_uint(flag))


class TieniSveglio:
    """Impedisce la sospensione del sistema finché è attivo. `SetThreadExecutionState` vale per il thread che lo
    chiama: attiva() e rilascia() vanno chiamati dallo stesso thread. Ripetere attiva() o rilascia() non fa danni."""

    def __init__(self, imposta: Callable[[int], int] = _imposta_stato_esecuzione):
        self._imposta = imposta
        self.attivo = False

    def attiva(self) -> None:
        if not self.attivo:
            self._imposta(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
            self.attivo = True

    def rilascia(self) -> None:
        if self.attivo:
            self._imposta(ES_CONTINUOUS)
            self.attivo = False
