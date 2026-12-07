# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 7a: fondamenta dell'interfaccia (senza schermo: Qt «offscreen»)."""
import ast
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

pytest.importorskip("PySide6")

from gui import crea_applicazione  # noqa: E402
from ui import testi  # noqa: E402
from ui.finestra import FinestraPrincipale, pagine  # noqa: E402
from ui.icona import icona_app  # noqa: E402
from ui.tema import foglio_di_stile  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return crea_applicazione(["prova"])


def test_testi_senza_nomi_ripetuti():
    albero = ast.parse((Path(testi.__file__).parent / "lingue" / "it.py").read_text(encoding="utf-8"))
    nomi = [t.id for n in albero.body if isinstance(n, ast.Assign) for t in n.targets]
    assert len(nomi) == len(set(nomi))


def test_etichette_di_navigazione_non_vuote_e_distinte():
    etichette = [testi.NAV_LIBRERIA, testi.NAV_CONVERTI, testi.NAV_IMPOSTAZIONI]
    assert all(isinstance(e, str) and e.strip() for e in etichette)
    assert len(set(etichette)) == len(etichette)


def test_foglio_di_stile_ha_i_colori(app):
    assert "#7C3AED" in foglio_di_stile()


def test_icona_non_vuota(app):
    assert not icona_app().isNull()
    assert not icona_app().pixmap(64).isNull()


def test_finestra_si_apre_sulla_libreria(app):
    f = FinestraPrincipale()
    assert f.windowTitle() == testi.APP_NOME
    assert len(f.bottoni) == len(pagine()) == f.pagine.count() == 3
    assert f.pagine.currentIndex() == 0
    assert f.bottoni[0].isChecked()


def test_navigazione_cambia_pagina_e_un_solo_bottone_attivo(app):
    f = FinestraPrincipale()
    for i, b in enumerate(f.bottoni):
        b.click()
        assert f.pagine.currentIndex() == i
        assert [x.isChecked() for x in f.bottoni].count(True) == 1
