# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
import pytest

from extractor import FORMATI, extract
from extractors.modelli import ExtractionError


def test_sceglie_estrattore_dall_estensione(tmp_path):
    (tmp_path / "a.txt").write_text("Solo del testo.", encoding="utf-8")
    (tmp_path / "b.MD").write_text("# Titolo\n\nCorpo.", encoding="utf-8")
    (tmp_path / "c.markdown").write_text("# Titolo\n\nCorpo.", encoding="utf-8")
    assert extract(tmp_path / "a.txt").capitoli[0].origine.startswith("txt:")
    assert extract(tmp_path / "b.MD").capitoli[0].origine.startswith("md:")
    assert extract(tmp_path / "c.markdown").capitoli[0].titolo == "Titolo"


def test_accetta_percorso_testuale(tmp_path):
    (tmp_path / "a.txt").write_text("Testo.", encoding="utf-8")
    assert extract(str(tmp_path / "a.txt")).capitoli


def test_estensione_non_supportata(tmp_path):
    (tmp_path / "a.xyz").write_text("x", encoding="utf-8")
    with pytest.raises(ExtractionError, match="non supportato") as e:
        extract(tmp_path / "a.xyz")
    assert all(f in str(e.value) for f in FORMATI)


def test_senza_estensione(tmp_path):
    (tmp_path / "libro").write_text("x", encoding="utf-8")
    with pytest.raises(ExtractionError, match="senza estensione"):
        extract(tmp_path / "libro")


def test_file_inesistente(tmp_path):
    with pytest.raises(ExtractionError, match="non trovato"):
        extract(tmp_path / "manca.txt")
