# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 7b: pagina Libreria (senza schermo: Qt «offscreen»; importazione ed Esplora file sono funzioni finte)."""
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

pytest.importorskip("PySide6")

from PySide6.QtCore import QMimeData, Qt, QUrl  # noqa: E402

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


def test_elimina_con_conferma(app, tmp_path):
    crea(tmp_path, "a")
    crea(tmp_path, "b")
    chieste, tolte = [], []
    p = PaginaLibreria(tmp_path, elimina=lambda c, radice=None: tolte.append(c),
                       conferma=lambda t: chieste.append(t) or True)
    voce = p.griglia.item(0)
    cartella = voce.data(Qt.UserRole)
    p.elimina_libro_voce(voce)
    assert len(chieste) == 1 and tolte == [cartella]


def test_elimina_annullata_non_tocca_nulla(app, tmp_path):
    crea(tmp_path, "a")
    tolte = []
    p = PaginaLibreria(tmp_path, elimina=lambda c, radice=None: tolte.append(c), conferma=lambda t: False)
    p.elimina_libro_voce(p.griglia.item(0))
    assert tolte == [] and p.griglia.count() == 1


def test_elimina_vera_aggiorna_la_griglia(app, tmp_path):
    crea(tmp_path, "a")
    crea(tmp_path, "b")
    p = PaginaLibreria(tmp_path, conferma=lambda t: True)
    p.elimina_libro_voce(p.griglia.item(0))
    assert p.griglia.count() == 1 and len(list(tmp_path.iterdir())) == 1


def test_errore_di_eliminazione_si_mostra(app, tmp_path):
    crea(tmp_path, "a")

    def guasta(c, radice=None):
        raise ErroreProgetto("C'è una conversione in corso per questo libro: annullala prima di eliminarlo.")

    p = PaginaLibreria(tmp_path, elimina=guasta, conferma=lambda t: True)
    p.elimina_libro_voce(p.griglia.item(0))
    assert "conversione in corso" in p.messaggio.text() and p.griglia.count() == 1


def test_finestra_ha_la_libreria_vera(app):
    f = FinestraPrincipale()
    assert isinstance(f.pagine.widget(0).libreria, PaginaLibreria)


def test_un_documento_di_testo_passa_alla_procedura_guidata(app, tmp_path):
    """Un .txt trascinato nella Libreria non crea subito un libro: lo prende la procedura guidata (7h-3)."""
    libro = tmp_path / "prova.txt"
    libro.write_text("Titolo\n\nCapitolo 1\n\nUna frase di prova.\n", encoding="utf-8")
    chiamate, richieste = [], []
    p = PaginaLibreria(tmp_path / "lib", importa=lambda *a, **k: chiamate.append(a))
    p.documento_richiesto.connect(richieste.append)
    p.importa([str(libro)])
    assert richieste == [str(libro)] and chiamate == [] and p._thread is None and p.griglia.count() == 0


def test_testo_e_resto_si_separano_e_i_documenti_in_piu_sono_segnalati(app, tmp_path):
    uno, due, audio = (tmp_path / n for n in ("a.txt", "b.txt", "c.mp3"))
    for f in (uno, due, audio):
        f.write_text("x")
    visti, richieste = [], []

    def finta(percorsi, radice=None):
        visti.append(list(percorsi))
        return EsitoImportazione([], [])

    p = PaginaLibreria(tmp_path / "lib", importa=finta)
    p.documento_richiesto.connect(richieste.append)
    p.importa([str(uno), str(due), str(audio)])
    attendi(app, p)
    assert richieste == [str(uno)] and visti == [[str(audio)]]
    assert testi.LIBRERIA_UN_DOCUMENTO in p.messaggio.text()
