"""Pagina Dettaglio libro: intestazione e capitoli con selezione e stato. Nessun testo del libro nei messaggi."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout, QWidget)

from engines import trova_voce
from project import Progetto
from project.errori import ErroreProgetto

from . import testi

COPERTINA = QSize(110, 165)
RUOLO_ORDINE = Qt.UserRole


@dataclass(frozen=True)
class RigaDettaglio:
    ordine: int
    titolo: str
    stato: str | None  # None per i libri solo audio
    durata_s: float | None


@dataclass(frozen=True)
class Dettaglio:
    cartella: Path
    titolo: str
    autore: str
    motore: str
    voce: str
    copertina: Path | None
    solo_audio: bool
    capitoli: tuple[RigaDettaglio, ...]

    @property
    def completati(self) -> int:
        return sum(1 for c in self.capitoli if c.stato == "completato")


def leggi_dettaglio(cartella: str | Path) -> Dettaglio:
    """Legge il progetto. Alza ErroreProgetto (in italiano) se non si può aprire."""
    cartella = Path(cartella)
    try:
        with Progetto.apri(cartella) as p:
            libro = p.libro()
            solo_audio = libro.origine == "importato"
            if solo_audio:
                righe = tuple(RigaDettaglio(a.ordine, a.titolo, None, a.durata_ms / 1000) for a in p.audio_importati())
            else:
                righe = tuple(RigaDettaglio(c.ordine, c.titolo, c.stato, c.durata_s) for c in p.capitoli())
            return Dettaglio(cartella, libro.titolo, libro.autore, libro.motore, libro.configurazione.voce,
                             p.copertina(), solo_audio, righe)
    except OSError as e:
        raise ErroreProgetto(testi.DETTAGLIO_ILLEGGIBILE) from e


def nome_voce(id_voce: str) -> str:
    """Nome leggibile della voce («Sara»); se non è nel catalogo, l'identificatore."""
    try:
        return trova_voce(id_voce)[1].nome
    except Exception:
        return id_voce


class PaginaDettaglio(QWidget):
    indietro = Signal()
    converti_richiesto = Signal(str, list)

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("pagina")
        self.dettaglio: Dettaglio | None = None
        v = QVBoxLayout(self)
        v.setContentsMargins(32, 28, 32, 28)

        self.torna = QPushButton(testi.DETTAGLIO_INDIETRO)
        self.torna.setObjectName("testo")
        self.torna.setCursor(Qt.PointingHandCursor)
        self.torna.clicked.connect(self.indietro)
        v.addWidget(self.torna, 0, Qt.AlignLeft)

        testa = QHBoxLayout()
        testa.setSpacing(18)
        self.copertina = QLabel()
        self.copertina.setFixedSize(COPERTINA)
        testa.addWidget(self.copertina)
        col = QVBoxLayout()
        self.titolo = QLabel()
        self.titolo.setObjectName("titolo")
        self.titolo.setWordWrap(True)
        self.autore = QLabel()
        self.autore.setObjectName("sottotitolo")
        self.motore = QLabel()
        self.motore.setObjectName("sottotitolo")
        self.riepilogo = QLabel()
        self.riepilogo.setObjectName("sottotitolo")
        for w in (self.titolo, self.autore, self.motore, self.riepilogo):
            col.addWidget(w)
        col.addStretch(1)
        testa.addLayout(col, 1)
        v.addLayout(testa)

        self.messaggio = QLabel()
        self.messaggio.setObjectName("striscia")
        self.messaggio.setWordWrap(True)
        self.messaggio.hide()
        v.addWidget(self.messaggio)

        self.scorciatoie = QWidget()
        riga = QHBoxLayout(self.scorciatoie)
        riga.setContentsMargins(0, 0, 0, 0)
        for testo, f in ((testi.DETTAGLIO_SELEZIONA_TUTTI, lambda s: True),
                         (testi.DETTAGLIO_NESSUNO, lambda s: False),
                         (testi.DETTAGLIO_SOLO_DA_FARE, lambda s: s == "da_fare")):
            b = QPushButton(testo)
            b.setObjectName("testo")
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, f=f: self._seleziona(f))
            riga.addWidget(b)
        riga.addStretch(1)
        v.addWidget(self.scorciatoie)

        self.elenco = QListWidget()
        self.elenco.setObjectName("capitoli")
        self.elenco.setSelectionMode(QListWidget.NoSelection)
        v.addWidget(self.elenco, 1)

        self.converti = QPushButton(testi.DETTAGLIO_CONVERTI)
        self.converti.setObjectName("principale")
        self.converti.setCursor(Qt.PointingHandCursor)
        self.converti.clicked.connect(self._converti)
        v.addWidget(self.converti, 0, Qt.AlignRight)

    def carica(self, cartella: str | Path) -> None:
        try:
            d = leggi_dettaglio(cartella)
        except ErroreProgetto as e:
            self.dettaglio = None
            self.elenco.clear()
            self.messaggio.setText(str(e))
            self.messaggio.show()
            return
        self.dettaglio = d
        self.titolo.setText(d.titolo)
        self.autore.setText(d.autore)
        self.autore.setVisible(bool(d.autore))
        self.motore.setText(f"{d.motore.capitalize()} · {nome_voce(d.voce)}" if not d.solo_audio else testi.LIBRERIA_SOLO_AUDIO)
        self.riepilogo.setText(testi.capitoli_testo(len(d.capitoli)) if d.solo_audio else
                               testi.DETTAGLIO_RIEPILOGO.format(capitoli=testi.capitoli_testo(len(d.capitoli)),
                                                               completati=d.completati))
        pm = QPixmap(str(d.copertina)) if d.copertina else QPixmap()
        if pm.isNull():
            self.copertina.clear()
        else:
            pm = pm.scaled(COPERTINA, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            x, y = (pm.width() - COPERTINA.width()) // 2, (pm.height() - COPERTINA.height()) // 2
            self.copertina.setPixmap(pm.copy(x, y, COPERTINA.width(), COPERTINA.height()))
        self.messaggio.setText(testi.DETTAGLIO_SOLO_AUDIO_NOTA)
        self.messaggio.setVisible(d.solo_audio)
        self.scorciatoie.setVisible(not d.solo_audio)
        self.converti.setVisible(not d.solo_audio)
        self.elenco.clear()
        for c in d.capitoli:
            parti = [c.titolo]
            if c.stato:
                parti.append(testi.STATI_CAPITOLO.get(c.stato, c.stato))
            if c.durata_s:
                parti.append(testi.durata_testo(c.durata_s))
            voce = QListWidgetItem("  ·  ".join(parti))
            voce.setData(RUOLO_ORDINE, c.ordine)
            if c.stato is not None:
                voce.setFlags(voce.flags() | Qt.ItemIsUserCheckable)
                voce.setCheckState(Qt.Checked if c.stato in ("da_fare", "errore") else Qt.Unchecked)
            self.elenco.addItem(voce)
        self.elenco.setFocus()  # il focus iniziale sta sull'elenco, non sul pulsante «←»

    def _seleziona(self, regola) -> None:
        if self.dettaglio is None:
            return
        for i, c in enumerate(self.dettaglio.capitoli):
            self.elenco.item(i).setCheckState(Qt.Checked if regola(c.stato) else Qt.Unchecked)

    def _converti(self) -> None:
        if self.dettaglio is None:
            return
        scelti = self.selezionati()
        if not scelti:
            self.messaggio.setText(testi.CONVERTI_NIENTE_DA_FARE)
            self.messaggio.show()
            return
        self.messaggio.hide()
        self.converti_richiesto.emit(str(self.dettaglio.cartella), scelti)

    def selezionati(self) -> list[int]:
        """Ordine dei capitoli con la casella accesa (vuoto per i libri solo audio)."""
        return [self.elenco.item(i).data(RUOLO_ORDINE) for i in range(self.elenco.count())
                if self.elenco.item(i).checkState() == Qt.Checked]
