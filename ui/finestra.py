# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Finestra principale: navigazione laterale (Libreria, Converti, Impostazioni) e pagine."""
from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (QButtonGroup, QFrame, QHBoxLayout, QLabel, QMainWindow, QPushButton, QStackedWidget, QVBoxLayout,
                               QWidget)

from . import testi
from .icona import icona_app, icona_nav, logo_pixmap
from .dettaglio import PaginaDettaglio
from .impostazioni import PaginaImpostazioni
from .libreria import PaginaLibreria
from .procedura_guidata import ProceduraGuidata

def pagine() -> tuple:
    """Etichetta di navigazione, titolo e testo vuoto di ogni pagina, nella lingua attiva."""
    return (
        (testi.NAV_LIBRERIA, testi.TITOLO_LIBRERIA, None),
        (testi.NAV_CONVERTI, testi.TITOLO_CONVERTI, None),
        (testi.NAV_IMPOSTAZIONI, testi.TITOLO_IMPOSTAZIONI, None),
    )


class SezioneLibreria(QStackedWidget):
    """Elenco dei libri e, dopo il doppio clic, il Dettaglio del libro."""

    converti_richiesto = Signal(str, list)  # cartella, ordini dei capitoli
    documento_richiesto = Signal(str)  # documento di testo da convertire con la procedura guidata

    def __init__(self) -> None:
        super().__init__()
        self.libreria = PaginaLibreria()
        self.dettaglio = PaginaDettaglio()
        self.addWidget(self.libreria)
        self.addWidget(self.dettaglio)
        self.libreria.libro_aperto.connect(self.apri_libro)
        self.dettaglio.indietro.connect(self.chiudi_libro)
        self.dettaglio.converti_richiesto.connect(self.converti_richiesto)
        self.libreria.documento_richiesto.connect(self.documento_richiesto)
        self.dettaglio.elimina_richiesto.connect(self.elimina_libro_aperto)

    def elimina_libro_aperto(self, cartella: str, titolo: str) -> None:
        if self.libreria.elimina_cartella(cartella, titolo):
            self.chiudi_libro()

    def apri_libro(self, cartella: str) -> None:
        self.dettaglio.carica(cartella)
        self.setCurrentWidget(self.dettaglio)

    def chiudi_libro(self) -> None:
        self.libreria.aggiorna()
        self.setCurrentWidget(self.libreria)


class FinestraPrincipale(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(testi.APP_NOME)
        self.setWindowIcon(icona_app())
        self.resize(1100, 720)
        self.setMinimumSize(760, 520)

        centro = QWidget()
        riga = QHBoxLayout(centro)
        riga.setContentsMargins(0, 0, 0, 0)
        riga.setSpacing(0)

        barra = QFrame()
        barra.setObjectName("barra")
        barra.setFixedWidth(210)
        colonna = QVBoxLayout(barra)
        colonna.setContentsMargins(12, 16, 12, 16)
        colonna.setSpacing(6)
        riga_marchio = QHBoxLayout()
        riga_marchio.setSpacing(10)
        logo = QLabel()
        logo.setPixmap(logo_pixmap(36))
        logo.setFixedSize(36, 36)
        marchio = QLabel(testi.APP_NOME)
        marchio.setObjectName("marchio")
        riga_marchio.addWidget(logo)
        riga_marchio.addWidget(marchio, 1)
        colonna.addLayout(riga_marchio)
        colonna.addSpacing(12)

        self.pagine = QStackedWidget()
        self.gruppo = QButtonGroup(self)
        self.gruppo.setExclusive(True)
        self.bottoni: list[QPushButton] = []
        for i, (nav, titolo, vuoto) in enumerate(pagine()):
            b = QPushButton(nav)
            b.setObjectName("nav")
            b.setIcon(icona_nav(("libreria", "converti", "impostazioni")[i]))
            b.setIconSize(QSize(20, 20))
            b.setCheckable(True)
            b.setFocusPolicy(Qt.TabFocus)  # il clic non lascia il focus sul pulsante
            b.setCursor(Qt.PointingHandCursor)
            self.gruppo.addButton(b, i)
            colonna.addWidget(b)
            self.bottoni.append(b)
            if i == 0:
                self.libreria = SezioneLibreria()
                self.pagine.addWidget(self.libreria)
            elif i == 1:
                self.converti = ProceduraGuidata()
                self.pagine.addWidget(self.converti)
            else:
                self.impostazioni = PaginaImpostazioni()
                self.pagine.addWidget(self.impostazioni)
        colonna.addStretch(1)
        self.gruppo.idClicked.connect(self.vai_a)
        self.libreria.converti_richiesto.connect(self._riprendi)
        self.libreria.documento_richiesto.connect(self._documento)
        self.converti.apri_libro_richiesto.connect(self._apri_libro)
        # il contatore delle quote lo scrive il lavoratore: a fine conversione (anche in errore) si rilegge
        self.converti.finita.connect(lambda _stato: self.impostazioni.aggiorna_quote())

        riga.addWidget(barra)
        riga.addWidget(self.pagine, 1)
        self.setCentralWidget(centro)
        self.pagine.setFocusPolicy(Qt.ClickFocus)
        self.pagine.setFocus()  # il focus iniziale non sta su un pulsante della navigazione
        self.vai_a(0)

    def _riprendi(self, cartella: str, capitoli: list) -> None:
        self.converti.riprendi(cartella, capitoli)  # se non parte, la procedura mostra il perché
        self.vai_a(1)

    def _documento(self, percorso: str) -> None:
        self.converti.apri_con_documento(percorso)
        self.vai_a(1)

    def _apri_libro(self, cartella: str) -> None:
        self.libreria.apri_libro(cartella)
        self.vai_a(0)

    def vai_a(self, indice: int) -> None:
        self.pagine.setCurrentIndex(indice)
        self.bottoni[indice].setChecked(True)
