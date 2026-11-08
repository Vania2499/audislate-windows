"""Pagina Libreria: griglia dei libri, importazione (trascinamento o pulsante) e «Mostra in Esplora file».
Nessun testo del libro nei messaggi o nei registri."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QObject, QSize, Qt, QThread, Signal
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (QFileDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMenu, QPushButton,
                               QStackedLayout, QVBoxLayout, QWidget)

from project import Progetto, cartella_progetti
from project.azioni import EsitoImportazione, importa_percorsi, mostra_in_esplora
from project.errori import ErroreProgetto

from . import testi

COPERTINA = QSize(132, 198)
RUOLO_CARTELLA = Qt.UserRole


@dataclass(frozen=True)
class SchedaLibro:
    cartella: Path
    titolo: str
    autore: str
    capitoli: int
    copertina: Path | None
    solo_audio: bool


def leggi_libreria(radice: str | Path | None = None) -> tuple[list[SchedaLibro], int]:
    """(schede in ordine di titolo, numero di cartelle illeggibili). Una cartella rovinata si salta, non ferma l'elenco."""
    radice = Path(radice) if radice is not None else cartella_progetti()
    schede: list[SchedaLibro] = []
    illeggibili = 0
    if not radice.is_dir():
        return schede, illeggibili
    for c in sorted(p for p in radice.iterdir() if p.is_dir()):
        try:
            with Progetto.apri(c) as p:
                libro = p.libro()
                solo_audio = libro.origine == "importato"
                n = len(p.audio_importati()) if solo_audio else len(p.capitoli())
                schede.append(SchedaLibro(c, libro.titolo, libro.autore, n, p.copertina(), solo_audio))
        except (ErroreProgetto, OSError):
            illeggibili += 1
    schede.sort(key=lambda s: s.titolo.casefold())
    return schede, illeggibili


def _icona(copertina: Path | None) -> QIcon:
    pm = QPixmap(str(copertina)) if copertina else QPixmap()
    if pm.isNull():
        vuoto = QPixmap(COPERTINA)
        vuoto.fill(Qt.GlobalColor.transparent)
        return QIcon(vuoto)
    pm = pm.scaled(COPERTINA, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)  # ritaglio centrale, come Crop
    x, y = (pm.width() - COPERTINA.width()) // 2, (pm.height() - COPERTINA.height()) // 2
    return QIcon(pm.copy(x, y, COPERTINA.width(), COPERTINA.height()))


class _LavoratoreImporto(QObject):
    finito = Signal(object)
    fallito = Signal(str)

    def __init__(self, percorsi: list[str], radice, funzione) -> None:
        super().__init__()
        self._percorsi, self._radice, self._funzione = percorsi, radice, funzione

    def esegui(self) -> None:
        try:
            self.finito.emit(self._funzione(self._percorsi, radice=self._radice))
        except ErroreProgetto as e:
            self.fallito.emit(str(e))
        except Exception as e:  # nessun testo del libro: solo il tipo
            self.fallito.emit(f"{testi.LIBRERIA_ERRORE_IMPORTAZIONE} ({type(e).__name__})")


class PaginaLibreria(QWidget):
    libro_aperto = Signal(str)  # cartella del progetto

    def __init__(self, radice: str | Path | None = None, *, importa=importa_percorsi, esplora=mostra_in_esplora) -> None:
        super().__init__()
        self.setObjectName("pagina")
        self.setAcceptDrops(True)
        self._radice, self._importa, self._esplora = radice, importa, esplora
        self._thread: QThread | None = None
        self._lavoratore: _LavoratoreImporto | None = None

        v = QVBoxLayout(self)
        v.setContentsMargins(32, 28, 32, 28)
        testa = QHBoxLayout()
        titolo = QLabel(testi.TITOLO_LIBRERIA)
        titolo.setObjectName("titolo")
        self.pulsante = QPushButton(testi.LIBRERIA_IMPORTA)
        self.pulsante.setObjectName("principale")
        self.pulsante.setCursor(Qt.PointingHandCursor)
        self.pulsante.clicked.connect(self.scegli_file)
        testa.addWidget(titolo, 1)
        testa.addWidget(self.pulsante)
        v.addLayout(testa)

        self.messaggio = QLabel()
        self.messaggio.setObjectName("striscia")
        self.messaggio.setWordWrap(True)
        self.messaggio.hide()
        v.addWidget(self.messaggio)

        self.griglia = QListWidget()
        self.griglia.setObjectName("griglia")
        self.griglia.setViewMode(QListWidget.IconMode)
        self.griglia.setResizeMode(QListWidget.Adjust)
        self.griglia.setMovement(QListWidget.Static)
        self.griglia.setIconSize(COPERTINA)
        self.griglia.setGridSize(QSize(COPERTINA.width() + 28, COPERTINA.height() + 78))
        self.griglia.setWordWrap(True)
        self.griglia.setSpacing(6)
        self.griglia.setContextMenuPolicy(Qt.CustomContextMenu)
        self.griglia.customContextMenuRequested.connect(self._menu)
        self.griglia.itemDoubleClicked.connect(lambda voce: self.libro_aperto.emit(voce.data(RUOLO_CARTELLA)))
        self.vuota = QLabel(testi.LIBRERIA_VUOTA)
        self.vuota.setObjectName("vuoto")
        self.vuota.setAlignment(Qt.AlignCenter)
        corpo = QWidget()
        self._pila = QStackedLayout(corpo)
        self._pila.addWidget(self.griglia)
        self._pila.addWidget(self.vuota)
        v.addWidget(corpo, 1)
        self.aggiorna()

    # ------------------------------------------------------------ elenco

    def aggiorna(self) -> None:
        schede, illeggibili = leggi_libreria(self._radice)
        self.griglia.clear()
        for s in schede:
            riga = testi.capitoli_testo(s.capitoli)
            if s.solo_audio:
                riga = f"{riga} · {testi.LIBRERIA_SOLO_AUDIO}"
            testo = f"{s.titolo}\n{s.autore}\n{riga}" if s.autore else f"{s.titolo}\n{riga}"
            voce = QListWidgetItem(_icona(s.copertina), testo)
            voce.setData(RUOLO_CARTELLA, str(s.cartella))
            voce.setTextAlignment(Qt.AlignHCenter | Qt.AlignTop)
            self.griglia.addItem(voce)
        self._pila.setCurrentIndex(0 if schede else 1)
        if illeggibili:
            self._mostra([testi.LIBRERIA_ILLEGGIBILI.format(n=illeggibili)])

    def _mostra(self, righe: list[str]) -> None:
        self.messaggio.setText("\n".join(righe))
        self.messaggio.setVisible(bool(righe))

    def _menu(self, pos) -> None:
        voce = self.griglia.itemAt(pos)
        if voce is None:
            return
        menu = QMenu(self)
        azione = menu.addAction(testi.LIBRERIA_MOSTRA)
        azione.triggered.connect(lambda: self.mostra_in_esplora(voce))
        menu.exec(self.griglia.viewport().mapToGlobal(pos))

    def mostra_in_esplora(self, voce: QListWidgetItem) -> None:
        try:
            self._esplora(voce.data(RUOLO_CARTELLA))
        except ErroreProgetto as e:
            self._mostra([str(e)])

    # ------------------------------------------------------------ importazione

    def scegli_file(self) -> None:
        file, _ = QFileDialog.getOpenFileNames(self, testi.LIBRERIA_SCEGLI_TITOLO, "", testi.LIBRERIA_FILTRO_FILE)
        if file:
            self.importa(file)

    def importa(self, percorsi: list[str]) -> None:
        if self._thread is not None or not percorsi:
            return
        self.pulsante.setEnabled(False)
        self._mostra([testi.LIBRERIA_IMPORTO_IN_CORSO])
        self._thread = QThread(self)
        self._lavoratore = _LavoratoreImporto(percorsi, self._radice, self._importa)
        self._lavoratore.moveToThread(self._thread)
        self._thread.started.connect(self._lavoratore.esegui)
        self._lavoratore.finito.connect(self._importazione_finita)
        self._lavoratore.fallito.connect(self._importazione_fallita)
        self._thread.start()

    def _chiudi_thread(self) -> None:
        t = self._thread
        if t is not None:
            t.quit()
            t.wait()
        self._thread = self._lavoratore = None
        self.pulsante.setEnabled(True)

    def _importazione_fallita(self, messaggio: str) -> None:
        self._chiudi_thread()
        self._mostra([messaggio])

    def _importazione_finita(self, esito: EsitoImportazione) -> None:
        self._chiudi_thread()
        self.aggiorna()
        righe: list[str] = []
        if esito.importati:
            righe.append(testi.LIBRERIA_ESITO_IMPORTATI.format(n=len(esito.importati)))
        for f in esito.falliti:
            righe.append(testi.LIBRERIA_ESITO_FALLITI.format(nome=f.sorgente, motivo=f.messaggio))
        for i in esito.importati:
            righe += [testi.LIBRERIA_ESITO_AVVISO.format(titolo=i.titolo, avviso=a) for a in i.avvisi]
        if esito.annullato:
            righe.append(testi.LIBRERIA_ESITO_ANNULLATO)
        self._mostra(righe)

    # ------------------------------------------------------------ trascinamento

    def dragEnterEvent(self, e) -> None:
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e) -> None:
        percorsi = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if percorsi:
            e.acceptProposedAction()
            self.importa(percorsi)

    def closeEvent(self, e) -> None:
        self._chiudi_thread()
        super().closeEvent(e)
