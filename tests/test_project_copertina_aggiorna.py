# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Passo W3b: la copertina scelta dall'utente entra nei file già compressi (capitoli e M4B) senza ricodificare. FFmpeg vero."""
from __future__ import annotations

import subprocess
import wave
from pathlib import Path

import numpy as np
import pytest

import project.compressione as modulo
from audio import FfmpegMancante, FfmpegNonAdatto, FfmpegNonParte, trova_ffmpeg
from extractors.modelli import Book, Chapter
from project import (Configurazione, OpzioniCompressione, Progetto, comprimi_libro, crea_m4b_libro, da_rifare, percorso_capitolo,
                     percorso_spezzone)
from project.azioni import scegli_copertina_azione
from project.compressione import OpzioniM4b, aggiorna_copertina_libro
from textprep import prepara_libro

pytestmark = pytest.mark.ffmpeg
TESTO = "Era una sera d'autunno e la città dormiva già. Lui camminava lungo il fiume."


@pytest.fixture(scope="module")
def ff():
    try:
        return trova_ffmpeg()
    except (FfmpegMancante, FfmpegNonAdatto, FfmpegNonParte):
        pytest.skip("FFmpeg non trovato: prova saltata")


def immagine(ff, cartella, nome, larghezza, altezza) -> Path:
    f = Path(cartella) / f"{nome}.jpg"
    subprocess.run([str(ff.ffmpeg), "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=s={larghezza}x{altezza}", "-frames:v", "1",
                    "-pix_fmt", "yuvj420p", "-q:v", "3", str(f)], check=True)
    return f


def scrivi_wav(percorso, secondi, hz):
    t = np.arange(int(secondi * 24000)) / 24000
    Path(percorso).parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(percorso), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(24000)
        w.writeframes((0.3 * np.sin(2 * np.pi * hz * t) * 32767).astype("<i2").tobytes())


def libro():
    capitoli = [Chapter("Il vecchio", f"Il vecchio\n\n{TESTO}", 1, "epub:a.xhtml"), Chapter("La fine", TESTO, 2, "epub:b.xhtml")]
    return prepara_libro(Book("Libro di prova", "Autrice", "it", capitoli=capitoli))


def completa(p, ordine, hz):
    scrivi_wav(p.percorso(percorso_capitolo(ordine)), 2.0, hz)
    for s in p.spezzoni(ordine):
        rel = percorso_spezzone(ordine, s.indice)
        f = p.percorso(rel)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b"RIFF")
        p.segna_spezzone(ordine, s.indice, rel, 0.5, "aa", 0.1)
    p.completa_capitolo(ordine, percorso_capitolo(ordine), 2.0)


def libro_compresso(tmp_path, ff, copertina: bytes | None, opzioni=OpzioniCompressione(), m4b=True) -> Path:
    """Un libro con due capitoli completati, compressi (e M4B) con la copertina data; chiuso."""
    p = Progetto.crea(tmp_path / "p", libro(), Configurazione("kokoro_if_sara"), copertina=copertina)
    for ordine, hz in ((1, 300.0), (2, 500.0)):
        completa(p, ordine, hz)
    comprimi_libro(p, ff, opzioni)
    if m4b:
        crea_m4b_libro(p, ff)
    p.chiudi()
    return tmp_path / "p"


def copertina_in(ff, file, tmp_path) -> bytes | None:
    uscita = tmp_path / "estratta.jpg"
    uscita.unlink(missing_ok=True)
    r = subprocess.run([str(ff.ffmpeg), "-v", "error", "-y", "-i", str(file), "-map", "0:v:0", "-c", "copy", "-frames:v", "1", "-f", "mjpeg",
                        str(uscita)], capture_output=True)
    return uscita.read_bytes() if r.returncode == 0 else None


def file_registrati(p):
    return [p.percorso(r.file) for r in p.compressi()] + ([p.percorso(p.m4b().file)] if p.m4b() else [])


@pytest.mark.parametrize("prima", [False, True])
def test_la_copertina_nuova_entra_nei_file_e_nulla_risulta_da_rifare(ff, tmp_path, prima):
    vecchia = immagine(ff, tmp_path, "vecchia", 600, 900).read_bytes() if prima else None
    cartella = libro_compresso(tmp_path, ff, vecchia)
    nuova = immagine(ff, tmp_path, "mia", 900, 900)
    passi = []
    esito = scegli_copertina_azione(cartella, nuova, ffmpeg=ff, opzioni=OpzioniCompressione(), avanzamento=lambda a, b: passi.append((a, b)))
    assert (esito.aggiornati, esito.da_rifare, esito.annullato) == (3, 0, False)  # due capitoli e il M4B
    assert passi[0] == (0, 3) and passi[-1] == (3, 3) and [a for a, _ in passi] == sorted(a for a, _ in passi)
    with Progetto.apri(cartella) as p:
        voluta = p.copertina().read_bytes()
        for f in file_registrati(p):
            assert copertina_in(ff, f, tmp_path) == voluta
        assert da_rifare(p, ff, OpzioniCompressione(), m4b=OpzioniM4b()) == []


def test_dopo_l_aggiornamento_comprimere_di_nuovo_non_ricodifica(ff, tmp_path, monkeypatch):
    cartella = libro_compresso(tmp_path, ff, None)
    scegli_copertina_azione(cartella, immagine(ff, tmp_path, "mia", 700, 700), ffmpeg=ff, opzioni=OpzioniCompressione())
    chiamate = []
    monkeypatch.setattr(modulo, "comprimi_wav", lambda *a, **k: chiamate.append(1))
    monkeypatch.setattr(modulo, "crea_m4b", lambda *a, **k: chiamate.append(1))
    with Progetto.apri(cartella) as p:
        r = comprimi_libro(p, ff, OpzioniCompressione())
        m = crea_m4b_libro(p, ff)
    assert r.riusati == [1, 2] and r.fatti == [] and r.obsoleti == [] and m.riusato is True and chiamate == []


def test_una_seconda_volta_con_la_stessa_copertina_non_tocca_niente(ff, tmp_path):
    cartella = libro_compresso(tmp_path, ff, None)
    nuova = immagine(ff, tmp_path, "mia", 700, 700)
    scegli_copertina_azione(cartella, nuova, ffmpeg=ff, opzioni=OpzioniCompressione())
    with Progetto.apri(cartella) as p:
        prima = [f.read_bytes() for f in file_registrati(p)]
        r = aggiorna_copertina_libro(p, ff, OpzioniCompressione())
        assert r.aggiornati == [] and r.gia_a_posto == 3 and r.da_rifare == []
        assert [f.read_bytes() for f in file_registrati(p)] == prima


def test_opzioni_diverse_i_file_non_si_toccano_e_restano_da_rifare(ff, tmp_path):
    cartella = libro_compresso(tmp_path, ff, None)  # fatti a 64 kbps
    with Progetto.apri(cartella) as p:
        prima = [f.read_bytes() for f in file_registrati(p)]
    esito = scegli_copertina_azione(cartella, immagine(ff, tmp_path, "mia", 700, 700), ffmpeg=ff, opzioni=OpzioniCompressione("m4a", 96))
    assert esito.aggiornati == 1 and esito.da_rifare == 2  # il M4B (bitrate proprio) sì; i capitoli a 96 kbps non corrispondono
    with Progetto.apri(cartella) as p:
        capitoli = [p.percorso(r.file) for r in p.compressi()]
        assert [f.read_bytes() for f in capitoli] == prima[:2]
        assert p.copertina() is not None


def test_file_sparito_e_segnalato_gli_altri_si_aggiornano(ff, tmp_path):
    cartella = libro_compresso(tmp_path, ff, None, m4b=False)
    with Progetto.apri(cartella) as p:
        p.percorso(p.compressi()[0].file).unlink()
    esito = scegli_copertina_azione(cartella, immagine(ff, tmp_path, "mia", 700, 700), ffmpeg=ff, opzioni=OpzioniCompressione())
    assert (esito.aggiornati, esito.da_rifare) == (1, 1)


def test_annullamento_lascia_la_copertina_collegata_e_il_resto_da_rifare(ff, tmp_path):
    cartella = libro_compresso(tmp_path, ff, None)
    nuova = immagine(ff, tmp_path, "mia", 700, 700)
    esito = scegli_copertina_azione(cartella, nuova, ffmpeg=ff, opzioni=OpzioniCompressione(), annulla=lambda: True)
    assert esito.annullato is True
    with Progetto.apri(cartella) as p:
        assert p.copertina().name == "copertina_utente.jpg"
        assert len(da_rifare(p, ff, OpzioniCompressione(), m4b=OpzioniM4b())) == 3
    assert sorted(x.name for x in (cartella / "audio").iterdir() if "parziale" in x.name) == []


def test_libro_senza_file_compressi(ff, tmp_path):
    p = Progetto.crea(tmp_path / "p", libro(), Configurazione("kokoro_if_sara"))
    p.chiudi()
    esito = scegli_copertina_azione(tmp_path / "p", immagine(ff, tmp_path, "mia", 700, 700), ffmpeg=ff, opzioni=OpzioniCompressione())
    assert (esito.aggiornati, esito.da_rifare, esito.annullato) == (0, 0, False)
