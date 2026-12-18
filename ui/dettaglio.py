# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Pagina Dettaglio libro: intestazione e capitoli con selezione e stato. Nessun testo del libro nei messaggi."""
from __future__ import annotations

import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QObject, QSize, Qt, QThread, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QFileDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QProgressBar,
                               QPushButton, QVBoxLayout, QWidget)

from audio.errori import ErroreAudio, FfmpegMancante
from engines import trova_voce
from project import Progetto
from project.azioni import esporta_libro_azione, mostra_in_esplora, scegli_copertina_azione
from project.condivisione import nome_zip
from project.errori import ErroreProgetto

from . import tema, testi
from .copertina import pixmap_copertina
from .icona import icona_pulsante
from .testo_capitolo import apri_testo_capitolo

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

    @property
    def rimasti(self) -> int:
        """Capitoli letti non ancora completati (0 per i libri solo audio)."""
        return sum(1 for c in self.capitoli if c.stato not in (None, "escluso", "completato"))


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
    elimina_richiesto = Signal(str, str)  # cartella, titolo: conferma ed eliminazione le fa la finestra

    def __init__(self, esporta: Callable | None = None, scegli_file: Callable[[str], str] | None = None,
                 mostra: Callable | None = None, scegli_immagine: Callable[[], str] | None = None,
                 imposta_copertina: Callable[[Path, str], None] | None = None) -> None:
        super().__init__()
        self.setObjectName("pagina")
        self._scegli_immagine = scegli_immagine or (lambda: QFileDialog.getOpenFileName(
            self, testi.DETTAGLIO_COPERTINA_SCEGLI, str(Path.home()), testi.DETTAGLIO_COPERTINA_FILTRO)[0])
        self._imposta_copertina = imposta_copertina or scegli_copertina_azione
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
        self.suggerimento = QLabel(testi.TESTO_CAPITOLO_SUGGERIMENTO)
        self.suggerimento.setObjectName("sottotitolo")
        riga.addWidget(self.suggerimento)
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
        self.esporta = QPushButton(testi.DETTAGLIO_ESPORTA)
        self.esporta.setObjectName("secondario")
        self.esporta.setIcon(icona_pulsante("esporta", tema.VIOLA_CHIARO))
        self.mostra = QPushButton(testi.DETTAGLIO_MOSTRA)
        self.mostra.setObjectName("secondario")
        self.mostra.hide()
        self.scegli_copertina = QPushButton(testi.DETTAGLIO_COPERTINA)
        self.scegli_copertina.setObjectName("secondario")
        self.scegli_copertina.hide()
        self.elimina = QPushButton(testi.LIBRERIA_ELIMINA)
        self.elimina.setObjectName("distruttivo")
        self.elimina.setIcon(icona_pulsante("cestino"))
        for b in (self.esporta, self.mostra, self.scegli_copertina, self.elimina):
            b.setCursor(Qt.PointingHandCursor)
        piede.addWidget(self.esporta)
        piede.addWidget(self.scegli_copertina)
        piede.addWidget(self.mostra)
        piede.addWidget(self.elimina)
        piede.addStretch(1)
        self.converti = QPushButton(testi.DETTAGLIO_RIPRENDI)
        self.converti.setObjectName("principale")
        self.converti.setIcon(icona_pulsante("riprendi"))
        self.converti.setCursor(Qt.PointingHandCursor)
        piede.addWidget(self.converti)
        v.addLayout(piede)
        self.elenco.itemDoubleClicked.connect(self._apri_testo)
        self.converti.clicked.connect(self._converti)
        self.esporta.clicked.connect(self._esporta_o_annulla)
        self.mostra.clicked.connect(self._mostra_clic)
        self.scegli_copertina.clicked.connect(self._scegli_copertina_clic)
        self.elimina.clicked.connect(self._elimina_clic)

    def _elimina_clic(self) -> None:
        if self.dettaglio is not None:
            self.elimina_richiesto.emit(str(self.dettaglio.cartella), self.dettaglio.titolo)

    def carica(self, cartella: str | Path) -> None:
        try:
            d = leggi_dettaglio(cartella)
        except ErroreProgetto as e:
            self.dettaglio = None
            self.elenco.clear()
            self.messaggio.setText(str(e))
            self.messaggio.show()
            self.esporta.setEnabled(False)
            self.converti.setEnabled(False)
            self.elimina.setEnabled(False)
            self.scegli_copertina.hide()
            return
        self.dettaglio = d
        self.elimina.setEnabled(True)
        self.titolo.setText(d.titolo)
        self.autore.setText(d.autore)
        self.autore.setVisible(bool(d.autore))
        self.motore.setText(f"{d.motore.capitalize()} · {nome_voce(d.voce)}" if not d.solo_audio else testi.LIBRERIA_SOLO_AUDIO)
        self.riepilogo.setText(testi.capitoli_testo(len(d.capitoli)) if d.solo_audio else
                               testi.DETTAGLIO_RIEPILOGO.format(capitoli=testi.capitoli_testo(len(d.capitoli)),
                                                               completati=d.completati))
        pm = pixmap_copertina(d.copertina, d.titolo, d.autore)
        if pm.isNull():
            self.copertina.clear()
        else:
            pm = pm.scaled(COPERTINA, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            x, y = (pm.width() - COPERTINA.width()) // 2, (pm.height() - COPERTINA.height()) // 2
            self.copertina.setPixmap(pm.copy(x, y, COPERTINA.width(), COPERTINA.height()))
        self.scegli_copertina.setVisible(d.copertina is None)  # solo per i libri senza copertina
        self.messaggio.setText(testi.DETTAGLIO_SOLO_AUDIO_NOTA)
        self.messaggio.setVisible(d.solo_audio)
        self.scorciatoie.setVisible(not d.solo_audio)
        self.converti.setEnabled(True)
        self.converti.setVisible(d.rimasti > 0)  # «Riprendi» solo se restano capitoli da convertire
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

    def _apri_testo(self, voce: QListWidgetItem) -> None:
        """Doppio clic su un capitolo: ne mostra il testo; modificabile solo se è da fare o in errore."""
        if self.dettaglio is None or self.dettaglio.solo_audio:
            return
        esito = apri_testo_capitolo(self.dettaglio.cartella, voce.data(RUOLO_ORDINE), self)
        if isinstance(esito, str):
            self.messaggio.setText(esito)
            self.messaggio.show()
        elif esito.salvato:
            self.carica(self.dettaglio.cartella)  # lo stato può essere cambiato (da «in errore» a «da fare»)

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

    # ------------------------------------------------------------ esportazione (solo da un clic)

    def _occupato(self, operazione: str) -> None:
        """Avvia lo stato «al lavoro»: spegne gli altri pulsanti, il pulsante in uso diventa «Annulla…»."""
        self._operazione = operazione
        self.esito.hide()
        self.mostra.hide()
        self.barra.setValue(0)
        self.barra.show()
        for w in (self.torna, self.converti, self.scorciatoie, self.elimina):
            w.setEnabled(False)
        if operazione != "copertina":
            self.scegli_copertina.setEnabled(False)

    def _scegli_copertina_clic(self) -> None:
        if self._lavoratore is not None:
            if self._operazione == "copertina":  # secondo clic = «Annulla»
                self._lavoratore.ferma()
                self.scegli_copertina.setEnabled(False)
            return
        d = self.dettaglio
        if d is None:
            return
        immagine = self._scegli_immagine()
        if not immagine:
            return
        cartella = d.cartella
        self._occupato("copertina")
        self.esporta.setEnabled(False)
        self.scegli_copertina.setText(testi.DETTAGLIO_COPERTINA_ANNULLA)
        self.scegli_copertina.setEnabled(True)  # durante il lavoro è il pulsante «Annulla»
        self._avvia(lambda avanzamento, annulla: self._imposta_copertina(cartella, immagine, avanzamento=avanzamento,
                                                                         annulla=annulla),
                    testi.DETTAGLIO_COPERTINA_ERRORE)

    def _avvia(self, lavoro: Callable, errore: str) -> None:
        self._thread = QThread(self)
        self._lavoratore = _Lavoratore(lavoro, errore)
        self._lavoratore.moveToThread(self._thread)
        self._thread.started.connect(self._lavoratore.esegui)
        self._lavoratore.avanzato.connect(self._avanzato)
        self._lavoratore.finito.connect(self._finito)
        self._lavoratore.fallito.connect(self._fallito)
        self._thread.start()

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
        if self._operazione == "copertina":
            if esito.annullato:
                testo = testi.DETTAGLIO_COPERTINA_INTERROTTA
            elif esito.da_rifare:
                testo = testi.DETTAGLIO_COPERTINA_DA_RIFARE.format(n=esito.da_rifare)
            elif esito.aggiornati:
                testo = testi.DETTAGLIO_COPERTINA_FATTA_FILE.format(n=len(esito.aggiornati))
            else:
                testo = testi.DETTAGLIO_COPERTINA_FATTA
            self._concludi(testo, None)
            if self.dettaglio is not None:
                self.carica(self.dettaglio.cartella)  # mostra la nuova copertina e nasconde il pulsante
                self.esito.setText(testo)
                self.esito.show()
            return
        da_mostrare: Path | None = None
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
        self.barra.setRange(0, 1000)
        self.esporta.setText(testi.DETTAGLIO_ESPORTA)
        self.scegli_copertina.setText(testi.DETTAGLIO_COPERTINA)
        d = self.dettaglio
        for w in (self.torna, self.converti, self.scorciatoie, self.scegli_copertina):
            w.setEnabled(True)
        self.elimina.setEnabled(d is not None)
        if d is not None:
            self.esporta.setEnabled(d.solo_audio or d.completati > 0)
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
