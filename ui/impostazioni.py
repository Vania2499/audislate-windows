# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Pagina Impostazioni (7e-2): voce per i libri nuovi, modelli (scarico), formato audio, cartelle. Ogni modifica si salva
subito. Nessun testo del libro."""
from __future__ import annotations

import threading
from pathlib import Path
from types import SimpleNamespace
from typing import Callable

from PySide6.QtCore import QObject, Qt, QThread, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                               QProgressBar, QPushButton, QScrollArea, QVBoxLayout, QWidget)

from percorsi import file_licenze
from audio.errori import ErroreAudio
from audio.ffmpeg import FFMPEG_9_0_2, scarica_ffmpeg, trova_ffmpeg
from engines import CATALOGO
from engines.modelli import CATALOGO_ALTRE_LINGUE
from engines.errori import ErroreMotore, ScaricoAnnullato
from engines.scarico import cartella_dati, modello_presente, scarica_modello
from project import cartella_progetti
from project.azioni import mostra_in_esplora
from project import chiave_google, quote
from project.chiave_google import ErroreChiave
from project.errori import ErroreProgetto
from project.impostazioni import FORMATI, Impostazioni, leggi, salva

from . import testi
from .lingue import NOMI


class _LavoratoreScarico(QObject):
    avanzato = Signal(str, int, int)  # fase, byte fatti, byte totali
    finito = Signal()
    annullato = Signal()
    fallito = Signal(str)

    def __init__(self, lavoro: Callable) -> None:
        super().__init__()
        self._lavoro = lavoro  # lavoro(avanzamento, annulla)
        self._stop = threading.Event()

    def ferma(self) -> None:
        self._stop.set()

    def esegui(self) -> None:
        try:
            self._lavoro(lambda a: self.avanzato.emit(a.fase, a.fatti, a.totale), self._stop.is_set)
            self.finito.emit()
        except ScaricoAnnullato:
            self.annullato.emit()
        except (ErroreMotore, ErroreAudio) as e:  # messaggi in italiano, senza testo del libro
            self.fallito.emit(str(e))
        except Exception as e:
            self.fallito.emit(f"{testi.IMPOSTAZIONI_SCARICO_ERRORE} ({type(e).__name__})")


class _RigaModello(QFrame):
    def __init__(self, definizione, pagina: "PaginaImpostazioni") -> None:
        super().__init__()
        self.definizione = definizione
        self.setObjectName("riquadro")
        v = QVBoxLayout(self)
        riga = QHBoxLayout()
        self.nome = QLabel(definizione.nome)
        self.stato = QLabel()
        self.stato.setObjectName("sottotitolo")
        self.pulsante = QPushButton(testi.IMPOSTAZIONI_SCARICA)
        self.pulsante.setObjectName("testo")
        self.pulsante.setCursor(Qt.PointingHandCursor)
        self.pulsante.clicked.connect(lambda: pagina.scarica_o_annulla(definizione.id))
        riga.addWidget(self.nome, 1)
        riga.addWidget(self.stato)
        riga.addWidget(self.pulsante)
        self.barra = QProgressBar()
        self.barra.setRange(0, 1000)
        self.barra.setTextVisible(False)
        self.barra.hide()
        self.fase = QLabel()
        self.fase.setObjectName("sottotitolo")
        self.fase.hide()
        v.addLayout(riga)
        v.addWidget(self.barra)
        v.addWidget(self.fase)


class PaginaImpostazioni(QWidget):
    cambiate = Signal(object)  # Impostazioni salvate

    def __init__(self, percorso: str | Path | None = None, *, catalogo=CATALOGO, scarica: Callable = scarica_modello,
                 esplora: Callable = mostra_in_esplora, scarica_ffmpeg: Callable = scarica_ffmpeg,
                 trova_ffmpeg: Callable = trova_ffmpeg, url_scarico: Callable[[object], str | None] | None = None,
                 ha_chiave: Callable = chiave_google.ha_chiave, salva_chiave: Callable = chiave_google.salva_chiave,
                 elimina_chiave: Callable = chiave_google.elimina_chiave, leggi_uso: Callable = quote.leggi_uso,
                 conferma_chiave: Callable[[], bool] | None = None) -> None:
        super().__init__()
        self.setObjectName("pagina")
        self._percorso = Path(percorso) if percorso else None
        self._catalogo, self._scarica, self._esplora = catalogo, scarica, esplora
        self._scarica_ffmpeg, self._trova_ffmpeg = scarica_ffmpeg, trova_ffmpeg
        self._url_scarico = url_scarico or (lambda d: None)  # solo per i test (server locale)
        self._ha_chiave, self._salva_chiave, self._elimina_chiave = ha_chiave, salva_chiave, elimina_chiave
        self._leggi_uso = leggi_uso
        self._conferma_chiave = conferma_chiave or self._chiedi_conferma_chiave
        self._thread: QThread | None = None
        self._lavoratore: _LavoratoreScarico | None = None
        self._in_scarico: str | None = None

        esito = leggi(self._percorso)
        self.impostazioni = esito.impostazioni

        esterno = QVBoxLayout(self)
        esterno.setContentsMargins(32, 28, 32, 28)
        t = QLabel(testi.TITOLO_IMPOSTAZIONI)
        t.setObjectName("titolo")
        esterno.addWidget(t)
        self.messaggio = QLabel()
        self.messaggio.setObjectName("striscia")
        self.messaggio.setWordWrap(True)
        self.messaggio.setVisible(False)
        esterno.addWidget(self.messaggio)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.NoFrame)
        corpo = QWidget()
        corpo.setObjectName("pagina")
        v = QVBoxLayout(corpo)
        v.setContentsMargins(0, 0, 12, 0)
        area.setWidget(corpo)
        esterno.addWidget(area, 1)

        # Lingua (in cima, per ritrovarla anche se non si capisce la lingua attuale)
        v.addWidget(self._sezione(testi.IMPOSTAZIONI_LINGUA))
        self.lingua = QComboBox()
        self.lingua.addItem(testi.IMPOSTAZIONI_LINGUA_AUTO, "")
        for codice, nome in NOMI.items():
            self.lingua.addItem(nome, codice)
        v.addWidget(self.lingua)
        nota = QLabel(testi.IMPOSTAZIONI_LINGUA_NOTA)
        nota.setObjectName("sottotitolo")
        nota.setWordWrap(True)
        v.addWidget(nota)

        # Voce
        v.addWidget(self._sezione(testi.IMPOSTAZIONI_VOCE))
        self.voce = QComboBox()
        for m in self._catalogo:
            for voce in m.voci:
                self.voce.addItem(testi.IMPOSTAZIONI_VOCE_ETICHETTA.format(nome=voce.nome, motore=m.motore.capitalize()), voce.id)
        v.addWidget(self.voce)
        nota = QLabel(testi.IMPOSTAZIONI_VOCE_NOTA)
        nota.setObjectName("sottotitolo")
        v.addWidget(nota)

        # Modelli
        v.addWidget(self._sezione(testi.IMPOSTAZIONI_MODELLI))
        self.righe: dict[str, _RigaModello] = {}
        # il modello tedesco si scarica da qui, ma non è una voce predefinita (L6c)
        extra = CATALOGO_ALTRE_LINGUE if catalogo is CATALOGO else ()
        for m in (*self._catalogo, *extra):
            r = _RigaModello(m, self)
            self.righe[m.id] = r
            v.addWidget(r)

        # Strumenti
        v.addWidget(self._sezione(testi.IMPOSTAZIONI_STRUMENTI))
        self.riga_ffmpeg = _RigaModello(SimpleNamespace(id="ffmpeg", nome=testi.IMPOSTAZIONI_FFMPEG,
                                                        byte_archivio=FFMPEG_9_0_2.byte_archivio), self)
        v.addWidget(self.riga_ffmpeg)
        nota = QLabel(testi.IMPOSTAZIONI_FFMPEG_NOTA)
        nota.setObjectName("sottotitolo")
        v.addWidget(nota)
        self._ffmpeg_presente = False

        # Google TTS
        v.addWidget(self._sezione(testi.IMPOSTAZIONI_GOOGLE))
        self.avviso_google = QLabel(testi.IMPOSTAZIONI_GOOGLE_AVVISO)
        self.avviso_google.setObjectName("striscia")
        self.avviso_google.setWordWrap(True)
        v.addWidget(self.avviso_google)
        riga = QHBoxLayout()
        self.stato_chiave = QLabel()
        self.campo_chiave = QLineEdit()
        self.campo_chiave.setEchoMode(QLineEdit.Password)
        self.campo_chiave.setPlaceholderText(testi.IMPOSTAZIONI_GOOGLE_CHIAVE_SEGNAPOSTO)
        self.salva_chiave_btn = QPushButton(testi.IMPOSTAZIONI_GOOGLE_SALVA)
        self.elimina_chiave_btn = QPushButton(testi.IMPOSTAZIONI_GOOGLE_ELIMINA)
        for b in (self.salva_chiave_btn, self.elimina_chiave_btn):
            b.setObjectName("testo")
            b.setCursor(Qt.PointingHandCursor)
        self.salva_chiave_btn.clicked.connect(self._salva_chiave_google)
        self.campo_chiave.returnPressed.connect(self._salva_chiave_google)
        self.elimina_chiave_btn.clicked.connect(self._elimina_chiave_google)
        riga.addWidget(self.stato_chiave)
        riga.addWidget(self.campo_chiave, 1)
        riga.addWidget(self.salva_chiave_btn)
        riga.addWidget(self.elimina_chiave_btn)
        v.addLayout(riga)
        self.esito_chiave = QLabel()  # conferma accanto al campo: la striscia in alto sparisce dalla vista scorrendo
        self.esito_chiave.setObjectName("striscia")
        self.esito_chiave.setWordWrap(True)
        self.esito_chiave.setVisible(False)
        v.addWidget(self.esito_chiave)
        self.titolo_quote = QLabel()
        v.addWidget(self.titolo_quote)
        self.quote_righe: dict[str, tuple[QLabel, QProgressBar]] = {}
        for f in quote.FAMIGLIE:
            r = QHBoxLayout()
            nome, uso = QLabel(testi.IMPOSTAZIONI_GOOGLE_FAMIGLIE[f]), QLabel()
            uso.setObjectName("sottotitolo")
            barra = QProgressBar()
            barra.setRange(0, 1000)
            barra.setTextVisible(False)
            r.addWidget(nome, 1)
            r.addWidget(uso)
            v.addLayout(r)
            v.addWidget(barra)
            self.quote_righe[f] = (uso, barra)
        self.errore_quote = QLabel()
        self.errore_quote.setObjectName("striscia")
        self.errore_quote.setWordWrap(True)
        v.addWidget(self.errore_quote)
        nota = QLabel(testi.IMPOSTAZIONI_GOOGLE_QUOTE_NOTA)
        nota.setObjectName("sottotitolo")
        nota.setWordWrap(True)
        v.addWidget(nota)

        # Audio
        v.addWidget(self._sezione(testi.IMPOSTAZIONI_AUDIO))
        self.formato = QComboBox()
        for f in FORMATI:
            self.formato.addItem(testi.IMPOSTAZIONI_FORMATI[f], f)
        v.addWidget(self.formato)
        self.normalizza = QCheckBox(testi.IMPOSTAZIONI_NORMALIZZA)
        v.addWidget(self.normalizza)

        # Cartelle
        v.addWidget(self._sezione(testi.IMPOSTAZIONI_CARTELLE))
        self.cartelle: dict[str, tuple[QLabel, QPushButton, QPushButton]] = {}
        for campo, nome in (("cartella_progetti", testi.IMPOSTAZIONI_CARTELLA_PROGETTI),
                            ("cartella_modelli", testi.IMPOSTAZIONI_CARTELLA_MODELLI)):
            v.addLayout(self._riga_cartella(campo, nome))
        nota = QLabel(testi.IMPOSTAZIONI_CARTELLE_NOTA)
        nota.setObjectName("sottotitolo")
        v.addWidget(nota)

        # Licenze
        v.addWidget(self._sezione(testi.IMPOSTAZIONI_LICENZE))
        self.licenze_btn = QPushButton(testi.IMPOSTAZIONI_LICENZE_APRI)
        self.licenze_btn.setObjectName("testo")
        self.licenze_btn.setCursor(Qt.PointingHandCursor)
        self.licenze_btn.clicked.connect(self._apri_licenze)
        v.addWidget(self.licenze_btn, 0, Qt.AlignLeft)
        v.addStretch(1)

        self._controlla_ffmpeg()
        self._mostra_impostazioni()
        self._aggiorna_google()
        self.voce.currentIndexChanged.connect(lambda _: self._cambia(voce=self.voce.currentData()))
        self.lingua.currentIndexChanged.connect(lambda _: self._cambia(lingua=self.lingua.currentData()))
        self.formato.currentIndexChanged.connect(lambda _: self._cambia(formato=self.formato.currentData()))
        self.normalizza.toggled.connect(lambda c: self._cambia(normalizza=c))
        self._mostra([*esito.avvisi])

    # ------------------------------------------------------------ costruzione

    @staticmethod
    def _sezione(testo: str) -> QLabel:
        s = QLabel(testo)
        s.setObjectName("sezione")
        return s

    def _apri_licenze(self) -> None:
        percorso = file_licenze()
        if not percorso.is_file() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(percorso))):
            self._mostra([testi.IMPOSTAZIONI_LICENZE_MANCA])

    def _riga_cartella(self, campo: str, nome: str) -> QHBoxLayout:
        riga = QHBoxLayout()
        etichetta = QLabel()
        etichetta.setWordWrap(True)
        cambia = QPushButton(testi.IMPOSTAZIONI_CAMBIA)
        ripristina = QPushButton(testi.IMPOSTAZIONI_RIPRISTINA)
        mostra = QPushButton(testi.IMPOSTAZIONI_MOSTRA)
        for b in (cambia, ripristina, mostra):
            b.setObjectName("testo")
            b.setCursor(Qt.PointingHandCursor)
        cambia.clicked.connect(lambda: self._cambia_cartella(campo))
        ripristina.clicked.connect(lambda: self._cambia(**{campo: ""}))
        mostra.clicked.connect(lambda: self._mostra_cartella(campo))
        titolo = QLabel(nome)
        titolo.setFixedWidth(80)
        riga.addWidget(titolo)
        riga.addWidget(etichetta, 1)
        for b in (cambia, ripristina, mostra):
            riga.addWidget(b)
        self.cartelle[campo] = (etichetta, ripristina, mostra)
        return riga

    # ------------------------------------------------------------ impostazioni

    def radice_modelli(self) -> Path:
        return Path(self.impostazioni.cartella_modelli) if self.impostazioni.cartella_modelli else cartella_dati()

    def _cartella_effettiva(self, campo: str) -> Path:
        valore = getattr(self.impostazioni, campo)
        if valore:
            return Path(valore)
        return cartella_progetti() if campo == "cartella_progetti" else cartella_dati()

    def _mostra_impostazioni(self) -> None:
        i = self.impostazioni
        for w, valore in ((self.voce, i.voce), (self.formato, i.formato), (self.lingua, i.lingua)):
            w.blockSignals(True)
            w.setCurrentIndex(max(0, w.findData(valore)))
            w.blockSignals(False)
        self.normalizza.blockSignals(True)
        self.normalizza.setChecked(i.normalizza)
        self.normalizza.blockSignals(False)
        for campo, (etichetta, ripristina, _mostra) in self.cartelle.items():
            valore = getattr(i, campo)
            etichetta.setText(valore or testi.IMPOSTAZIONI_CARTELLA_PREDEFINITA)
            ripristina.setVisible(bool(valore))
        self._aggiorna_modelli()

    def _cambia(self, **modifiche) -> None:
        try:
            nuove = self.impostazioni.con(**modifiche)
            salva(nuove, self._percorso)
        except ErroreProgetto as e:
            self._mostra([str(e)])
            self._mostra_impostazioni()
            return
        self.impostazioni = nuove
        self._mostra([])
        self._mostra_impostazioni()
        self.cambiate.emit(nuove)

    def _scegli_cartella(self) -> str:
        return QFileDialog.getExistingDirectory(self, testi.IMPOSTAZIONI_SCEGLI_CARTELLA)

    def _cambia_cartella(self, campo: str) -> None:
        scelta = self._scegli_cartella()
        if scelta:
            self._cambia(**{campo: str(Path(scelta))})

    def _mostra_cartella(self, campo: str) -> None:
        c = self._cartella_effettiva(campo)
        try:
            c.mkdir(parents=True, exist_ok=True)
            self._esplora(c)
        except (ErroreProgetto, OSError) as e:
            self._mostra([str(e) if isinstance(e, ErroreProgetto) else testi.IMPOSTAZIONI_ERRORE_SALVATAGGIO])

    def _mostra(self, righe: list[str]) -> None:
        self.messaggio.setText("\n".join(righe))
        self.messaggio.setVisible(bool(righe))

    # ------------------------------------------------------------ Google TTS

    @staticmethod
    def _num(n: int) -> str:
        return f"{n:,}".replace(",", ".")

    def aggiorna_quote(self) -> None:
        """Rilegge chiave e contatore (anche da fuori, dopo una conversione)."""
        self._aggiorna_google()

    def _aggiorna_google(self) -> None:
        try:
            presente = bool(self._ha_chiave())
        except ErroreChiave as e:
            presente = False
            self._mostra([str(e)])
        self.stato_chiave.setText(testi.IMPOSTAZIONI_GOOGLE_CHIAVE_SALVATA if presente
                                  else testi.IMPOSTAZIONI_GOOGLE_CHIAVE_ASSENTE)
        self.stato_chiave.setObjectName("stato_ok" if presente else "stato_no")
        self.stato_chiave.style().unpolish(self.stato_chiave)
        self.stato_chiave.style().polish(self.stato_chiave)
        self.campo_chiave.setPlaceholderText(testi.IMPOSTAZIONI_GOOGLE_CHIAVE_SEGNAPOSTO_SALVATA if presente
                                             else testi.IMPOSTAZIONI_GOOGLE_CHIAVE_SEGNAPOSTO)
        self.elimina_chiave_btn.setVisible(presente)
        try:
            uso = self._leggi_uso()
        except ErroreProgetto as e:  # file rovinato: si dice, non si azzera
            self.errore_quote.setText(str(e))
            self.errore_quote.setVisible(True)
            self.titolo_quote.setText(testi.IMPOSTAZIONI_GOOGLE_QUOTE.format(mese=quote.mese_corrente()))
            for u, b in self.quote_righe.values():
                u.setText("")
                b.setValue(0)
            return
        self.errore_quote.setVisible(False)
        self.titolo_quote.setText(testi.IMPOSTAZIONI_GOOGLE_QUOTE.format(mese=uso.mese))
        for f, (u, b) in self.quote_righe.items():
            u.setText(testi.IMPOSTAZIONI_GOOGLE_USO.format(usati=self._num(uso.usati_famiglia(f)),
                                                           limite=self._num(quote.LIMITI_GRATUITI[f]),
                                                           residuo=self._num(uso.residuo(f))))
            b.setValue(round(1000 * uso.frazione_usata(f)))

    def _salva_chiave_google(self) -> None:
        try:
            self._salva_chiave(self.campo_chiave.text())
        except ErroreChiave as e:
            self._esito_chiave(str(e))
            return
        self.campo_chiave.clear()
        self._mostra([])
        self._aggiorna_google()
        self._esito_chiave(testi.IMPOSTAZIONI_GOOGLE_CHIAVE_CONFERMA)

    def _elimina_chiave_google(self) -> None:
        if not self._conferma_chiave():
            return
        try:
            self._elimina_chiave()
        except ErroreChiave as e:
            self._esito_chiave(str(e))
            return
        self._mostra([])
        self._aggiorna_google()
        self._esito_chiave(testi.IMPOSTAZIONI_GOOGLE_CHIAVE_ELIMINATA)

    def _esito_chiave(self, testo: str) -> None:
        self.esito_chiave.setText(testo)
        self.esito_chiave.setVisible(bool(testo))

    def _chiedi_conferma_chiave(self) -> bool:
        scatola = QMessageBox(QMessageBox.Question, testi.IMPOSTAZIONI_GOOGLE_ELIMINA_TITOLO,
                              testi.IMPOSTAZIONI_GOOGLE_ELIMINA_CONFERMA, parent=self)
        si, no = QPushButton(testi.IMPOSTAZIONI_GOOGLE_ELIMINA), QPushButton(testi.LIBRERIA_ELIMINA_NO)
        si.setObjectName("distruttivo")
        no.setObjectName("annulla")
        scatola.addButton(si, QMessageBox.AcceptRole)
        scatola.addButton(no, QMessageBox.RejectRole)
        scatola.setDefaultButton(no)
        scatola.exec()
        return scatola.clickedButton() is si

    # ------------------------------------------------------------ modelli

    def _aggiorna_modelli(self) -> None:
        radice = self.radice_modelli()
        for id_modello, r in self.righe.items():
            if id_modello == self._in_scarico:
                continue
            presente = modello_presente(r.definizione, radice)
            r.stato.setText(testi.IMPOSTAZIONI_MODELLO_PRESENTE if presente else testi.IMPOSTAZIONI_MODELLO_MANCA.format(
                dimensione=testi.dimensione_testo(r.definizione.byte_archivio)))
            r.pulsante.setVisible(not presente)
            r.pulsante.setText(testi.IMPOSTAZIONI_SCARICA)
            r.pulsante.setEnabled(self._in_scarico is None)
            r.barra.hide()
            r.fase.hide()
        self._aggiorna_ffmpeg()

    def _controlla_ffmpeg(self) -> None:
        """Una sola verifica (avvia ffmpeg.exe): all'apertura e dopo ogni scarico, non a ogni modifica."""
        try:
            self._trova_ffmpeg()
            self._ffmpeg_presente = True
        except (ErroreAudio, OSError):
            self._ffmpeg_presente = False

    def _aggiorna_ffmpeg(self) -> None:
        r = self.riga_ffmpeg
        if self._in_scarico == "ffmpeg":
            return
        r.stato.setText(testi.IMPOSTAZIONI_MODELLO_PRESENTE if self._ffmpeg_presente else testi.IMPOSTAZIONI_MODELLO_MANCA.format(
            dimensione=testi.dimensione_testo(r.definizione.byte_archivio)))
        r.pulsante.setVisible(not self._ffmpeg_presente)
        r.pulsante.setText(testi.IMPOSTAZIONI_SCARICA)
        r.pulsante.setEnabled(self._in_scarico is None)
        r.barra.hide()
        r.fase.hide()

    def _riga(self, id_riga: str) -> _RigaModello | None:
        return self.riga_ffmpeg if id_riga == "ffmpeg" else self.righe.get(id_riga)

    def scarica_o_annulla(self, id_modello: str) -> None:
        if self._in_scarico == id_modello and self._lavoratore is not None:
            self._lavoratore.ferma()
            return
        if self._in_scarico is not None:
            return
        r = self._riga(id_modello)
        self._in_scarico = id_modello
        self._mostra([])
        for altra in (*self.righe.values(), self.riga_ffmpeg):
            altra.pulsante.setEnabled(altra is r)
        r.pulsante.setText(testi.IMPOSTAZIONI_ANNULLA)
        r.barra.setValue(0)
        r.barra.show()
        r.fase.setText(testi.IMPOSTAZIONI_FASI["scarico"])
        r.fase.show()
        self._thread = QThread(self)
        url = self._url_scarico(r.definizione)
        if id_modello == "ffmpeg":
            def lavoro(avanzamento, annulla):
                self._scarica_ffmpeg(url=url, avanzamento=avanzamento, annulla=annulla)
        else:
            radice = self.radice_modelli()

            def lavoro(avanzamento, annulla):
                self._scarica(r.definizione, radice, url=url, avanzamento=avanzamento, annulla=annulla)
        self._lavoratore = _LavoratoreScarico(lavoro)
        self._lavoratore.moveToThread(self._thread)
        self._thread.started.connect(self._lavoratore.esegui)
        self._lavoratore.avanzato.connect(self._avanzato)
        self._lavoratore.finito.connect(self._scarico_finito)
        self._lavoratore.annullato.connect(self._scarico_annullato)
        self._lavoratore.fallito.connect(self._scarico_fallito)
        self._thread.start()

    def _avanzato(self, fase: str, fatti: int, totale: int) -> None:
        r = self._riga(self._in_scarico or "")
        if r is None:
            return
        r.fase.setText(testi.IMPOSTAZIONI_FASI.get(fase, fase))
        r.barra.setValue(round(1000 * fatti / totale) if totale else 0)

    # Metodi dell'oggetto (non lambda): così il segnale arriva nel thread dell'interfaccia.
    def _scarico_finito(self) -> None:
        self._scarico_concluso([])

    def _scarico_annullato(self) -> None:
        self._scarico_concluso([testi.IMPOSTAZIONI_SCARICO_ANNULLATO])

    def _scarico_fallito(self, messaggio: str) -> None:
        self._scarico_concluso([messaggio])

    def _scarico_concluso(self, righe: list[str]) -> None:
        self._chiudi_thread()
        if self._in_scarico == "ffmpeg":
            self._controlla_ffmpeg()
        self._in_scarico = None
        self._aggiorna_modelli()
        self._mostra(righe)

    def _chiudi_thread(self) -> None:
        t = self._thread
        if t is not None:
            t.quit()
            t.wait()
        self._thread = self._lavoratore = None

    def scarico_in_corso(self) -> bool:
        return self._in_scarico is not None

    def attendi_scarico(self, timeout_ms: int = 60000) -> bool:
        """Per i test e la chiusura: True se non c'è più uno scarico in corso."""
        t = self._thread
        return t is None or t.wait(timeout_ms)

    def closeEvent(self, e) -> None:
        if self._lavoratore is not None:
            self._lavoratore.ferma()
        self._chiudi_thread()  # il parziale resta: si riprende al prossimo scarico
        super().closeEvent(e)
