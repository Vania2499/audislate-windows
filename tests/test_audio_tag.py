# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Test del passo 5c (parte pura): tag dei capitoli per M4A e Opus. Non servono FFmpeg né file."""
import pytest

from audio.tag import (GENERE, LINGUE, Tag, argomenti_m4a, campi, campi_vorbis, lingua_iso3, pulisci, _escape)
from audio.tag import testo_ffmetadata as scrivi_ffmetadata  # senza «test» nel nome, o pytest lo raccoglie come test


def test_pulisci_toglie_controlli_e_comprime_gli_spazi():
    assert pulisci("  Il   vecchio\t\ne il\r mare \x00\x07 ") == "Il vecchio e il mare"
    assert pulisci("a​b c d") == "a b c d"                      # invisibili e separatori di riga → spazio
    assert pulisci("àèìòù « » – … 日本語 😀") == "àèìòù « » – … 日本語 😀"       # il resto di Unicode si conserva


def test_pulisci_taglia_senza_spezzare_i_caratteri_e_senza_spazio_finale():
    assert pulisci("x" * 500) == "x" * 200
    assert pulisci("ab " * 100, 10) == "ab ab ab a"
    assert pulisci("😀" * 300) == "😀" * 200                                    # 200 caratteri, non 200 byte
    assert pulisci("", 5) == "" and pulisci("   ") == ""


@pytest.mark.parametrize("codice, atteso", [("it", "ita"), ("IT", "ita"), ("it-IT", "ita"), ("it_IT", "ita"), (" en ", "eng"),
                                            ("ita", "ita"), ("ENG", "eng"), ("xx", ""), ("", ""), ("italiano", ""), ("zz-ZZ", "")])
def test_lingua(codice, atteso):
    assert lingua_iso3(codice) == atteso


def test_tutte_le_lingue_note_sono_di_due_e_tre_lettere():
    assert all(len(k) == 2 and len(v) == 3 and k.isalpha() and v.isalpha() and v.islower() for k, v in LINGUE.items())


def test_campi_completi():
    t = Tag("Il vecchio", "Libro di prova", "Victor Serge", 3, 12, "it")
    assert campi(t) == {"title": "Il vecchio", "album": "Libro di prova", "artist": "Victor Serge", "album_artist": "Victor Serge",
                        "track": "3/12", "genre": "Audiolibro"}
    assert GENERE == "Audiolibro"


def test_campi_omette_i_vuoti_e_gestisce_la_traccia():
    assert campi(Tag("Solo titolo", genere="")) == {"title": "Solo titolo"}
    assert campi(Tag("T", traccia=5))["track"] == "5"                          # senza totale
    assert campi(Tag("T", traccia=5, totale=3))["track"] == "5"               # un totale più piccolo non ha senso
    assert "track" not in campi(Tag("T", traccia=0, totale=3)) and "track" not in campi(Tag("T", traccia=None, totale=3))
    assert campi(Tag("   ", traccia=4, totale=9))["title"] == "Capitolo 4"      # titolo vuoto ma posto noto
    assert "title" not in campi(Tag("   "))


def test_argomenti_m4a():
    a = argomenti_m4a(Tag("Il vecchio", "Libro", "Autore", 1, 2, "it-IT"))
    assert a == ["-metadata", "title=Il vecchio", "-metadata", "album=Libro", "-metadata", "artist=Autore", "-metadata",
                 "album_artist=Autore", "-metadata", "track=1/2", "-metadata", f"genre={GENERE}", "-metadata:s:a:0", "language=ita"]
    assert "-metadata:s:a:0" not in argomenti_m4a(Tag("T", lingua="xx"))        # lingua sconosciuta: meglio niente


def test_argomenti_m4a_con_caratteri_strani_restano_un_argomento_a_testa():
    a = argomenti_m4a(Tag('Titolo "con virgolette" e = uguale; punto e virgola # cancelletto \\ barra'))
    assert a[:2] == ["-metadata", 'title=Titolo "con virgolette" e = uguale; punto e virgola # cancelletto \\ barra']


def test_campi_vorbis():
    v = campi_vorbis(Tag("Il vecchio", "Libro", "Autore", 3, 12, "it"))
    assert v == {"TITLE": "Il vecchio", "ARTIST": "Autore", "ALBUM": "Libro", "ALBUMARTIST": "Autore", "GENRE": GENERE,
                 "LANGUAGE": "ita", "TRACKNUMBER": "3", "TRACKTOTAL": "12"}
    assert "TRACKTOTAL" not in campi_vorbis(Tag("T", traccia=3)) and "TRACKNUMBER" not in campi_vorbis(Tag("T"))


@pytest.mark.parametrize("testo, atteso", [("a=b", "a\\=b"), ("a;b", "a\\;b"), ("a#b", "a\\#b"), ("a\\b", "a\\\\b"), ("a\nb", "a\\\nb"),
                                           ("normale", "normale"), ("=;#\\", "\\=\\;\\#\\\\")])
def test_escape_ffmetadata(testo, atteso):
    assert _escape(testo) == atteso


def test_scrivi_ffmetadata():
    t = scrivi_ffmetadata(Tag("A=B", "Libro", "Autore", 1, 2, "it"), "QUJD+/==")
    righe = t.split("\n")
    assert righe[0] == ";FFMETADATA1" and righe[1] == "METADATA_BLOCK_PICTURE=QUJD+/\\=\\=" and "TITLE=A\\=B" in righe
    assert t.endswith("\n") and "\r" not in t
    assert "METADATA_BLOCK_PICTURE" not in scrivi_ffmetadata(Tag("T")) and scrivi_ffmetadata(Tag("")) == ";FFMETADATA1\nGENRE=Audiolibro\n"
