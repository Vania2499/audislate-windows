# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
import zipfile

import pytest

from tools.crea_portable import ErrorePortable, crea_portable


def _finto_pacchetto(base):
    pacchetto = base / "Audislate"
    (pacchetto / "_internal").mkdir(parents=True)
    (pacchetto / "Audislate.exe").write_bytes(b"exe")
    (pacchetto / "_internal" / "lib.dll").write_bytes(b"dll")
    return pacchetto


def test_zip_con_portable_e_file(tmp_path):
    pacchetto = _finto_pacchetto(tmp_path)
    destinazione = tmp_path / "Audislate-portable.zip"
    n, byte = crea_portable(pacchetto, destinazione)
    with zipfile.ZipFile(destinazione) as zf:
        nomi = set(zf.namelist())
    assert nomi == {"Audislate/portable.txt", "Audislate/Audislate.exe", "Audislate/_internal/lib.dll"}
    assert n == 3
    assert byte == destinazione.stat().st_size
    assert not (pacchetto / "portable.txt").exists()
    assert not list(tmp_path.glob("*.tmp"))


def test_errore_senza_exe(tmp_path):
    pacchetto = _finto_pacchetto(tmp_path)
    (pacchetto / "Audislate.exe").unlink()
    with pytest.raises(ErrorePortable, match="PyInstaller"):
        crea_portable(pacchetto, tmp_path / "z.zip")


def test_errore_con_portable_gia_presente(tmp_path):
    pacchetto = _finto_pacchetto(tmp_path)
    (pacchetto / "portable.txt").write_text("x")
    with pytest.raises(ErrorePortable, match="portable.txt"):
        crea_portable(pacchetto, tmp_path / "z.zip")


def test_errore_con_cartella_dati(tmp_path):
    pacchetto = _finto_pacchetto(tmp_path)
    (pacchetto / "dati").mkdir()
    with pytest.raises(ErrorePortable, match="dati"):
        crea_portable(pacchetto, tmp_path / "z.zip")


def test_seconda_esecuzione_sovrascrive(tmp_path):
    pacchetto = _finto_pacchetto(tmp_path)
    destinazione = tmp_path / "z.zip"
    crea_portable(pacchetto, destinazione)
    (pacchetto / "extra.txt").write_bytes(b"e")
    n, _ = crea_portable(pacchetto, destinazione)
    assert n == 4
    with zipfile.ZipFile(destinazione) as zf:
        assert "Audislate/extra.txt" in zf.namelist()
