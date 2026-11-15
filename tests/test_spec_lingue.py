# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""L6d: i pacchetti lingua (JSON) devono finire nel pacchetto PyInstaller."""
from pathlib import Path

from textprep.lingue.caricatore import CARTELLA_INCORPORATI

RADICE = Path(__file__).resolve().parent.parent


def test_spec_include_la_cartella_dei_pacchetti_lingua():
    spec = (RADICE / "audislate.spec").read_text(encoding="utf-8")
    assert '("textprep/lingue/dati", "textprep/lingue/dati")' in spec


def test_pacchetti_lingua_presenti():
    nomi = {p.stem for p in CARTELLA_INCORPORATI.glob("*.json")}
    assert {"en", "fr", "es", "de"} <= nomi
