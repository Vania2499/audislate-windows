# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 8g-1: radice dei dati normale o portable."""
import percorsi
from audio.ffmpeg import cartella_strumenti
from engines.scarico import cartella_dati
from project.db import cartella_progetti
from project.impostazioni import cartella_impostazioni
from project.registro import cartella_registri


def test_senza_marcatore_non_e_portable(tmp_path):
    assert percorsi.e_portable(tmp_path) is False


def test_con_marcatore_e_portable(tmp_path):
    (tmp_path / percorsi.NOME_MARCATORE).write_text("", encoding="utf-8")
    assert percorsi.e_portable(tmp_path) is True


def test_marcatore_cartella_non_conta(tmp_path):
    (tmp_path / percorsi.NOME_MARCATORE).mkdir()
    assert percorsi.e_portable(tmp_path) is False


def test_radice_normale_usa_localappdata(monkeypatch, tmp_path):
    app = tmp_path / "app"
    app.mkdir()
    monkeypatch.setattr(percorsi, "cartella_app", lambda: app)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "locale"))
    assert percorsi.radice_dati() == tmp_path / "locale" / "Audislate"


def test_radice_portable_usa_dati_accanto_all_app(monkeypatch, tmp_path):
    app = tmp_path / "app"
    app.mkdir()
    (app / percorsi.NOME_MARCATORE).write_text("", encoding="utf-8")
    monkeypatch.setattr(percorsi, "cartella_app", lambda: app)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "locale"))
    assert percorsi.radice_dati() == app / "dati"


def test_le_cinque_cartelle_seguono_la_radice(monkeypatch, tmp_path):
    app = tmp_path / "app"
    app.mkdir()
    (app / percorsi.NOME_MARCATORE).write_text("", encoding="utf-8")
    monkeypatch.setattr(percorsi, "cartella_app", lambda: app)
    radice = app / "dati"
    assert cartella_strumenti() == radice / "strumenti"
    assert cartella_dati() == radice / "modelli"
    assert cartella_progetti() == radice / "progetti"
    assert cartella_impostazioni() == radice
    assert cartella_registri() == radice / "registri"


def test_nel_repository_non_c_il_marcatore():
    assert not percorsi.e_portable(), "portable.txt nella cartella del progetto: i test userebbero dati/"


def test_file_licenze_esiste_e_cita_qt():
    from percorsi import file_licenze
    p = file_licenze()
    assert p.is_file()
    testo = p.read_text(encoding="utf-8")
    assert "LGPL" in testo and "6.12.0" in testo
    # solo l'indirizzo noreply di GitHub e la mail del progetto (decisione del 2026-12-22)
    assert testo.replace("@users.noreply.github.com", "").replace("audislate@gmail.com", "").count("@") == 0
    for nome in ("LGPL-3.0.txt", "GPL-3.0.txt"):
        assert (p.parent / "licenses" / nome).is_file()
