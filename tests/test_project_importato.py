# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Test del passo 6c-2: creazione del progetto di un libro importato («solo audio»). Servono FFprobe e FFmpeg veri."""
import dataclasses
import json
import wave
import zipfile
from pathlib import Path

import pytest

from audio import FfmpegMancante, FfmpegNonAdatto, FfmpegNonParte, trova_ffmpeg
from project.db import FILE_STATO, Progetto
from project.errori import (ImportazioneAnnullata, ImportazioneNonValida, ProgettoGiaEsistente, StatoNonValido)
from project.importazione import leggi_sorgente

pytestmark = pytest.mark.ffmpeg

SEGRETO = "FRASE-RISERVATA-DEL-LIBRO"
PNG = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x04\x00\x00\x00\x03\x08\x02\x00\x00\x00\xd9\x8a\x1f\xd4"
       b"\x00\x00\x00\x00IEND\xaeB`\x82")


@pytest.fixture(scope="module")
def ff():
    try:
        return trova_ffmpeg()
    except (FfmpegMancante, FfmpegNonAdatto, FfmpegNonParte):
        pytest.skip("FFmpeg non trovato: prova saltata")


def wav_bytes(tmp_path, secondi=1.0, nome="w.wav"):
    f = tmp_path / nome
    with wave.open(str(f), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\x10\x00" * int(16000 * secondi))
    return f.read_bytes()


def meta(capitoli):
    return json.dumps({"version": 1, "title": "Il libro", "author": "Chi", "language": "it", "id": "abc-123", "chapters": capitoli})


def cap(i, testo="", durata=0):
    return {"chapterIndex": i, "title": f"Cap {i}", "audioFile": f"{i:02d}_cap.wav", "textFile": testo,
            "durationMs": durata, "characterCount": 0}


def zip_libro(tmp_path, audio_a, audio_b, con_copertina=True):
    p = tmp_path / "libro.zip"
    with zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("metadata.json", meta([cap(1, testo="01_cap.txt", durata=5000), cap(2)]))
        z.writestr("01_cap.wav", audio_a)
        z.writestr("02_cap.wav", audio_b)
        z.writestr("01_cap.txt", SEGRETO.encode())
        if con_copertina:
            z.writestr("cover.jpg", PNG)
    return p


def importa(sorgente, destinazione, ff, trasforma=None, **kw):
    libro = leggi_sorgente(sorgente)
    try:
        if trasforma:
            libro = trasforma(libro)
        return Progetto.crea_importato(destinazione, libro, ff, **kw)
    finally:
        libro.chiudi()


def righe(p):
    return p._con.execute("SELECT ordine, titolo, file, durata_ms, byte, caratteri, testo_file FROM audio_importato ORDER BY ordine").fetchall()


def senza_tracce(cartella: Path):
    return not cartella.exists() or not any(cartella.iterdir())


# ---------- importazione riuscita ----------

def test_da_zip(tmp_path, ff):
    a, b = wav_bytes(tmp_path, 1.0), wav_bytes(tmp_path, 2.0)
    dest = tmp_path / "progetto"
    with importa(zip_libro(tmp_path, a, b), dest, ff) as p:
        libro = p.libro()
        assert (libro.titolo, libro.autore, libro.lingua, libro.origine, libro.motore) == ("Il libro", "Chi", "it", "importato", "importato")
        assert libro.id_condivisione == "abc-123"
        r = righe(p)
        assert [x[:3] for x in r] == [(1, "Cap 1", "audio/01.wav"), (2, "Cap 2", "audio/02.wav")]
        assert r[0][3] == 5000  # durata dichiarata e positiva: si tiene
        assert abs(r[1][3] - 2000) <= 50  # dichiarata nulla: la legge FFprobe
        assert (r[0][4], r[1][4]) == (len(a), len(b))
        assert r[0][6] == "audio/01.txt" and r[1][6] is None
        assert (dest / "audio" / "01.wav").read_bytes() == a and (dest / "audio" / "02.wav").read_bytes() == b
        assert (dest / "audio" / "01.txt").read_text(encoding="utf-8") == SEGRETO
        assert p.copertina() is not None and p.copertina().read_bytes() == PNG
    assert not list(dest.rglob("*.parziale"))
    with Progetto.apri(dest) as p:  # si riapre
        assert p.libro().origine == "importato" and len(righe(p)) == 2


def test_da_cartella(tmp_path, ff):
    sorg = tmp_path / "Mio libro"
    sorg.mkdir()
    (sorg / "01_a.wav").write_bytes(wav_bytes(tmp_path, 1.0))
    (sorg / "02_b.wav").write_bytes(wav_bytes(tmp_path, 1.0))
    with importa(sorg, tmp_path / "progetto", ff) as p:
        assert p.libro().titolo == "Mio libro" and len(righe(p)) == 2
        assert all(x[3] > 0 for x in righe(p))


def test_da_file_sciolti(tmp_path, ff):
    d = tmp_path / "audio_sciolti"
    d.mkdir()
    (d / "uno.wav").write_bytes(wav_bytes(tmp_path))
    (d / "due.wav").write_bytes(wav_bytes(tmp_path))
    with importa([d / "uno.wav", d / "due.wav"], tmp_path / "progetto", ff) as p:
        assert len(righe(p)) == 2


def test_id_di_condivisione_nuovo_se_manca(tmp_path, ff):
    sorg = tmp_path / "L"
    sorg.mkdir()
    (sorg / "01.wav").write_bytes(wav_bytes(tmp_path))
    with importa(sorg, tmp_path / "p1", ff) as p1, importa(sorg, tmp_path / "p2", ff) as p2:
        assert p1.libro().id_condivisione and p1.libro().id_condivisione != p2.libro().id_condivisione


def test_senza_copertina(tmp_path, ff):
    with importa(zip_libro(tmp_path, wav_bytes(tmp_path), wav_bytes(tmp_path), con_copertina=False), tmp_path / "p", ff) as p:
        assert p.copertina() is None


# ---------- rifiuti e pulizia ----------

def test_byte_piu_dei_dichiarati(tmp_path, ff):
    def mente(libro):
        libro.capitoli[0] = dataclasses.replace(libro.capitoli[0], byte=libro.capitoli[0].byte - 10)
        return libro
    dest = tmp_path / "progetto"
    with pytest.raises(ImportazioneNonValida, match="più grande"):
        importa(zip_libro(tmp_path, wav_bytes(tmp_path), wav_bytes(tmp_path)), dest, ff, mente)
    assert senza_tracce(dest)


def test_byte_meno_dei_dichiarati(tmp_path, ff):
    def mente(libro):
        libro.capitoli[1] = dataclasses.replace(libro.capitoli[1], byte=libro.capitoli[1].byte + 10)
        return libro
    dest = tmp_path / "progetto"
    with pytest.raises(ImportazioneNonValida, match="più corto"):
        importa(zip_libro(tmp_path, wav_bytes(tmp_path), wav_bytes(tmp_path)), dest, ff, mente)
    assert senza_tracce(dest)


def test_tetto_totale_dei_byte(tmp_path, ff, monkeypatch):
    import project.db as db
    monkeypatch.setattr(db, "MAX_BYTE_TOTALI", 100)
    dest = tmp_path / "progetto"
    with pytest.raises(ImportazioneNonValida, match="più grande"):
        importa(zip_libro(tmp_path, wav_bytes(tmp_path), wav_bytes(tmp_path)), dest, ff)
    assert senza_tracce(dest)


def test_annullamento(tmp_path, ff):
    dest = tmp_path / "progetto"
    with pytest.raises(ImportazioneAnnullata):
        importa(zip_libro(tmp_path, wav_bytes(tmp_path), wav_bytes(tmp_path)), dest, ff, annulla=lambda: True)
    assert senza_tracce(dest)


def test_annullamento_al_secondo_capitolo(tmp_path, ff):
    chiamate = []

    def annulla():
        chiamate.append(1)
        return len(chiamate) >= 2  # il primo blocco del primo file passa, il secondo no
    sorg = tmp_path / "L"
    sorg.mkdir()
    (sorg / "01.wav").write_bytes(wav_bytes(tmp_path))
    (sorg / "02.wav").write_bytes(wav_bytes(tmp_path))
    dest = tmp_path / "progetto"
    with pytest.raises(ImportazioneAnnullata):
        importa(sorg, dest, ff, annulla=annulla)
    assert senza_tracce(dest) and len(chiamate) >= 2


def test_file_non_audio_lascia_cartella_esistente_intatta(tmp_path, ff):
    sorg = tmp_path / "L"
    sorg.mkdir()
    (sorg / "01.wav").write_bytes(wav_bytes(tmp_path))
    (sorg / "02.wav").write_bytes(b"questo non e' audio " + SEGRETO.encode())
    dest = tmp_path / "progetto"
    dest.mkdir()
    (dest / "mio.txt").write_text("resta")
    with pytest.raises(ImportazioneNonValida, match="non è leggibile") as e:
        importa(sorg, dest, ff)
    assert SEGRETO not in str(e.value) and str(tmp_path) not in str(e.value)
    assert sorted(x.name for x in dest.iterdir()) == ["mio.txt"]  # niente DB, niente audio/, niente parziali


def test_cartella_gia_occupata(tmp_path, ff):
    sorg = tmp_path / "L"
    sorg.mkdir()
    (sorg / "01.wav").write_bytes(wav_bytes(tmp_path))
    dest = tmp_path / "progetto"
    importa(sorg, dest, ff).chiudi()
    prima = {x: x.read_bytes() for x in dest.rglob("*") if x.is_file() and x.name != FILE_STATO and not x.name.startswith(FILE_STATO)}
    with pytest.raises(ProgettoGiaEsistente):
        importa(sorg, dest, ff)
    dopo = {x: x.read_bytes() for x in dest.rglob("*") if x.is_file() and x.name != FILE_STATO and not x.name.startswith(FILE_STATO)}
    assert prima == dopo and (dest / FILE_STATO).is_file()
    with Progetto.apri(dest) as p:  # il primo progetto è ancora valido
        assert len(righe(p)) == 1


def test_libro_importato_non_si_converte(tmp_path, ff):
    sorg = tmp_path / "L"
    sorg.mkdir()
    (sorg / "01.wav").write_bytes(wav_bytes(tmp_path))
    with importa(sorg, tmp_path / "progetto", ff) as p:
        with pytest.raises(StatoNonValido, match="solo audio"):
            p.nuovo_lavoro([1])


# ---------- aggiunti dopo la prova di mutazione ----------

def cartella_con(tmp_path, n=1):
    sorg = tmp_path / "L"
    sorg.mkdir()
    for i in range(1, n + 1):
        (sorg / f"{i:02d}.wav").write_bytes(wav_bytes(tmp_path))
    return sorg


def test_cartella_inesistente_non_lascia_nemmeno_la_cartella(tmp_path, ff):
    sorg = cartella_con(tmp_path)
    dest = tmp_path / "progetto"

    def mente(libro):
        libro.capitoli[0] = dataclasses.replace(libro.capitoli[0], byte=libro.capitoli[0].byte - 1)
        return libro
    with pytest.raises(ImportazioneNonValida):
        importa(sorg, dest, ff, mente)
    assert not dest.exists()


def test_parziale_non_resta_se_la_copia_fallisce(tmp_path, ff):
    sorg = cartella_con(tmp_path)
    dest = tmp_path / "progetto"
    dest.mkdir()

    def mente(libro):
        libro.capitoli[0] = dataclasses.replace(libro.capitoli[0], byte=libro.capitoli[0].byte - 1)
        return libro
    with pytest.raises(ImportazioneNonValida):
        importa(sorg, dest, ff, mente)
    assert list(dest.iterdir()) == []


def test_tetto_totale_e_cumulativo(tmp_path, ff, monkeypatch):
    import project.db as db
    a, b = wav_bytes(tmp_path, 1.0), wav_bytes(tmp_path, 1.0)
    monkeypatch.setattr(db, "MAX_BYTE_TOTALI", len(a) + len(b) - 1)  # ognuno ci sta, insieme no
    dest = tmp_path / "progetto"
    with pytest.raises(ImportazioneNonValida, match="più grande"):
        importa(zip_libro(tmp_path, a, b), dest, ff)
    assert not dest.exists()


@pytest.mark.parametrize("esiste", [False, True])
def test_guasto_dopo_la_creazione_del_database_non_lascia_tracce(tmp_path, ff, monkeypatch, esiste):
    import project.db as db
    sorg = cartella_con(tmp_path)
    dest = tmp_path / "progetto"
    if esiste:
        dest.mkdir()
        (dest / "mio.txt").write_text("resta")

    def guasto():
        raise RuntimeError("guasto di prova")
    monkeypatch.setattr(db.uuid, "uuid4", guasto)  # l'id si crea dentro la transazione, dopo aver aperto il database
    with pytest.raises(RuntimeError):
        importa(sorg, dest, ff)
    if esiste:
        assert [x.name for x in dest.iterdir()] == ["mio.txt"]
    else:
        assert not dest.exists()


def test_avvisi_della_sorgente_arrivano_al_progetto(tmp_path, ff):
    p = tmp_path / "libro.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("metadata.json", "{}")  # senza capitoli: ripiego sui nomi, con avviso
        z.writestr("01.wav", wav_bytes(tmp_path))
    with importa(p, tmp_path / "progetto", ff) as pr:
        assert pr.avvisi and len(righe(pr)) == 1


def test_estensione_originale_si_conserva(tmp_path, ff):
    import subprocess
    sorg = tmp_path / "L"
    sorg.mkdir()
    (tmp_path / "w.wav").write_bytes(wav_bytes(tmp_path))
    subprocess.run([str(ff.ffmpeg), "-v", "error", "-y", "-i", str(tmp_path / "w.wav"), "-c:a", "aac", str(sorg / "01.m4a")], check=True)
    with importa(sorg, tmp_path / "progetto", ff) as p:
        assert righe(p)[0][2] == "audio/01.m4a" and (tmp_path / "progetto" / "audio" / "01.m4a").is_file()
