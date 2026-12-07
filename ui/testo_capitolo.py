# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Dialogo per leggere (e, se il capitolo è da fare, correggere) il testo di un capitolo. Nessun testo del libro nei
messaggi d'errore. La logica sta in `project/azioni.py` (senza Qt)."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget

from project.azioni import MAX_TITOLO, leggi_capitolo_azione, salva_testo_capitolo_azione
from project.errori import ErroreProgetto

from . import testi


class PannelloTestoCapitolo(QWidget):
    """Titolo, editor, contatore e «Salva» per il testo di un capitolo. Si riempie con `carica`; senza capitolo è spento.
    Riusato dal dialogo (Dettaglio) e dal passo «Testo e capitoli» della procedura."""
    salvato = Signal(int)  # ordine del capitolo salvato

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._cartella: str | Path | None = None
        self._ordine: int | None = None
        self._originale = ""
        self._titolo_originale = ""
        self.dati = None
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        self.titolo = QLineEdit()  # il titolo del capitolo: si legge prima del testo e si può cambiare
        self.titolo.setMaxLength(MAX_TITOLO)
        self.titolo.setPlaceholderText(testi.TESTO_CAPITOLO_TITOLO)
        v.addWidget(self.titolo)
        self.nota = QLabel()
        self.nota.setObjectName("sottotitolo")
        self.nota.setWordWrap(True)
        v.addWidget(self.nota)
        self.editor = QPlainTextEdit()
        v.addWidget(self.editor, 1)
        self.errore = QLabel()
        self.errore.setObjectName("striscia")
        self.errore.setWordWrap(True)
        self.errore.hide()
        v.addWidget(self.errore)
        self.piede = QHBoxLayout()
        self.caratteri = QLabel()
        self.caratteri.setObjectName("sottotitolo")
        self.piede.addWidget(self.caratteri)
        self.piede.addStretch(1)
        self.salva = QPushButton(testi.TESTO_CAPITOLO_SALVA)
        self.salva.setObjectName("principale")
        self.salva.setCursor(Qt.PointingHandCursor)
        self.salva.clicked.connect(self.salva_testo)
        self.piede.addWidget(self.salva)
        v.addLayout(self.piede)
        self.editor.textChanged.connect(self._aggiorna_caratteri)
        self.svuota()

    @property
    def ordine(self) -> int | None:
        return self._ordine

    @property
    def modificabile(self) -> bool:
        return self.dati is not None and self.dati.modificabile

    def modificato(self) -> bool:
        """Ci sono modifiche non salvate."""
        return self.modificabile and (self.editor.toPlainText() != self._originale
                                      or self.titolo.text() != self._titolo_originale)

    def svuota(self) -> None:
        self._cartella = self._ordine = self.dati = None
        self._originale = self._titolo_originale = ""
        self.titolo.setText("")
        self.titolo.setReadOnly(True)
        self.nota.setText(testi.TESTO_CAPITOLO_NESSUNO)
        self.editor.setPlainText("")
        self.editor.setReadOnly(True)
        self.salva.setVisible(False)
        self.errore.hide()
        self._aggiorna_caratteri()

    def carica(self, cartella: str | Path, ordine: int) -> None:
        """Mostra il capitolo. ErroreProgetto (in italiano) se non si legge: chi chiama lo mostra."""
        dati = leggi_capitolo_azione(cartella, ordine)
        self._cartella, self._ordine, self.dati = cartella, ordine, dati
        self._originale = dati.testo
        self._titolo_originale = dati.titolo
        self.titolo.setText(dati.titolo)
        self.titolo.setReadOnly(not dati.modificabile)
        self.nota.setText(testi.TESTO_CAPITOLO_NOTA if dati.modificabile else dati.motivo)
        self.editor.setPlainText(dati.testo)
        self.editor.setReadOnly(not dati.modificabile)
        self.salva.setVisible(dati.modificabile)
        self.errore.hide()
        self._aggiorna_caratteri()

    def _aggiorna_caratteri(self) -> None:
        self.caratteri.setText(testi.TESTO_CAPITOLO_CARATTERI.format(caratteri=f"{len(self.editor.toPlainText()):,}".replace(",", ".")))

    def salva_testo(self) -> bool:
        if self._ordine is None or not self.modificabile:
            return False
        ordine = self._ordine
        try:
            salva_testo_capitolo_azione(self._cartella, ordine, self.editor.toPlainText(), self.titolo.text())
        except ErroreProgetto as e:
            self.errore.setText(str(e))
            self.errore.show()
            return False
        except Exception as e:  # mai il messaggio: potrebbe contenere testo del libro
            self.errore.setText(f"{testi.TESTO_CAPITOLO_NON_SALVATO} ({type(e).__name__})")
            self.errore.show()
            return False
        try:
            self.carica(self._cartella, ordine)  # il testo com'è nel progetto (paragrafi ricomposti)
        except ErroreProgetto:
            self._originale = self.editor.toPlainText()
            self._titolo_originale = self.titolo.text()
        self.salvato.emit(ordine)
        return True


class DialogoTestoCapitolo(QDialog):
    def __init__(self, cartella: str | Path, ordine: int, parent=None) -> None:
        super().__init__(parent)
        self.salvato = False
        self.setWindowTitle(testi.APP_NOME)
        self.resize(720, 560)
        v = QVBoxLayout(self)
        self.pannello = PannelloTestoCapitolo()
        self.pannello.carica(cartella, ordine)  # ErroreProgetto: la gestisce chi apre il dialogo
        v.addWidget(self.pannello)
        self.dati = self.pannello.dati
        self.editor, self.errore, self.nota = self.pannello.editor, self.pannello.errore, self.pannello.nota
        self.caratteri = self.pannello.caratteri
        if self.dati.modificabile:
            self.salva = self.pannello.salva
            self.chiudi = QPushButton(testi.TESTO_CAPITOLO_ANNULLA)
            self.chiudi.setObjectName("secondario")
            self.chiudi.clicked.connect(self.reject)
            self.pannello.piede.insertWidget(self.pannello.piede.count() - 1, self.chiudi)
        else:
            self.salva = None
            self.chiudi = QPushButton(testi.TESTO_CAPITOLO_CHIUDI)
            self.chiudi.setObjectName("principale")
            self.chiudi.clicked.connect(self.accept)
            self.pannello.piede.addWidget(self.chiudi)
        self.chiudi.setCursor(Qt.PointingHandCursor)
        self.pannello.salvato.connect(self._salvato)

    def _salva(self) -> None:
        self.pannello.salva_testo()

    def _salvato(self, _ordine: int) -> None:
        self.salvato = True
        self.accept()


def apri_testo_capitolo(cartella: str | Path, ordine: int, parent=None, *, esegui: bool = True) -> DialogoTestoCapitolo | str:
    """Apre il dialogo. Restituisce il dialogo (dopo la chiusura se `esegui`) oppure, se il testo non si legge, il messaggio
    d'errore in italiano."""
    try:
        d = DialogoTestoCapitolo(cartella, ordine, parent)
    except ErroreProgetto as e:
        return str(e)
    except Exception:
        return testi.TESTO_CAPITOLO_ILLEGGIBILE
    if esegui:
        d.exec()
    return d
