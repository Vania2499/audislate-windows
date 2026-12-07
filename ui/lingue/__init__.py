# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Lingue dell'interfaccia: un modulo per lingua in questa cartella (it, en, es, fr, de)."""
import ctypes
import sys

BASE = "it"
# Nome di ogni lingua scritto nella propria lingua. Ci sono solo le lingue con un modulo completo.
NOMI = {"it": "Italiano", "en": "English", "es": "Español", "fr": "Français", "de": "Deutsch"}


def lingue_disponibili() -> tuple[str, ...]:
    return tuple(NOMI)


def _codice_windows() -> str:
    """Prime due lettere della lingua dell'utente in Windows («it-IT» → «it»); vuoto se non si legge."""
    if sys.platform != "win32":
        return ""
    try:
        buffer = ctypes.create_unicode_buffer(85)
        if ctypes.windll.kernel32.GetUserDefaultLocaleName(buffer, len(buffer)):
            return buffer.value[:2].lower()
    except (OSError, AttributeError):
        pass
    return ""


def lingua_di_sistema() -> str:
    """La lingua di Windows se è una di quelle disponibili, altrimenti l'inglese (o l'italiano se manca)."""
    codice = _codice_windows()
    if codice in NOMI:
        return codice
    return "en" if "en" in NOMI else BASE
