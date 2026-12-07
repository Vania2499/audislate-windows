# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Pagina Converti (7d-2): avanzamento della conversione in corso, Pausa/Riprendi e Annulla. Nessun testo del libro."""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QObject, Qt, QThread, QTimer, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QMessageBox, QProgressBar, QPushButton, QVBoxLayout, QWidget

from audio.errori import ErroreAudio, FfmpegMancante
from project import Progetto
from project.azioni import comprimi_libro_azione
from project.controllore import Conversione, lavoratore_vivo
from project.errori import ErroreProgetto, LavoroGiaAttivo

from . import testi
from .icona import icona_pulsante
from .conversione import Avanzamento, leggi_avanzamento

INTERVALLO_MS = 1000


def esiti() -> dict:
    """Testo di fine lavoro per stato, nella lingua attiva."""
    return {"completato": testi.CONVERTI_FINITO, "annullato": testi.CONVERTI_ANNULLATO,
            "interrotto": testi.CONVERTI_INTERROTTO}


class _LavoratoreCompressione(QObject):
    avanzato = Signal(int, int)  # capitoli fatti, totali
    finito = Signal(object)  # EsitoCompressione
    fallito = Signal(str)

    def __init__(self, lavoro: Callable) -> None:
        super().__init__()
        self._lavoro = lavoro  # lavoro(avanzamento, annulla) -> EsitoCompressione
        self._stop = threading.Event()

    def ferma(self) -> None:
        self._stop.set()

    def esegui(self) -> None:
        try:
            self.finito.emit(self._lavoro(lambda a, b: self.avanzato.emit(a, b), self._stop.is_set))
        except FfmpegMancante:
            self.fallito.emit(testi.CONVERTI_MANCA_FFMPEG)
        except (ErroreAudio, ErroreProgetto) as e:  # messaggi in italiano, senza testo del libro
            self.fallito.emit(str(e))
        except Exception as e:  # mai il messaggio: potrebbe contenere testo del libro
            self.fallito.emit(f"{testi.CONVERTI_COMPRESSIONE_ERRORE} ({type(e).__name__})")


class PaginaConverti(QWidget):
    finita = Signal(str)  # stato finale
    apri_libro_richiesto = Signal(str)  # cartella del progetto
    compressione_conclusa = Signal()

    def __init__(self, fabbrica: Callable[[Path], Conversione] | None = None,
                 comprimi: Callable | None = None) -> None:
        super().__init__()
        self.setObjectName("pagina")
        self.compressione_automatica = False  # la procedura guidata la accende (7h-2)
        self._fabbrica = fabbrica or (lambda cartella: Conversione(cartella))
        self._comprimi = comprimi or (lambda cartella, avanzamento, annulla: comprimi_libro_azione(
            cartella, avanzamento=avanzamento, annulla=annulla))
        self._thread: QThread | None = None
        self._lavoratore: _LavoratoreCompressione | None = None
        self.conversione: Conversione | None = None
        self.cartella: Path | None = None

        v = QVBoxLayout(self)
        v.setContentsMargins(32, 28, 32, 28)
        v.setSpacing(6)
        self.libro = QLabel()
        self.libro.setObjectName("libro_titolo")
        self.libro.setWordWrap(True)
        self.autore = QLabel()
        self.autore.setObjectName("libro_autore")
        self.autore.setWordWrap(True)
        v.addWidget(self.libro)
        v.addWidget(self.autore)
        self.vuoto = QLabel(testi.CONVERTI_NIENTE)
        self.vuoto.setObjectName("vuoto")
        self.vuoto.setAlignment(Qt.AlignCenter)
        self.capitolo = QLabel()
        self.barra = QProgressBar()
        self.barra.setRange(0, 1000)
        self.barra.setTextVisible(False)
        self.dettaglio = QLabel()
        self.dettaglio.setObjectName("sottotitolo")
        self.restante = QLabel()
        self.restante.setObjectName("sottotitolo")
        self.standby = QLabel(testi.CONVERTI_STANDBY)
        self.standby.setObjectName("sottotitolo")
        self.standby.setWordWrap(True)
        self.esito = QLabel()
        self.esito.setObjectName("striscia")
        self.esito.setWordWrap(True)
        riga = QHBoxLayout()
        self.pausa = QPushButton(testi.CONVERTI_PAUSA)
        self.pausa.setObjectName("principale")
        self.pausa.setIcon(icona_pulsante("pausa"))
        self.annulla = QPushButton(testi.CONVERTI_ANNULLA)
        self.annulla.setObjectName("secondario")
        for b in (self.pausa, self.annulla):
            b.setCursor(Qt.PointingHandCursor)
            riga.addWidget(b)
        riga.addStretch(1)
        self.attivi = (self.capitolo, self.barra, self.dettaglio, self.restante, self.standby, self.pausa, self.annulla)
        for w in (self.capitolo, self.barra, self.dettaglio, self.restante, self.standby):
            v.addWidget(w)
        v.addLayout(riga)
        v.addWidget(self.esito)
        # a fine lavoro: Comprimi e Apri il libro, con la barra della compressione
        self.barra_compressione = QProgressBar()
        self.barra_compressione.setRange(0, 1000)
        self.barra_compressione.setTextVisible(False)
        v.addWidget(self.barra_compressione)
        riga_fine = QHBoxLayout()
        self.comprimi = QPushButton(testi.CONVERTI_COMPRIMI)
        self.comprimi.setObjectName("principale")
        self.apri = QPushButton(testi.CONVERTI_APRI_LIBRO)
        self.apri.setObjectName("secondario")
        for b in (self.comprimi, self.apri):
            b.setCursor(Qt.PointingHandCursor)
            riga_fine.addWidget(b)
        riga_fine.addStretch(1)
        self.fine = (self.comprimi, self.apri, self.barra_compressione)
        v.addLayout(riga_fine)
        v.addWidget(self.vuoto, 1)
        self.pausa.clicked.connect(self._pausa_riprendi)
        self.annulla.clicked.connect(self._annulla)
        self.comprimi.clicked.connect(self._comprimi_o_annulla)
        self.apri.clicked.connect(self._apri_libro)

        self.timer = QTimer(self)
        self.timer.setInterval(INTERVALLO_MS)
        self.timer.timeout.connect(self.aggiorna)
        self._mostra_riposo()

    # ------------------------------------------------------------ stato della pagina

    def _mostra_riposo(self) -> None:
        for w in self.attivi:
            w.hide()
        self.libro.hide()
        self.autore.hide()
        self.esito.hide()
        for w in self.fine:
            w.hide()
        self.vuoto.show()

    def _mostra_attivo(self) -> None:
        self.vuoto.hide()
        self.esito.hide()
        for w in self.fine:
            w.hide()
        for w in self.attivi:
            w.show()
        self.libro.show()
        self.autore.setVisible(bool(self.autore.text()))

    def _titolo_e_autore(self) -> tuple[str, str]:
        try:
            with Progetto.apri(self.cartella) as p:
                libro = p.libro()
                return libro.titolo, libro.autore
        except (OSError, ErroreProgetto):
            return "", ""

    # ------------------------------------------------------------ azioni

    def avvia(self, cartella: str | Path, capitoli: list[int]) -> bool:
        """Avvia la conversione. True se è partita (e la pagina la mostra)."""
        cartella = Path(cartella)
        conv = self._fabbrica(cartella)
        try:
            conv.avvia(list(capitoli))
        except LavoroGiaAttivo:
            self._mostra_esito(testi.CONVERTI_GIA_ATTIVA)
            return False
        except Exception as e:  # mai il messaggio: potrebbe contenere testo del libro
            self._mostra_esito(f"{testi.CONVERTI_NON_AVVIATA} ({type(e).__name__})")
            return False
        self._segui(cartella, conv)
        return True

    def riprendi_se_attiva(self, cartella: str | Path) -> bool:
        """All'apertura: se una conversione di questo progetto è viva, la mostra (senza poterla comandare)."""
        cartella = Path(cartella)
        if not lavoratore_vivo(cartella):
            return False
        self._segui(cartella, None)
        return True

    def segui(self, cartella: str | Path, conv: Conversione) -> None:
        """Mostra una conversione già avviata da chi chiama (la procedura guidata)."""
        self._segui(Path(cartella), conv)

    def _segui(self, cartella: Path, conv: Conversione | None) -> None:
        self.cartella, self.conversione = cartella, conv
        titolo, autore = self._titolo_e_autore()
        self.libro.setText(titolo)
        self.autore.setText(autore)
        self._mostra_attivo()
        self.timer.start()
        self.aggiorna()

    def _mostra_esito(self, testo: str) -> None:
        self.esito.setText(testo)
        self.esito.show()

    def _pausa_riprendi(self) -> None:
        if self.conversione is None:
            return
        (self.conversione.riprendi if self.pausa.text() == testi.CONVERTI_RIPRENDI else self.conversione.pausa)()

    def _conferma_annulla(self) -> bool:
        return QMessageBox.question(self, testi.APP_NOME, testi.CONVERTI_CONFERMA) == QMessageBox.Yes

    def _annulla(self) -> None:
        if self.conversione is None or not self._conferma_annulla():
            return
        self.annulla.setEnabled(False)
        self.conversione.annulla()
        self.aggiorna()
        self.annulla.setEnabled(True)

    # ------------------------------------------------------------ aggiornamento

    def aggiorna(self) -> None:
        if self.cartella is None:
            return
        try:
            if self.conversione is not None:
                self.conversione.controlla()
            a = leggi_avanzamento(self.cartella, self.conversione.id_lavoro if self.conversione else None)
        except (ErroreProgetto, OSError) as e:
            self._finisci("errore", str(e))
            return
        if a is None:  # nessun lavoro attivo: quello seguito senza controllore è finito
            self._finisci("interrotto", "")
        elif a.attivo:
            self._mostra_avanzamento(a)
        else:
            self._finisci(a.stato, a.errore, a)

    def _mostra_avanzamento(self, a: Avanzamento) -> None:
        self.barra.setValue(round(a.frazione * 1000))
        if a.capitolo_corrente is None:
            testo = testi.CONVERTI_IN_ATTESA
        else:
            testo = testi.CONVERTI_CAPITOLO.format(
                n=min(a.capitoli_fatti + 1, a.capitoli_totali), tot=a.capitoli_totali, titolo=a.titolo_corrente)
        if a.stato == "in_pausa":
            testo = f"{testo} · {testi.CONVERTI_IN_PAUSA}"
        self.capitolo.setText(testo)
        self.dettaglio.setText(testi.CONVERTI_CAPITOLI_FATTI.format(fatti=a.capitoli_fatti, tot=a.capitoli_totali))
        self.restante.setText(testi.CONVERTI_RESTANTE.format(tempo=a.tempo_restante) if a.tempo_restante else "")
        self.restante.setVisible(bool(a.tempo_restante))
        in_pausa = a.stato == "in_pausa"
        self.pausa.setText(testi.CONVERTI_RIPRENDI if in_pausa else testi.CONVERTI_PAUSA)
        self.pausa.setIcon(icona_pulsante("riprendi" if in_pausa else "pausa"))
        self.pausa.setEnabled(self.conversione is not None)
        self.annulla.setEnabled(self.conversione is not None)

    def _finisci(self, stato: str, errore: str, a: Avanzamento | None = None) -> None:
        self.timer.stop()
        for w in (self.capitolo, self.dettaglio, self.restante, self.pausa, self.annulla, self.barra):
            w.hide()
        if stato in esiti():
            self._mostra_esito(esiti()[stato])
        else:
            self._mostra_esito(testi.CONVERTI_ERRORE.format(motivo=errore).strip())
        if self.conversione is not None:
            self.conversione.attendi(5)
        self.conversione = None
        if self._capitoli_completati() > 0:
            self.comprimi.setText(testi.CONVERTI_COMPRIMI)
            self.comprimi.setEnabled(True)
            self.comprimi.show()
            self.apri.show()
            if stato == "completato" and self.compressione_automatica:
                self._comprimi_o_annulla()  # solo se completata: annullata o in errore non comprime
        self.finita.emit(stato)

    def _capitoli_completati(self) -> int:
        try:
            with Progetto.apri(self.cartella) as p:
                return sum(1 for c in p.capitoli() if c.stato == "completato")
        except (OSError, ErroreProgetto):
            return 0

    # ------------------------------------------------------------ compressione (solo da un clic)

    def _apri_libro(self) -> None:
        if self.cartella is not None:
            self.apri_libro_richiesto.emit(str(self.cartella))

    def _comprimi_o_annulla(self) -> None:
        if self._lavoratore is not None:
            self._lavoratore.ferma()
            self.comprimi.setEnabled(False)
            return
        if self.cartella is None:
            return
        cartella = self.cartella
        self.esito.hide()
        self.barra_compressione.setValue(0)
        self.barra_compressione.show()
        self.apri.setEnabled(False)
        self.comprimi.setText(testi.CONVERTI_COMPRIMI_ANNULLA)
        self._thread = QThread(self)
        lavoro = self._comprimi
        self._lavoratore = _LavoratoreCompressione(lambda avanzamento, annulla: lavoro(cartella, avanzamento, annulla))
        self._lavoratore.moveToThread(self._thread)
        self._thread.started.connect(self._lavoratore.esegui)
        self._lavoratore.avanzato.connect(self._compressione_avanzata)
        self._lavoratore.finito.connect(self._compressione_finita)
        self._lavoratore.fallito.connect(self._compressione_fallita)
        self._thread.start()

    # Metodi dell'oggetto (non lambda): così i segnali arrivano nel thread dell'interfaccia.
    def _compressione_avanzata(self, fatti: int, totale: int) -> None:
        self.barra_compressione.setValue(round(1000 * fatti / totale) if totale else 0)

    def _compressione_finita(self, esito) -> None:
        if esito.annullato:
            testo = testi.CONVERTI_COMPRESSIONE_ANNULLATA
        elif esito.fatti + esito.riusati == 0:
            testo = testi.CONVERTI_COMPRESSO_NIENTE
        else:
            testo = testi.CONVERTI_COMPRESSO.format(n=esito.fatti + esito.riusati)
        self._compressione_conclusa(testo)

    def _compressione_fallita(self, messaggio: str) -> None:
        self._compressione_conclusa(messaggio)

    def _compressione_conclusa(self, testo: str) -> None:
        self._chiudi_thread()
        self.barra_compressione.hide()
        self.comprimi.setText(testi.CONVERTI_COMPRIMI)
        self.comprimi.setEnabled(True)
        self.apri.setEnabled(True)
        self._mostra_esito(testo)
        self.compressione_conclusa.emit()

    def _chiudi_thread(self) -> None:
        t = self._thread
        if t is not None:
            t.quit()
            t.wait()
        self._thread = self._lavoratore = None

    def compressione_in_corso(self) -> bool:
        return self._lavoratore is not None

    def attendi_compressione(self, timeout_ms: int = 60000) -> bool:
        """Per i test e la chiusura: True se non c'è più una compressione in corso."""
        t = self._thread
        return t is None or t.wait(timeout_ms)

    def closeEvent(self, e) -> None:
        if self._lavoratore is not None:
            self._lavoratore.ferma()
        self._chiudi_thread()
        super().closeEvent(e)
