# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Dialogo per leggere (e, se il capitolo è da fare, correggere) il testo di un capitolo. Nessun testo del libro nei
messaggi d'errore. La logica sta in `project/azioni.py` (senza Qt)."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout

from project.azioni import leggi_capitolo_azione, salva_testo_capitolo_azione
from project.errori import ErroreProgetto

from . import testi


class DialogoTestoCapitolo(QDialog):
    def __init__(self, cartella: str | Path, ordine: int, parent=None) -> None:
        super().__init__(parent)
        self._cartella = cartella
        self._ordine = ordine
        self.salvato = False
        self.setWindowTitle(testi.APP_NOME)
        self.resize(720, 560)
        self.dati = leggi_capitolo_azione(cartella, ordine)  # ErroreProgetto: la gestisce chi apre il dialogo
        v = QVBoxLayout(self)
        titolo = QLabel(self.dati.titolo)
        titolo.setObjectName("titolo")
        titolo.setWordWrap(True)
        v.addWidget(titolo)
        self.nota = QLabel(testi.TESTO_CAPITOLO_NOTA if self.dati.modificabile else self.dati.motivo)
        self.nota.setObjectName("sottotitolo")
        self.nota.setWordWrap(True)
        v.addWidget(self.nota)
        self.editor = QPlainTextEdit()
        self.editor.setPlainText(self.dati.testo)
        self.editor.setReadOnly(not self.dati.modificabile)
        v.addWidget(self.editor, 1)
        self.errore = QLabel()
        self.errore.setObjectName("striscia")
        self.errore.setWordWrap(True)
        self.errore.hide()
        v.addWidget(self.errore)
        piede = QHBoxLayout()
        self.caratteri = QLabel()
        self.caratteri.setObjectName("sottotitolo")
        piede.addWidget(self.caratteri)
        piede.addStretch(1)
        if self.dati.modificabile:
            self.chiudi = QPushButton(testi.TESTO_CAPITOLO_ANNULLA)
            self.chiudi.setObjectName("secondario")
            self.chiudi.clicked.connect(self.reject)
            self.salva = QPushButton(testi.TESTO_CAPITOLO_SALVA)
            self.salva.setObjectName("principale")
            self.salva.clicked.connect(self._salva)
            for b in (self.chiudi, self.salva):
                b.setCursor(Qt.PointingHandCursor)
                piede.addWidget(b)
        else:
            self.salva = None
            self.chiudi = QPushButton(testi.TESTO_CAPITOLO_CHIUDI)
            self.chiudi.setObjectName("principale")
            self.chiudi.setCursor(Qt.PointingHandCursor)
            self.chiudi.clicked.connect(self.accept)
            piede.addWidget(self.chiudi)
        v.addLayout(piede)
        self.editor.textChanged.connect(self._aggiorna_caratteri)
        self._aggiorna_caratteri()

    def _aggiorna_caratteri(self) -> None:
        self.caratteri.setText(testi.TESTO_CAPITOLO_CARATTERI.format(caratteri=f"{len(self.editor.toPlainText()):,}".replace(",", ".")))

    def _salva(self) -> None:
        try:
            salva_testo_capitolo_azione(self._cartella, self._ordine, self.editor.toPlainText())
        except ErroreProgetto as e:
            self.errore.setText(str(e))
            self.errore.show()
            return
        except Exception as e:  # mai il messaggio: potrebbe contenere testo del libro
            self.errore.setText(f"{testi.TESTO_CAPITOLO_NON_SALVATO} ({type(e).__name__})")
            self.errore.show()
            return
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
