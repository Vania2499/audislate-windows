# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Test del passo 6c-3: riesportazione di un libro importato («solo audio»). Servono FFprobe e FFmpeg veri."""
import json
import wave
import zipfile

import pytest

from audio import FfmpegMancante, FfmpegNonAdatto, FfmpegNonParte, trova_ffmpeg
from project.condivisione import esporta_cartella, esporta_m4b, esporta_zip
from project.db import Progetto
from project.errori import CompressioneObsoleta, EsportazioneNonValida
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


def wav_bytes(tmp_path, secondi=1.0):
    f = tmp_path / "w.wav"
    with wave.open(str(f), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\x10\x00" * int(16000 * secondi))
    return f.read_bytes()


def cap(i, testo=""):
    return {"chapterIndex": i, "title": f"Cap {i}", "audioFile": f"{i:02d}_cap.wav", "textFile": testo,
            "durationMs": 0, "characterCount": 0}


def importato(tmp_path, ff, con_testo=True, con_copertina=True):
    audio = wav_bytes(tmp_path)
    sorgente = tmp_path / "libro.zip"
    with zipfile.ZipFile(sorgente, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("metadata.json", json.dumps({"version": 1, "title": "Il libro", "author": "Chi", "language": "it",
                                                "id": "abc-123", "chapters": [cap(1, "01_cap.txt" if con_testo else ""), cap(2)]}))
        z.writestr("01_cap.wav", audio)
        z.writestr("02_cap.wav", audio)
        if con_testo:
            z.writestr("01_cap.txt", f"{SEGRETO} è così.".encode())
        if con_copertina:
            z.writestr("cover.jpg", PNG)
    libro = leggi_sorgente(sorgente)
    try:
        return Progetto.crea_importato(tmp_path / "proj", libro, ff), audio
    finally:
        libro.chiudi()


def leggi_zip(percorso):
    with zipfile.ZipFile(percorso) as z:
        return {n: z.read(n) for n in z.namelist()}


def test_giro_completo_zip(tmp_path, ff):
    p, audio = importato(tmp_path, ff)
    esito = esporta_zip(p, tmp_path / "out.zip")
    voci = leggi_zip(esito.percorso)
    meta = json.loads(voci["metadata.json"])
    assert esito.capitoli == 2 and meta["id"] == "abc-123" and meta["title"] == "Il libro"
    assert [c["audioFile"][:3] for c in meta["chapters"]] == ["01_", "02_"]
    assert all(c["audioFile"].endswith(".wav") for c in meta["chapters"])  # estensione originale conservata
    c1, c2 = meta["chapters"]
    assert voci[c1["audioFile"]] == audio and voci[c2["audioFile"]] == audio  # nessuna ricompressione
    testo = f"{SEGRETO} è così."
    assert voci[c1["textFile"]].decode() == testo
    assert c1["characterCount"] == len(testo)  # il testo non ha caratteri fuori dal piano base: UTF-16 = len
    assert c2["textFile"] == "" and len([n for n in voci if n.endswith(".txt") and n != "info.txt"]) == 1
    assert "cover.png" in voci and voci["cover.png"] == PNG
    assert meta["totalDurationMs"] == c1["durationMs"] + c2["durationMs"] > 0
    assert esito.avvisi == []


def test_giro_completo_cartella(tmp_path, ff):
    p, audio = importato(tmp_path, ff)
    esito = esporta_cartella(p, tmp_path / "cartella")
    nomi = {f.name for f in esito.percorso.iterdir()}
    meta = json.loads((esito.percorso / "metadata.json").read_text(encoding="utf-8"))
    assert meta["id"] == "abc-123"
    for c in meta["chapters"]:
        assert (esito.percorso / c["audioFile"]).read_bytes() == audio
    assert len(nomi) == 2 + 1 + 2 + 1  # metadata, info, cover, 2 audio, 1 testo


def test_senza_testi_ne_copertina(tmp_path, ff):
    p, _ = importato(tmp_path, ff, con_testo=False, con_copertina=False)
    voci = leggi_zip(esporta_zip(p, tmp_path / "out.zip").percorso)
    assert not [n for n in voci if n.endswith(".txt") and n != "info.txt"]
    assert not [n for n in voci if n.startswith("cover")]
    assert all(c["textFile"] == "" for c in json.loads(voci["metadata.json"])["chapters"])


def test_il_formato_scelto_non_conta_e_non_c_e_avviso_opus(tmp_path, ff):
    p, _ = importato(tmp_path, ff)
    esito = esporta_zip(p, tmp_path / "out.zip", formato="opus")
    assert esito.avvisi == []
    assert all(n.endswith(".wav") for n in leggi_zip(esito.percorso) if n.startswith(("01_", "02_")) and not n.endswith(".txt"))


def test_file_audio_sparito(tmp_path, ff):
    p, _ = importato(tmp_path, ff)
    p.percorso(p.audio_importati()[1].file).unlink()
    with pytest.raises(CompressioneObsoleta):
        esporta_zip(p, tmp_path / "out.zip")
    assert not (tmp_path / "out.zip").exists() and not (tmp_path / "out.zip.parziale").exists()


def test_testo_sparito_esce_con_avviso(tmp_path, ff):
    p, _ = importato(tmp_path, ff)
    p.percorso(p.audio_importati()[0].testo_file).unlink()
    esito = esporta_zip(p, tmp_path / "out.zip")
    voci = leggi_zip(esito.percorso)
    assert len(esito.avvisi) == 1 and SEGRETO not in esito.avvisi[0]
    assert not [n for n in voci if n.endswith(".txt") and n != "info.txt"]
    assert json.loads(voci["metadata.json"])["chapters"][0]["textFile"] == ""


def test_m4b_di_un_libro_importato_da_errore_chiaro(tmp_path, ff):
    p, _ = importato(tmp_path, ff)
    with pytest.raises(EsportazioneNonValida, match="M4B"):
        esporta_m4b(p, tmp_path / "out.m4b")


def test_riesportazione_riimportabile(tmp_path, ff):
    """Importa -> esporta -> importa di nuovo: stessi capitoli, stesso id."""
    p, _ = importato(tmp_path, ff)
    esito = esporta_zip(p, tmp_path / "out.zip")
    libro = leggi_sorgente(esito.percorso)
    try:
        q = Progetto.crea_importato(tmp_path / "proj2", libro, ff)
    finally:
        libro.chiudi()
    assert q.libro().id_condivisione == "abc-123"
    assert [r.titolo for r in q.audio_importati()] == [r.titolo for r in p.audio_importati()]
    assert [r.durata_ms for r in q.audio_importati()] == [r.durata_ms for r in p.audio_importati()]
