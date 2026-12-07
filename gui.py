# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Avvio dell'interfaccia grafica."""
import sys

from PySide6.QtWidgets import QApplication

from project.impostazioni import leggi
from ui import testi
from ui.finestra import FinestraPrincipale
from ui.icona import icona_app
from ui.tema import foglio_di_stile


def crea_applicazione(argv: list[str]) -> QApplication:
    app = QApplication.instance() or QApplication(argv)
    app.setApplicationName(testi.APP_NOME)
    app.setWindowIcon(icona_app())
    app.setStyle("Fusion")  # base uniforme; i colori vengono dal foglio di stile
    app.setStyleSheet(foglio_di_stile())
    return app


def applica_lingua() -> None:
    """Imposta la lingua dell'interfaccia dalle impostazioni, una volta all'avvio (il cambio vale dal riavvio)."""
    testi.imposta_lingua(leggi().impostazioni.lingua_effettiva())


def esegui(argv: list[str] | None = None) -> int:
    applica_lingua()
    app = crea_applicazione(argv if argv is not None else sys.argv)
    finestra = FinestraPrincipale()
    finestra.show()
    return app.exec()
