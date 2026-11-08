"""Fase 7c: pagina Dettaglio libro (Qt «offscreen»)."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

pytest.importorskip("PySide6")

from gui import crea_applicazione  # noqa: E402
from project import Configurazione, Progetto  # noqa: E402
from project.errori import ErroreProgetto  # noqa: E402
from test_project_db import libro_preparato  # noqa: E402
from ui import testi  # noqa: E402
from ui.dettaglio import PaginaDettaglio, leggi_dettaglio  # noqa: E402
from ui.finestra import SezioneLibreria  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return crea_applicazione(["prova"])


@pytest.fixture
def cartella(tmp_path):
    Progetto.crea(tmp_path / "a", libro_preparato(), Configurazione("kokoro_if_sara")).chiudi()
    return tmp_path / "a"


def test_legge_il_dettaglio(cartella):
    d = leggi_dettaglio(cartella)
    assert d.titolo == "Libro di prova" and d.voce == "kokoro_if_sara" and not d.solo_audio
    assert len(d.capitoli) == 5 and d.completati == 0
    assert all(c.stato in testi.STATI_CAPITOLO for c in d.capitoli)


def test_cartella_rovinata_da_errore_in_italiano(tmp_path):
    (tmp_path / "rotta").mkdir()
    with pytest.raises(ErroreProgetto):
        leggi_dettaglio(tmp_path / "rotta")


def test_pagina_selezione(app, cartella):
    p = PaginaDettaglio()
    p.carica(cartella)
    assert p.elenco.count() == 5 and not p.scorciatoie.isHidden()
    ordini = [c.ordine for c in p.dettaglio.capitoli]
    da_fare = [c.ordine for c in p.dettaglio.capitoli if c.stato == "da_fare"]
    p._seleziona(lambda s: False)
    assert p.selezionati() == []
    p._seleziona(lambda s: True)
    assert p.selezionati() == ordini
    p._seleziona(lambda s: s == "da_fare")
    assert p.selezionati() == da_fare


def test_pagina_illeggibile_mostra_messaggio(app, tmp_path):
    (tmp_path / "rotta").mkdir()
    p = PaginaDettaglio()
    p.carica(tmp_path / "rotta")
    assert p.dettaglio is None and not p.messaggio.isHidden()


def test_durata_testo():
    assert testi.durata_testo(None) == "" and testi.durata_testo(65) == "1:05" and testi.durata_testo(3725) == "1:02:05"


def test_sezione_apre_e_chiude(app, cartella):
    s = SezioneLibreria()
    s.apri_libro(str(cartella))
    assert s.currentWidget() is s.dettaglio
    s.dettaglio.torna.click()
    assert s.currentWidget() is s.libreria
