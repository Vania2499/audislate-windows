# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Palette ispirata all'app Android (viola schiarito su nero) e foglio di stile Qt per Windows 11."""

SFONDO = "#000000"           # nero puro come l'Android (misurato dagli screenshot)
SUPERFICIE = "#171322"       # SlatePurpleSurface
SUPERFICIE_ALTA = "#241B38"  # SlatePurpleGlow
PILLOLA = "#3B2556"          # SlatePurplePill (selezioni)
PILLOLA_NAV = "#251336"      # pillola della navigazione, misurata dagli screenshot
DIALOGO = "#181E24"           # fondo dei dialoghi (misurato)
DISATTIVO = "#232B33"         # pulsanti disattivati (misurato)
BORDO = "#2A313A"            # SlateBorder
VIOLA = "#7C3AED"            # DarkPurpleBorder: titolo, bordi, pulsante principale
VIOLA_ACCENTO = "#A855F7"    # SlatePurpleAccent
VIOLA_CHIARO = "#D8B4FE"     # LightPurpleNav
VERDE = "#22C55E"            # selezione e stato attivo
ROSSO = "#EF4444"
TESTO = "#FFFFFF"
TESTO_SECONDARIO = "#A0A0A0"
TESTO_SPENTO = "#6B7280"

RAGGIO = 12
VERDE_SCURO = "#04180B"      # scheda scelta (misurato)
PASSO_SPENTO = "#826C98"      # passo non attivo (misurato)
RAGGIO_VIOLA = 20            # grandi riquadri con anello viola
RAGGIO_PILLOLA = 15  # pulsanti a pillola
RAGGIO_SCHEDA = 18  # schede e righe (l'Android: circa 20)


def _percorso_spunta() -> str:
    """Disegna una volta la spunta bianca della casella (serve un file per il foglio di stile); nessun file nel progetto."""
    import tempfile
    from pathlib import Path

    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QPainter, QPen, QPixmap

    cartella = Path(tempfile.gettempdir()) / "audislate-ui"
    cartella.mkdir(exist_ok=True)
    file = cartella / "spunta.png"
    pm = QPixmap(36, 36)
    pm.fill(Qt.transparent)
    g = QPainter(pm)
    g.setRenderHint(QPainter.Antialiasing)
    g.setPen(QPen(Qt.white, 4.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    g.drawPolyline([QPointF(9, 19), QPointF(15, 25), QPointF(27, 11)])
    g.end()
    pm.save(str(file), "PNG")
    return file.as_posix()


def foglio_di_stile() -> str:
    spunta = _percorso_spunta()
    return f"""
* {{ font-family: "Segoe UI Variable", "Segoe UI"; font-size: 14px; color: {TESTO}; }}
QMainWindow, QWidget#pagina {{ background: {SFONDO}; }}
QLabel#titolo {{ font-size: 26px; font-weight: 700; color: {VIOLA}; }}
QLabel#vuoto {{ color: {TESTO_SECONDARIO}; }}
QFrame#barra {{ background: {SFONDO}; border-right: 1px solid {BORDO}; }}
QLabel#marchio {{ font-size: 22px; font-weight: 700; color: {VIOLA}; padding: 4px 8px; }}
QPushButton#nav {{ background: transparent; border: none; border-radius: {RAGGIO}px; padding: 10px 14px;
    text-align: left; color: {TESTO_SECONDARIO}; font-weight: 600; }}
QPushButton#nav:hover {{ background: {SUPERFICIE_ALTA}; }}
QPushButton#nav:checked {{ background: {PILLOLA_NAV}; color: {VIOLA_CHIARO}; }}
QPushButton#nav:focus {{ background: {SUPERFICIE_ALTA}; }}
QPushButton#nav:checked:focus {{ background: {PILLOLA_NAV}; }}
QPushButton#principale {{ background: {VIOLA}; border: none; border-radius: {RAGGIO_PILLOLA}px; padding: 9px 18px; font-weight: 600; }}
QPushButton#principale:hover {{ background: {VIOLA_ACCENTO}; }}
QPushButton#principale:disabled {{ background: {DISATTIVO}; color: {TESTO_SPENTO}; }}
QPushButton#principale:focus {{ background: {VIOLA_ACCENTO}; }}
QPushButton#secondario {{ background: transparent; border: 2px solid {VIOLA}; border-radius: {RAGGIO_PILLOLA}px; padding: 7px 18px;
    color: {VIOLA_CHIARO}; font-weight: 600; }}
QPushButton#secondario:hover {{ background: {SUPERFICIE_ALTA}; }}
QPushButton#secondario:focus {{ border-color: {VIOLA_ACCENTO}; }}
QPushButton#secondario:disabled {{ border-color: {DISATTIVO}; color: {TESTO_SPENTO}; background: transparent; }}
QLabel#stato_ok {{ color: {VERDE}; font-weight: 600; }}
QLabel#stato_no {{ color: {TESTO_SPENTO}; }}
QLabel#striscia {{ background: {SUPERFICIE_ALTA}; border-radius: {RAGGIO}px; padding: 10px 14px; color: {VIOLA_CHIARO}; }}
QListWidget#griglia {{ background: transparent; border: none; outline: none; }}
QListWidget#griglia::item {{ border-radius: {RAGGIO}px; padding: 6px; color: {TESTO}; }}
QListWidget#griglia::item:hover {{ background: {SUPERFICIE_ALTA}; }}
QListWidget#griglia::item:selected {{ background: {PILLOLA}; border: 1px solid {VERDE}; }}
QPushButton#testo {{ background: transparent; border: none; border-radius: {RAGGIO}px; padding: 8px 12px;
    color: {VIOLA_CHIARO}; font-weight: 600; }}
QPushButton#testo:hover {{ background: {SUPERFICIE_ALTA}; }}
QPushButton#testo:focus {{ border: 2px solid {VIOLA_ACCENTO}; }}
QLabel#sottotitolo {{ color: {TESTO_SECONDARIO}; }}
QListWidget#capitoli {{ background: transparent; border: none; outline: none; }}
QListWidget#capitoli::item {{ background: {SUPERFICIE}; padding: 12px 10px; margin: 0 0 8px 0; border-radius: {RAGGIO_SCHEDA}px; }}
QListWidget#capitoli::item:hover {{ background: {SUPERFICIE_ALTA}; }}
QLabel#libro_titolo {{ font-size: 28px; font-weight: 700; color: {TESTO}; }}
QLabel#libro_autore {{ font-size: 18px; color: {TESTO_SECONDARIO}; }}
QLabel#passo {{ font-size: 16px; color: {PASSO_SPENTO}; border: 2px solid transparent; border-radius: {RAGGIO_PILLOLA}px; padding: 6px 18px; }}
QLabel#passo_attivo {{ font-size: 16px; font-weight: 700; color: {VIOLA_ACCENTO}; border: 2px solid {VIOLA}; border-radius: {RAGGIO_PILLOLA}px; padding: 6px 18px; }}
QFrame#riquadro_viola {{ background: {SFONDO}; border: 2px solid {VIOLA}; border-radius: {RAGGIO_VIOLA}px; }}
QFrame#riquadro_viola QLabel {{ background: transparent; }}
QRadioButton#voce {{ background: transparent; border: 1px solid {BORDO}; border-radius: {RAGGIO}px; padding: 12px 14px; }}
QRadioButton#voce:checked {{ background: {VERDE_SCURO}; border: 2px solid {VERDE}; color: {VERDE}; font-weight: 600; }}
QLabel#sezione {{ font-size: 16px; font-weight: 700; color: {VIOLA_CHIARO}; padding-top: 14px; }}
QFrame#riquadro {{ background: {SUPERFICIE}; border: 1px solid {BORDO}; border-radius: {RAGGIO_SCHEDA}px; }}
QFrame#riquadro QLabel {{ background: transparent; }}
QComboBox {{ background: {SUPERFICIE}; border: 1px solid {BORDO}; border-radius: 8px; padding: 8px 12px; }}
QComboBox:focus {{ border: 2px solid {VIOLA_ACCENTO}; }}
QComboBox QAbstractItemView {{ background: {SUPERFICIE}; selection-background-color: {PILLOLA}; }}
QCheckBox {{ spacing: 8px; padding: 6px 0; }}
QCheckBox:focus {{ color: {VIOLA_CHIARO}; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border: 2px solid {TESTO_SPENTO}; border-radius: 5px; background: transparent; }}
QCheckBox::indicator:hover {{ border-color: {VIOLA_CHIARO}; }}
QCheckBox::indicator:checked {{ background: {VIOLA}; border-color: {VIOLA}; image: url({spunta}); }}
QCheckBox::indicator:checked:hover {{ background: {VIOLA_ACCENTO}; border-color: {VIOLA_ACCENTO}; }}
QCheckBox::indicator:disabled {{ border-color: {BORDO}; background: {SUPERFICIE_ALTA}; }}
QListWidget#capitoli::indicator {{ width: 18px; height: 18px; border: 2px solid {TESTO_SPENTO}; border-radius: 5px; background: transparent; }}
QListWidget#capitoli::indicator:checked {{ background: {VIOLA}; border-color: {VIOLA}; image: url({spunta}); }}
QRadioButton {{ spacing: 8px; padding: 6px 0; }}
QRadioButton:focus {{ color: {VIOLA_CHIARO}; }}
QRadioButton::indicator {{ width: 16px; height: 16px; border: 2px solid {TESTO_SPENTO}; border-radius: 10px; background: transparent; }}
QRadioButton::indicator:hover {{ border-color: {VIOLA_CHIARO}; }}
QRadioButton::indicator:checked {{ border-color: {VIOLA}; background: qradialgradient(cx:0.5, cy:0.5, radius:0.5, fx:0.5, fy:0.5, stop:0 {VIOLA}, stop:0.5 {VIOLA}, stop:0.6 transparent, stop:1 transparent); }}
QRadioButton::indicator:disabled {{ border-color: {BORDO}; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {DISATTIVO}; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {TESTO_SPENTO}; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {DISATTIVO}; border-radius: 4px; min-width: 30px; }}
QScrollBar::handle:horizontal:hover {{ background: {TESTO_SPENTO}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; border: none; background: none; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QMessageBox, QDialog {{ background: {DIALOGO}; }}
QMessageBox QLabel {{ background: transparent; font-size: 15px; }}
QMessageBox QPushButton {{ background: transparent; border: none; border-radius: {RAGGIO}px; padding: 8px 18px; min-width: 64px; color: {VIOLA_CHIARO}; font-weight: 600; }}
QMessageBox QPushButton:hover {{ background: {SUPERFICIE_ALTA}; }}
QMessageBox QPushButton#annulla {{ color: {TESTO_SECONDARIO}; }}
QMessageBox QPushButton#annulla:focus {{ background: {SUPERFICIE_ALTA}; }}
QMessageBox QPushButton#distruttivo {{ color: {ROSSO}; }}
QMessageBox QPushButton#distruttivo:focus {{ background: {SUPERFICIE_ALTA}; }}
QProgressBar {{ background: {SUPERFICIE_ALTA}; border: none; border-radius: 4px; max-height: 8px; }}
QProgressBar::chunk {{ background: {VIOLA_ACCENTO}; border-radius: 4px; }}
QScrollArea {{ background: transparent; }}
QMenu {{ background: {SUPERFICIE}; border: 1px solid {BORDO}; padding: 4px; }}
QMenu::item {{ padding: 8px 18px; border-radius: 8px; }}
QMenu::item:selected {{ background: {PILLOLA}; }}
"""
