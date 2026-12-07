# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Procedura guidata (7h-2): Voce → Documento → Testo e capitoli → Conversione. Un'azione sola per passo; nessun testo del
libro nei messaggi. La logica sta in `project/procedura.py` (senza Qt)."""
from __future__ import annotations

from pathlib import Path
from typing import Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                               QMessageBox, QPushButton, QRadioButton, QScrollArea, QSplitter, QStackedWidget, QVBoxLayout,
                               QWidget)

from audio.errori import FfmpegMancante
from engines.modelli import CATALOGO, VOCI_ALTRE_LINGUE, VOCI_GOOGLE
from engines.scarico import modello_presente
from project.errori import ErroreProgetto, LavoroGiaAttivo
from project.impostazioni import leggi as leggi_impostazioni
from project.procedura import Procedura

from . import tema, testi
from .icona import icona_pulsante
from .converti import PaginaConverti
from .testo_capitolo import PannelloTestoCapitolo

RUOLO_ORDINE = Qt.UserRole
RUOLO_TITOLO = Qt.UserRole + 1


def _riquadro() -> QFrame:
    """Contenitore di un passo: interno nero con anello viola di 2 px (come l'Android)."""
    f = QFrame()
    f.setObjectName("riquadro_viola")
    return f


def _num(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def _procedura_dalle_impostazioni() -> Procedura:
    i = leggi_impostazioni().impostazioni
    return Procedura(radice=i.cartella_progetti or None, modelli=i.cartella_modelli or None)


class ProceduraGuidata(QWidget):
    finita = Signal(str)  # stato finale della conversione
    apri_libro_richiesto = Signal(str)

    def __init__(self, nuova_procedura: Callable[[], Procedura] | None = None, *, converti: PaginaConverti | None = None,
                 scegli_file: Callable[[], str] | None = None) -> None:
        super().__init__()
        self.setObjectName("pagina")
        self.setAcceptDrops(True)
        self._nuova = nuova_procedura or _procedura_dalle_impostazioni
        self._scegli_file = scegli_file or self._dialogo_file
        self.procedura = self._nuova()
        self.documento: str | None = None  # percorso scelto al passo 2
        self._aperto: str | None = None  # documento da cui esiste già il progetto

        v = QVBoxLayout(self)
        v.setContentsMargins(32, 28, 32, 28)
        v.setSpacing(10)
        t = QLabel(testi.TITOLO_CONVERTI)
        t.setObjectName("titolo")
        v.addWidget(t)
        riga_passi = QHBoxLayout()
        self.etichette: list[QLabel] = []
        for nome in testi.PASSI:
            e = QLabel(nome)
            e.setObjectName("passo")
            riga_passi.addWidget(e)
            self.etichette.append(e)
        riga_passi.addStretch(1)
        v.addLayout(riga_passi)
        self.errore = QLabel()
        self.errore.setObjectName("striscia")
        self.errore.setWordWrap(True)
        self.errore.hide()
        v.addWidget(self.errore)
        self.passi = QStackedWidget()
        v.addWidget(self.passi, 1)

        # 1. Voce
        p1 = _riquadro()
        l1 = QVBoxLayout(p1)
        l1.setContentsMargins(18, 16, 18, 16)
        l1.addWidget(QLabel(testi.PASSO_VOCE_NOTA))
        # le voci stanno in un'area scorrevole: con le voci Google sono tante e il riquadro le schiacciava
        self.area_voci = QScrollArea()
        self.area_voci.setWidgetResizable(True)
        self.area_voci.setFrameShape(QFrame.NoFrame)
        corpo_voci = QWidget()
        corpo_voci.setObjectName("pagina")
        lv = QVBoxLayout(corpo_voci)
        lv.setContentsMargins(0, 0, 8, 0)
        self.area_voci.setWidget(corpo_voci)
        l1.addWidget(self.area_voci, 1)
        self.gruppo_voci = QButtonGroup(self)
        self.voci: dict[str, QRadioButton] = {}
        for m in CATALOGO:
            for voce in m.voci:
                r = QRadioButton()
                r.setObjectName("voce")
                r.setProperty("etichetta", testi.IMPOSTAZIONI_VOCE_ETICHETTA.format(nome=voce.nome, motore=m.motore.capitalize()))
                self.gruppo_voci.addButton(r)
                self.voci[voce.id] = r
                lv.addWidget(r)
        # voci di altre lingue (L6c): sotto quelle italiane, con la lingua nell'etichetta
        self.voci_altre: list[tuple[object, QRadioButton]] = []
        for m, voce in VOCI_ALTRE_LINGUE:
            r = QRadioButton()
            r.setObjectName("voce")
            r.setProperty("etichetta", testi.PASSO_VOCE_ETICHETTA_LINGUA.format(
                nome=voce.nome, motore=m.motore.capitalize(), lingua=testi.NOMI_LINGUA[voce.lingua]))
            self.gruppo_voci.addButton(r)
            self.voci[voce.id] = r
            self.voci_altre.append((m, r))
            lv.addWidget(r)
        # voci Google: visibili solo con la chiave salvata (decisione del 2026-11-10)
        self.voci_google: list[QRadioButton] = []
        for voce in VOCI_GOOGLE:
            r = QRadioButton()
            r.setObjectName("voce")
            r.setProperty("etichetta", testi.IMPOSTAZIONI_VOCE_ETICHETTA.format(nome=voce.nome, motore="Google"))
            r.setText(r.property("etichetta"))
            self.gruppo_voci.addButton(r)
            self.voci[voce.id] = r
            self.voci_google.append(r)
            lv.addWidget(r)
        self.avviso_google = QLabel(testi.PASSO_VOCE_GOOGLE_AVVISO)
        self.avviso_google.setWordWrap(True)
        lv.addWidget(self.avviso_google)
        self.avviso_lingua = QLabel()
        self.avviso_lingua.setWordWrap(True)
        self.avviso_lingua.setVisible(False)
        lv.addWidget(self.avviso_lingua)
        lv.addStretch(1)
        self.passi.addWidget(p1)

        # 2. Documento
        p2 = _riquadro()
        l2 = QVBoxLayout(p2)
        l2.setContentsMargins(18, 16, 18, 16)
        nota = QLabel(testi.PASSO_DOCUMENTO_NOTA)
        nota.setWordWrap(True)
        l2.addWidget(nota)
        self.scegli = QPushButton(testi.PASSO_DOCUMENTO_SCEGLI)
        self.scegli.setObjectName("principale")
        self.scegli.setCursor(Qt.PointingHandCursor)
        self.nome_documento = QLabel(testi.PASSO_DOCUMENTO_NESSUNO)
        self.nome_documento.setObjectName("sottotitolo")
        self.m4b = QCheckBox(testi.PASSO_M4B)
        for w in (self.scegli, self.nome_documento, self.m4b):
            l2.addWidget(w)
        l2.addStretch(1)
        self.passi.addWidget(p2)

        # 3. Testo e capitoli
        p3 = _riquadro()
        l3 = QVBoxLayout(p3)
        l3.setContentsMargins(18, 16, 18, 16)
        nota = QLabel(testi.PASSO_CAPITOLI_NOTA)
        nota.setWordWrap(True)
        l3.addWidget(nota)
        riga_sel = QHBoxLayout()
        self.tutti = QPushButton(testi.DETTAGLIO_SELEZIONA_TUTTI)
        self.nessuno = QPushButton(testi.DETTAGLIO_NESSUNO)
        for b in (self.tutti, self.nessuno):
            b.setObjectName("testo")
            b.setCursor(Qt.PointingHandCursor)
            riga_sel.addWidget(b)
        riga_sel.addStretch(1)
        l3.addLayout(riga_sel)
        # elenco a sinistra, testo del capitolo scelto a destra (modificabile)
        self.divisore = QSplitter(Qt.Horizontal)
        self.divisore.setChildrenCollapsible(False)
        self.elenco = QListWidget()
        self.elenco.setSelectionMode(QListWidget.SingleSelection)
        self.pannello = PannelloTestoCapitolo()
        self.divisore.addWidget(self.elenco)
        self.divisore.addWidget(self.pannello)
        self.divisore.setStretchFactor(0, 2)
        self.divisore.setStretchFactor(1, 3)
        l3.addWidget(self.divisore, 1)
        self.quota = QLabel()
        self.quota.setWordWrap(True)
        self.quota.hide()
        l3.addWidget(self.quota)
        self.passi.addWidget(p3)

        # 4. Conversione (avanzamento e compressione automatica)
        self.converti = converti or PaginaConverti()
        self.converti.compressione_automatica = True
        self.converti._comprimi = self._comprimi
        self.passi.addWidget(self.converti)

        nav = QHBoxLayout()
        self.indietro = QPushButton(testi.PASSO_INDIETRO)
        self.indietro.setObjectName("secondario")
        self.indietro.setIcon(icona_pulsante("indietro", tema.VIOLA_CHIARO))
        self.avanti = QPushButton(testi.PASSO_AVANTI)
        self.avanti.setObjectName("principale")
        for b in (self.indietro, self.avanti):
            b.setCursor(Qt.PointingHandCursor)
        nav.addStretch(1)
        nav.addWidget(self.indietro)
        nav.addWidget(self.avanti)
        v.addLayout(nav)

        self.scegli.clicked.connect(self._scegli_documento)
        self.tutti.clicked.connect(lambda: self._imposta_caselle(Qt.Checked))
        self.nessuno.clicked.connect(lambda: self._imposta_caselle(Qt.Unchecked))
        self.elenco.itemChanged.connect(lambda _: self._aggiorna_quota())
        self.elenco.currentItemChanged.connect(self._cambia_capitolo)
        self.pannello.salvato.connect(self._testo_salvato)
        self.indietro.clicked.connect(self._indietro)
        self.avanti.clicked.connect(self._avanti)
        self.gruppo_voci.buttonClicked.connect(lambda _: self._invalida_progetto())
        self.gruppo_voci.buttonClicked.connect(lambda _: self._aggiorna_avviso_lingua())
        self.converti.finita.connect(self._conversione_finita)
        self.converti.compressione_conclusa.connect(self._compressione_conclusa)
        self.converti.apri_libro_richiesto.connect(self.apri_libro_richiesto)
        self.vai_al_passo(0)

    # ------------------------------------------------------------ navigazione

    @property
    def passo(self) -> int:
        return self.passi.currentIndex()

    def showEvent(self, evento) -> None:
        # tornando alla pagina (dalla navigazione) la chiave Google può essere cambiata: si rileggono le voci
        super().showEvent(evento)
        if self.passo == 0:
            self._aggiorna_voci()

    def vai_al_passo(self, n: int) -> None:
        self.passi.setCurrentIndex(n)
        self.errore.hide()
        if n == 0:
            self._aggiorna_voci()
        for i, e in enumerate(self.etichette):
            e.setObjectName("passo_attivo" if i == n else "passo")
            e.style().unpolish(e)
            e.style().polish(e)
        self.indietro.setVisible(0 < n < 3)
        self.avanti.setVisible(n < 3)
        self.avanti.setText(testi.PASSO_AVVIA if n == 2 else testi.PASSO_AVANTI)
        self.avanti.setEnabled(True)

    def _mostra_errore(self, testo: str) -> None:
        self.errore.setText(testo)
        self.errore.show()

    def _indietro(self) -> None:
        if self.passo == 2 and not self._risolvi_modifiche():
            return
        if 0 < self.passo < 3:
            self.vai_al_passo(self.passo - 1)

    def _avanti(self) -> None:
        self.errore.hide()
        if self.passo == 0:
            self._passo_voce()
        elif self.passo == 1:
            self._passo_documento()
        elif self.passo == 2:
            if self._risolvi_modifiche():
                self._passo_capitoli()
        else:
            self.nuova()

    def nuova(self) -> None:
        """Ricomincia da capo (solo a conversione finita e senza compressione in corso)."""
        if self.converti.compressione_in_corso():
            return
        self.procedura = self._nuova()
        self.documento = self._aperto = None
        self.nome_documento.setText(testi.PASSO_DOCUMENTO_NESSUNO)
        self._aggiorna_scegli()
        self._svuota_capitoli()
        self.vai_al_passo(0)

    def occupata(self) -> bool:
        """Una conversione o una compressione sono in corso: non si può ricominciare né riprendere."""
        return self.converti.conversione is not None or self.converti.compressione_in_corso()

    def apri_con_documento(self, percorso: str) -> bool:
        """Dalla Libreria: riparte dal passo Voce con il documento già scelto. False se c'è un lavoro in corso."""
        if self.occupata():
            return False
        self.nuova()
        self.imposta_documento(percorso)
        return True

    def riprendi(self, cartella: str, ordini: list[int]) -> bool:
        """Dal Dettaglio: converte i capitoli scelti di un libro già in libreria (passo 4). True se è partita."""
        if self.occupata():
            return False
        self.procedura = self._nuova()
        self.documento = self._aperto = None
        try:
            conv = self.procedura.riprendi(cartella, ordini)
        except FfmpegMancante:
            self._mostra_errore(testi.CONVERTI_MANCA_FFMPEG)
            return False
        except LavoroGiaAttivo:
            self._mostra_errore(testi.CONVERTI_GIA_ATTIVA)
            return False
        except ErroreProgetto as e:
            self._mostra_errore(str(e))
            return False
        except Exception as e:  # mai il messaggio: potrebbe contenere testo del libro
            self._mostra_errore(f"{testi.CONVERTI_NON_AVVIATA} ({type(e).__name__})")
            return False
        self.converti.segui(cartella, conv)
        self.vai_al_passo(3)
        return True

    # ------------------------------------------------------------ 1. Voce

    def _aggiorna_voci(self) -> None:
        scelta = self.voce_scelta()
        disponibili = 0
        for m in CATALOGO:
            presente = modello_presente(m, self.procedura._modelli)
            for voce in m.voci:
                r = self.voci[voce.id]
                etichetta = r.property("etichetta")
                r.setText(etichetta if presente else testi.PASSO_VOCE_NON_SCARICATA.format(voce=etichetta))
                r.setEnabled(presente)
                disponibili += presente
        for m, r in self.voci_altre:
            presente = modello_presente(m, self.procedura._modelli)
            etichetta = r.property("etichetta")
            r.setText(etichetta if presente else testi.PASSO_VOCE_NON_SCARICATA.format(voce=etichetta))
            r.setEnabled(presente)
            disponibili += presente
        google = self.procedura.chiave_google_salvata()
        for r in self.voci_google:
            r.setVisible(google)
            r.setEnabled(google)
        self.avviso_google.setVisible(google)
        disponibili += len(self.voci_google) if google else 0
        if scelta is None or not self.voci[scelta].isEnabled():
            for r in self.voci.values():
                if r.isEnabled():
                    r.setChecked(True)
                    break
        self._aggiorna_avviso_lingua()
        if disponibili == 0:
            self._mostra_errore(testi.PASSO_VOCE_NESSUNA)

    def _aggiorna_avviso_lingua(self) -> None:
        voce = self.voce_scelta()
        avviso = self.procedura.avviso_lingua(voce) if voce else None
        self.avviso_lingua.setText(avviso or "")
        self.avviso_lingua.setVisible(bool(avviso))

    def voce_scelta(self) -> str | None:
        for id_voce, r in self.voci.items():
            if r.isChecked():
                return id_voce
        return None

    def _invalida_progetto(self) -> None:
        self._aperto = None  # un'altra voce vale per un altro progetto: al passo 2 si ricrea

    def _passo_voce(self) -> None:
        voce = self.voce_scelta()
        if voce is None:
            self._mostra_errore(testi.PASSO_VOCE_PRIMA)
            return
        try:
            self.procedura.scegli_voce(voce)
        except ErroreProgetto as e:
            self._mostra_errore(str(e))
            return
        self.vai_al_passo(1)

    # ------------------------------------------------------------ 2. Documento

    def _dialogo_file(self) -> str:
        file, _ = QFileDialog.getOpenFileName(self, testi.PASSO_DOCUMENTO_TITOLO, "", testi.PASSO_DOCUMENTO_FILTRO)
        return file

    def _scegli_documento(self) -> None:
        self.imposta_documento(self._scegli_file())

    def imposta_documento(self, percorso: str) -> None:
        if not percorso:
            return
        self.documento = percorso
        self._aperto = None
        self.nome_documento.setText(Path(percorso).name)
        self._aggiorna_scegli()
        self.errore.hide()

    def _aggiorna_scegli(self) -> None:
        """Con un documento già scelto il pulsante diventa «Cambia documento», secondario."""
        scelto = bool(self.documento)
        self.scegli.setText(testi.PASSO_DOCUMENTO_CAMBIA if scelto else testi.PASSO_DOCUMENTO_SCEGLI)
        self.scegli.setObjectName("secondario" if scelto else "principale")
        self.scegli.style().unpolish(self.scegli)
        self.scegli.style().polish(self.scegli)

    def dragEnterEvent(self, e) -> None:
        if self.passo == 1 and e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e) -> None:
        percorsi = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if self.passo == 1 and percorsi:
            e.acceptProposedAction()
            self.imposta_documento(percorsi[0])

    def _passo_documento(self) -> None:
        if not self.documento:
            self._mostra_errore(testi.PASSO_DOCUMENTO_PRIMA)
            return
        self.procedura.m4b = self.m4b.isChecked()
        if self._aperto != self.documento:
            try:
                self.procedura.apri_documento(self.documento)
            except FfmpegMancante:
                self._mostra_errore(testi.CONVERTI_MANCA_FFMPEG)
                return
            except ErroreProgetto as e:  # messaggi in italiano, senza testo del libro
                self._mostra_errore(str(e))
                return
            except Exception as e:  # mai il messaggio: potrebbe contenere testo del libro
                self._mostra_errore(f"{testi.PASSO_DOCUMENTO_NON_LETTO} ({type(e).__name__})")
                return
            self._aperto = self.documento
        try:
            capitoli = self.procedura.capitoli()
        except ErroreProgetto as e:
            self._mostra_errore(str(e))
            return
        self._svuota_capitoli()
        self.elenco.blockSignals(True)
        for c in capitoli:
            voce = QListWidgetItem()
            voce.setData(RUOLO_ORDINE, c.ordine)
            voce.setFlags(voce.flags() | Qt.ItemIsUserCheckable)
            # un capitolo senza testo (escluso) parte non spuntato: spuntato, si legge solo il suo titolo
            voce.setCheckState(Qt.Unchecked if c.stato == "escluso" else Qt.Checked)
            self._scrivi_riga(voce, c.titolo, c.caratteri_totali)
            self.elenco.addItem(voce)
        self.elenco.blockSignals(False)
        self.vai_al_passo(2)
        self._aggiorna_quota()

    # ------------------------------------------------------------ 3. Testo e capitoli

    def _imposta_caselle(self, stato) -> None:
        for i in range(self.elenco.count()):
            self.elenco.item(i).setCheckState(stato)

    def selezionati(self) -> list[int]:
        return [self.elenco.item(i).data(RUOLO_ORDINE) for i in range(self.elenco.count())
                if self.elenco.item(i).checkState() == Qt.Checked]

    def _svuota_capitoli(self) -> None:
        self.elenco.blockSignals(True)
        self.elenco.clear()
        self.elenco.blockSignals(False)
        self.pannello.svuota()

    @staticmethod
    def _scrivi_riga(voce: QListWidgetItem, titolo: str, caratteri: int) -> None:
        """Titolo e numero di caratteri; a zero la riga è attenuata (il testo si può inserire a mano)."""
        voce.setData(RUOLO_TITOLO, titolo)
        voce.setText(testi.PASSO_CAPITOLO_RIGA.format(titolo=titolo, caratteri=_num(caratteri)))
        voce.setForeground(QBrush(QColor(tema.TESTO_SPENTO if caratteri == 0 else tema.TESTO)))

    def _chiedi_modifiche(self) -> str:
        """Testo cambiato e non salvato: «salva», «scarta» o «resta»."""
        scatola = QMessageBox(QMessageBox.Question, testi.APP_NOME, testi.PASSO_MODIFICHE_DOMANDA, parent=self)
        salva = scatola.addButton(testi.PASSO_MODIFICHE_SALVA, QMessageBox.AcceptRole)
        scarta = scatola.addButton(testi.PASSO_MODIFICHE_SCARTA, QMessageBox.DestructiveRole)
        scatola.addButton(testi.PASSO_MODIFICHE_RESTA, QMessageBox.RejectRole)
        scatola.exec()
        return {salva: "salva", scarta: "scarta"}.get(scatola.clickedButton(), "resta")

    def _risolvi_modifiche(self) -> bool:
        """True se si può lasciare il capitolo mostrato: nessuna modifica, oppure salvata o scartata."""
        if not self.pannello.modificato():
            return True
        scelta = self._chiedi_modifiche()
        if scelta == "salva":
            return self.pannello.salva_testo()  # se il salvataggio fallisce l'errore resta nel pannello
        return scelta == "scarta"

    def _cambia_capitolo(self, corrente: QListWidgetItem | None, precedente: QListWidgetItem | None) -> None:
        if corrente is None or self.procedura.cartella is None:
            return
        if not self._risolvi_modifiche():
            self.elenco.blockSignals(True)
            self.elenco.setCurrentItem(precedente)
            self.elenco.blockSignals(False)
            return
        try:
            self.pannello.carica(self.procedura.cartella, corrente.data(RUOLO_ORDINE))
        except ErroreProgetto as e:
            self.pannello.svuota()
            self._mostra_errore(str(e))
        except Exception:
            self.pannello.svuota()
            self._mostra_errore(testi.TESTO_CAPITOLO_ILLEGGIBILE)

    def _testo_salvato(self, ordine: int) -> None:
        """Aggiorna titolo e caratteri della riga; un capitolo che era vuoto (escluso) e ora ha testo si spunta; ricalcola la quota."""
        try:
            riga = next(c for c in self.procedura.capitoli() if c.ordine == ordine)
        except (ErroreProgetto, StopIteration):
            return
        for i in range(self.elenco.count()):
            voce = self.elenco.item(i)
            if voce.data(RUOLO_ORDINE) == ordine:
                self.elenco.blockSignals(True)
                self._scrivi_riga(voce, riga.titolo, riga.caratteri_totali)
                if riga.stato != "escluso":  # ora ha del testo: si spunta; solo il titolo cambiato: la spunta resta com'è
                    voce.setCheckState(Qt.Checked)
                self.elenco.blockSignals(False)
                break
        self._aggiorna_quota()

    def _aggiorna_quota(self) -> None:
        """Solo con una voce Google: caratteri dei capitoli scelti contro la quota gratuita residua. Non blocca."""
        try:
            esito = self.procedura.quota_prevista(self.selezionati())
        except ErroreProgetto:
            self.quota.setText(testi.PASSO_QUOTA_ILLEGGIBILE)
            self.quota.show()
            return
        if esito is None:
            self.quota.hide()
            return
        testo = testi.PASSO_QUOTA.format(caratteri=_num(esito.caratteri), residuo=_num(esito.residuo))
        if not esito.basta:
            testo += "\n" + testi.PASSO_QUOTA_ECCEDE.format(eccedenza=_num(esito.eccedenza))
        self.quota.setText(testo)
        self.quota.show()

    def _passo_capitoli(self) -> None:
        try:
            conv = self.procedura.avvia(self.selezionati())
        except LavoroGiaAttivo:
            self._mostra_errore(testi.CONVERTI_GIA_ATTIVA)
            return
        except ErroreProgetto as e:
            self._mostra_errore(str(e))
            return
        except Exception as e:  # mai il messaggio: potrebbe contenere testo del libro
            self._mostra_errore(f"{testi.CONVERTI_NON_AVVIATA} ({type(e).__name__})")
            return
        self.converti.segui(self.procedura.cartella, conv)
        self.vai_al_passo(3)

    # ------------------------------------------------------------ 4. Conversione e compressione automatica

    def _comprimi(self, cartella, avanzamento, annulla):
        """Per il lavoratore della compressione: la logica sta in `Procedura.concludi` (comprime solo se «completato»)."""
        esito = self.procedura.concludi("completato", annulla=annulla, avanzamento=avanzamento)
        if esito.errore_compressione:
            raise ErroreProgetto(esito.errore_compressione)
        return esito.compressione

    def _conversione_finita(self, stato: str) -> None:
        self.avanti.setText(testi.PASSO_NUOVA)
        self.avanti.setEnabled(not self.converti.compressione_in_corso())
        self.avanti.show()
        self.finita.emit(stato)

    def _compressione_conclusa(self) -> None:
        self.avanti.setEnabled(True)

    def closeEvent(self, e) -> None:
        self.converti.close()
        super().closeEvent(e)
