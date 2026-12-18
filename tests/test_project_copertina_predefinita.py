# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Copertina predefinita Audislate: disegno, file nel progetto, compressione, zip, Libreria e Dettaglio (Qt «offscreen»: i caratteri
non ci sono, quindi si controllano forme, dimensioni e colori, non le lettere)."""
import os
import threading
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

pytest.importorskip("PySide6")

from PySide6.QtGui import QImage  # noqa: E402

import project.copertina_predefinita as modulo  # noqa: E402
from audio.copertina import valida_copertina  # noqa: E402
from gui import crea_applicazione  # noqa: E402
from project import Configurazione, Progetto, prepara_copertina  # noqa: E402
from project.copertina_predefinita import (CopertinaPredefinitaNonDisponibile, file_predefinito,  # noqa: E402
                                           immagine_predefinita)
from test_project_db import libro_preparato  # noqa: E402
from ui.copertina import pixmap_copertina  # noqa: E402
from ui.libreria import COPERTINA, _icona  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return crea_applicazione(["prova"])


@pytest.fixture
def progetto(app, tmp_path):
    p = Progetto.crea(tmp_path / "p", libro_preparato(), Configurazione("kokoro_if_sara"))
    yield p
    p.chiudi()


def test_immagine_quadrata_con_bande_nere(app):
    img = immagine_predefinita("Un titolo", "Un autore", 800)
    assert img.width() == img.height() == 800
    lato = img.pixelColor(5, 400)  # banda nera a sinistra (l'immagine di base è verticale)
    assert (lato.red(), lato.green(), lato.blue()) == (0, 0, 0)
    centro = img.pixelColor(400, 400)  # il disegno al centro non è nero
    assert centro.red() + centro.green() + centro.blue() > 60


def test_mai_ingrandita_oltre_l_immagine_di_base(app):
    assert immagine_predefinita("T", "A", 5000).width() <= 1200


def test_titolo_e_autore_cambiano_l_immagine(app):
    # (offscreen non ha caratteri: le lettere sono quadratini, quindi si confrontano testi di lunghezza diversa)
    a = immagine_predefinita("Titolo", "Autore", 400)
    b = immagine_predefinita("Un titolo molto più lungo del primo", "Autore", 400)
    assert a != b
    assert immagine_predefinita("Titolo", "Autore", 400) is a  # dalla cache


def test_testi_lunghi_vuoti_e_strani_non_rompono(app):
    lungo = "Parola " * 400
    for titolo, autore in ((lungo, lungo), ("", ""), ("   ", "\n\t"), ("Ünïcödé ✓ 日本語", "Ж"),
                           ("Supercalifragilistichespiralidoso" * 5, "X")):
        img = immagine_predefinita(titolo, autore, 300)
        assert isinstance(img, QImage) and not img.isNull()


def test_file_predefinito_jpeg_quadrato_di_800_e_una_sola_volta(app, progetto):
    f = file_predefinito(progetto)
    info = valida_copertina(f.read_bytes())
    assert f.parent == progetto.cartella and f.name.startswith("copertina_predefinita_")
    assert info.tipo == "jpeg" and info.larghezza == info.altezza == 800
    mtime = f.stat().st_mtime_ns
    assert file_predefinito(progetto) == f and f.stat().st_mtime_ns == mtime
    assert not list(progetto.cartella.glob("*.tmp"))
    assert progetto.copertina() is None  # non è la copertina scelta: il pulsante «Scegli copertina» resta


def test_cambiando_titolo_il_file_si_rifa_e_il_vecchio_sparisce(app, progetto):
    primo = file_predefinito(progetto)
    progetto._con.execute("UPDATE libro SET titolo = 'Un altro titolo'")
    secondo = file_predefinito(progetto)
    assert secondo != primo and secondo.is_file() and not primo.exists()
    assert len(list(progetto.cartella.glob("copertina_predefinita_*.jpg"))) == 1


def test_si_disegna_anche_da_un_thread(app, progetto):
    # la compressione parte da un thread dell'interfaccia (e vi apre il progetto: SQLite non passa da un thread all'altro)
    esito = []
    cartella = progetto.cartella

    def lavoro():
        with Progetto.apri(cartella) as p:
            esito.append(file_predefinito(p))

    t = threading.Thread(target=lavoro)
    t.start()
    t.join(30)
    assert esito and esito[0] is not None and esito[0].is_file()


def test_senza_immagine_di_base_nessuna_copertina_e_nessun_errore(app, progetto, monkeypatch):
    monkeypatch.setattr(modulo, "BASE", Path("non_esiste.jpg"))
    assert file_predefinito(progetto) is None
    with pytest.raises(CopertinaPredefinitaNonDisponibile):
        modulo._disegna("T", "A", 400)
    assert pixmap_copertina(None, "T", "A").isNull()
    assert not _icona(None, "T", "A").isNull()  # la Libreria ripiega su un riquadro vuoto


def test_libro_importato_non_riceve_la_predefinita(app, progetto, ff_o_none):
    progetto._con.execute("UPDATE libro SET origine = 'importato'")
    assert prepara_copertina(progetto, ff_o_none) is None
    assert not list(progetto.cartella.glob("copertina_predefinita_*"))


def test_libreria_e_dettaglio_mostrano_la_predefinita(app, progetto):
    pm = pixmap_copertina(None, "Titolo", "Autore")
    assert not pm.isNull() and pm.width() == pm.height()
    icona = _icona(None, "Titolo", "Autore")
    assert icona.pixmap(COPERTINA).size() == COPERTINA
    # una copertina illeggibile vale come mancante
    rotta = progetto.cartella / "rotta.jpg"
    rotta.write_bytes(b"non e' un'immagine")
    assert not pixmap_copertina(rotta, "T", "A").isNull()


@pytest.fixture
def ff_o_none():
    return None  # per un libro importato prepara_copertina non usa FFmpeg
