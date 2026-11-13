# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Icone dei pulsanti (7i-E4)."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

pytest.importorskip("PySide6")

from PySide6.QtGui import QIcon  # noqa: E402

from gui import crea_applicazione  # noqa: E402
from ui.icona import ICONE_PULSANTE, icona_pulsante  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return crea_applicazione(["prova"])


@pytest.mark.parametrize("nome", ICONE_PULSANTE)
def test_icona_pulsante_disegnata(app, nome):
    i = icona_pulsante(nome)
    assert not i.isNull()
    assert not i.pixmap(18).isNull()
    assert not i.pixmap(18, QIcon.Disabled).isNull()


def test_icona_pulsante_sconosciuta(app):
    with pytest.raises(ValueError):
        icona_pulsante("inesistente")


def test_pulsanti_con_icona(app, tmp_path):
    from ui.dettaglio import PaginaDettaglio
    from ui.procedura_guidata import ProceduraGuidata

    g = ProceduraGuidata()
    assert not g.indietro.icon().isNull()
    d = PaginaDettaglio()
    assert not d.esporta.icon().isNull() and not d.converti.icon().isNull()
