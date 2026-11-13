# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 8c: registro dell'applicazione (non del lavoratore, che scrive nel registro del progetto).

File: %LOCALAPPDATA%\\Audislate\\registri\\audislate.log, a rotazione (500 KB, 3 copie). Contiene solo conteggi, tempi e tipi di
errore: mai testo del libro né messaggi di eccezioni di terze parti (di un'eccezione si scrivono il tipo e i punti del codice).
"""
from __future__ import annotations

import logging
import logging.handlers
import os
import sys
import traceback
from pathlib import Path

from percorsi import radice_dati

NOME_LOGGER = "audislate"
NOME_FILE = "audislate.log"
DIMENSIONE_MAX = 500_000
COPIE = 3
_FORMATO = "%(asctime)s %(levelname)s %(name)s: %(message)s"


def cartella_registri() -> Path:
    """<radice dati>\\registri (%LOCALAPPDATA%\\Audislate o, se portable, `dati` accanto all'exe)."""
    return radice_dati() / "registri"


def riassunto_eccezione(tipo: type, tb) -> str:
    """Il tipo e i punti del codice, senza il messaggio."""
    punti = "; ".join(f"{Path(f.filename).name}:{f.lineno} {f.name}" for f in traceback.extract_tb(tb)[-6:])
    return f"{tipo.__name__} ({punti})"


def _hook(tipo, valore, tb) -> None:
    if issubclass(tipo, KeyboardInterrupt):
        sys.__excepthook__(tipo, valore, tb)
        return
    logging.getLogger(NOME_LOGGER).error("Errore non gestito: %s", riassunto_eccezione(tipo, tb))


def configura_registro(cartella: str | Path | None = None) -> logging.Logger:
    """Crea il gestore a rotazione (una sola volta) e installa `sys.excepthook`. Se il file non si può aprire,
    l'app parte lo stesso, senza registro."""
    logger = logging.getLogger(NOME_LOGGER)
    logger.setLevel(logging.INFO)
    if any(isinstance(h, logging.handlers.RotatingFileHandler) for h in logger.handlers):
        return logger
    try:
        dest = Path(cartella) if cartella is not None else cartella_registri()
        dest.mkdir(parents=True, exist_ok=True)
        gestore = logging.handlers.RotatingFileHandler(dest / NOME_FILE, maxBytes=DIMENSIONE_MAX, backupCount=COPIE,
                                                       encoding="utf-8")
    except (OSError, RuntimeError):
        return logger
    gestore.setFormatter(logging.Formatter(_FORMATO))
    logger.addHandler(gestore)
    sys.excepthook = _hook
    if sys.stderr is None:  # exe senza console: print e avvisi non devono far cadere l'app
        sys.stderr = open(os.devnull, "w")
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w")
    return logger


def registro() -> logging.Logger:
    return logging.getLogger(NOME_LOGGER)
