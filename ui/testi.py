# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Testi dell'interfaccia nella lingua scelta. Si usa sempre `testi.NOME`.

La lingua si imposta una volta all'avvio con `imposta_lingua` (cambiarla vale dal riavvio): senza chiamata, italiano.
I testi non si leggono all'importazione di un modulo, ma solo quando servono. I testi veri stanno in
ui/lingue/<codice>.py; qui restano solo le funzioni che non dipendono dalla lingua."""
import importlib

import messaggi

from .lingue import BASE, lingue_disponibili

lingua_attiva = ""


def imposta_lingua(codice: str) -> None:
    """Carica i testi della lingua. Un codice non disponibile alza ValueError (mai passare in silenzio a un'altra)."""
    global lingua_attiva
    if codice not in lingue_disponibili():
        raise ValueError(f"Lingua dell'interfaccia non disponibile: {codice!r}.")
    modulo = importlib.import_module(f"{__package__}.lingue.{codice}")
    globals().update({k: v for k, v in vars(modulo).items() if not k.startswith("_")})
    messaggi.imposta_lingua(codice)  # errori e avvisi nella stessa lingua dell'interfaccia
    lingua_attiva = codice


def dimensione_testo(byte: int) -> str:
    return f"{byte / 1_048_576:.0f} MB"


def durata_testo(secondi: float | None) -> str:
    if secondi is None:
        return ""
    s = int(round(secondi))
    h, resto = divmod(s, 3600)
    m, s = divmod(resto, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


imposta_lingua(BASE)
