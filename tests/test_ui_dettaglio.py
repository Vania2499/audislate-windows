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


# ---------------------------------------------------------------- 7g-4: Comprimi, Esporta, Mostra in Esplora file

def _pagina_con_completati(monkeypatch, cartella, quanti, **iniettati):
    """Pagina con `quanti` capitoli completati (gli altri da fare), senza toccare il database."""
    from dataclasses import replace

    import ui.dettaglio as modulo
    vero = modulo.leggi_dettaglio(cartella)
    capitoli = tuple(replace(c, stato="completato" if i < quanti else "da_fare") for i, c in enumerate(vero.capitoli))
    monkeypatch.setattr(modulo, "leggi_dettaglio", lambda c: replace(vero, capitoli=capitoli))
    p = PaginaDettaglio(**iniettati)
    p.carica(cartella)
    return p


def _aspetta(app, p):
    import time
    fine = time.time() + 30
    while p.al_lavoro() and time.time() < fine:
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()
    assert not p.al_lavoro()


def test_senza_capitoli_completati_comprimi_ed_esporta_sono_spenti(app, cartella):
    p = PaginaDettaglio()
    p.carica(cartella)
    assert not p.comprimi.isEnabled() and not p.esporta.isEnabled() and not p.m4b.isEnabled()


def test_m4b_si_accende_solo_a_libro_completo(app, cartella, monkeypatch):
    assert not _pagina_con_completati(monkeypatch, cartella, 3).m4b.isEnabled()
    p = _pagina_con_completati(monkeypatch, cartella, 5)
    assert p.m4b.isEnabled() and not p.m4b.isChecked()


def test_comprimi_parte_da_un_clic_con_la_casella_e_dice_l_esito(app, cartella, monkeypatch):
    from project.azioni import EsitoCompressione
    visti = []

    def finto(c, m4b, avanzamento, annulla):
        visti.append((c, m4b))
        avanzamento(1, 2)
        return EsitoCompressione(fatti=3, riusati=2)

    p = _pagina_con_completati(monkeypatch, cartella, 5, comprimi=finto)
    p.m4b.setChecked(True)
    p.comprimi.click()
    assert p.comprimi.text() == testi.DETTAGLIO_COMPRIMI_ANNULLA and not p.esporta.isEnabled() and not p.torna.isEnabled()
    _aspetta(app, p)
    assert visti == [(cartella, True)]
    assert p.esito.text() == testi.CONVERTI_COMPRESSO.format(n=5)
    assert p.comprimi.text() == testi.DETTAGLIO_COMPRIMI and p.comprimi.isEnabled() and p.torna.isEnabled()
    assert not p.mostra.isHidden() and p.barra.isHidden()


def test_comprimi_errori_in_italiano_senza_testo_del_libro(app, cartella, monkeypatch):
    from audio.errori import FfmpegMancante

    def manca(*a):
        raise FfmpegMancante()

    p = _pagina_con_completati(monkeypatch, cartella, 2, comprimi=manca)
    p.comprimi.click()
    _aspetta(app, p)
    assert p.esito.text() == testi.CONVERTI_MANCA_FFMPEG and p.mostra.isHidden()

    def guasto(*a):
        raise RuntimeError("TESTO SEGRETO DEL LIBRO")

    p = _pagina_con_completati(monkeypatch, cartella, 2, comprimi=guasto)
    p.comprimi.click()
    _aspetta(app, p)
    assert "RuntimeError" in p.esito.text() and "SEGRETO" not in p.esito.text()


def test_comprimi_si_puo_annullare(app, cartella, monkeypatch):
    import time
    from project.azioni import EsitoCompressione

    def lento(c, m4b, avanzamento, annulla):
        while not annulla():
            time.sleep(0.01)
        return EsitoCompressione(annullato=True)

    p = _pagina_con_completati(monkeypatch, cartella, 2, comprimi=lento)
    p.comprimi.click()
    p.comprimi.click()  # «Annulla compressione»
    _aspetta(app, p)
    assert p.esito.text() == testi.CONVERTI_COMPRESSIONE_ANNULLATA and p.mostra.isHidden()


def test_esporta_chiede_dove_salvare_e_senza_scelta_non_parte(app, cartella, monkeypatch):
    chiamate = []
    p = _pagina_con_completati(monkeypatch, cartella, 5, esporta=lambda *a: chiamate.append(a), scegli_file=lambda proposto: "")
    p.esporta.click()
    assert not p.al_lavoro() and chiamate == []


def test_esporta_zip_dice_l_esito_e_mostra_il_file(app, cartella, monkeypatch, tmp_path):
    from project.azioni import EsitoEsportazioneLibro
    from project.condivisione import EsitoEsportazione
    destinazione = tmp_path / "x.zip"
    proposti, aperti, chiamate = [], [], []

    def finto(c, dest, solo_pronti, avanzamento, annulla):
        chiamate.append((c, dest, solo_pronti))
        return EsitoEsportazioneLibro(EsitoEsportazione(Path(dest), 5))

    from pathlib import Path
    p = _pagina_con_completati(monkeypatch, cartella, 5, esporta=finto,
                               scegli_file=lambda pr: proposti.append(pr) or str(destinazione), mostra=aperti.append)
    p.esporta.click()
    _aspetta(app, p)
    assert proposti[0].endswith("_audiolibro.zip") and chiamate == [(cartella, str(destinazione), False)]
    assert p.esito.text() == testi.DETTAGLIO_ESPORTATO.format(n=5)
    p.mostra.click()
    assert aperti == [destinazione]


def test_esporta_con_capitoli_non_pronti_li_lascia_fuori_e_lo_dice(app, cartella, monkeypatch, tmp_path):
    from pathlib import Path

    from project.azioni import EsitoEsportazioneLibro
    from project.condivisione import EsitoEsportazione
    chiamate = []

    def finto(c, dest, solo_pronti, avanzamento, annulla):
        chiamate.append(solo_pronti)
        return EsitoEsportazioneLibro(EsitoEsportazione(Path(dest), 2, saltati=[3, 4, 5]))

    p = _pagina_con_completati(monkeypatch, cartella, 2, esporta=finto, scegli_file=lambda pr: str(tmp_path / "y.zip"))
    p.esporta.click()
    _aspetta(app, p)
    assert chiamate == [True]
    assert p.esito.text() == testi.DETTAGLIO_ESPORTATO_SALTATI.format(n=2, saltati=3)


def test_libro_solo_audio_ha_solo_esporta(app, tmp_path):
    from dataclasses import replace

    import ui.dettaglio as modulo
    Progetto.crea(tmp_path / "b", libro_preparato(), Configurazione("kokoro_if_sara")).chiudi()
    vero = modulo.leggi_dettaglio(tmp_path / "b")
    righe = tuple(replace(c, stato=None) for c in vero.capitoli)
    p = PaginaDettaglio()
    import pytest as _p
    with _p.MonkeyPatch.context() as m:
        m.setattr(modulo, "leggi_dettaglio", lambda c: replace(vero, solo_audio=True, capitoli=righe))
        p.carica(tmp_path / "b")
    assert p.comprimi.isHidden() and p.m4b.isHidden() and p.converti.isHidden()
    assert not p.esporta.isHidden() and p.esporta.isEnabled()
