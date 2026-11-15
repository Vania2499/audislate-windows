# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Pacchetti lingua (schema 1): validatore e caricatore. Solo dati, nessuna regola (Fase L1)."""
from .caricatore import carica_incorporato, carica_pacchetto
from .validazione import LINGUE_AMMESSE, PacchettoLingua, PacchettoLinguaError, valida_pacchetto

__all__ = ["LINGUE_AMMESSE", "PacchettoLingua", "PacchettoLinguaError", "carica_incorporato", "carica_pacchetto", "valida_pacchetto"]
