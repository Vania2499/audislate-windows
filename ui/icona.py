"""Icona dell'app, disegnata nel codice (nota musicale bianca su quadrato viola): nessun file binario."""
from PySide6.QtCore import QRectF, Qt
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


def icona_app() -> QIcon:
    i = QIcon()
    for lato in (16, 24, 32, 48, 64, 128, 256):
        i.addPixmap(_disegna(lato))
    return i
