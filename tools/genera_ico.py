# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Genera ui/risorse/audislate.ico (piÃ¹ misure, voci PNG) da ui/risorse/logo.png. Si lancia a mano quando cambia il logo."""
import struct
import sys
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt
from PySide6.QtGui import QImage

MISURE = (16, 24, 32, 48, 64, 128, 256)
cartella = Path(__file__).resolve().parent.parent / "ui" / "risorse"

logo = QImage(str(cartella / "logo.png"))
voci = []
for m in MISURE:
    dati_png = QByteArray()
    buf = QBuffer(dati_png)
    buf.open(QIODevice.WriteOnly)
    logo.scaled(m, m, Qt.KeepAspectRatio, Qt.SmoothTransformation).save(buf, "PNG")
    voci.append((m, bytes(dati_png)))
testa = struct.pack("<HHH", 0, 1, len(voci))
offset = 6 + 16 * len(voci)
dir_, dati = b"", b""
for m, png in voci:
    dir_ += struct.pack("<BBBBHHII", m % 256, m % 256, 0, 0, 1, 32, len(png), offset + len(dati))
    dati += png
(cartella / "audislate.ico").write_bytes(testa + dir_ + dati)

