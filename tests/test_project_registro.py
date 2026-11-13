# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
import logging
import logging.handlers
import sys

import pytest

from project import registro as r


@pytest.fixture
def pulito():
    logger = logging.getLogger(r.NOME_LOGGER)
    prima, hook = list(logger.handlers), sys.excepthook
    for h in prima:
        logger.removeHandler(h)
    yield logger
    for h in list(logger.handlers):
        h.close()
        logger.removeHandler(h)
    for h in prima:
        logger.addHandler(h)
    sys.excepthook = hook


def test_crea_file_e_scrive(tmp_path, pulito):
    r.configura_registro(tmp_path)
    r.registro().info("Prova %d", 3)
    for h in pulito.handlers:
        h.flush()
    assert "Prova 3" in (tmp_path / r.NOME_FILE).read_text(encoding="utf-8")


def test_configura_due_volte_un_solo_gestore(tmp_path, pulito):
    r.configura_registro(tmp_path)
    r.configura_registro(tmp_path)
    assert len(pulito.handlers) == 1


def test_cartella_da_localappdata(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert r.cartella_registri() == tmp_path / "Audislate" / "registri"


def test_rotazione(tmp_path, pulito, monkeypatch):
    monkeypatch.setattr(r, "DIMENSIONE_MAX", 300)
    r.configura_registro(tmp_path)
    for i in range(50):
        r.registro().info("riga numero %d con un po' di riempimento", i)
    assert (tmp_path / (r.NOME_FILE + ".1")).exists()


def test_excepthook_senza_messaggio(tmp_path, pulito):
    r.configura_registro(tmp_path)
    try:
        raise ValueError("TESTO SEGRETO DEL LIBRO")
    except ValueError:
        sys.excepthook(*sys.exc_info())
    for h in pulito.handlers:
        h.flush()
    contenuto = (tmp_path / r.NOME_FILE).read_text(encoding="utf-8")
    assert "ValueError" in contenuto
    assert "SEGRETO" not in contenuto


def test_cartella_non_scrivibile_non_solleva(tmp_path, pulito):
    file = tmp_path / "file"
    file.write_text("x")
    r.configura_registro(file / "sotto")  # un file al posto della cartella
    assert not pulito.handlers
