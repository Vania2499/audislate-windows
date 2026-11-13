# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Test del passo 6d: importa_percorsi e mostra_in_esplora. L'importazione richiede FFmpeg vero; Esplora non si apre mai davvero."""
import json
import wave
import zipfile
from pathlib import Path

import pytest

from audio import FfmpegMancante, FfmpegNonAdatto, FfmpegNonParte, trova_ffmpeg
from project.azioni import importa_percorsi, mostra_in_esplora
from project.db import Progetto
from project.errori import ErroreProgetto


@pytest.fixture(scope="module")
def ff():
    try:
        return trova_ffmpeg()
    except (FfmpegMancante, FfmpegNonAdatto, FfmpegNonParte):
        pytest.skip("FFmpeg non trovato: prova saltata")


def wav(percorso: Path, secondi=0.5) -> Path:
    percorso.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(percorso), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\x10\x00" * int(16000 * secondi))
    return percorso


def zip_libro(percorso: Path, titolo="Libro zip", id_="id-1", capitoli=2) -> Path:
    voci = [{"chapterIndex": i, "title": f"Cap {i}", "audioFile": f"{i:02d}_c.wav", "textFile": "", "durationMs": 0,
             "characterCount": 0} for i in range(1, capitoli + 1)]
    percorso.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(percorso, "w") as z:
        z.writestr("metadata.json", json.dumps({"version": 1, "title": titolo, "author": "Chi", "language": "it", "id": id_,
                                                "chapters": voci}))
        for i in range(1, capitoli + 1):
            wav(percorso.parent / "tmp.wav")
            z.writestr(f"{i:02d}_c.wav", (percorso.parent / "tmp.wav").read_bytes())
    return percorso


def cartella_libro(percorso: Path, n=2) -> Path:
    for i in range(1, n + 1):
        wav(percorso / f"{i:02d}_a.wav")
    return percorso


def libri(radice: Path):
    out = []
    for c in sorted(radice.iterdir()):
        with Progetto.apri(c) as p:
            out.append((c, p.libro()))
    return out


# ---------- importa_percorsi ----------

@pytest.mark.ffmpeg
def test_zip_cartella_e_file_sciolti_sono_tre_libri(tmp_path, ff):
    z = zip_libro(tmp_path / "in" / "uno.zip")
    c = cartella_libro(tmp_path / "in" / "Mia cartella")
    s1, s2 = wav(tmp_path / "altrove" / "a.wav"), wav(tmp_path / "ancora" / "b.wav")
    radice = tmp_path / "progetti"
    esito = importa_percorsi([z, c, s1, s2], radice=radice, ffmpeg=ff)
    assert not esito.falliti and not esito.annullato
    assert sorted((x.titolo, x.capitoli) for x in esito.importati) == sorted([("Libro zip", 2), ("Mia cartella", 2), ("Audiolibro importato", 2)])
    assert len(libri(radice)) == 3
    assert all(l.origine == "importato" for _, l in libri(radice))


@pytest.mark.ffmpeg
def test_libro_fallito_non_ferma_gli_altri(tmp_path, ff):
    buono = cartella_libro(tmp_path / "in" / "Buono")
    vuota = tmp_path / "in" / "Vuota"
    vuota.mkdir()
    esito = importa_percorsi([vuota, buono], radice=tmp_path / "progetti", ffmpeg=ff)
    assert [x.titolo for x in esito.importati] == ["Buono"]
    assert len(esito.falliti) == 1 and esito.falliti[0].sorgente == "Vuota" and esito.falliti[0].messaggio
    assert str(tmp_path) not in esito.falliti[0].messaggio
    assert len(list((tmp_path / "progetti").iterdir())) == 1  # niente avanzi del fallito


@pytest.mark.ffmpeg
def test_percorso_inesistente_e_un_fallimento(tmp_path, ff):
    esito = importa_percorsi([tmp_path / "non_c_e.zip"], radice=tmp_path / "progetti", ffmpeg=ff)
    assert not esito.importati and len(esito.falliti) == 1


@pytest.mark.ffmpeg
def test_stesso_titolo_non_si_sovrappone(tmp_path, ff):
    a = cartella_libro(tmp_path / "x" / "Libro")
    b = cartella_libro(tmp_path / "y" / "Libro")
    esito = importa_percorsi([a, b], radice=tmp_path / "progetti", ffmpeg=ff)
    assert len(esito.importati) == 2 and esito.importati[0].cartella != esito.importati[1].cartella


@pytest.mark.ffmpeg
def test_stesso_id_si_importa_con_nuovo_id_e_avviso(tmp_path, ff):
    z = zip_libro(tmp_path / "in" / "uno.zip", id_="id-fisso")
    radice = tmp_path / "progetti"
    primo = importa_percorsi([z], radice=radice, ffmpeg=ff)
    assert primo.importati[0].avvisi == []
    secondo = importa_percorsi([z], radice=radice, ffmpeg=ff)
    assert len(secondo.importati) == 1 and len(secondo.importati[0].avvisi) == 1
    assert "stesso identificativo" in secondo.importati[0].avvisi[0]
    ids = [l.id_condivisione for _, l in libri(radice)]
    assert len(ids) == 2 and len(set(ids)) == 2 and "id-fisso" in ids


@pytest.mark.ffmpeg
def test_stesso_id_nella_stessa_chiamata(tmp_path, ff):
    a = zip_libro(tmp_path / "in" / "a.zip", titolo="A", id_="uguale")
    b = zip_libro(tmp_path / "in" / "b.zip", titolo="B", id_="uguale")
    esito = importa_percorsi([a, b], radice=tmp_path / "progetti", ffmpeg=ff)
    assert len(esito.importati) == 2
    assert sum(1 for x in esito.importati if x.avvisi) == 1
    assert len({l.id_condivisione for _, l in libri(tmp_path / "progetti")}) == 2


@pytest.mark.ffmpeg
def test_annullo_prima_del_secondo_libro(tmp_path, ff):
    a = cartella_libro(tmp_path / "in" / "A")
    b = cartella_libro(tmp_path / "in" / "B")
    radice = tmp_path / "progetti"

    def annulla():  # scatta dopo che il primo libro è finito
        return len(list(radice.glob("*/stato.sqlite"))) >= 1

    esito = importa_percorsi([a, b], radice=radice, ffmpeg=ff, annulla=annulla)
    assert esito.annullato and [x.titolo for x in esito.importati] == ["A"]
    assert len(libri(radice)) == 1


@pytest.mark.ffmpeg
def test_annullo_durante_la_copia(tmp_path, ff):
    a = cartella_libro(tmp_path / "in" / "A")
    radice = tmp_path / "progetti"
    chiamate = []

    def annulla():  # il controllo fra i libri passa; scatta solo quello della copia
        chiamate.append(1)
        return len(chiamate) > 1

    esito = importa_percorsi([a], radice=radice, ffmpeg=ff, annulla=annulla)
    assert esito.annullato and not esito.importati and not esito.falliti
    assert not radice.exists() or not any(radice.iterdir())


@pytest.mark.ffmpeg
def test_cartella_gia_occupata_si_sceglie_un_altro_nome(tmp_path, ff, monkeypatch):
    import types
    import uuid
    from project import azioni
    radice = tmp_path / "progetti"
    (radice / "Libro_aaaaaaaa").mkdir(parents=True)
    suffissi = iter(["aaaaaaaa", "bbbbbbbb"])
    finto = types.SimpleNamespace(uuid4=lambda: types.SimpleNamespace(hex=next(suffissi) + "0" * 24))
    monkeypatch.setattr(azioni, "uuid", finto)
    esito = importa_percorsi([cartella_libro(tmp_path / "in" / "Libro")], radice=radice, ffmpeg=ff)
    assert esito.importati[0].cartella == radice / "Libro_bbbbbbbb"
    assert list((radice / "Libro_aaaaaaaa").iterdir()) == []


@pytest.mark.ffmpeg
def test_errore_del_disco_e_un_fallimento_senza_percorsi(tmp_path, ff, monkeypatch):
    def guasto(*a, **k):
        raise OSError(f"disco {tmp_path}")
    monkeypatch.setattr(Progetto, "crea_importato", guasto)
    esito = importa_percorsi([cartella_libro(tmp_path / "in" / "A")], radice=tmp_path / "progetti", ffmpeg=ff)
    assert len(esito.falliti) == 1 and str(tmp_path) not in esito.falliti[0].messaggio and "disco" in esito.falliti[0].messaggio.lower()


@pytest.mark.ffmpeg
def test_la_sorgente_si_chiude_sempre(tmp_path, ff, monkeypatch):
    from project import azioni
    originale = azioni.leggi_sorgente
    chiusure = []

    def spia(sorgente):
        libro = originale(sorgente)
        vera = libro.chiudi
        libro.chiudi = lambda: (chiusure.append(1), vera())
        return libro

    monkeypatch.setattr(azioni, "leggi_sorgente", spia)
    importa_percorsi([cartella_libro(tmp_path / "in" / "Buono")], radice=tmp_path / "progetti", ffmpeg=ff)
    assert len(chiusure) == 1
    monkeypatch.setattr(Progetto, "crea_importato", lambda *a, **k: (_ for _ in ()).throw(ErroreProgetto("x")))
    importa_percorsi([cartella_libro(tmp_path / "in" / "Altro")], radice=tmp_path / "p2", ffmpeg=ff)
    assert len(chiusure) == 2


@pytest.mark.ffmpeg
def test_annullo_subito_non_crea_nulla(tmp_path, ff):
    a = cartella_libro(tmp_path / "in" / "A")
    radice = tmp_path / "progetti"
    esito = importa_percorsi([a], radice=radice, ffmpeg=ff, annulla=lambda: True)
    assert esito.annullato and not esito.importati
    assert not radice.exists() or not any(radice.iterdir())


def test_nessun_percorso(tmp_path):
    with pytest.raises(ErroreProgetto):
        importa_percorsi([], radice=tmp_path)


def test_senza_ffmpeg_non_importa_nulla(tmp_path, monkeypatch):
    def manca():
        raise FfmpegMancante()
    monkeypatch.setattr("project.azioni.trova_ffmpeg", manca)
    c = cartella_libro(tmp_path / "in" / "A")
    radice = tmp_path / "progetti"
    with pytest.raises(FfmpegMancante):
        importa_percorsi([c], radice=radice)
    assert not radice.exists()


# ---------- mostra_in_esplora ----------

def test_esplora_file_selezionato(tmp_path):
    f = tmp_path / "libro.m4a"
    f.write_bytes(b"x")
    visti = []
    mostra_in_esplora(f, lancia=visti.append)
    assert len(visti) == 1 and visti[0][0] == "explorer"
    assert visti[0][1].startswith("/select,") and visti[0][1].endswith("libro.m4a")


def test_esplora_cartella(tmp_path):
    visti = []
    mostra_in_esplora(tmp_path, lancia=visti.append)
    assert len(visti) == 1 and visti[0][0] == "explorer" and not visti[0][1].startswith("/select,")
    assert Path(visti[0][1]) == tmp_path


def test_esplora_percorso_inesistente(tmp_path):
    visti = []
    with pytest.raises(ErroreProgetto):
        mostra_in_esplora(tmp_path / "no", lancia=visti.append)
    assert not visti


def test_esplora_errore_del_lancio(tmp_path):
    def guasto(_):
        raise OSError("dettaglio con percorso")
    with pytest.raises(ErroreProgetto) as e:
        mostra_in_esplora(tmp_path, lancia=guasto)
    assert "dettaglio" not in str(e.value)
