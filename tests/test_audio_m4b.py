# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Test del passo 5d: tutto il libro in un M4B con i capitoli. FFmpeg vero (si salta se non c'è)."""
import json
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np
import pytest

import audio.m4b as modulo
from audio import (CodificaAnnullata, CodificaFallita, CopertinaNonValida, FfmpegMancante, FfmpegNonAdatto, FfmpegNonParte,
                   ImpostazioneAudioNonValida, WavNonValido, normalizza_copertina, trova_ffmpeg)
from audio.ffmpeg import Ffmpeg
from audio.m4b import (CapitoloM4b, SUFFISSO_TEMPORANEO, TagLibro, calcola_capitoli, comando_m4b, crea_m4b, elenco_concat,
                       scrivi_metadati_m4b)

FREQ = 24000
LIBRO = TagLibro("Libro di prova", "Victor Serge", "it")


@pytest.fixture(scope="module")
def ff():
    try:
        return trova_ffmpeg()
    except (FfmpegMancante, FfmpegNonAdatto, FfmpegNonParte):
        pytest.skip("FFmpeg non trovato: prova saltata")


def scrivi_wav(percorso, secondi, hz, frequenza=FREQ, canali=1):
    n = int(round(secondi * frequenza))
    t = np.arange(n) / frequenza
    onda = (0.4 * np.sin(2 * np.pi * hz * t) * 32767).astype("<i2")
    if canali == 2:
        onda = np.repeat(onda, 2)
    Path(percorso).parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(percorso), "wb") as w:
        w.setnchannels(canali)
        w.setsampwidth(2)
        w.setframerate(frequenza)
        w.writeframes(onda.tobytes())
    return Path(percorso)


# (frequenza del suono, durata, titolo): ogni capitolo si riconosce dal suono
PROVA = [(300, 2.0, "Il vecchio – prima parte"), (600, 3.5, "Capitolo 2: «L'arrivo»"), (900, 1.25, "日本語 e emoji 😀")]


@pytest.fixture
def capitoli(tmp_path):
    return [CapitoloM4b(scrivi_wav(tmp_path / "w" / f"c{i}.wav", s, hz), t) for i, (hz, s, t) in enumerate(PROVA, 1)]


@pytest.fixture(scope="module")
def jpeg(ff, tmp_path_factory):
    cartella = tmp_path_factory.mktemp("cop")
    sorgente = cartella / "s.jpg"
    subprocess.run([str(ff.ffmpeg), "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=1000x1500", "-frames:v", "1", "-pix_fmt", "yuvj420p",
                    "-q:v", "3", str(sorgente)], check=True)
    ridotta = cartella / "ridotta.jpg"
    normalizza_copertina(ff, sorgente.read_bytes(), ridotta)
    return ridotta


def sonda(ff, file):
    r = subprocess.run([str(ff.ffprobe), "-v", "error", "-show_format", "-show_streams", "-show_chapters", "-of", "json", str(file)],
                       capture_output=True, text=True, encoding="utf-8")
    return json.loads(r.stdout)


def frequenza_dominante(ff, file, inizio_s, durata_s=0.2):
    r = subprocess.run([str(ff.ffmpeg), "-v", "error", "-ss", f"{inizio_s:.3f}", "-t", f"{durata_s:.3f}", "-i", str(file), "-f", "s16le", "-ac", "1",
                        "-ar", str(FREQ), "-"], capture_output=True)
    x = np.frombuffer(r.stdout, dtype="<i2").astype(np.float64)
    spettro = np.abs(np.fft.rfft(x * np.hanning(len(x))))
    return float(np.argmax(spettro) * FREQ / len(x))


def residui(cartella):
    return sorted(p.name for p in Path(cartella).iterdir())


# ---------- i calcoli, senza FFmpeg ----------

def test_capitoli_dai_campioni_esatti(capitoli):
    frequenza, punti, durata = calcola_capitoli(capitoli)
    assert frequenza == FREQ and durata == pytest.approx(6.75)
    assert [(p.inizio_ms, p.fine_ms) for p in punti] == [(0, 2000), (2000, 5500), (5500, 6750)]       # contigui
    assert [p.titolo for p in punti] == [t for _, _, t in PROVA]


def test_i_tempi_non_si_accumulano_in_errore_con_molti_capitoli(tmp_path):
    wav = scrivi_wav(tmp_path / "x.wav", 0.12345, 200)                                              # durata non multipla del millisecondo
    _, punti, durata = calcola_capitoli([CapitoloM4b(wav, f"c{i}") for i in range(500)])
    frame = round(0.12345 * FREQ)                                                                   # un numero intero di campioni: 2963
    assert punti[-1].fine_ms == round(500 * frame * 1000 / FREQ) and all(a.fine_ms == b.inizio_ms for a, b in zip(punti, punti[1:]))
    assert durata == pytest.approx(500 * frame / FREQ, abs=1e-9)                                    # nessuna deriva: i tempi vengono dai campioni


def test_titoli_puliti_e_numerati(tmp_path):
    wav = scrivi_wav(tmp_path / "x.wav", 1, 200)
    _, punti, _ = calcola_capitoli([CapitoloM4b(wav, t) for t in ("", "   ", "x" * 500, "a\x00b\nc", "  Due   spazi ")])
    assert [p.titolo for p in punti] == ["Capitolo 1", "Capitolo 2", "x" * 200, "a b c", "Due spazi"]


def test_elenco_concat_con_percorsi_difficili(tmp_path):
    d = tmp_path / "l'autore & co #1 日本語"
    f = scrivi_wav(d / "c'è.wav", 0.1, 200)
    riga = elenco_concat([f]).strip()
    assert riga.startswith("file '") and riga.endswith("'") and "\\" not in riga.replace("'\\''", "") and "'\\''" in riga


def test_metadati_del_libro_e_dei_capitoli(capitoli):
    _, punti, _ = calcola_capitoli(capitoli[:1] + [CapitoloM4b(capitoli[1].wav, "A=B; C#D \\ E")])
    t = scrivi_metadati_m4b(TagLibro("Il libro", "L'autore"), punti)
    righe = t.split("\n")
    assert righe[0] == ";FFMETADATA1" and "title=Il libro" in righe and "album=Il libro" in righe and "artist=L'autore" in righe
    assert "album_artist=L'autore" in righe and "genre=Audiolibro" in righe and "media_type=2" in righe
    assert righe.count("[CHAPTER]") == 2 and "TIMEBASE=1/1000" in righe and "START=0" in righe and "END=2000" in righe
    assert "title=A\\=B\\; C\\#D \\\\ E" in righe and t.endswith("\n") and "\r" not in t
    assert not any(r.startswith("artist=") for r in scrivi_metadati_m4b(TagLibro("L"), punti).split("\n"))     # autore vuoto: omesso


def test_comando(ff, tmp_path):
    base = comando_m4b(ff, tmp_path / "l.txt", tmp_path / "m.txt", tmp_path / "u.parziale", 64)
    assert base == [str(ff.ffmpeg), "-hide_banner", "-nostdin", "-loglevel", "error", "-nostats", "-y", "-f", "concat", "-safe", "0", "-i",
                    str(tmp_path / "l.txt"), "-f", "ffmetadata", "-i", str(tmp_path / "m.txt"), "-map", "0:a:0", "-map_metadata", "1",
                    "-map_chapters", "1", "-c:a", "aac", "-b:a", "64k", "-brand", "M4B ", "-movflags", "+faststart", "-f", "ipod",
                    str(tmp_path / "u.parziale")]
    pieno = comando_m4b(ff, tmp_path / "l.txt", tmp_path / "m.txt", tmp_path / "u.parziale", 96, copertina=tmp_path / "c.jpg", lingua="it",
                        progresso=tmp_path / "p.txt")
    assert pieno[pieno.index("-progress") + 1] == str(tmp_path / "p.txt") and "2:v:0" in pieno and "attached_pic" in pieno
    assert pieno[pieno.index("-metadata:s:a:0") + 1] == "language=ita" and pieno[pieno.index("-b:a") + 1] == "96k"
    assert "-metadata:s:a:0" not in comando_m4b(ff, tmp_path / "l.txt", tmp_path / "m.txt", tmp_path / "u", 64, lingua="xx")


# ---------- il file vero ----------

@pytest.mark.ffmpeg
def test_i_capitoli_puntano_all_audio_giusto(ff, capitoli, tmp_path):
    """Non basta che i metadati siano giusti: a ogni confine il suono deve cambiare proprio lì."""
    r = crea_m4b(ff, capitoli, tmp_path / "libro.m4b", LIBRO)
    assert r.capitoli == 3 and abs(r.durata_s - 6.75) < 0.05
    for (hz, secondi, _), inizio in zip(PROVA, (0.0, 2.0, 5.5)):
        assert abs(frequenza_dominante(ff, r.percorso, inizio + 0.3, 0.4) - hz) < 15        # dentro il capitolo
    for confine, prima, dopo in ((2.0, 300, 600), (5.5, 600, 900)):
        assert abs(frequenza_dominante(ff, r.percorso, confine - 0.35, 0.25) - prima) < 20  # appena prima del confine
        assert abs(frequenza_dominante(ff, r.percorso, confine + 0.10, 0.25) - dopo) < 20   # appena dopo


@pytest.mark.ffmpeg
def test_capitoli_nel_file(ff, capitoli, tmp_path):
    r = crea_m4b(ff, capitoli, tmp_path / "libro.m4b", LIBRO)
    d = sonda(ff, r.percorso)
    inizi = [(round(float(c["start_time"]) * 1000), round(float(c["end_time"]) * 1000), c["tags"]["title"]) for c in d["chapters"]]
    assert inizi == [(0, 2000, PROVA[0][2]), (2000, 5500, PROVA[1][2]), (5500, 6750, PROVA[2][2])]       # scarto 0, titoli Unicode intatti
    assert float(d["format"]["duration"]) == pytest.approx(6.75, abs=0.01) and r.byte == r.percorso.stat().st_size


@pytest.mark.ffmpeg
def test_marchio_tag_flag_lingua_e_copertina(ff, capitoli, jpeg, tmp_path):
    r = crea_m4b(ff, capitoli, tmp_path / "libro.m4b", LIBRO, jpeg)
    d = sonda(ff, r.percorso)
    tag = d["format"]["tags"]
    assert tag["major_brand"].strip() == "M4B" and tag["title"] == "Libro di prova" and tag["album"] == "Libro di prova"
    assert tag["artist"] == "Victor Serge" and tag["album_artist"] == "Victor Serge" and tag["genre"] == "Audiolibro" and tag["media_type"] == "2"
    audio = next(s for s in d["streams"] if s["codec_type"] == "audio")
    assert audio["codec_name"] == "aac" and audio["channels"] == 1 and int(audio["sample_rate"]) == FREQ and audio["tags"]["language"] == "ita"
    assert any(s["codec_type"] == "video" and s["disposition"]["attached_pic"] == 1 for s in d["streams"]) and r.con_copertina
    estratta = tmp_path / "e.jpg"
    subprocess.run([str(ff.ffmpeg), "-v", "error", "-y", "-i", str(r.percorso), "-map", "0:v:0", "-c", "copy", "-frames:v", "1", "-f", "mjpeg",
                    str(estratta)], check=True)
    assert estratta.read_bytes() == jpeg.read_bytes()
    assert b"chpl" in r.percorso.read_bytes() and r.percorso.read_bytes().find(b"moov") < r.percorso.read_bytes().find(b"mdat")   # faststart


@pytest.mark.ffmpeg
def test_senza_copertina_e_senza_lingua(ff, capitoli, tmp_path):
    r = crea_m4b(ff, capitoli, tmp_path / "libro.m4b", TagLibro("Solo titolo"))
    d = sonda(ff, r.percorso)
    assert not r.con_copertina and all(s["codec_type"] != "video" for s in d["streams"]) and "artist" not in d["format"]["tags"]
    assert next(s for s in d["streams"] if s["codec_type"] == "audio")["tags"].get("language", "und") == "und"


@pytest.mark.ffmpeg
def test_titoli_speciali_e_vuoti_nel_file(ff, tmp_path):
    titoli = ["", "A=B; C#D \\ E", "x" * 500, "a\x00b\nc"]
    cap = [CapitoloM4b(scrivi_wav(tmp_path / "w" / f"{i}.wav", 0.5, 200 + 50 * i), t) for i, t in enumerate(titoli)]
    r = crea_m4b(ff, cap, tmp_path / "libro.m4b", LIBRO)
    letti = [c["tags"]["title"] for c in sonda(ff, r.percorso)["chapters"]]
    assert letti == ["Capitolo 1", "A=B; C#D \\ E", "x" * 200, "a b c"]


@pytest.mark.ffmpeg
def test_duecento_capitoli(ff, tmp_path):
    wav = scrivi_wav(tmp_path / "x.wav", 0.2, 440)
    r = crea_m4b(ff, [CapitoloM4b(wav, f"Capitolo {i}") for i in range(1, 201)], tmp_path / "libro.m4b", LIBRO)
    capitoli = sonda(ff, r.percorso)["chapters"]
    assert len(capitoli) == 200 and r.capitoli == 200
    assert all(abs(round(float(c["start_time"]) * 1000) - i * 200) <= 50 for i, c in enumerate(capitoli))


@pytest.mark.ffmpeg
def test_percorsi_con_apostrofi_spazi_accenti_e_giapponese(ff, tmp_path):
    d = tmp_path / "l'autore & co #1 àè 日本語"
    cap = [CapitoloM4b(scrivi_wav(d / f"c'è {i} 日本.wav", 0.6, 300 * i), f"T{i}") for i in (1, 2)]
    r = crea_m4b(ff, cap, d / "uscita" / "il libro d'oro 日本.m4b", LIBRO)
    assert r.percorso.is_file() and len(sonda(ff, r.percorso)["chapters"]) == 2
    assert abs(frequenza_dominante(ff, r.percorso, 0.9, 0.2) - 600) < 20


@pytest.mark.ffmpeg
def test_il_bitrate_cambia_la_dimensione(ff, capitoli, tmp_path):
    piccolo = crea_m4b(ff, capitoli, tmp_path / "a.m4b", LIBRO, bitrate_kbps=32)
    grande = crea_m4b(ff, capitoli, tmp_path / "b.m4b", LIBRO, bitrate_kbps=128)
    assert piccolo.bitrate_kbps == 32 and grande.bitrate_kbps == 128 and piccolo.byte < grande.byte


@pytest.mark.ffmpeg
def test_avanzamento(ff, tmp_path):
    cap = [CapitoloM4b(scrivi_wav(tmp_path / "w" / f"{i}.wav", 60, 200 + i), f"T{i}") for i in range(10)]     # 10 minuti
    visti = []
    crea_m4b(ff, cap, tmp_path / "libro.m4b", LIBRO, avanzamento=visti.append)
    assert visti and visti[-1] == 1.0 and visti == sorted(visti) and all(0.0 <= v <= 1.0 for v in visti)
    assert len(visti) >= 2                                                                                    # almeno un valore intermedio o iniziale


# ---------- errori e casi limite ----------

@pytest.mark.ffmpeg
def test_input_non_validi(ff, tmp_path):
    ok = scrivi_wav(tmp_path / "ok.wav", 0.5, 300)
    stereo = scrivi_wav(tmp_path / "stereo.wav", 0.5, 300, canali=2)
    altra = scrivi_wav(tmp_path / "altra.wav", 0.5, 300, frequenza=22050)
    dest = tmp_path / "usc" / "libro.m4b"
    casi = [([], ImpostazioneAudioNonValida, "almeno un capitolo"),
            ([CapitoloM4b(ok, "a"), CapitoloM4b(tmp_path / "manca.wav", "b")], WavNonValido, "capitolo 2.*non si trova"),
            ([CapitoloM4b(ok, "a"), CapitoloM4b(stereo, "b")], WavNonValido, "capitolo 2.*mono"),
            ([CapitoloM4b(ok, "a"), CapitoloM4b(altra, "b")], WavNonValido, "stessa frequenza")]
    for elenco, eccezione, motivo in casi:
        with pytest.raises(eccezione, match=motivo):
            crea_m4b(ff, elenco, dest, LIBRO)
    with pytest.raises(ImpostazioneAudioNonValida, match="partenza"):
        crea_m4b(ff, [CapitoloM4b(ok, "a")], ok, LIBRO)
    for bitrate in (31, 193, True, 64.5):
        with pytest.raises(ImpostazioneAudioNonValida):
            crea_m4b(ff, [CapitoloM4b(ok, "a")], dest, LIBRO, bitrate_kbps=bitrate)
    assert not dest.parent.exists()                                                                          # non si è creato niente


@pytest.mark.ffmpeg
def test_copertine_non_incorporabili(ff, capitoli, tmp_path):
    (tmp_path / "c.png").write_bytes(bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108020000009077" "53de0000000c4944415408d763f8cfc000000301010018dd8db00000000049454e44ae426082"))
    for nome, motivo in (("c.png", "serve un JPEG"), ("manca.jpg", "non si legge")):
        with pytest.raises(CopertinaNonValida, match=motivo):
            crea_m4b(ff, capitoli, tmp_path / "u" / "libro.m4b", LIBRO, tmp_path / nome)
    assert not (tmp_path / "u").exists()


@pytest.mark.ffmpeg
def test_spazio_insufficiente_e_destinazione_impossibile(ff, capitoli, tmp_path, monkeypatch):
    (tmp_path / "file").write_bytes(b"x")
    with pytest.raises(CodificaFallita, match="cartella di destinazione"):
        crea_m4b(ff, capitoli, tmp_path / "file" / "libro.m4b", LIBRO)
    monkeypatch.setattr(modulo.shutil, "disk_usage", lambda p: type("U", (), {"free": 100})())
    with pytest.raises(CodificaFallita, match="spazio su disco insufficiente"):
        crea_m4b(ff, capitoli, tmp_path / "libro.m4b", LIBRO)
    assert not (tmp_path / "libro.m4b").exists()


@pytest.mark.ffmpeg
def test_un_file_esistente_resta_se_ffmpeg_fallisce_e_l_errore_grezzo_non_si_mostra(ff, capitoli, tmp_path):
    falso = tmp_path / "falso.cmd"
    falso.write_text("@echo Unknown option con il titolo del libro 1>&2" + chr(13) + chr(10) + "@exit /b 2" + chr(13) + chr(10))
    finto = Ffmpeg(falso, ff.ffprobe, "finto", "lgpl", frozenset())
    dest = tmp_path / "libro.m4b"
    dest.write_bytes(b"vecchio")
    with pytest.raises(CodificaFallita) as e:
        crea_m4b(finto, capitoli, dest, LIBRO)
    assert "codice 2" in str(e.value) and "Unknown option" not in str(e.value) and "titolo" not in str(e.value)
    assert dest.read_bytes() == b"vecchio" and "libro.m4b.parziale" not in residui(tmp_path) and not [r for r in residui(tmp_path) if r.endswith(SUFFISSO_TEMPORANEO)]


@pytest.mark.ffmpeg
def test_annullamento_e_tempo_scaduto_non_lasciano_niente(ff, tmp_path):
    cap = [CapitoloM4b(scrivi_wav(tmp_path / "w" / f"{i}.wav", 300, 200 + i), f"T{i}") for i in range(2)]   # 10 minuti
    import time
    inizio = time.monotonic()
    with pytest.raises(CodificaAnnullata):
        crea_m4b(ff, cap, tmp_path / "libro.m4b", LIBRO, annulla=lambda: time.monotonic() - inizio > 0.3)
    with pytest.raises(CodificaFallita, match="troppo lento"):
        crea_m4b(ff, cap, tmp_path / "libro.m4b", LIBRO, timeout_s=0.001)
    assert residui(tmp_path) == ["w"]


@pytest.mark.ffmpeg
def test_avanzi_di_un_crash_si_cancellano(ff, capitoli, tmp_path):
    for suffisso in ("", ".lista", ".meta", ".progresso", ".cop"):
        (tmp_path / f"libro.m4b{suffisso}{SUFFISSO_TEMPORANEO}").write_bytes(b"avanzo")
    crea_m4b(ff, capitoli, tmp_path / "libro.m4b", LIBRO)
    assert residui(tmp_path) == ["libro.m4b", "w"]


# ---------- il controllo del risultato ----------

class Falsa:
    """Sostituisce `esegui` per far credere che il file prodotto sia sbagliato in un punto preciso."""

    def __init__(self, vera, **difetto):
        self.vera, self.difetto = vera, difetto

    def __call__(self, comando, timeout):
        codice, uscita, err = self.vera(comando, timeout)
        if "-show_chapters" in comando:
            d = json.loads(uscita)
            dif = self.difetto
            if "sposta" in dif:
                d["chapters"][1]["start_time"] = str(float(d["chapters"][1]["start_time"]) + dif["sposta"])
            if dif.get("meno_capitoli"):
                d["chapters"].pop()
            if "titolo" in dif:
                d["chapters"][0]["tags"]["title"] = dif["titolo"]
            if "marchio" in dif:
                d["format"]["tags"]["major_brand"] = dif["marchio"]
            if "tag" in dif:
                d["format"]["tags"].pop(dif["tag"], None)
            if "durata" in dif:
                d["format"]["duration"] = str(dif["durata"])
            if dif.get("senza_video"):
                for s in d["streams"]:
                    s["disposition"]["attached_pic"] = 0
            if "lingua" in dif:
                next(s for s in d["streams"] if s["codec_type"] == "audio")["tags"]["language"] = dif["lingua"]
            if dif.get("rotto"):
                return codice, "non json", err
            return codice, json.dumps(d), err
        if "null" in comando and "decodifica" in self.difetto:
            return 0, "", self.difetto["decodifica"]
        return codice, uscita, err


@pytest.mark.ffmpeg
@pytest.mark.parametrize("difetto, messaggio", [
    ({"sposta": 0.2}, "fuori posto"), ({"meno_capitoli": True}, "non sono quelli attesi"), ({"titolo": "Altro"}, "fuori posto"),
    ({"marchio": "M4A "}, "marchio M4B"), ({"tag": "artist"}, "tag nel file"), ({"tag": "media_type"}, "tag nel file"),
    ({"durata": 99.0}, "durata diversa"), ({"senza_video": True}, "non è nel file"), ({"lingua": "eng"}, "lingua"),
    ({"rotto": True}, "non è valido"), ({"decodifica": "[aac] errore di decodifica"}, "non si decodifica"),
])
def test_un_risultato_sbagliato_si_scarta(ff, capitoli, jpeg, tmp_path, monkeypatch, difetto, messaggio):
    monkeypatch.setattr(modulo, "esegui", Falsa(modulo.esegui, **difetto))
    dest = tmp_path / "libro.m4b"
    dest.write_bytes(b"vecchio")
    with pytest.raises(CodificaFallita, match=messaggio):
        crea_m4b(ff, capitoli, dest, LIBRO, jpeg)
    assert dest.read_bytes() == b"vecchio" and not [r for r in residui(tmp_path) if r.endswith(SUFFISSO_TEMPORANEO)]


@pytest.mark.ffmpeg
def test_copertina_diversa_da_quella_data_si_scarta(ff, capitoli, jpeg, tmp_path, monkeypatch):
    monkeypatch.setattr(modulo, "_estrai_copertina", lambda *a, **k: b"un'altra immagine")
    with pytest.raises(CodificaFallita, match="non coincide"):
        crea_m4b(ff, capitoli, tmp_path / "libro.m4b", LIBRO, jpeg)
    assert not (tmp_path / "libro.m4b").exists()
