"""Pagina Dettaglio libro: intestazione e capitoli con selezione e stato. Nessun testo del libro nei messaggi."""
from __future__ import annotations

import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QObject, QSize, Qt, QThread, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QCheckBox, QFileDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QProgressBar,
                               QPushButton, QVBoxLayout, QWidget)

from audio.errori import ErroreAudio, FfmpegMancante
from engines import trova_voce
from project import Progetto
from project.azioni import comprimi_libro_azione, esporta_libro_azione, mostra_in_esplora
from project.condivisione import nome_zip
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


class _Lavoratore(QObject):
    """Esegue `lavoro(avanzamento, annulla)` in un thread. Messaggi sempre in italiano, mai testo del libro."""
    avanzato = Signal(int, int)
    finito = Signal(object)
    fallito = Signal(str)

    def __init__(self, lavoro: Callable, errore_generico: str) -> None:
        super().__init__()
        self._lavoro = lavoro
        self._errore = errore_generico
        self._stop = threading.Event()

    def ferma(self) -> None:
        self._stop.set()

    def esegui(self) -> None:
        try:
            self.finito.emit(self._lavoro(lambda a, b: self.avanzato.emit(a, b), self._stop.is_set))
        except FfmpegMancante:
            self.fallito.emit(testi.CONVERTI_MANCA_FFMPEG)
        except (ErroreAudio, ErroreProgetto) as e:
            self.fallito.emit(str(e))
        except Exception as e:  # mai il messaggio: potrebbe contenere testo del libro
            self.fallito.emit(f"{self._errore} ({type(e).__name__})")


class PaginaDettaglio(QWidget):
    indietro = Signal()
    converti_richiesto = Signal(str, list)

    def __init__(self, comprimi: Callable | None = None, esporta: Callable | None = None,
                 scegli_file: Callable[[str], str] | None = None, mostra: Callable | None = None) -> None:
        super().__init__()
        self.setObjectName("pagina")
        self._comprimi = comprimi or (lambda cartella, m4b, avanzamento, annulla: comprimi_libro_azione(
            cartella, m4b=m4b, avanzamento=avanzamento, annulla=annulla))
        self._esporta = esporta or (lambda cartella, destinazione, solo_pronti, avanzamento, annulla: esporta_libro_azione(
            cartella, destinazione, solo_pronti=solo_pronti, avanzamento=avanzamento, annulla=annulla))
        self._scegli_file = scegli_file or (lambda proposto: QFileDialog.getSaveFileName(
            self, testi.DETTAGLIO_SCEGLI_ZIP, proposto, testi.DETTAGLIO_FILTRO_ZIP)[0])
        self._mostra = mostra or mostra_in_esplora
        self._thread: QThread | None = None
        self._lavoratore: _Lavoratore | None = None
        self._operazione = ""
        self._da_mostrare: Path | None = None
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

        self.barra = QProgressBar()
        self.barra.setRange(0, 1000)
        self.barra.setTextVisible(False)
        self.barra.hide()
        v.addWidget(self.barra)
        self.esito = QLabel()
        self.esito.setObjectName("striscia")
        self.esito.setWordWrap(True)
        self.esito.hide()
        v.addWidget(self.esito)

        piede = QHBoxLayout()
        self.comprimi = QPushButton(testi.DETTAGLIO_COMPRIMI)
        self.comprimi.setObjectName("testo")
        self.m4b = QCheckBox(testi.DETTAGLIO_M4B)
        self.m4b.setToolTip(testi.DETTAGLIO_M4B_SUGGERIMENTO)
        self.esporta = QPushButton(testi.DETTAGLIO_ESPORTA)
        self.esporta.setObjectName("testo")
        self.mostra = QPushButton(testi.DETTAGLIO_MOSTRA)
        self.mostra.setObjectName("testo")
        self.mostra.hide()
        for b in (self.comprimi, self.esporta, self.mostra):
            b.setCursor(Qt.PointingHandCursor)
        piede.addWidget(self.comprimi)
        piede.addWidget(self.m4b)
        piede.addWidget(self.esporta)
        piede.addWidget(self.mostra)
        piede.addStretch(1)
        self.converti = QPushButton(testi.DETTAGLIO_CONVERTI)
        self.converti.setObjectName("principale")
        self.converti.setCursor(Qt.PointingHandCursor)
        piede.addWidget(self.converti)
        v.addLayout(piede)
        self.converti.clicked.connect(self._converti)
        self.comprimi.clicked.connect(self._comprimi_o_annulla)
        self.esporta.clicked.connect(self._esporta_o_annulla)
        self.mostra.clicked.connect(self._mostra_clic)

    def carica(self, cartella: str | Path) -> None:
        try:
            d = leggi_dettaglio(cartella)
        except ErroreProgetto as e:
            self.dettaglio = None
            self.elenco.clear()
            self.messaggio.setText(str(e))
            self.messaggio.show()
            for w in (self.comprimi, self.esporta, self.m4b):
                w.setEnabled(False)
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
        letti = sum(1 for c in d.capitoli if c.stato not in (None, "escluso"))
        self.comprimi.setVisible(not d.solo_audio)
        self.comprimi.setEnabled(d.completati > 0)
        self.m4b.setVisible(not d.solo_audio)
        self.m4b.setChecked(False)
        self.m4b.setEnabled(letti > 0 and d.completati == letti)
        self.esporta.setEnabled(d.solo_audio or d.completati > 0)
        self.mostra.hide()
        self.esito.hide()
        self.barra.hide()
        self._da_mostrare = None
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

    # ------------------------------------------------------------ compressione ed esportazione (solo da un clic)

    def _occupato(self, operazione: str) -> None:
        """Avvia lo stato «al lavoro»: spegne gli altri pulsanti, il pulsante in uso diventa «Annulla…»."""
        self._operazione = operazione
        self.esito.hide()
        self.mostra.hide()
        self.barra.setValue(0)
        self.barra.show()
        for w in (self.torna, self.converti, self.m4b, self.scorciatoie):
            w.setEnabled(False)
        (self.esporta if operazione == "comprimi" else self.comprimi).setEnabled(False)

    def _avvia(self, lavoro: Callable, errore: str) -> None:
        self._thread = QThread(self)
        self._lavoratore = _Lavoratore(lavoro, errore)
        self._lavoratore.moveToThread(self._thread)
        self._thread.started.connect(self._lavoratore.esegui)
        self._lavoratore.avanzato.connect(self._avanzato)
        self._lavoratore.finito.connect(self._finito)
        self._lavoratore.fallito.connect(self._fallito)
        self._thread.start()

    def _comprimi_o_annulla(self) -> None:
        if self._lavoratore is not None:
            self._lavoratore.ferma()
            self.comprimi.setEnabled(False)
            return
        if self.dettaglio is None:
            return
        cartella, m4b = self.dettaglio.cartella, self.m4b.isChecked()
        self._occupato("comprimi")
        self.comprimi.setText(testi.DETTAGLIO_COMPRIMI_ANNULLA)
        self._avvia(lambda avanzamento, annulla: self._comprimi(cartella, m4b, avanzamento, annulla),
                    testi.CONVERTI_COMPRESSIONE_ERRORE)

    def _esporta_o_annulla(self) -> None:
        if self._lavoratore is not None:
            self._lavoratore.ferma()
            self.esporta.setEnabled(False)
            return
        d = self.dettaglio
        if d is None:
            return
        destinazione = self._scegli_file(str(Path.home() / nome_zip(d.titolo)))
        if not destinazione:
            return
        cartella = d.cartella
        letti = sum(1 for c in d.capitoli if c.stato not in (None, "escluso"))
        solo_pronti = not d.solo_audio and d.completati < letti
        self._occupato("esporta")
        self.esporta.setText(testi.DETTAGLIO_ESPORTA_ANNULLA)
        self._avvia(lambda avanzamento, annulla: self._esporta(cartella, destinazione, solo_pronti, avanzamento, annulla),
                    testi.DETTAGLIO_ESPORTAZIONE_ERRORE)

    # Metodi dell'oggetto (non lambda): così i segnali arrivano nel thread dell'interfaccia.
    def _avanzato(self, fatti: int, totale: int) -> None:
        self.barra.setValue(round(1000 * fatti / totale) if totale else 0)

    def _finito(self, esito) -> None:
        da_mostrare: Path | None = None
        if self._operazione == "comprimi":
            if esito.annullato:
                testo = testi.CONVERTI_COMPRESSIONE_ANNULLATA
            elif esito.fatti + esito.riusati == 0:
                testo = testi.CONVERTI_COMPRESSO_NIENTE
            else:
                n = esito.fatti + esito.riusati
                testo = (testi.DETTAGLIO_COMPRESSO_M4B if esito.m4b else testi.CONVERTI_COMPRESSO).format(n=n)
                da_mostrare = esito.m4b.percorso if esito.m4b else self.dettaglio.cartella
            if esito.avvisi and not esito.annullato:
                testo = f"{testo} {' '.join(esito.avvisi)}"
        else:
            if esito.annullato or esito.esito is None:
                testo = testi.DETTAGLIO_ESPORTAZIONE_ANNULLATA
            else:
                e = esito.esito
                testo = (testi.DETTAGLIO_ESPORTATO_SALTATI.format(n=e.capitoli, saltati=len(e.saltati)) if e.saltati
                         else testi.DETTAGLIO_ESPORTATO.format(n=e.capitoli))
                da_mostrare = e.percorso
        self._concludi(testo, da_mostrare)

    def _fallito(self, messaggio: str) -> None:
        self._concludi(messaggio, None)

    def _concludi(self, testo: str, da_mostrare: Path | None) -> None:
        t = self._thread
        if t is not None:
            t.quit()
            t.wait()
        self._thread = self._lavoratore = None
        self._operazione = ""
        self.barra.hide()
        self.comprimi.setText(testi.DETTAGLIO_COMPRIMI)
        self.esporta.setText(testi.DETTAGLIO_ESPORTA)
        d = self.dettaglio
        for w in (self.torna, self.converti, self.scorciatoie):
            w.setEnabled(True)
        if d is not None:
            self.comprimi.setEnabled(d.completati > 0)
            self.esporta.setEnabled(d.solo_audio or d.completati > 0)
            letti = sum(1 for c in d.capitoli if c.stato not in (None, "escluso"))
            self.m4b.setEnabled(letti > 0 and d.completati == letti)
        self._da_mostrare = da_mostrare
        self.mostra.setVisible(da_mostrare is not None)
        self.esito.setText(testo)
        self.esito.show()

    def _mostra_clic(self) -> None:
        if self._da_mostrare is None:
            return
        try:
            self._mostra(self._da_mostrare)
        except ErroreProgetto as e:
            self.esito.setText(str(e))
            self.esito.show()

    def al_lavoro(self) -> bool:
        return self._lavoratore is not None

    def attendi_lavoro(self, timeout_ms: int = 60000) -> bool:
        """Per i test e la chiusura: True se non c'è più un lavoro in corso."""
        t = self._thread
        return t is None or t.wait(timeout_ms)

    def closeEvent(self, e) -> None:
        if self._lavoratore is not None:
            self._lavoratore.ferma()
            self.attendi_lavoro(10000)
        super().closeEvent(e)

    def selezionati(self) -> list[int]:
        """Ordine dei capitoli con la casella accesa (vuoto per i libri solo audio)."""
        return [self.elenco.item(i).data(RUOLO_ORDINE) for i in range(self.elenco.count())
                if self.elenco.item(i).checkState() == Qt.Checked]
