# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Copertina scelta dall'utente: riduzione a 1000 px, collegamento al libro, priorità, file compressi da rifare."""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from audio import FfmpegMancante, FfmpegNonAdatto, FfmpegNonParte, trova_ffmpeg, valida_copertina
from extractors.modelli import Book, Chapter
from project import Configurazione, OpzioniCompressione, Progetto, prepara_copertina
from project.azioni import scegli_copertina_azione
from project.errori import ErroreProgetto
from textprep import prepara_libro

pytestmark = pytest.mark.ffmpeg


@pytest.fixture(scope="module")
def ff():
    try:
        return trova_ffmpeg()
    except (FfmpegMancante, FfmpegNonAdatto, FfmpegNonParte):
        pytest.skip("FFmpeg non trovato: prova saltata")


def immagine(ff, cartella, nome, larghezza, altezza, estensione="jpg") -> Path:
    f = Path(cartella) / f"{nome}.{estensione}"
    codec = ["-c:v", "png"] if estensione == "png" else ["-q:v", "3", "-pix_fmt", "yuvj420p"]
    subprocess.run([str(ff.ffmpeg), "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=s={larghezza}x{altezza}", "-frames:v", "1",
                    *codec, str(f)], check=True)
    return f


def libro():
    return prepara_libro(Book("Titolo", "Autore", "it", None, [Chapter("Uno", "Una frase di prova abbastanza lunga.", 1, "t:1")], [], "titoli"))


def crea(tmp_path, copertina=None):
    p = Progetto.crea(tmp_path / "p", libro(), Configurazione("kokoro_if_sara"), copertina=copertina)
    p.chiudi()
    return tmp_path / "p"


@pytest.mark.parametrize("larghezza, altezza, estensione", [(2000, 3000, "jpg"), (1500, 1000, "png")])
def test_la_copertina_scelta_si_riduce_a_1000_px_e_si_collega(ff, tmp_path, larghezza, altezza, estensione):
    cartella = crea(tmp_path)
    sorgente = immagine(ff, tmp_path, "scelta", larghezza, altezza, estensione)
    scegli_copertina_azione(cartella, sorgente, ffmpeg=ff, opzioni=OpzioniCompressione())
    with Progetto.apri(cartella) as p:
        f = p.copertina()
        assert f is not None and f.name == "copertina_utente.jpg"
        info = valida_copertina(f.read_bytes())
    assert info.tipo == "jpeg" and max(info.larghezza, info.altezza) == 1000
    assert sorted(x.name for x in cartella.iterdir() if "parziale" in x.name) == []


def test_ha_priorita_su_quella_incorporata_e_la_ridotta_vecchia_sparisce(ff, tmp_path):
    originale = immagine(ff, tmp_path, "epub", 1200, 1800)
    cartella = crea(tmp_path, originale.read_bytes())
    with Progetto.apri(cartella) as p:
        vecchia = prepara_copertina(p, ff)
        assert vecchia is not None and vecchia.name == "copertina_800.jpg"
    scegli_copertina_azione(cartella, immagine(ff, tmp_path, "mia", 900, 900), ffmpeg=ff, opzioni=OpzioniCompressione())
    assert not (cartella / "copertina_800.jpg").exists()
    with Progetto.apri(cartella) as p:
        usata = prepara_copertina(p, ff)
        assert usata == p.copertina() and usata.name == "copertina_utente.jpg"


def test_immagine_non_valida_lascia_la_copertina_di_prima(ff, tmp_path):
    originale = immagine(ff, tmp_path, "epub", 600, 900)
    cartella = crea(tmp_path, originale.read_bytes())
    falsa = tmp_path / "falsa.jpg"
    falsa.write_bytes(b"non sono un'immagine")
    with pytest.raises(ErroreProgetto) as e:
        scegli_copertina_azione(cartella, falsa, ffmpeg=ff, opzioni=OpzioniCompressione())
    assert str(e.value)[0].isupper() and str(e.value).endswith(".")
    with Progetto.apri(cartella) as p:
        assert p.copertina().name == "copertina_originale.jpg"


def test_file_mancante_errore_in_italiano(ff, tmp_path):
    cartella = crea(tmp_path)
    with pytest.raises(ErroreProgetto, match="Non riesco a leggere"):
        scegli_copertina_azione(cartella, tmp_path / "non_c_e.jpg", ffmpeg=ff, opzioni=OpzioniCompressione())
