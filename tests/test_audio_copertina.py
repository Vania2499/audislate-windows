# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Test del passo 5c: copertina (controllo senza decodificare, riduzione a JPEG piccolo, blocco immagine di Opus)."""
import base64
import struct
import subprocess
import zlib

import pytest

import audio.copertina as modulo
from audio import CopertinaNonValida, FfmpegMancante, FfmpegNonAdatto, FfmpegNonParte, normalizza_copertina, trova_ffmpeg, valida_copertina
from audio.copertina import MAX_BYTE, blocco_immagine_base64


# ---------- immagini di prova fatte a mano (senza librerie) ----------

def png(larghezza=4, altezza=3, rgba=False):
    def blocco(tipo, dati):
        return struct.pack(">I", len(dati)) + tipo + dati + struct.pack(">I", zlib.crc32(tipo + dati))
    canali = 4 if rgba else 3
    righe = b"".join(b"\x00" + bytes([200, 30, 30, 128][:canali]) * larghezza for _ in range(altezza))
    ihdr = struct.pack(">IIBBBBB", larghezza, altezza, 8, 6 if rgba else 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + blocco(b"IHDR", ihdr) + blocco(b"IDAT", zlib.compress(righe)) + blocco(b"IEND", b"")


def jpeg_finto(larghezza, altezza, fine=True):
    """Solo la struttura che il controllo legge (non si decodifica): SOF0 con le dimensioni, poi la fine."""
    sof = b"\xff\xc0" + struct.pack(">HBHHB", 11, 8, altezza, larghezza, 1) + b"\x01\x11\x00"
    return b"\xff\xd8" + sof + (b"\xff\xd9" if fine else b"\x00" * 10)


# ---------- il controllo ----------

def test_png_valido():
    info = valida_copertina(png(40, 30))
    assert (info.tipo, info.larghezza, info.altezza, info.mime, info.estensione) == ("png", 40, 30, "image/png", ".png")


def test_jpeg_finto_con_dimensioni():
    info = valida_copertina(jpeg_finto(640, 480))
    assert (info.tipo, info.larghezza, info.altezza, info.mime, info.estensione) == ("jpeg", 640, 480, "image/jpeg", ".jpg")


@pytest.mark.parametrize("dati, motivo", [
    (b"", "vuota"),
    (b"GIF89a" + b"\x00" * 50, "JPEG o PNG"),
    (b"RIFF\x00\x00\x00\x00WEBPVP8 " + b"\x00" * 50, "JPEG o PNG"),
    (b"%PDF-1.4 " + b"x" * 50, "JPEG o PNG"),
    (bytes(range(256)) * 4, "JPEG o PNG"),
    (b"\xff\xd8\xff", "non trovo le dimensioni|danneggiato"),                     # solo la firma
    (jpeg_finto(640, 480, fine=False), "troncato"),
    (jpeg_finto(0, 480), "dimensioni"),
    (jpeg_finto(640, 0), "dimensioni"),
    (jpeg_finto(10_001, 100), "dimensioni"),
    (jpeg_finto(9_000, 9_000), "dimensioni"),                                    # area enorme
    (png()[:-5], "troncato"),
    (png()[:20], "danneggiato"),
    (b"\x89PNG\r\n\x1a\n" + b"\x00" * 40, "danneggiato"),
    (b"\xff\xd8\xff\xe0" + b"\x00\x02" + b"\xff\xd9", "non trovo le dimensioni|danneggiato"),   # niente SOF
])
def test_copertine_non_valide(dati, motivo):
    with pytest.raises(CopertinaNonValida, match=motivo):
        valida_copertina(dati)


def test_troppo_grande():
    with pytest.raises(CopertinaNonValida, match="troppo grande"):
        valida_copertina(jpeg_finto(10, 10) + b"\x00" * MAX_BYTE)


def test_non_sono_byte():
    with pytest.raises(CopertinaNonValida):
        valida_copertina("testo")        # type: ignore[arg-type]
    with pytest.raises(CopertinaNonValida):
        valida_copertina(None)           # type: ignore[arg-type]


def test_il_messaggio_non_contiene_i_byte_della_copertina():
    try:
        valida_copertina(b"SEGRETO-DEL-LIBRO" * 10)
    except CopertinaNonValida as e:
        assert "SEGRETO" not in str(e) and str(e).startswith("La copertina non si può usare")


# ---------- il blocco immagine di Opus ----------

def test_blocco_immagine_si_rilegge_come_da_specifica():
    dati = jpeg_finto(640, 480)
    info = valida_copertina(dati)
    b = base64.b64decode(blocco_immagine_base64(dati, info))
    tipo, lun_mime = struct.unpack(">II", b[:8])
    mime = b[8:8 + lun_mime]
    pos = 8 + lun_mime
    lun_desc, = struct.unpack(">I", b[pos:pos + 4])
    larghezza, altezza, profondita, colori, lun_dati = struct.unpack(">IIIII", b[pos + 4 + lun_desc:pos + 24 + lun_desc])
    assert (tipo, mime, lun_desc, larghezza, altezza, profondita, colori) == (3, b"image/jpeg", 0, 640, 480, 24, 0)
    assert b[pos + 24 + lun_desc:] == dati and lun_dati == len(dati)
    pb = png(8, 6)
    assert base64.b64decode(blocco_immagine_base64(pb, valida_copertina(pb)))[8:17] == b"image/png"


# ---------- la riduzione, con FFmpeg vero ----------

@pytest.fixture(scope="module")
def ff():
    try:
        return trova_ffmpeg()
    except (FfmpegMancante, FfmpegNonAdatto, FfmpegNonParte):
        pytest.skip("FFmpeg non trovato: prova saltata")


def immagine(ff, tmp_path, nome, larghezza, altezza, estensione="jpg", qualita="2", formato="yuvj420p"):
    f = tmp_path / f"{nome}.{estensione}"
    codec = ["-c:v", "png"] if estensione == "png" else ["-q:v", qualita]
    subprocess.run([str(ff.ffmpeg), "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=s={larghezza}x{altezza}", "-frames:v", "1",
                    "-pix_fmt", formato, *codec, str(f)], check=True)
    return f.read_bytes()


@pytest.mark.ffmpeg
@pytest.mark.parametrize("larghezza, altezza", [(2000, 3000), (3000, 2000), (801, 533), (1200, 801)])
def test_grande_si_riduce_a_800_px_mantenendo_le_proporzioni(ff, tmp_path, larghezza, altezza):
    dati = immagine(ff, tmp_path, "g", larghezza, altezza)
    info = normalizza_copertina(ff, dati, tmp_path / "usc" / "copertina.jpg", quadrata=False)
    scritto = (tmp_path / "usc" / "copertina.jpg").read_bytes()
    assert valida_copertina(scritto) == info and info.tipo == "jpeg" and max(info.larghezza, info.altezza) == 800
    assert abs(info.larghezza / info.altezza - larghezza / altezza) < 0.01 and len(scritto) < len(dati)
    assert sorted(p.name for p in (tmp_path / "usc").iterdir()) == ["copertina.jpg"]          # niente avanzi


@pytest.mark.ffmpeg
def test_dimensione_tipica_del_jpeg_ridotto(ff, tmp_path):
    dati = immagine(ff, tmp_path, "g", 2000, 3000)
    normalizza_copertina(ff, dati, tmp_path / "c.jpg")
    assert len(dati) > 200_000 and (tmp_path / "c.jpg").stat().st_size < 60_000               # circa 26 KB misurati


@pytest.mark.ffmpeg
def test_piccola_non_si_ingrandisce_ma_si_normalizza(ff, tmp_path):
    dati = immagine(ff, tmp_path, "p", 120, 80)
    info = normalizza_copertina(ff, dati, tmp_path / "c.jpg", quadrata=False)
    assert (info.larghezza, info.altezza) == (120, 80)
    info = normalizza_copertina(ff, dati, tmp_path / "q.jpg")
    assert (info.larghezza, info.altezza) == (120, 120)


@pytest.mark.ffmpeg
@pytest.mark.parametrize("larghezza, altezza", [(2000, 3000), (3000, 2000), (387, 599), (1000, 1000)])
def test_quadrata_di_predefinito_con_immagine_intera_e_bordi_neri(ff, tmp_path, larghezza, altezza):
    dati = immagine(ff, tmp_path, "g", larghezza, altezza)
    info = normalizza_copertina(ff, dati, tmp_path / "c.jpg")
    assert info.tipo == "jpeg" and info.larghezza == info.altezza and info.larghezza <= 800
    if larghezza != altezza:
        # un pixel d'angolo cade nella banda: nero (tolleranza della compressione JPEG)
        r = subprocess.run([str(ff.ffmpeg), "-v", "error", "-i", str(tmp_path / "c.jpg"), "-vf", "crop=2:2:0:0,format=gray",
                            "-frames:v", "1", "-f", "rawvideo", "-"], capture_output=True, check=True)
        assert max(r.stdout) <= 24  # nero (0 in JPEG a pieno intervallo, 16 nel limitato)


@pytest.mark.ffmpeg
def test_png_con_trasparenza_diventa_jpeg(ff, tmp_path):
    dati = png(1000, 1500, rgba=True)
    info = normalizza_copertina(ff, dati, tmp_path / "c.jpg")
    assert info.tipo == "jpeg" and max(info.larghezza, info.altezza) == 800
    assert (tmp_path / "c.jpg").read_bytes()[:3] == b"\xff\xd8\xff"


@pytest.mark.ffmpeg
def test_png_a_16_bit_e_jpeg_progressivo(ff, tmp_path):
    p16 = immagine(ff, tmp_path, "s", 900, 900, estensione="png", formato="rgb48be")
    assert valida_copertina(p16).tipo == "png"
    assert normalizza_copertina(ff, p16, tmp_path / "a.jpg").tipo == "jpeg"
    sorgente = tmp_path / "base.jpg"
    sorgente.write_bytes(immagine(ff, tmp_path, "b", 1000, 1000))
    prog = tmp_path / "prog.jpg"
    subprocess.run([str(ff.ffmpeg), "-v", "error", "-y", "-i", str(sorgente), "-c:v", "mjpeg", "-huffman", "optimal", "-q:v", "3", str(prog)],
                   check=True)
    assert normalizza_copertina(ff, prog.read_bytes(), tmp_path / "b.jpg").larghezza <= 800


@pytest.mark.ffmpeg
def test_immagine_valida_per_il_controllo_ma_indecodificabile_non_tocca_il_vecchio_file(ff, tmp_path):
    dest = tmp_path / "c.jpg"
    dest.write_bytes(b"vecchia copertina")
    with pytest.raises(CopertinaNonValida, match="non riesco a ridurre"):
        normalizza_copertina(ff, jpeg_finto(300, 300), dest)       # struttura giusta, nessun dato dell'immagine
    assert dest.read_bytes() == b"vecchia copertina" and sorted(p.name for p in tmp_path.iterdir()) == ["c.jpg"]


@pytest.mark.ffmpeg
def test_dati_non_validi_non_arrivano_a_ffmpeg(ff, tmp_path, monkeypatch):
    def vietato(*a, **k):
        raise AssertionError("FFmpeg non doveva partire")
    monkeypatch.setattr(modulo.subprocess, "run", vietato)
    with pytest.raises(CopertinaNonValida):
        normalizza_copertina(ff, b"GIF89a" + b"\x00" * 100, tmp_path / "c.jpg")
    assert list(tmp_path.iterdir()) == []                                                      # nemmeno la cartella o un avanzo


@pytest.mark.ffmpeg
def test_tempo_scaduto(ff, tmp_path):
    dati = immagine(ff, tmp_path, "g", 2000, 3000)
    with pytest.raises(CopertinaNonValida, match="troppo lenta"):
        normalizza_copertina(ff, dati, tmp_path / "usc" / "c.jpg", timeout_s=0.001)
    assert sorted(p.name for p in (tmp_path / "usc").iterdir()) == []


@pytest.mark.ffmpeg
def test_destinazione_impossibile(ff, tmp_path):
    (tmp_path / "file").write_bytes(b"x")
    with pytest.raises(CopertinaNonValida, match="salvare"):
        normalizza_copertina(ff, png(), tmp_path / "file" / "c.jpg")
