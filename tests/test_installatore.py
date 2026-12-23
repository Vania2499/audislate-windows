# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
import re
from pathlib import Path

import pytest

from tools.crea_installatore import ErroreInstallatore, controlla_pacchetto

RADICE = Path(__file__).resolve().parent.parent
ISS = RADICE / "installer" / "audislate.iss"


def _testo():
    return ISS.read_text(encoding="utf-8")


def test_versione_e_privilegi():
    t = _testo()
    assert '#define Versione "0.1.2"' in t
    assert "PrivilegesRequired=lowest" in t


def test_file_citati_esistono():
    t = _testo()
    base = ISS.parent
    icona = re.search(r"SetupIconFile=(.+)", t).group(1).strip()
    assert (base / icona).is_file()


def test_esclude_portable_e_dati():
    t = _testo()
    assert re.search(r'Excludes: "[^"]*portable\.txt', t)
    assert re.search(r'Excludes: "[^"]*\bdati\b', t)


def test_nessun_percorso_personale():
    t = _testo().lower()
    assert "c:\\users" not in t


def _finto(base):
    (base / "Audislate.exe").write_bytes(b"exe")
    return base


def test_controlla_pacchetto_ok(tmp_path):
    controlla_pacchetto(_finto(tmp_path))


def test_errore_senza_exe(tmp_path):
    with pytest.raises(ErroreInstallatore, match="PyInstaller"):
        controlla_pacchetto(tmp_path)


def test_errore_con_portable_o_dati(tmp_path):
    p = _finto(tmp_path)
    (p / "portable.txt").write_text("x")
    with pytest.raises(ErroreInstallatore, match="portable.txt"):
        controlla_pacchetto(p)
    (p / "portable.txt").unlink()
    (p / "dati").mkdir()
    with pytest.raises(ErroreInstallatore, match="dati"):
        controlla_pacchetto(p)
