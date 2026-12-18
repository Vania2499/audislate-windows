# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Copertina di un libro per l'interfaccia (Libreria e Dettaglio): quella del libro o, se manca, la predefinita Audislate."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QPixmap

from project.copertina_predefinita import CopertinaPredefinitaNonDisponibile, immagine_predefinita


def pixmap_copertina(copertina: Path | None, titolo: str, autore: str) -> QPixmap:
    """La copertina del libro; se manca (o non si legge) la copertina predefinita Audislate con titolo e autore, e se nemmeno
    quella si disegna un pixmap nullo."""
    pm = QPixmap(str(copertina)) if copertina else QPixmap()
    if pm.isNull():
        try:
            pm = QPixmap.fromImage(immagine_predefinita(titolo or "", autore or ""))
        except CopertinaPredefinitaNonDisponibile:
            pm = QPixmap()
    return pm
