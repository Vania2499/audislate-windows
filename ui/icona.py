"""Icona dell'app, disegnata nel codice (nota musicale bianca su quadrato viola): nessun file binario."""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QIcon, QPainter, QPixmap

from . import tema


def _disegna(lato: int) -> QPixmap:
    p = QPixmap(lato, lato)
    p.fill(Qt.transparent)
    g = QPainter(p)
    g.setRenderHint(QPainter.Antialiasing)
    g.setPen(Qt.NoPen)
    g.setBrush(QBrush(QColor(tema.VIOLA)))
    g.drawRoundedRect(QRectF(0, 0, lato, lato), lato * 0.22, lato * 0.22)
    g.setBrush(QBrush(QColor("white")))
    g.drawEllipse(QRectF(lato * 0.30, lato * 0.58, lato * 0.22, lato * 0.18))
    g.drawRect(QRectF(lato * 0.49, lato * 0.24, lato * 0.04, lato * 0.43))
    g.drawRect(QRectF(lato * 0.49, lato * 0.24, lato * 0.20, lato * 0.07))
    g.end()
    return p


def _disegna_nav(nome: str, lato: int, colore: str) -> QPixmap:
    p = QPixmap(lato, lato)
    p.fill(Qt.transparent)
    g = QPainter(p)
    g.setRenderHint(QPainter.Antialiasing)
    g.setPen(Qt.NoPen)
    g.setBrush(QBrush(QColor(colore)))
    u = lato / 24
    if nome == "libreria":  # tre libri in piedi
        g.drawRoundedRect(QRectF(4 * u, 5 * u, 4 * u, 14 * u), u, u)
        g.drawRoundedRect(QRectF(10 * u, 5 * u, 4 * u, 14 * u), u, u)
        g.save()
        g.translate(18.5 * u, 12 * u)
        g.rotate(-14)
        g.drawRoundedRect(QRectF(-2 * u, -7 * u, 4 * u, 14 * u), u, u)
        g.restore()
    elif nome == "converti":  # triangolo di «avvio»
        g.drawPolygon([QPointF(7 * u, 4.5 * u), QPointF(19 * u, 12 * u), QPointF(7 * u, 19.5 * u)])
    else:  # impostazioni: tre cursori
        for y, x in ((6, 15), (12, 8), (18, 13)):
            g.drawRoundedRect(QRectF(3 * u, (y - 1) * u, 18 * u, 2 * u), u, u)
            g.drawEllipse(QRectF((x - 2.5) * u, (y - 2.5) * u, 5 * u, 5 * u))
    g.end()
    return p


def icona_nav(nome: str) -> QIcon:
    """Icona della navigazione: grigia da spenta, viola chiaro da selezionata."""
    i = QIcon()
    for lato in (20, 40):
        i.addPixmap(_disegna_nav(nome, lato, tema.TESTO_SECONDARIO), QIcon.Normal, QIcon.Off)
        i.addPixmap(_disegna_nav(nome, lato, tema.VIOLA_CHIARO), QIcon.Normal, QIcon.On)
    return i


def icona_app() -> QIcon:
    i = QIcon()
    for lato in (16, 24, 32, 48, 64, 128, 256):
        i.addPixmap(_disegna(lato))
    return i
