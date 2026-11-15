# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 7f-2a: crea_libri_da_testo e importa_libri. I libri si generano nel test; nessun testo vero nei messaggi."""
from pathlib import Path

import pytest

from project import azioni
from project.azioni import crea_libri_da_testo, importa_libri
from project.db import Configurazione, Progetto

SEGRETO = "ZxQuasimodoSegreto"
VOCE = "piper_paola"


@pytest.fixture
def conf() -> Configurazione:
    from engines import CATALOGO
    voce = CATALOGO[0].voci[0].id if hasattr(CATALOGO[0].voci[0], "id") else CATALOGO[0].voci[0]
    return Configurazione(voce, thread=1)


def txt(cartella: Path, nome="libro.txt", corpo=None) -> Path:
    p = cartella / nome
    p.write_text(corpo or f"Il mio libro\n\nCapitolo 1\n\nC'era una volta {SEGRETO}. Poi finì.\n", encoding="utf-8")
    return p


def test_crea_progetto_da_txt(tmp_path, conf):
    esito = crea_libri_da_testo([txt(tmp_path)], radice=tmp_path / "lib", configurazione=conf)
    assert not esito.falliti and len(esito.importati) == 1
    with Progetto.apri(esito.importati[0].cartella) as p:
        assert p.libro().configurazione == conf
        assert len(p.capitoli()) == esito.importati[0].capitoli >= 1


def test_un_libro_fallito_non_ferma_gli_altri(tmp_path, conf):
    cattivo = tmp_path / "vecchio.doc"
    cattivo.write_bytes(b"x")
    vuoto = txt(tmp_path, "vuoto.txt", "   \n")
    esito = crea_libri_da_testo([cattivo, vuoto, txt(tmp_path)], radice=tmp_path / "lib", configurazione=conf)
    assert len(esito.importati) == 1
    assert {f.sorgente for f in esito.falliti} == {"vecchio.doc", "vuoto.txt"}
    assert all(SEGRETO not in f.messaggio for f in esito.falliti)
    # nessuna cartella lasciata a metà
    assert len(list((tmp_path / "lib").iterdir())) == 1


def test_errore_inatteso_senza_testo_del_libro(tmp_path, conf, monkeypatch):
    def rotto(_):
        raise RuntimeError(SEGRETO)
    monkeypatch.setattr(azioni, "extract", rotto)
    esito = crea_libri_da_testo([txt(tmp_path)], radice=tmp_path / "lib", configurazione=conf)
    assert len(esito.falliti) == 1 and SEGRETO not in esito.falliti[0].messaggio
    assert "RuntimeError" in esito.falliti[0].messaggio


def test_voce_non_valida_e_pulizia(tmp_path):
    esito = crea_libri_da_testo([txt(tmp_path)], radice=tmp_path / "lib", configurazione=Configurazione("voce_che_non_c_e"))
    assert len(esito.falliti) == 1 and not esito.importati
    assert not (tmp_path / "lib").exists() or not list((tmp_path / "lib").iterdir())
    assert "voce_che_non_c_e" in esito.falliti[0].messaggio


def test_annullamento(tmp_path, conf):
    esito = crea_libri_da_testo([txt(tmp_path)], radice=tmp_path / "lib", configurazione=conf, annulla=lambda: True)
    assert esito.annullato and not esito.importati


def test_elenco_vuoto(tmp_path):
    from project.errori import ErroreProgetto
    with pytest.raises(ErroreProgetto):
        crea_libri_da_testo([], radice=tmp_path)


def test_importa_libri_smista(tmp_path, conf, monkeypatch):
    chiamate = []

    def finto_audio(percorsi, **kw):
        chiamate.append([Path(p).name for p in percorsi])
        return azioni.EsitoImportazione([], [azioni.ImportazioneFallita("audio", "x")])
    monkeypatch.setattr(azioni, "importa_percorsi", finto_audio)
    cartella_audio = tmp_path / "zip_finto"
    cartella_audio.mkdir()
    esito = importa_libri([txt(tmp_path), cartella_audio], radice=tmp_path / "lib", configurazione=conf)
    assert chiamate == [["zip_finto"]]  # il testo non va all'importatore audio
    assert len(esito.importati) == 1 and [f.sorgente for f in esito.falliti] == ["audio"]
    chiamate.clear()
    importa_libri([cartella_audio], radice=tmp_path / "lib2")
    assert chiamate == [["zip_finto"]]
