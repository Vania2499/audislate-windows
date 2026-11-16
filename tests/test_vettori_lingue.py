# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""A2: i vettori condivisi con l'Android devono corrispondere al motore Python e ai pacchetti attuali."""
import importlib.util
from pathlib import Path

import pytest

RADICE = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("genera_vettori_lingue", RADICE / "tools" / "genera_vettori_lingue.py")
genera = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(genera)


@pytest.mark.parametrize("lingua", genera.LINGUE)
def test_vettori_aggiornati(lingua):
    percorso = genera.DESTINAZIONE / f"{lingua}.json"
    atteso = genera._serializza(genera._vettori_pacchetto(lingua))
    assert percorso.is_file(), "Mancano i vettori: eseguire tools/genera_vettori_lingue.py"
    assert percorso.read_bytes().decode("utf-8").replace("\r\n", "\n") == atteso, (
        "Vettori vecchi: eseguire tools/genera_vettori_lingue.py e poi tools/sincronizza_android.py")
