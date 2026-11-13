# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 7g-1: comprimi_libro_azione e esporta_libro_azione (senza GUI). FFmpeg vero per la compressione, file finti per l'esportazione."""
import zipfile

import pytest

from project import azioni
from project.azioni import comprimi_libro_azione, esporta_libro_azione
from project.db import Progetto
from project.errori import ErroreProgetto
from project import OpzioniCompressione
from audio import FfmpegMancante

from test_project_compressione import SEGRETO, completa, completa_tutto, ff, libro as libro_prova  # noqa: F401
from test_project_condivisione import costruisci

from project import Configurazione


@pytest.fixture(autouse=True)
def impostazioni_vuote(tmp_path, monkeypatch):
    """Impostazioni predefinite: nessun file dell'utente."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "locale"))


@pytest.fixture
def cartella(tmp_path):
    p = Progetto.crea(tmp_path / "libro", libro_prova(), Configurazione("kokoro_if_sara"))
    cartella = p.cartella
    p.chiudi()
    return cartella


def pronto(cartella):
    with Progetto.apri(cartella) as p:
        completa_tutto(p)


@pytest.fixture
def chiusure(monkeypatch):
    n = {"aperti": 0, "chiusi": 0}
    apri, chiudi = Progetto.apri, Progetto.chiudi

    def a(*x, **k):
        n["aperti"] += 1
        return apri(*x, **k)

    def c(self):
        n["chiusi"] += 1
        return chiudi(self)

    monkeypatch.setattr(Progetto, "apri", staticmethod(a))
    monkeypatch.setattr(Progetto, "chiudi", c)
    return n


# ---------- compressione ----------

@pytest.mark.ffmpeg
def test_compressione_poi_riuso(ff, cartella):
    pronto(cartella)
    e = comprimi_libro_azione(cartella, ffmpeg=ff)
    assert (e.fatti, e.riusati, e.obsoleti, e.non_pronti, e.annullato, e.m4b) == (3, 0, 0, 0, False, None)
    e = comprimi_libro_azione(cartella, ffmpeg=ff)
    assert (e.fatti, e.riusati) == (0, 3)


@pytest.mark.ffmpeg
def test_avanzamento_arriva_al_totale(ff, cartella):
    pronto(cartella)
    visti = []
    comprimi_libro_azione(cartella, ffmpeg=ff, avanzamento=lambda a, b: visti.append((a, b)))
    assert visti[-1] == (3, 3)


@pytest.mark.ffmpeg
def test_opzioni_dalle_impostazioni_se_mancano(ff, cartella):
    pronto(cartella)
    comprimi_libro_azione(cartella, ffmpeg=ff)  # predefinito: m4a
    with Progetto.apri(cartella) as p:
        assert {r.formato for r in p.compressi()} == {"m4a"}
    comprimi_libro_azione(cartella, ffmpeg=ff, opzioni=OpzioniCompressione("opus"))
    with Progetto.apri(cartella) as p:
        assert {r.formato for r in p.compressi()} == {"m4a", "opus"}


@pytest.mark.ffmpeg
def test_annullamento_non_solleva(ff, cartella):
    pronto(cartella)
    e = comprimi_libro_azione(cartella, ffmpeg=ff, annulla=lambda: True)
    assert e.annullato is True and e.fatti == 0


@pytest.mark.ffmpeg
def test_m4b_con_libro_completo(ff, cartella):
    pronto(cartella)
    e = comprimi_libro_azione(cartella, ffmpeg=ff, m4b=True)
    assert e.m4b is not None and e.m4b.percorso.is_file() and e.m4b.capitoli == 3 and not e.avvisi


@pytest.mark.ffmpeg
def test_m4b_con_libro_incompleto_da_avviso_e_tiene_i_m4a(ff, cartella):
    with Progetto.apri(cartella) as p:
        completa(p, 1)
    e = comprimi_libro_azione(cartella, ffmpeg=ff, m4b=True)
    assert e.fatti == 1 and e.non_pronti == 2 and e.m4b is None
    assert len(e.avvisi) == 1 and "M4B" in e.avvisi[0]


@pytest.mark.ffmpeg
def test_file_obsoleti_contati_e_rifatti_solo_su_richiesta(ff, cartella):
    pronto(cartella)
    comprimi_libro_azione(cartella, ffmpeg=ff)
    with Progetto.apri(cartella) as p:
        for r in p.compressi():
            p.percorso(r.file).unlink()
    e = comprimi_libro_azione(cartella, ffmpeg=ff)
    assert (e.fatti, e.obsoleti) == (0, 3)
    e = comprimi_libro_azione(cartella, ffmpeg=ff, rifai=True)
    assert (e.fatti, e.obsoleti) == (3, 0)


def test_senza_ffmpeg_errore_prima_di_aprire(cartella, monkeypatch, chiusure):
    def manca():
        raise FfmpegMancante()

    monkeypatch.setattr(azioni, "trova_ffmpeg", manca)
    with pytest.raises(FfmpegMancante):
        comprimi_libro_azione(cartella)
    assert chiusure["aperti"] == 0


def test_libro_solo_audio_rifiutato_e_progetto_chiuso(cartella, monkeypatch, chiusure):
    monkeypatch.setattr(azioni, "_solo_audio", lambda p: True)
    with pytest.raises(ErroreProgetto, match="solo audio"):
        comprimi_libro_azione(cartella, ffmpeg=object())
    assert chiusure["aperti"] == chiusure["chiusi"] == 1


def test_progetto_chiuso_anche_dopo_un_errore(cartella, monkeypatch, chiusure):
    def rotto(*a, **k):
        raise ErroreProgetto("Errore di prova.")

    monkeypatch.setattr(azioni, "comprimi_libro", rotto)
    with pytest.raises(ErroreProgetto):
        comprimi_libro_azione(cartella, ffmpeg=object())
    assert chiusure["aperti"] == chiusure["chiusi"] == 1


def test_progetto_inesistente_errore_italiano(tmp_path):
    with pytest.raises(ErroreProgetto) as e:
        comprimi_libro_azione(tmp_path / "non_c_e", ffmpeg=object())
    assert str(tmp_path) not in str(e.value)


# ---------- esportazione ----------

def test_esporta_zip_con_formato_delle_impostazioni(tmp_path, chiusure):
    costruisci(tmp_path).chiudi()
    dest = tmp_path / "fuori" / "libro.zip"
    r = esporta_libro_azione(tmp_path / "p", dest, avanzamento=lambda a, b: None)
    assert r.annullato is False and r.esito.capitoli == 3 and dest.is_file()
    assert any(n.endswith(".m4a") for n in zipfile.ZipFile(dest).namelist())
    assert chiusure["chiusi"] >= 1 and chiusure["aperti"] == 1


def test_esporta_con_formato_esplicito(tmp_path):
    costruisci(tmp_path, formati=("opus",)).chiudi()
    dest = tmp_path / "libro.zip"
    r = esporta_libro_azione(tmp_path / "p", dest, formato="opus")
    assert any(n.endswith(".opus") for n in zipfile.ZipFile(dest).namelist())
    assert r.esito.avvisi  # Opus non provato sull'Android


def test_esportazione_annullata_non_solleva_e_non_lascia_file(tmp_path):
    costruisci(tmp_path).chiudi()
    dest = tmp_path / "libro.zip"
    r = esporta_libro_azione(tmp_path / "p", dest, annulla=lambda: True)
    assert r.annullato is True and r.esito is None
    assert not dest.exists() and not list(tmp_path.glob("*.parziale"))


def test_esporta_libro_incompleto_errore_chiaro_e_progetto_chiuso(tmp_path, chiusure):
    costruisci(tmp_path, ordini=(1,)).chiudi()
    chiusure["aperti"] = chiusure["chiusi"] = 0
    with pytest.raises(ErroreProgetto) as e:
        esporta_libro_azione(tmp_path / "p", tmp_path / "libro.zip")
    assert SEGRETO not in str(e.value) and str(tmp_path) not in str(e.value)
    assert chiusure["aperti"] == chiusure["chiusi"] == 1
