"""Palette ispirata all'app Android (viola schiarito su nero) e foglio di stile Qt per Windows 11."""

SFONDO = "#0D0A14"           # SlatePurpleBg
SUPERFICIE = "#171322"       # SlatePurpleSurface
SUPERFICIE_ALTA = "#241B38"  # SlatePurpleGlow
PILLOLA = "#3B2556"          # SlatePurplePill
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
QFrame#barra {{ background: {SUPERFICIE}; border-right: 1px solid {BORDO}; }}
QLabel#marchio {{ font-size: 22px; font-weight: 700; color: {VIOLA}; padding: 4px 8px; }}
QPushButton#nav {{ background: transparent; border: none; border-radius: {RAGGIO}px; padding: 10px 14px;
    text-align: left; color: {TESTO_SECONDARIO}; font-weight: 600; }}
QPushButton#nav:hover {{ background: {SUPERFICIE_ALTA}; }}
QPushButton#nav:checked {{ background: {PILLOLA}; color: {VIOLA_CHIARO}; }}
QPushButton#nav:focus {{ background: {SUPERFICIE_ALTA}; }}
QPushButton#nav:checked:focus {{ background: {PILLOLA}; }}
QPushButton#principale {{ background: {VIOLA}; border: none; border-radius: {RAGGIO}px; padding: 9px 18px; font-weight: 600; }}
QPushButton#principale:hover {{ background: {VIOLA_ACCENTO}; }}
QPushButton#principale:disabled {{ background: {PILLOLA}; color: {TESTO_SPENTO}; }}
QPushButton#principale:focus {{ background: {VIOLA_ACCENTO}; }}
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
QListWidget#capitoli {{ background: {SUPERFICIE}; border: 1px solid {BORDO}; border-radius: {RAGGIO}px; outline: none; padding: 4px; }}
QListWidget#capitoli::item {{ padding: 8px; border-radius: 8px; }}
QListWidget#capitoli::item:hover {{ background: {SUPERFICIE_ALTA}; }}
QLabel#libro_titolo {{ font-size: 28px; font-weight: 700; color: {TESTO}; }}
QLabel#libro_autore {{ font-size: 18px; color: {TESTO_SECONDARIO}; }}
QLabel#passo {{ font-size: 16px; color: {TESTO_SECONDARIO}; }}
QLabel#passo_attivo {{ font-size: 16px; font-weight: 700; color: {VIOLA_CHIARO}; }}
QLabel#sezione {{ font-size: 16px; font-weight: 700; color: {VIOLA_CHIARO}; padding-top: 14px; }}
QFrame#riquadro {{ background: {SUPERFICIE}; border: 1px solid {BORDO}; border-radius: {RAGGIO}px; }}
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
QProgressBar {{ background: {SUPERFICIE_ALTA}; border: none; border-radius: 4px; max-height: 8px; }}
QProgressBar::chunk {{ background: {VIOLA_ACCENTO}; border-radius: 4px; }}
QScrollArea {{ background: transparent; }}
QMenu {{ background: {SUPERFICIE}; border: 1px solid {BORDO}; padding: 4px; }}
QMenu::item {{ padding: 8px 18px; border-radius: 8px; }}
QMenu::item:selected {{ background: {PILLOLA}; }}
"""
