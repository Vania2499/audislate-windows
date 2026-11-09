"""Fase 7b: pagina Libreria (senza schermo: Qt «offscreen»; importazione ed Esplora file sono funzioni finte)."""
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

pytest.importorskip("PySide6")

from PySide6.QtCore import QMimeData, QUrl  # noqa: E402

from gui import crea_applicazione  # noqa: E402
from project import Configurazione, Progetto  # noqa: E402
from project.azioni import EsitoImportazione, ImportazioneFallita, LibroImportato  # noqa: E402
from project.errori import ErroreProgetto  # noqa: E402
from test_project_db import libro_preparato  # noqa: E402
from ui import testi  # noqa: E402
from ui.finestra import FinestraPrincipale  # noqa: E402
from ui.libreria import PaginaLibreria, leggi_libreria  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return crea_applicazione(["prova"])


def crea(radice, nome):
    Progetto.crea(radice / nome, libro_preparato(), Configurazione("kokoro_if_sara")).chiudi()


def attendi(app, pagina):
    while pagina._thread is not None:
        app.processEvents()


def test_libreria_assente_o_vuota(tmp_path):
    assert leggi_libreria(tmp_path / "non_esiste") == ([], 0)
    assert leggi_libreria(tmp_path) == ([], 0)


def test_legge_i_libri_e_salta_le_cartelle_rovinate(tmp_path):
    crea(tmp_path, "a")
    crea(tmp_path, "b")
    (tmp_path / "rotta").mkdir()
    schede, illeggibili = leggi_libreria(tmp_path)
    assert len(schede) == 2 and illeggibili == 1
    assert schede[0].titolo == "Libro di prova" and schede[0].capitoli == 5 and not schede[0].solo_audio


def test_pagina_vuota_poi_con_libri(app, tmp_path):
    p = PaginaLibreria(tmp_path)
    assert p.griglia.count() == 0 and p._pila.currentIndex() == 1
    crea(tmp_path, "a")
    p.aggiorna()
    assert p.griglia.count() == 1 and p._pila.currentIndex() == 0
    assert testi.capitoli_testo(5) in p.griglia.item(0).text()


def test_pagina_segnala_le_cartelle_illeggibili(app, tmp_path):
    (tmp_path / "rotta").mkdir()
    p = PaginaLibreria(tmp_path)
    assert not p.messaggio.isHidden()
    assert testi.LIBRERIA_ILLEGGIBILI.format(n=1) == p.messaggio.text()


def test_drop_importa_e_aggiorna(app, tmp_path):
    chiamate = []

    def finta(percorsi, *, radice):
        chiamate.append((list(percorsi), radice))
        crea(tmp_path, "nuovo")
        return EsitoImportazione([LibroImportato(tmp_path / "nuovo", "Titolo", 3, ["Un avviso."])],
                                 [ImportazioneFallita("rotto.zip", "Zip non valido.")])

    p = PaginaLibreria(tmp_path, importa=finta)
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(tmp_path / "x.zip"))])
    e = type("E", (), {"mimeData": lambda s: mime, "acceptProposedAction": lambda s: None})()
    p.dropEvent(e)
    attendi(app, p)
    assert [([Path(x) for x in a], r) for a, r in chiamate] == [([tmp_path / "x.zip"], tmp_path)]
    assert p.griglia.count() == 1
    testo = p.messaggio.text()
    assert testi.LIBRERIA_ESITO_IMPORTATI.format(n=1) in testo
    assert "rotto.zip" in testo and "Un avviso." in testo
    assert p.pulsante.isEnabled()


def test_errore_di_importazione_in_italiano_e_pulsante_riattivato(app, tmp_path):
    def finta(percorsi, *, radice):
        raise ErroreProgetto("FFmpeg non trovato.")

    p = PaginaLibreria(tmp_path, importa=finta)
    p.importa(["a.zip"])
    attendi(app, p)
    assert p.messaggio.text() == "FFmpeg non trovato."
    assert p.pulsante.isEnabled()


def test_errore_imprevisto_mostra_solo_il_tipo(app, tmp_path):
    def finta(percorsi, *, radice):
        raise RuntimeError("TESTO-RISERVATO")

    p = PaginaLibreria(tmp_path, importa=finta)
    p.importa(["a.zip"])
    attendi(app, p)
    assert "RuntimeError" in p.messaggio.text() and "TESTO-RISERVATO" not in p.messaggio.text()


def test_mostra_in_esplora_dal_menu(app, tmp_path):
    crea(tmp_path, "a")
    aperti = []
    p = PaginaLibreria(tmp_path, esplora=aperti.append)
    p.mostra_in_esplora(p.griglia.item(0))
    assert aperti == [str(tmp_path / "a")]


def test_errore_di_esplora_si_mostra(app, tmp_path):
    crea(tmp_path, "a")

    def guasta(_):
        raise ErroreProgetto("Il file o la cartella non esiste più.")

    p = PaginaLibreria(tmp_path, esplora=guasta)
    p.mostra_in_esplora(p.griglia.item(0))
    assert p.messaggio.text() == "Il file o la cartella non esiste più."


def test_finestra_ha_la_libreria_vera(app):
    f = FinestraPrincipale()
    assert isinstance(f.pagine.widget(0).libreria, PaginaLibreria)


def test_importa_di_predefinito_crea_libri_da_testo(app, tmp_path, monkeypatch):
    """Un .txt trascinato nella Libreria diventa un libro da convertire (voce delle Impostazioni, senza FFmpeg)."""
    from project import azioni, impostazioni
    monkeypatch.setattr(azioni, "leggi_impostazioni", lambda: impostazioni.EsitoLettura(impostazioni.Impostazioni()))
    libro = tmp_path / "prova.txt"
    libro.write_text("Titolo\n\nCapitolo 1\n\nUna frase di prova. Un'altra frase.\n", encoding="utf-8")
    radice = tmp_path / "lib"
    p = PaginaLibreria(radice)
    p.importa([str(libro)])
    attendi(app, p)
    assert p.griglia.count() == 1
    assert testi.LIBRERIA_ESITO_IMPORTATI.format(n=1) in p.messaggio.text()
    assert "Solo audio" not in p.griglia.item(0).text()
