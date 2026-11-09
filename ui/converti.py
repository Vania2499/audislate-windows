"""Pagina Converti (7d-2): avanzamento della conversione in corso, Pausa/Riprendi e Annulla. Nessun testo del libro."""
from __future__ import annotations

from pathlib import Path
from typing import Callable

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QMessageBox, QProgressBar, QPushButton, QVBoxLayout, QWidget

from project import Progetto
from project.controllore import Conversione, lavoratore_vivo
from project.errori import ErroreProgetto, LavoroGiaAttivo

from . import testi
from .conversione import Avanzamento, leggi_avanzamento

INTERVALLO_MS = 1000
ESITI = {"completato": testi.CONVERTI_FINITO, "annullato": testi.CONVERTI_ANNULLATO,
         "interrotto": testi.CONVERTI_INTERROTTO}


class PaginaConverti(QWidget):
    finita = Signal(str)  # stato finale

    def __init__(self, fabbrica: Callable[[Path], Conversione] | None = None) -> None:
        super().__init__()
        self.setObjectName("pagina")
        self._fabbrica = fabbrica or (lambda cartella: Conversione(cartella))
        self.conversione: Conversione | None = None
        self.cartella: Path | None = None

        v = QVBoxLayout(self)
        v.setContentsMargins(32, 28, 32, 28)
        t = QLabel(testi.TITOLO_CONVERTI)
        t.setObjectName("titolo")
        v.addWidget(t)
        self.libro = QLabel()
        self.libro.setObjectName("sottotitolo")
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
        self.esito = QLabel()
        self.esito.setObjectName("striscia")
        self.esito.setWordWrap(True)
        riga = QHBoxLayout()
        self.pausa = QPushButton(testi.CONVERTI_PAUSA)
        self.pausa.setObjectName("principale")
        self.annulla = QPushButton(testi.CONVERTI_ANNULLA)
        self.annulla.setObjectName("testo")
        for b in (self.pausa, self.annulla):
            b.setCursor(Qt.PointingHandCursor)
            riga.addWidget(b)
        riga.addStretch(1)
        self.attivi = (self.capitolo, self.barra, self.dettaglio, self.restante, self.pausa, self.annulla)
        for w in (self.libro, self.capitolo, self.barra, self.dettaglio, self.restante):
            v.addWidget(w)
        v.addLayout(riga)
        v.addWidget(self.esito)
        v.addWidget(self.vuoto, 1)
        self.pausa.clicked.connect(self._pausa_riprendi)
        self.annulla.clicked.connect(self._annulla)

        self.timer = QTimer(self)
        self.timer.setInterval(INTERVALLO_MS)
        self.timer.timeout.connect(self.aggiorna)
        self._mostra_riposo()

    # ------------------------------------------------------------ stato della pagina

    def _mostra_riposo(self) -> None:
        for w in self.attivi:
            w.hide()
        self.libro.hide()
        self.esito.hide()
        self.vuoto.show()

    def _mostra_attivo(self) -> None:
        self.vuoto.hide()
        self.esito.hide()
        for w in self.attivi:
            w.show()
        self.libro.show()

    def _titolo_libro(self) -> str:
        try:
            with Progetto.apri(self.cartella) as p:
                return p.libro().titolo
        except (OSError, ErroreProgetto):
            return ""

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

    def _segui(self, cartella: Path, conv: Conversione | None) -> None:
        self.cartella, self.conversione = cartella, conv
        self.libro.setText(self._titolo_libro())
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
        self.pausa.setText(testi.CONVERTI_RIPRENDI if a.stato == "in_pausa" else testi.CONVERTI_PAUSA)
        self.pausa.setEnabled(self.conversione is not None)
        self.annulla.setEnabled(self.conversione is not None)

    def _finisci(self, stato: str, errore: str, a: Avanzamento | None = None) -> None:
        self.timer.stop()
        for w in (self.capitolo, self.dettaglio, self.restante, self.pausa, self.annulla, self.barra):
            w.hide()
        if stato in ESITI:
            self._mostra_esito(ESITI[stato])
        else:
            self._mostra_esito(testi.CONVERTI_ERRORE.format(motivo=errore).strip())
        if self.conversione is not None:
            self.conversione.attendi(5)
        self.conversione = None
        self.finita.emit(stato)
