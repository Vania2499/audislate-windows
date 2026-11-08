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


def foglio_di_stile() -> str:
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
QPushButton#nav:focus {{ border: 2px solid {VIOLA_ACCENTO}; }}
"""
