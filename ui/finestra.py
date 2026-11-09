"""Finestra principale: navigazione laterale (Libreria, Converti, Impostazioni) e pagine. La Libreria è la pagina vera (7b); le altre sono ancora vuote."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QButtonGroup, QFrame, QHBoxLayout, QLabel, QMainWindow, QPushButton, QStackedWidget, QVBoxLayout,
                               QWidget)

from . import testi
from .icona import icona_app
from .converti import PaginaConverti
from .dettaglio import PaginaDettaglio
from .libreria import PaginaLibreria

PAGINE = (
    (testi.NAV_LIBRERIA, testi.TITOLO_LIBRERIA, None),
    (testi.NAV_CONVERTI, testi.TITOLO_CONVERTI, None),
    (testi.NAV_IMPOSTAZIONI, testi.TITOLO_IMPOSTAZIONI, testi.VUOTO_IMPOSTAZIONI),
)


def _pagina(titolo: str, vuoto: str) -> QWidget:
    w = QWidget()
    w.setObjectName("pagina")
    v = QVBoxLayout(w)
    v.setContentsMargins(32, 28, 32, 28)
    t = QLabel(titolo)
    t.setObjectName("titolo")
    e = QLabel(vuoto)
    e.setObjectName("vuoto")
    e.setAlignment(Qt.AlignCenter)
    v.addWidget(t)
    v.addWidget(e, 1)
    return w


class SezioneLibreria(QStackedWidget):
    """Elenco dei libri e, dopo il doppio clic, il Dettaglio del libro."""

    converti_richiesto = Signal(str, list)  # cartella, ordini dei capitoli

    def __init__(self) -> None:
        super().__init__()
        self.libreria = PaginaLibreria()
        self.dettaglio = PaginaDettaglio()
        self.addWidget(self.libreria)
        self.addWidget(self.dettaglio)
        self.libreria.libro_aperto.connect(self.apri_libro)
        self.dettaglio.indietro.connect(self.chiudi_libro)
        self.dettaglio.converti_richiesto.connect(self.converti_richiesto)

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
        marchio = QLabel(testi.APP_NOME)
        marchio.setObjectName("marchio")
        colonna.addWidget(marchio)
        colonna.addSpacing(12)

        self.pagine = QStackedWidget()
        self.gruppo = QButtonGroup(self)
        self.gruppo.setExclusive(True)
        self.bottoni: list[QPushButton] = []
        for i, (nav, titolo, vuoto) in enumerate(PAGINE):
            b = QPushButton(nav)
            b.setObjectName("nav")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            self.gruppo.addButton(b, i)
            colonna.addWidget(b)
            self.bottoni.append(b)
            if i == 0:
                self.libreria = SezioneLibreria()
                self.pagine.addWidget(self.libreria)
            elif i == 1:
                self.converti = PaginaConverti()
                self.pagine.addWidget(self.converti)
            else:
                self.pagine.addWidget(_pagina(titolo, vuoto))
        colonna.addStretch(1)
        self.gruppo.idClicked.connect(self.vai_a)
        self.libreria.converti_richiesto.connect(self._converti)

        riga.addWidget(barra)
        riga.addWidget(self.pagine, 1)
        self.setCentralWidget(centro)
        self.vai_a(0)

    def _converti(self, cartella: str, capitoli: list) -> None:
        if self.converti.avvia(cartella, capitoli):
            self.vai_a(1)

    def vai_a(self, indice: int) -> None:
        self.pagine.setCurrentIndex(indice)
        self.bottoni[indice].setChecked(True)
