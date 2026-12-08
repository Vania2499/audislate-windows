# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Messaggi per l'utente: ogni lingua ha le stesse chiavi e gli stessi segnaposto; ogni t("...") usa un codice vero."""
import re
import string
from pathlib import Path

import pytest

import messaggi
from messaggi import BASE, LINGUE, catalogo, t

RADICE = Path(__file__).resolve().parent.parent
PACCHETTI = ("engines", "audio", "extractors", "textprep", "project", "ui")


def _segnaposto(testo: str) -> list[str]:
    return sorted(n for _, n, _, _ in string.Formatter().parse(testo) if n)


@pytest.fixture(autouse=True)
def _ripristina():
    yield
    messaggi.imposta_lingua(BASE)


@pytest.mark.parametrize("codice", [c for c in LINGUE if c != BASE])
def test_stesse_chiavi_e_segnaposto_dell_italiano(codice):
    base, altra = catalogo(BASE), catalogo(codice)
    assert set(altra) == set(base), set(base) ^ set(altra)
    for chiave, testo in base.items():
        assert _segnaposto(altra[chiave]) == _segnaposto(testo), chiave
        assert altra[chiave].strip(), chiave


def test_i_codici_usati_nel_codice_esistono():
    usati = set()
    for pacchetto in (*PACCHETTI, "."):
        cartella = RADICE / pacchetto
        file = cartella.glob("*.py") if pacchetto == "." else cartella.rglob("*.py")
        for f in file:
            if f.name.startswith("test_"):
                continue
            usati |= set(re.findall(r'(?<![\w.])t\("([a-z_0-9]+)"', f.read_text(encoding="utf-8")))
    mancanti = usati - set(catalogo(BASE))
    assert not mancanti, mancanti


def test_codice_inesistente_alza_errore():
    with pytest.raises(KeyError):
        t("non_esiste")


def test_lingua_sconosciuta_alza_errore():
    with pytest.raises(ValueError):
        messaggi.imposta_lingua("xx")
    assert messaggi.lingua_attiva == BASE


def test_il_testo_segue_la_lingua():
    from engines.errori import ModelloMancante, SintesiFallita
    assert "non è scaricato" in str(ModelloMancante("X"))
    messaggi.imposta_lingua("en")
    assert "is not downloaded" in str(ModelloMancante("X"))
    assert "(piece 2 of 5), 40 characters" in str(SintesiFallita("m", 2, 5, 40))
    messaggi.imposta_lingua("de")
    assert "Abschnitt 2 von 5" in str(SintesiFallita("m", 2, 5, 40))


def test_gli_errori_di_audio_seguono_la_lingua(tmp_path):
    from audio import CodificaFallita, FfmpegMancante, WavNonValido
    from audio.codifica import classifica_errore, leggi_wav
    assert "non è stato trovato" in str(FfmpegMancante())
    messaggi.imposta_lingua("en")
    assert "was not found" in str(FfmpegMancante())
    assert "Compression failed: x." == str(CodificaFallita("x"))
    assert classifica_errore(1, "No space left on device") == "the disk is full"
    with pytest.raises(WavNonValido) as e:
        leggi_wav(tmp_path / "manca.wav")
    assert e.value.motivo == "the file cannot be found"
    messaggi.imposta_lingua("fr")
    assert str(CodificaFallita("x")) == "La compression a échoué : x."


def test_gli_errori_e_gli_avvisi_degli_estrattori_seguono_la_lingua(tmp_path):
    from extractor import ExtractionError, extract
    manca = tmp_path / "manca.txt"
    vuoto = tmp_path / "vuoto.txt"
    vuoto.write_text("   ", encoding="utf-8")
    sconosciuto = tmp_path / "libro.xyz"
    sconosciuto.write_text("x", encoding="utf-8")
    with pytest.raises(ExtractionError) as e:
        extract(manca)
    assert str(e.value) == "File non trovato: manca.txt"
    messaggi.imposta_lingua("en")
    with pytest.raises(ExtractionError) as e:
        extract(manca)
    assert str(e.value) == "File not found: manca.txt"
    with pytest.raises(ExtractionError) as e:
        extract(vuoto)
    assert "is empty or contains no text" in str(e.value)
    with pytest.raises(ExtractionError) as e:
        extract(sconosciuto)
    assert "is not supported" in str(e.value)
    messaggi.imposta_lingua("de")
    with pytest.raises(ExtractionError) as e:
        extract(tmp_path / "a.doc")
    assert "nicht gefunden" in str(e.value)


def test_gli_avvisi_di_textprep_seguono_la_lingua():
    from extractors.modelli import Book, Chapter
    from textprep import prepara_libro
    libro = Book(titolo="T", capitoli=[Chapter("A", "", 0, "x")])
    assert prepara_libro(libro).avvisi == ["Capitoli che non si leggono: 1 su 1."]
    messaggi.imposta_lingua("en")
    assert prepara_libro(libro).avvisi == ["Chapters that are not read: 1 of 1."]


def test_ogni_stato_ha_un_nome_in_ogni_lingua():
    from project.db import STATI_CAPITOLO, STATI_LAVORO
    from project.errori import nome_stato
    for codice in LINGUE:
        messaggi.imposta_lingua(codice)
        for stato in {*STATI_CAPITOLO, *STATI_LAVORO}:
            assert nome_stato(stato)
    messaggi.imposta_lingua("en")
    assert nome_stato("da_fare") == "to do"


def test_gli_errori_del_progetto_seguono_la_lingua():
    from project.errori import LavoroGiaAttivo, LibroIncompleto
    assert "conversione in corso" in str(LavoroGiaAttivo())
    messaggi.imposta_lingua("en")
    assert "already running" in str(LavoroGiaAttivo())
    assert "2 chapters are still" in str(LibroIncompleto([3, 4], 5))


def test_importazione_ed_esportazione_seguono_la_lingua(tmp_path):
    from project.azioni import importa_percorsi
    from project.errori import ErroreProgetto
    with pytest.raises(ErroreProgetto) as e:
        importa_percorsi([])
    assert str(e.value) == "Non c'è niente da importare."
    messaggi.imposta_lingua("es")
    with pytest.raises(ErroreProgetto) as e:
        importa_percorsi([])
    assert str(e.value) == "No hay nada que importar."
    messaggi.imposta_lingua("de")
    assert t("cmp_motivo_sparito") == "Die Datei ist nicht mehr da."


def test_durate_stima_e_chiave_seguono_la_lingua():
    from project.stima import formatta_durata
    from project.chiave_google import ErroreChiave, _pulisci
    from project.procedura import avviso_lingua
    assert formatta_durata(70) == "circa 1 minuto" and formatta_durata(3600 * 2) == "circa 2 ore"
    assert avviso_lingua("it") is None
    messaggi.imposta_lingua("en")
    assert formatta_durata(70) == "about 1 minute" and formatta_durata(3600 + 20 * 60) == "about 1 hour and 20 minutes"
    assert "(German)" in avviso_lingua("de")
    with pytest.raises(ErroreChiave, match="empty"):
        _pulisci("  ")
    messaggi.imposta_lingua("fr")
    assert formatta_durata(30) == "moins d'une minute"


def test_la_lingua_arriva_al_processo_lavoratore(monkeypatch):
    messaggi.imposta_lingua("it")
    assert messaggi.lingua_da_ambiente({}) is False and messaggi.lingua_attiva == "it"
    assert messaggi.lingua_da_ambiente({messaggi.VARIABILE_LINGUA: "xx"}) is False and messaggi.lingua_attiva == "it"
    assert messaggi.lingua_da_ambiente({messaggi.VARIABILE_LINGUA: "fr"}) is True and messaggi.lingua_attiva == "fr"
    monkeypatch.setenv(messaggi.VARIABILE_LINGUA, "de")
    assert messaggi.lingua_da_ambiente() is True and messaggi.lingua_attiva == "de"
