# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Copertina predefinita Audislate per i libri senza copertina (come nell'app Android): l'immagine di base
(`ui/risorse/copertina_predefinita.jpg`, la stessa dell'Android) con titolo e autore veri al posto delle scritte «TITOLO» e
«AUTORE», centrata su un quadrato nero (la cornice dell'Android ritaglia). Si disegna con Qt (nessuna libreria nuova).

Non è mai la copertina «scelta» del libro nel database: la Libreria e il Dettaglio la disegnano al volo, i file compressi e lo zip
usano un JPEG di 800 px in `copertina_predefinita_<impronta>.jpg` nella cartella del progetto. Se non si riesce a disegnarla
(Qt o immagine di base mancanti) il libro resta senza copertina, come prima. Il titolo e l'autore non finiscono in nessun registro."""
from __future__ import annotations

import hashlib
from functools import lru_cache
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent / "ui" / "risorse" / "copertina_predefinita.jpg"
LATO_FILE = 800  # come la copertina ridotta (audio.copertina.LATO_RIDOTTO)
PREFISSO_FILE = "copertina_predefinita_"
QUALITA_JPEG = 92

# Riquadri (frazioni di larghezza e altezza dell'immagine di base) delle scritte da coprire: gli stessi dell'Android
# (CoverArt.kt). La linea sottile tra i due resta.
_SINISTRA, _DESTRA = 0.13, 0.87
_TITOLO = (0.760, 0.825)
_AUTORE = (0.862, 0.915)
_CAMPIONE_X = 0.20  # il colore del fondo si prende dentro il riquadro, dove è quasi nero
_CARATTERE = "Segoe UI"

_app = None  # QApplication creata qui solo se non ce n'è una (prove, strumenti)


class CopertinaPredefinitaNonDisponibile(Exception):
    """Non si riesce a disegnare la copertina predefinita (Qt o immagine di base mancanti)."""


def _assicura_app() -> None:
    global _app
    from PySide6.QtGui import QGuiApplication
    if QGuiApplication.instance() is None:
        from PySide6.QtWidgets import QApplication  # non una QGuiApplication: bloccherebbe una QApplication creata dopo
        _app = QApplication(["audislate"])


def _scrivi(painter, img, testo: str, fascia: tuple[float, float], max_righe: int) -> None:
    from PySide6.QtCore import QRect, Qt
    from PySide6.QtGui import QColor, QFont, QFontMetrics
    w, h = img.width(), img.height()
    sinistra, destra = int(w * _SINISTRA), int(w * _DESTRA)
    alto, basso = int(h * fascia[0]), int(h * fascia[1])
    riquadro = QRect(sinistra, alto, destra - sinistra, basso - alto)
    painter.fillRect(riquadro, _fondo(img, alto, basso))
    pulito = " ".join(testo.split())
    if not pulito:
        return
    larghezza = riquadro.width() - 8
    altezza = riquadro.height()
    font = QFont(_CARATTERE)
    grandezza = altezza * 0.8 / (1.6 if max_righe > 1 else 1.0)
    minimo = altezza * 0.22
    flag = int(Qt.AlignHCenter | Qt.AlignVCenter) | (int(Qt.TextWordWrap) if max_righe > 1 else 0)

    def misura(px: float):
        font.setPixelSize(max(1, round(px)))
        fm = QFontMetrics(font)
        if max_righe > 1:
            r = fm.boundingRect(QRect(0, 0, larghezza, 100_000), int(Qt.AlignHCenter | Qt.TextWordWrap), pulito)
            righe = round(r.height() / max(1, fm.lineSpacing()))
            return fm, r.width() <= larghezza and r.height() <= altezza and righe <= max_righe
        return fm, fm.horizontalAdvance(pulito) <= larghezza and fm.height() <= altezza

    fm, sta = misura(grandezza)
    while not sta and grandezza > minimo:  # si riduce il carattere finché il testo sta intero
        grandezza *= 0.92
        fm, sta = misura(grandezza)
    testo_finale = pulito if sta else fm.elidedText(pulito, Qt.ElideRight, larghezza * max_righe)
    painter.save()
    painter.setClipRect(riquadro)
    painter.setFont(font)
    painter.setPen(QColor("white"))
    painter.drawText(riquadro.adjusted(4, 0, -4, 0), flag, testo_finale)
    painter.restore()


def _fondo(img, alto: int, basso: int):
    return img.pixelColor(int(img.width() * _CAMPIONE_X), (alto + basso) // 2)


def _disegna(titolo: str, autore: str, lato: int):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor, QImage, QPainter
    _assicura_app()
    base = QImage(str(BASE))
    if base.isNull():
        raise CopertinaPredefinitaNonDisponibile("immagine di base mancante")
    k = min(1.0, lato / max(base.width(), base.height()))  # mai ingrandita rispetto all'immagine di base
    w, h = max(1, round(base.width() * k)), max(1, round(base.height() * k))
    img = base.scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation).convertToFormat(QImage.Format_RGB32)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.TextAntialiasing)
    _scrivi(p, img, titolo, _TITOLO, 2)
    _scrivi(p, img, autore, _AUTORE, 1)
    p.end()
    quadrato = max(w, h)
    out = QImage(quadrato, quadrato, QImage.Format_RGB32)
    out.fill(QColor("black"))
    q = QPainter(out)
    q.drawImage((quadrato - w) // 2, (quadrato - h) // 2, img)
    q.end()
    return out


@lru_cache(maxsize=128)
def immagine_predefinita(titolo: str, autore: str, lato: int = 400):
    """La copertina predefinita come QImage quadrata (lato massimo `lato` px, mai oltre l'immagine di base). Per l'interfaccia:
    si tiene in una piccola cache. Alza CopertinaPredefinitaNonDisponibile se non si può disegnare."""
    return _disegna(titolo, autore, lato)


def _impronta(titolo: str, autore: str) -> str:
    return hashlib.sha256(f"{titolo}\0{autore}".encode("utf-8")).hexdigest()[:8]


def file_predefinito(progetto) -> Path | None:
    """JPEG quadrato di 800 px della copertina predefinita del libro, nella cartella del progetto (si crea una volta; cambiando
    titolo o autore si rifà). None se non si riesce a disegnarla: il libro resta senza copertina."""
    try:
        libro = progetto.libro()
        dest = progetto.cartella / f"{PREFISSO_FILE}{_impronta(libro.titolo, libro.autore)}.jpg"
        if dest.is_file() and dest.stat().st_size > 0:
            return dest
        from PySide6.QtCore import QBuffer, QIODevice
        img = _disegna(libro.titolo, libro.autore, LATO_FILE)
        buf = QBuffer()
        buf.open(QIODevice.WriteOnly)
        if not img.save(buf, "JPG", QUALITA_JPEG):
            return None
        tmp = dest.with_name(dest.name + ".tmp")
        try:
            tmp.write_bytes(bytes(buf.data()))
            tmp.replace(dest)
        finally:
            tmp.unlink(missing_ok=True)
        for vecchio in progetto.cartella.glob(f"{PREFISSO_FILE}*.jpg"):
            if vecchio != dest:
                vecchio.unlink(missing_ok=True)
        return dest
    except (OSError, ImportError, RuntimeError, CopertinaPredefinitaNonDisponibile):
        return None
