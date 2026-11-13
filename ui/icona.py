# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Icona dell'app: il logo dell'app Android (ui/risorse/logo.png); se manca, una nota bianca su quadrato viola disegnata nel codice."""
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QIcon, QPainter, QPen, QPixmap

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


def _disegna_pulsante(nome: str, lato: int, colore: str) -> QPixmap:
    p = QPixmap(lato, lato)
    p.fill(Qt.transparent)
    g = QPainter(p)
    g.setRenderHint(QPainter.Antialiasing)
    u = lato / 24
    c = QColor(colore)
    g.setPen(QPen(c, 2 * u, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    g.setBrush(Qt.NoBrush)
    if nome == "indietro":  # freccia a sinistra
        g.drawLine(QPointF(19 * u, 12 * u), QPointF(5 * u, 12 * u))
        g.drawPolyline([QPointF(11 * u, 6 * u), QPointF(5 * u, 12 * u), QPointF(11 * u, 18 * u)])
    elif nome == "esporta":  # freccia verso l'alto sopra un vassoio
        g.drawLine(QPointF(12 * u, 15 * u), QPointF(12 * u, 4 * u))
        g.drawPolyline([QPointF(7 * u, 9 * u), QPointF(12 * u, 4 * u), QPointF(17 * u, 9 * u)])
        g.drawPolyline([QPointF(5 * u, 14 * u), QPointF(5 * u, 20 * u), QPointF(19 * u, 20 * u), QPointF(19 * u, 14 * u)])
    elif nome == "cestino":
        g.drawLine(QPointF(4 * u, 7 * u), QPointF(20 * u, 7 * u))
        g.drawPolyline([QPointF(9 * u, 7 * u), QPointF(9 * u, 4 * u), QPointF(15 * u, 4 * u), QPointF(15 * u, 7 * u)])
        g.drawPolyline([QPointF(6 * u, 7 * u), QPointF(7 * u, 20 * u), QPointF(17 * u, 20 * u), QPointF(18 * u, 7 * u)])
    else:  # riprendi (triangolo) e pausa (due barre), pieni
        g.setPen(Qt.NoPen)
        g.setBrush(QBrush(c))
        if nome == "riprendi":
            g.drawPolygon([QPointF(7 * u, 4.5 * u), QPointF(19 * u, 12 * u), QPointF(7 * u, 19.5 * u)])
        else:
            g.drawRoundedRect(QRectF(6 * u, 5 * u, 4 * u, 14 * u), u, u)
            g.drawRoundedRect(QRectF(14 * u, 5 * u, 4 * u, 14 * u), u, u)
    g.end()
    return p


ICONE_PULSANTE = ("indietro", "esporta", "cestino", "riprendi", "pausa")


def icona_pulsante(nome: str, colore: str = tema.TESTO) -> QIcon:
    """Icona di un pulsante, nel colore del suo testo; da disattivata TESTO_SPENTO."""
    if nome not in ICONE_PULSANTE:
        raise ValueError(f"Icona sconosciuta: {nome}")
    i = QIcon()
    for lato in (18, 36):
        i.addPixmap(_disegna_pulsante(nome, lato, colore), QIcon.Normal, QIcon.Off)
        i.addPixmap(_disegna_pulsante(nome, lato, tema.TESTO_SPENTO), QIcon.Disabled, QIcon.Off)
    return i


LOGO = Path(__file__).resolve().parent / "risorse" / "logo.png"  # il logo dell'app Android


def logo_pixmap(lato: int) -> QPixmap:
    """Il logo originale ridimensionato; se il file manca, la vecchia icona disegnata."""
    pm = QPixmap(str(LOGO))
    if pm.isNull():
        return _disegna(lato)
    return pm.scaled(lato, lato, Qt.KeepAspectRatio, Qt.SmoothTransformation)


def icona_app() -> QIcon:
    i = QIcon()
    for lato in (16, 24, 32, 48, 64, 128, 256):
        i.addPixmap(logo_pixmap(lato))
    return i
