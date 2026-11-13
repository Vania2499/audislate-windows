# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 7i-C: `elimina_libro` (solo la cartella del progetto, solo sotto la radice, mai con una conversione attiva)."""
import pytest

from project import Configurazione, Progetto
from project.azioni import elimina_libro
from project.blocco import NOME_FILE, Blocco
from project.errori import ErroreProgetto
from test_project_db import libro_preparato


def crea(radice, nome):
    Progetto.crea(radice / nome, libro_preparato(), Configurazione("kokoro_if_sara")).chiudi()
    return radice / nome


def test_elimina_solo_quel_libro(tmp_path):
    a, b = crea(tmp_path, "a"), crea(tmp_path, "b")
    zip_fuori = tmp_path.parent / (tmp_path.name + "_esportato.zip")
    zip_fuori.write_bytes(b"zip")
    elimina_libro(a, radice=tmp_path)
    assert not a.exists() and b.is_dir() and zip_fuori.read_bytes() == b"zip"


def test_rifiuta_fuori_dalla_radice(tmp_path):
    radice = tmp_path / "progetti"
    radice.mkdir()
    fuori = crea(tmp_path, "fuori")
    with pytest.raises(ErroreProgetto):
        elimina_libro(fuori, radice=radice)
    assert fuori.is_dir()


def test_rifiuta_la_radice_e_i_percorsi_con_punti(tmp_path):
    radice = tmp_path / "progetti"
    radice.mkdir()
    libro = crea(radice, "a")
    altro = crea(tmp_path, "altro")
    for p in (radice, radice / "a" / ".." / ".." / "altro"):
        with pytest.raises(ErroreProgetto):
            elimina_libro(p, radice=radice)
    assert libro.is_dir() and altro.is_dir()


def test_rifiuta_una_cartella_che_non_e_un_progetto(tmp_path):
    (tmp_path / "x").mkdir()
    (tmp_path / "x" / "foto.jpg").write_bytes(b"1")
    with pytest.raises(ErroreProgetto):
        elimina_libro(tmp_path / "x", radice=tmp_path)
    assert (tmp_path / "x" / "foto.jpg").exists()


def test_rifiuta_se_non_esiste(tmp_path):
    with pytest.raises(ErroreProgetto):
        elimina_libro(tmp_path / "manca", radice=tmp_path)


def test_rifiuta_con_conversione_attiva(tmp_path):
    a = crea(tmp_path, "a")
    with Blocco(a / NOME_FILE):
        with pytest.raises(ErroreProgetto, match="conversione in corso"):
            elimina_libro(a, radice=tmp_path)
    assert a.is_dir()
    elimina_libro(a, radice=tmp_path)  # a blocco libero si può
    assert not a.exists()


def test_errore_di_cancellazione_in_italiano(tmp_path, monkeypatch):
    a = crea(tmp_path, "a")

    def guasta(_):
        raise PermissionError("C:\\percorso\\segreto")

    monkeypatch.setattr("project.azioni.shutil.rmtree", guasta)
    with pytest.raises(ErroreProgetto) as e:
        elimina_libro(a, radice=tmp_path)
    assert "segreto" not in str(e.value) and "aperti" in str(e.value)
