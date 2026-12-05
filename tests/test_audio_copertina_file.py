# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Test del passo W3a: sostituire la copertina in un file già compresso senza ricodificare l'audio. FFmpeg vero."""
import json
import subprocess
import wave
from pathlib import Path

import numpy as np
import pytest

from audio import (CapitoloM4b, CodificaAnnullata, CodificaFallita, CopertinaNonValida, FfmpegMancante, FfmpegNonAdatto, FfmpegNonParte,
                   ImpostazioneAudioNonValida, Opzioni, Tag, TagLibro, comprimi_wav, crea_m4b, normalizza_copertina, riscrivi_copertina,
                   trova_ffmpeg)
from audio.codifica import SUFFISSO_TEMPORANEO

pytestmark = pytest.mark.ffmpeg
TAG = Tag(titolo="Capitolo 1: «L'arrivo»", album="Libro di prova", autore="Victor Serge", traccia=2, totale=5, lingua="it")


@pytest.fixture(scope="module")
def ff():
    try:
        return trova_ffmpeg()
    except (FfmpegMancante, FfmpegNonAdatto, FfmpegNonParte):
        pytest.skip("FFmpeg non trovato: prova saltata")


def scrivi_wav(percorso, secondi, hz):
    t = np.arange(int(secondi * 24000)) / 24000
    with wave.open(str(percorso), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(24000)
        w.writeframes((0.3 * np.sin(2 * np.pi * hz * t) * 32767).astype("<i2").tobytes())
    return Path(percorso)


def crea_jpeg(ff, cartella, nome, sorgente):
    grezzo = Path(cartella) / f"{nome}_grezzo.jpg"
    subprocess.run([str(ff.ffmpeg), "-v", "error", "-y", "-f", "lavfi", "-i", sorgente, "-frames:v", "1", "-pix_fmt", "yuvj420p",
                    "-q:v", "3", str(grezzo)], check=True)
    ridotta = Path(cartella) / f"{nome}.jpg"
    normalizza_copertina(ff, grezzo.read_bytes(), ridotta, lato_max=1000)
    return ridotta


@pytest.fixture(scope="module")
def jpeg(ff, tmp_path_factory):
    cartella = tmp_path_factory.mktemp("cop")
    return crea_jpeg(ff, cartella, "a", "testsrc2=s=900x1300"), crea_jpeg(ff, cartella, "b", "smptebars=s=1000x700")


def crea_file(ff, cartella, formato, copertina):
    """(file, tag da ridare per Opus)"""
    wav = scrivi_wav(Path(cartella) / "c.wav", 4, 440)
    if formato == "m4b":
        scrivi_wav(Path(cartella) / "d.wav", 2.5, 660)
        file = Path(cartella) / "libro.m4b"
        crea_m4b(ff, [CapitoloM4b(wav, "Primo «capitolo»"), CapitoloM4b(Path(cartella) / "d.wav", "日本語 e emoji 😀")], file,
                 TagLibro("Libro di prova", "Victor Serge", "it"), copertina, 64)
    else:
        file = Path(cartella) / f"c.{formato}"
        comprimi_wav(ff, wav, file, Opzioni(formato), tag=TAG, copertina=copertina)
    return file


def sonda(ff, file):
    r = subprocess.run([str(ff.ffprobe), "-v", "error", "-show_format", "-show_streams", "-show_chapters", "-of", "json", str(file)],
                       capture_output=True, text=True, encoding="utf-8")
    return json.loads(r.stdout)


def md5_audio(ff, file):
    r = subprocess.run([str(ff.ffmpeg), "-v", "error", "-i", str(file), "-map", "0:a:0", "-c", "copy", "-f", "md5", "-"],
                       capture_output=True, text=True)
    return r.stdout.strip()


def copertina_nel_file(ff, file, tmp_path):
    uscita = tmp_path / "estratta.jpg"
    subprocess.run([str(ff.ffmpeg), "-v", "error", "-y", "-i", str(file), "-map", "0:v:0", "-c", "copy", "-frames:v", "1", "-f", "mjpeg",
                    str(uscita)], check=True)
    return uscita.read_bytes()


def tag_e_capitoli(d):
    audio = next(s for s in d["streams"] if s["codec_type"] == "audio")
    tag = {k.lower(): v for k, v in {**d["format"].get("tags", {}), **audio.get("tags", {})}.items()}
    capitoli = [(c["start_time"], c["end_time"], c["tags"]["title"]) for c in d.get("chapters", [])]
    return tag, capitoli


@pytest.mark.parametrize("formato", ["m4a", "m4b", "opus"])
def test_sostituisce_la_copertina_e_non_tocca_il_resto(ff, jpeg, tmp_path, formato):
    vecchia, nuova = jpeg
    file = crea_file(ff, tmp_path, formato, vecchia)
    prima = sonda(ff, file)
    audio_prima = md5_audio(ff, file)
    assert copertina_nel_file(ff, file, tmp_path) == vecchia.read_bytes()

    r = riscrivi_copertina(ff, file, nuova, formato, tag=TAG if formato == "opus" else None)

    assert r.percorso == file and r.byte == file.stat().st_size
    assert copertina_nel_file(ff, file, tmp_path) == nuova.read_bytes()
    dopo = sonda(ff, file)
    assert md5_audio(ff, file) == audio_prima                                  # pacchetti audio identici: nessuna ricodifica
    assert abs(float(dopo["format"]["duration"]) - float(prima["format"]["duration"])) < 0.01
    assert tag_e_capitoli(dopo) == tag_e_capitoli(prima)
    video = [s for s in dopo["streams"] if s["codec_type"] == "video"]
    assert len(video) == 1 and video[0]["disposition"]["attached_pic"] == 1    # una sola copertina
    assert sorted(p.name for p in tmp_path.iterdir() if p.name.endswith(SUFFISSO_TEMPORANEO)) == []


def test_m4b_resta_m4b_con_i_capitoli(ff, jpeg, tmp_path):
    vecchia, nuova = jpeg
    file = crea_file(ff, tmp_path, "m4b", vecchia)
    riscrivi_copertina(ff, file, nuova, "m4b")
    d = sonda(ff, file)
    assert "M4B" in d["format"]["tags"].get("major_brand", "")
    assert [c["tags"]["title"] for c in d["chapters"]] == ["Primo «capitolo»", "日本語 e emoji 😀"]


@pytest.mark.parametrize("formato", ["m4a", "opus"])
def test_file_senza_copertina_la_riceve(ff, jpeg, tmp_path, formato):
    _, nuova = jpeg
    file = crea_file(ff, tmp_path, formato, None)
    assert not [s for s in sonda(ff, file)["streams"] if s["codec_type"] == "video"]
    riscrivi_copertina(ff, file, nuova, formato, tag=TAG if formato == "opus" else None)
    assert copertina_nel_file(ff, file, tmp_path) == nuova.read_bytes()


def test_annullamento_lascia_il_file_com_era(ff, jpeg, tmp_path):
    vecchia, nuova = jpeg
    file = crea_file(ff, tmp_path, "m4a", vecchia)
    prima = file.read_bytes()
    with pytest.raises(CodificaAnnullata):
        riscrivi_copertina(ff, file, nuova, "m4a", annulla=lambda: True)
    assert file.read_bytes() == prima
    assert sorted(p.name for p in tmp_path.iterdir() if p.name.endswith(SUFFISSO_TEMPORANEO)) == []


def test_file_rovinato_non_si_tocca(ff, jpeg, tmp_path):
    _, nuova = jpeg
    file = tmp_path / "rotto.m4a"
    file.write_bytes(b"non e' un file audio" * 100)
    with pytest.raises(CodificaFallita):
        riscrivi_copertina(ff, file, nuova, "m4a")
    assert file.read_bytes() == b"non e' un file audio" * 100
    assert sorted(p.name for p in tmp_path.iterdir()) == ["rotto.m4a"]


def test_file_mancante(ff, jpeg, tmp_path):
    with pytest.raises(CodificaFallita, match="non si trova"):
        riscrivi_copertina(ff, tmp_path / "non_c_e.m4a", jpeg[1], "m4a")


def test_copertina_non_valida(ff, jpeg, tmp_path):
    file = crea_file(ff, tmp_path, "m4a", None)
    prima = file.read_bytes()
    cattiva = tmp_path / "x.jpg"
    cattiva.write_bytes(b"niente immagine")
    with pytest.raises(CopertinaNonValida):
        riscrivi_copertina(ff, file, cattiva, "m4a")
    with pytest.raises(CopertinaNonValida, match="si legge"):
        riscrivi_copertina(ff, file, tmp_path / "manca.jpg", "m4a")
    assert file.read_bytes() == prima


def test_opzioni_sbagliate(ff, jpeg, tmp_path):
    file = crea_file(ff, tmp_path, "opus", None)
    with pytest.raises(ImpostazioneAudioNonValida, match="tag"):
        riscrivi_copertina(ff, file, jpeg[1], "opus")
    with pytest.raises(ImpostazioneAudioNonValida, match="Formato"):
        riscrivi_copertina(ff, file, jpeg[1], "mp3")
