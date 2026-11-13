# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Test del passo 5c: tag e copertina dentro i file compressi (M4A e Opus), con FFmpeg vero."""
import json
import subprocess
import wave
from pathlib import Path

import numpy as np
import pytest

import audio.codifica as modulo
from audio import (CodificaFallita, CopertinaNonValida, FfmpegMancante, FfmpegNonAdatto, FfmpegNonParte, Opzioni, Tag, comprimi_wav,
                   normalizza_copertina, trova_ffmpeg)
from audio.codifica import FORMATI, SUFFISSO_TEMPORANEO, comando_codifica

pytestmark = pytest.mark.ffmpeg
FORMATI_PROVA = ["m4a", "opus"]


@pytest.fixture(scope="module")
def ff():
    try:
        return trova_ffmpeg()
    except (FfmpegMancante, FfmpegNonAdatto, FfmpegNonParte):
        pytest.skip("FFmpeg non trovato: prova saltata")


@pytest.fixture(scope="module")
def wav(tmp_path_factory):
    f = tmp_path_factory.mktemp("w") / "c.wav"
    t = np.arange(4 * 24000) / 24000
    with wave.open(str(f), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(24000)
        w.writeframes((0.3 * np.sin(2 * np.pi * 440 * t) * 32767).astype("<i2").tobytes())
    return f


def jpeg(ff, cartella, nome, larghezza, altezza, qualita="3"):
    f = Path(cartella) / f"{nome}.jpg"
    subprocess.run([str(ff.ffmpeg), "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=s={larghezza}x{altezza}", "-frames:v", "1",
                    "-pix_fmt", "yuvj420p", "-q:v", qualita, str(f)], check=True)
    return f


@pytest.fixture(scope="module")
def copertina(ff, tmp_path_factory):
    cartella = tmp_path_factory.mktemp("cop")
    grande = jpeg(ff, cartella, "grande", 1600, 2400)
    ridotta = cartella / "ridotta.jpg"
    normalizza_copertina(ff, grande.read_bytes(), ridotta)
    return ridotta


def leggi(ff, file):
    r = subprocess.run([str(ff.ffprobe), "-v", "error", "-show_format", "-show_streams", "-of", "json", str(file)],
                       capture_output=True, text=True, encoding="utf-8")
    d = json.loads(r.stdout)
    audio = next(s for s in d["streams"] if s["codec_type"] == "audio")
    tag = {k.lower(): v for k, v in {**d["format"].get("tags", {}), **audio.get("tags", {})}.items()}
    video = [s for s in d["streams"] if s["codec_type"] == "video"]
    return tag, video, float(d["format"]["duration"]), audio


def estrai(ff, file, destinazione):
    subprocess.run([str(ff.ffmpeg), "-v", "error", "-y", "-i", str(file), "-map", "0:v:0", "-c", "copy", "-frames:v", "1", "-f", "mjpeg",
                    str(destinazione)], check=True)
    return Path(destinazione).read_bytes()


def residui(cartella):
    return sorted(p.name for p in Path(cartella).iterdir())


TAG = Tag("Il vecchio", "Libro di prova", "Victor Serge", 3, 12, "it")


# ---------- andata e ritorno ----------

@pytest.mark.parametrize("formato", FORMATI_PROVA)
def test_tag_e_copertina_arrivano_nel_file(ff, wav, copertina, tmp_path, formato):
    dest = tmp_path / ("c" + FORMATI[formato].estensione)
    r = comprimi_wav(ff, wav, dest, Opzioni(formato), tag=TAG, copertina=copertina)
    tag, video, durata, audio = leggi(ff, dest)
    assert r.con_copertina and abs(durata - 4.0) <= 0.05                                 # la copertina non cambia la durata
    assert tag["title"] == "Il vecchio" and tag["album"] == "Libro di prova" and tag["artist"] == "Victor Serge"
    assert tag["genre"] == "Audiolibro"
    if formato == "m4a":
        assert tag["track"] == "3/12" and tag["album_artist"] == "Victor Serge" and audio["tags"]["language"] == "ita"
    else:
        assert tag["track"] == "3" and tag["tracktotal"] == "12" and tag["album_artist"] == "Victor Serge"      # nomi come li legge FFmpeg
        assert tag["language"] == "ita"
    assert len(video) == 1 and video[0]["disposition"]["attached_pic"] == 1 and video[0]["codec_name"] == "mjpeg"
    assert estrai(ff, dest, tmp_path / "estratta.jpg") == copertina.read_bytes()          # la stessa copertina, byte per byte
    assert residui(tmp_path) == [dest.name, "estratta.jpg"]


def test_opus_scrive_i_nomi_standard_dei_commenti(ff, wav, copertina, tmp_path):
    """Gli altri lettori leggono TRACKNUMBER, non «track»: si guardano i byte del file."""
    dest = tmp_path / "c.opus"
    comprimi_wav(ff, wav, dest, Opzioni("opus"), tag=TAG, copertina=copertina)
    dati = dest.read_bytes().upper()
    for chiave in (b"TITLE=IL VECCHIO", b"ARTIST=VICTOR SERGE", b"ALBUM=LIBRO DI PROVA", b"TRACKNUMBER=3", b"TRACKTOTAL=12",
                   b"ALBUMARTIST=VICTOR SERGE", b"METADATA_BLOCK_PICTURE="):
        assert chiave in dati, chiave


@pytest.mark.parametrize("formato", FORMATI_PROVA)
def test_solo_tag_e_solo_copertina(ff, wav, copertina, tmp_path, formato):
    est = FORMATI[formato].estensione
    solo_tag = comprimi_wav(ff, wav, tmp_path / ("t" + est), Opzioni(formato), tag=TAG)
    tag, video, _, _ = leggi(ff, solo_tag.percorso)
    assert tag["title"] == "Il vecchio" and video == [] and not solo_tag.con_copertina
    solo_cop = comprimi_wav(ff, wav, tmp_path / ("c" + est), Opzioni(formato), copertina=copertina)
    tag, video, _, _ = leggi(ff, solo_cop.percorso)
    assert "title" not in tag and len(video) == 1 and solo_cop.con_copertina


@pytest.mark.parametrize("formato", FORMATI_PROVA)
def test_senza_tag_ne_copertina_il_file_resta_come_nel_5b(ff, wav, tmp_path, formato):
    dest = tmp_path / ("c" + FORMATI[formato].estensione)
    r = comprimi_wav(ff, wav, dest, Opzioni(formato))
    tag, video, _, _ = leggi(ff, dest)
    assert video == [] and "title" not in tag and "artist" not in tag and not r.con_copertina


@pytest.mark.parametrize("formato", FORMATI_PROVA)
def test_unicode_e_caratteri_speciali(ff, wav, tmp_path, formato):
    titoli = ["àèìòù « » – … 日本語 😀", 'Titolo "con virgolette" e \'apici\'', "a = b ; c # d \\ e", "Capitolo ‘uno’ — fine", "Ünïcödé ß ç ñ"]
    for i, titolo in enumerate(titoli, 1):
        dest = tmp_path / f"u{i}{FORMATI[formato].estensione}"
        comprimi_wav(ff, wav, dest, Opzioni(formato), tag=Tag(titolo, "Álbum «Ω»", "Ñandú Åström", i, len(titoli), "it"))
        tag, _, _, _ = leggi(ff, dest)
        assert tag["title"] == titolo and tag["album"] == "Álbum «Ω»" and tag["artist"] == "Ñandú Åström"


@pytest.mark.parametrize("formato", FORMATI_PROVA)
def test_valori_lunghi_e_con_controlli_si_puliscono(ff, wav, tmp_path, formato):
    dest = tmp_path / ("c" + FORMATI[formato].estensione)
    comprimi_wav(ff, wav, dest, Opzioni(formato), tag=Tag("T" * 500, "Libro\x00\x07 con\ncontrolli\r\n", "  Autore   Spazi  ", 1, 1))
    tag, _, _, _ = leggi(ff, dest)
    assert tag["title"] == "T" * 200 and tag["album"] == "Libro con controlli" and tag["artist"] == "Autore Spazi"


@pytest.mark.parametrize("formato", FORMATI_PROVA)
def test_lingua_sconosciuta_o_titolo_vuoto(ff, wav, tmp_path, formato):
    dest = tmp_path / ("c" + FORMATI[formato].estensione)
    comprimi_wav(ff, wav, dest, Opzioni(formato), tag=Tag("   ", "Libro", "", 7, 9, "xx"))
    tag, _, _, audio = leggi(ff, dest)
    assert tag["title"] == "Capitolo 7" and "artist" not in tag
    assert tag.get("language", "und") == "und"                                      # in M4A FFmpeg scrive «und» (indeterminata)


def test_copertina_grande_non_ridotta_in_opus(ff, wav, tmp_path):
    """Una riga di metadati lunga centinaia di KB (base64) passa lo stesso."""
    grande = jpeg(ff, tmp_path, "grande", 2400, 3600, qualita="2")
    assert grande.stat().st_size > 300_000
    dest = tmp_path / "c.opus"
    comprimi_wav(ff, wav, dest, Opzioni("opus"), tag=TAG, copertina=grande)
    assert estrai(ff, dest, tmp_path / "e.jpg") == grande.read_bytes()


# ---------- copertina non valida: si ferma prima di FFmpeg ----------

def test_copertine_non_incorporabili(ff, wav, tmp_path):
    png_bytes = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108020000009077" "53de0000000c4944415408d763f8cfc000000301010018dd8db00000000049454e44ae426082")
    (tmp_path / "c.png").write_bytes(png_bytes)
    (tmp_path / "rotta.jpg").write_bytes(b"GIF89a" + b"\x00" * 50)
    casi = {"c.png": "serve un JPEG", "rotta.jpg": "JPEG o PNG", "manca.jpg": "non si legge"}
    for nome, motivo in casi.items():
        with pytest.raises(CopertinaNonValida, match=motivo):
            comprimi_wav(ff, wav, tmp_path / "usc" / "c.m4a", tag=TAG, copertina=tmp_path / nome)
    assert not (tmp_path / "usc").exists()                                                # non si è creato niente


# ---------- il controllo del risultato ----------

class Falsa:
    """Sostituisce `esegui` per far credere che tag o copertina nel file prodotto siano sbagliati."""

    def __init__(self, vera, togli_titolo=False, senza_video=False, rotto=False):
        self.vera, self.togli_titolo, self.senza_video, self.rotto = vera, togli_titolo, senza_video, rotto

    def __call__(self, comando, timeout):
        codice, uscita, err = self.vera(comando, timeout)
        if "-show_format" in comando and "-show_streams" in comando:
            if self.rotto:
                return codice, "non json", err
            d = json.loads(uscita)
            if self.togli_titolo:
                for blocco in [d["format"]] + d["streams"]:
                    blocco.get("tags", {}).pop("title", None)
                    blocco.get("tags", {}).pop("TITLE", None)
            if self.senza_video:
                for s in d["streams"]:
                    s["disposition"]["attached_pic"] = 0
            return codice, json.dumps(d), err
        return codice, uscita, err


@pytest.mark.parametrize("formato", FORMATI_PROVA)
@pytest.mark.parametrize("difetto, motivo", [({"togli_titolo": True}, "tag nel file prodotto non coincidono"),
                                              ({"senza_video": True}, "non è nel file prodotto"),
                                              ({"rotto": True}, "non riesco a rileggere")])
def test_se_tag_o_copertina_non_tornano_il_file_si_scarta(ff, wav, copertina, tmp_path, monkeypatch, formato, difetto, motivo):
    monkeypatch.setattr(modulo, "esegui", Falsa(modulo.esegui, **difetto))
    dest = tmp_path / ("c" + FORMATI[formato].estensione)
    dest.write_bytes(b"vecchio")
    with pytest.raises(CodificaFallita, match=motivo):
        comprimi_wav(ff, wav, dest, Opzioni(formato), tag=TAG, copertina=copertina)
    assert dest.read_bytes() == b"vecchio" and residui(tmp_path) == [dest.name]           # niente .parziale, .meta o .cop


@pytest.mark.parametrize("formato", FORMATI_PROVA)
def test_copertina_diversa_da_quella_data_si_scarta(ff, wav, copertina, tmp_path, monkeypatch, formato):
    monkeypatch.setattr(modulo, "_estrai_copertina", lambda *a, **k: b"un'altra immagine")
    with pytest.raises(CodificaFallita, match="non coincide"):
        comprimi_wav(ff, wav, tmp_path / ("c" + FORMATI[formato].estensione), Opzioni(formato), tag=TAG, copertina=copertina)
    assert residui(tmp_path) == []


@pytest.mark.parametrize("formato", FORMATI_PROVA)
def test_nessun_avanzo_dopo_l_annullamento(ff, wav, copertina, tmp_path, formato):
    from audio import CodificaAnnullata
    with pytest.raises(CodificaAnnullata):
        comprimi_wav(ff, wav, tmp_path / ("c" + FORMATI[formato].estensione), Opzioni(formato), tag=TAG, copertina=copertina,
                     annulla=lambda: True)
    assert residui(tmp_path) == []


def test_avanzo_del_file_di_metadati_di_un_crash_si_cancella(ff, wav, tmp_path):
    (tmp_path / ("c.opus.meta" + SUFFISSO_TEMPORANEO)).write_bytes(b"avanzo")
    comprimi_wav(ff, wav, tmp_path / "c.opus", Opzioni("opus"), tag=TAG)
    assert residui(tmp_path) == ["c.opus"]


# ---------- il comando ----------

def test_comando_m4a_con_tag_e_copertina(ff, tmp_path):
    c = comando_codifica(ff, tmp_path / "a.wav", tmp_path / "u.parziale", FORMATI["m4a"], 64, tag=Tag("T", "A", "Au", 1, 2, "it"),
                         copertina=tmp_path / "cop.jpg")
    i = c.index("-i")
    assert c[i:i + 4] == ["-i", str(tmp_path / "a.wav"), "-i", str(tmp_path / "cop.jpg")]
    assert c[c.index("-map") - 0:][:8] == ["-map", "0:a:0", "-map", "1:v:0", "-c:v", "copy", "-disposition:v", "attached_pic"]
    assert c[c.index("title=T") - 1] == "-metadata" and "language=ita" in c and c[-3:] == ["-f", "ipod", str(tmp_path / "u.parziale")]
    assert "-map_metadata" not in c and "ffmetadata" not in c


def test_comando_opus_con_metadati(ff, tmp_path):
    c = comando_codifica(ff, tmp_path / "a.wav", tmp_path / "u.parziale", FORMATI["opus"], 32, tag=Tag("T"), copertina=tmp_path / "cop.jpg",
                         metadati=tmp_path / "m.txt")
    assert c[c.index("-f") + 1] == "ffmetadata" and str(tmp_path / "m.txt") in c and c[c.index("-map_metadata") + 1] == "1"
    assert "-metadata" not in c and "-disposition:v" not in c and str(tmp_path / "cop.jpg") not in c          # la copertina va nei metadati
