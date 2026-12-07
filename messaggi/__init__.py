# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Messaggi per l'utente (errori, avvisi) nella lingua scelta. Senza Qt, usabile da ogni pacchetto.

`t("codice", nome=valore)` dà il testo nella lingua attiva (predefinita: italiano). Il testo si sceglie quando
l'errore nasce, quindi la lingua va impostata una volta all'avvio (app e processo di conversione). Un codice mancante
alza KeyError: mai un testo vuoto o in un'altra lingua al suo posto. I parametri sono solo nomi, numeri e tipi di
errore: mai testo del libro (lo controlla tests/test_messaggi.py solo nei segnaposto; la regola è nel codice che chiama).
"""
from __future__ import annotations

import importlib

BASE = "it"
LINGUE = ("it", "en", "es", "fr", "de")

lingua_attiva = BASE
_cataloghi: dict[str, dict[str, str]] = {}


def catalogo(codice: str) -> dict[str, str]:
    """Il catalogo di una lingua (caricato la prima volta)."""
    if codice not in LINGUE:
        raise ValueError(f"Lingua dei messaggi non disponibile: {codice!r}.")
    if codice not in _cataloghi:
        _cataloghi[codice] = importlib.import_module(f"{__name__}.{codice}").MESSAGGI
    return _cataloghi[codice]


def imposta_lingua(codice: str) -> None:
    global lingua_attiva
    catalogo(codice)  # alza ValueError se la lingua non c'è
    lingua_attiva = codice


def t(chiave: str, /, **parametri) -> str:
    return catalogo(lingua_attiva)[chiave].format(**parametri)
