# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Test del passo 5b: un capitolo WAV compresso in M4A (AAC) o Opus. Si saltano se FFmpeg non c'è."""
import json
import subprocess
import sys
import time
import wave
from pathlib import Path

import numpy as np
import pytest

import audio.codifica as modulo
from audio import (CodificaAnnullata, CodificaFallita, FfmpegMancante, FfmpegNonAdatto, FfmpegNonParte, ImpostazioneAudioNonValida,
                   Opzioni, WavNonValido, comprimi_wav, trova_ffmpeg)
from audio.codifica import FORMATI, SUFFISSO_TEMPORANEO, classifica_errore, comando_codifica, leggi_wav
from audio.ffmpeg import Ffmpeg

pytestmark = pytest.mark.ffmpeg


@pytest.fixture(scope="module")
def ff():
    try:
        return trova_ffmpeg()
    except (FfmpegMancante, FfmpegNonAdatto, FfmpegNonParte):
        pytest.skip("FFmpeg non trovato: prova saltata")


def scrivi_wav(percorso, secondi=3.0, frequenza=24000, ampiezza=0.3, hz=440.0, canali=1, larghezza=2):
    n = int(secondi * frequenza)
    t = np.arange(n) / frequenza
    onda = (ampiezza * np.sin(2 * np.pi * hz * t) * (32767 if larghezza == 2 else 127)).astype("<i2" if larghezza == 2 else "u1")
    if larghezza == 1:
        onda = (onda.astype(np.int16) + 128).astype("u1")
    if canali == 2:
        onda = np.repeat(onda, 2)
    with wave.open(str(percorso), "wb") as w:
        w.setnchannels(canali)
        w.setsampwidth(larghezza)
        w.setframerate(frequenza)
        w.writeframes(onda.tobytes())
    return percorso


@pytest.fixture(scope="module")
def lungo(tmp_path_factory):
    """Dieci minuti di audio: la codifica dura qualche secondo, il tempo di annullarla o di scadere."""
    return scrivi_wav(tmp_path_factory.mktemp("lungo") / "lungo.wav", secondi=600)


def sonda(ff, file):
    r = subprocess.run([str(ff.ffprobe), "-v", "error", "-select_streams", "a:0", "-show_entries",
                        "stream=codec_name,profile,sample_rate,channels:format=duration,size", "-of", "json", str(file)],
                       capture_output=True, text=True, encoding="utf-8")
    d = json.loads(r.stdout)
    return d["streams"][0], float(d["format"]["duration"]), int(d["format"]["size"])


def livello_efficace(ff, file, frequenza):
    r = subprocess.run([str(ff.ffmpeg), "-v", "error", "-i", str(file), "-f", "s16le", "-ac", "1", "-ar", str(frequenza), "-"],
                       capture_output=True)
    campioni = np.frombuffer(r.stdout, dtype="<i2").astype(np.float64)
    return float(np.sqrt((campioni ** 2).mean()))


def residui(cartella):
    return sorted(p.name for p in Path(cartella).iterdir())


# ---------- il risultato ----------

@pytest.mark.parametrize("formato, frequenza", [("m4a", 24000), ("m4a", 22050), ("opus", 24000), ("opus", 22050)])
def test_formati_e_proprieta(ff, tmp_path, formato, frequenza):
    wav = scrivi_wav(tmp_path / "c.wav", secondi=4, frequenza=frequenza)
    dest = tmp_path / "usc" / ("c" + FORMATI[formato].estensione)
    r = comprimi_wav(ff, wav, dest, Opzioni(formato))
    flusso, durata, byte = sonda(ff, dest)
    assert r.percorso == dest and r.formato == formato and r.byte == byte == dest.stat().st_size
    assert flusso["codec_name"] == FORMATI[formato].nome_codec and int(flusso["channels"]) == 1
    assert int(flusso["sample_rate"]) == (frequenza if formato == "m4a" else 48000)       # Opus lavora a 48 kHz
    if formato == "m4a":
        assert flusso["profile"] == "LC"
    assert abs(durata - 4.0) <= 0.05 and r.durata_s == pytest.approx(durata) and r.durata_wav_s == pytest.approx(4.0)
    kbps = byte * 8 / durata / 1000
    assert 0.4 * r.bitrate_kbps < kbps < 1.6 * r.bitrate_kbps and r.secondi_lavoro > 0
    assert residui(dest.parent) == [dest.name]                                             # niente .parziale


@pytest.mark.parametrize("formato, frequenza", [("m4a", 24000), ("opus", 24000)])
def test_l_audio_c_e_davvero(ff, tmp_path, formato, frequenza):
    wav = scrivi_wav(tmp_path / "c.wav", secondi=4, frequenza=frequenza, ampiezza=0.3)
    dest = tmp_path / ("c" + FORMATI[formato].estensione)
    comprimi_wav(ff, wav, dest, Opzioni(formato))
    prima, dopo = livello_efficace(ff, wav, frequenza), livello_efficace(ff, dest, frequenza)
    assert prima > 3000 and abs(20 * np.log10(dopo / prima)) < 3.0        # entro 3 dB: non è silenzio né distorto a morte


def test_il_bitrate_cambia_la_dimensione(ff, tmp_path):
    wav = scrivi_wav(tmp_path / "c.wav", secondi=10, hz=300)
    for formato, basso, alto in (("m4a", 32, 128), ("opus", 16, 64)):
        a = comprimi_wav(ff, wav, tmp_path / f"b{basso}{FORMATI[formato].estensione}", Opzioni(formato, basso))
        b = comprimi_wav(ff, wav, tmp_path / f"b{alto}{FORMATI[formato].estensione}", Opzioni(formato, alto))
        assert (a.bitrate_kbps, b.bitrate_kbps) == (basso, alto) and a.byte < b.byte


def test_i_predefiniti_sono_quelli_dell_android_e_di_opus():
    assert Opzioni().risolvi()[1] == 64 and Opzioni("opus").risolvi()[1] == 32 and Opzioni("m4a").risolvi()[0].codec == "aac"


@pytest.mark.parametrize("opzioni", [Opzioni("mp3"), Opzioni("m4a", 31), Opzioni("m4a", 193), Opzioni("opus", 15), Opzioni("opus", 129),
                                     Opzioni("m4a", True), Opzioni("opus", 32.5)])
def test_opzioni_non_valide(opzioni):
    with pytest.raises(ImpostazioneAudioNonValida):
        opzioni.risolvi()


def test_estremi_dei_bitrate_ammessi():
    for formato, minimo, massimo in (("m4a", 32, 192), ("opus", 16, 128)):
        assert Opzioni(formato, minimo).risolvi()[1] == minimo and Opzioni(formato, massimo).risolvi()[1] == massimo


# ---------- il comando ----------

def test_comando_m4a_e_opus(ff, tmp_path):
    c = comando_codifica(ff, tmp_path / "a.wav", tmp_path / "u.parziale", FORMATI["m4a"], 64)
    assert c == [str(ff.ffmpeg), "-hide_banner", "-nostdin", "-loglevel", "error", "-nostats", "-y", "-i", str(tmp_path / "a.wav"),
                 "-map", "0:a:0", "-c:a", "aac", "-b:a", "64k", "-movflags", "+faststart", "-f", "ipod", str(tmp_path / "u.parziale")]
    o = comando_codifica(ff, tmp_path / "a.wav", tmp_path / "u.parziale", FORMATI["opus"], 32)
    assert o[o.index("-c:a") + 1] == "libopus" and o[o.index("-b:a") + 1] == "32k" and o[o.index("-f") + 1] == "opus"
    assert "-movflags" not in o and "-nostdin" in o and o[-1] == str(tmp_path / "u.parziale")


# ---------- WAV non validi: non si lancia nemmeno FFmpeg ----------

def test_wav_non_validi(ff, tmp_path):
    (tmp_path / "rumore.wav").write_bytes(b"questo non e un wav" * 50)
    scrivi_wav(tmp_path / "stereo.wav", canali=2)
    scrivi_wav(tmp_path / "otto_bit.wav", larghezza=1)
    with wave.open(str(tmp_path / "vuoto.wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(24000)
    casi = {"rumore.wav": "WAV leggibile", "stereo.wav": "mono", "otto_bit.wav": "16 bit", "vuoto.wav": "non contiene audio",
            "manca.wav": "non si trova"}
    for nome, motivo in casi.items():
        with pytest.raises(WavNonValido, match=motivo):
            comprimi_wav(ff, tmp_path / nome, tmp_path / "nuova" / "u.m4a")
    assert not (tmp_path / "nuova").exists()                                              # non si è creato niente


def test_la_destinazione_non_puo_essere_la_partenza(ff, tmp_path):
    wav = scrivi_wav(tmp_path / "c.wav")
    with pytest.raises(ImpostazioneAudioNonValida, match="partenza"):
        comprimi_wav(ff, wav, wav)
    assert leggi_wav(wav).frame == 72000                                                  # il WAV è intatto


# ---------- niente file a metà, niente file buono rovinato ----------

def test_un_file_esistente_si_sostituisce_solo_a_codifica_riuscita(ff, tmp_path):
    wav = scrivi_wav(tmp_path / "c.wav")
    dest = tmp_path / "c.m4a"
    dest.write_bytes(b"vecchio")
    (tmp_path / ("c.m4a" + SUFFISSO_TEMPORANEO)).write_bytes(b"avanzo di un crash")
    comprimi_wav(ff, wav, dest)
    assert dest.read_bytes() != b"vecchio" and sonda(ff, dest)[0]["codec_name"] == "aac" and residui(tmp_path) == ["c.m4a", "c.wav"]


def test_errore_di_ffmpeg_non_tocca_il_vecchio_file_e_non_mostra_l_errore_grezzo(ff, tmp_path):
    falso = tmp_path / "falso.cmd"                                                       # un «FFmpeg» che esce con errore e protesta
    falso.write_text("@echo Unknown option nostdin con il titolo del libro 1>&2\r\n@exit /b 2\r\n")
    finto = Ffmpeg(falso, ff.ffprobe, "finto", "lgpl", frozenset())
    wav = scrivi_wav(tmp_path / "c.wav")
    dest = tmp_path / "c.m4a"
    dest.write_bytes(b"vecchio")
    with pytest.raises(CodificaFallita) as e:
        comprimi_wav(finto, wav, dest)
    assert "codice 2" in str(e.value) and "Unknown option" not in str(e.value) and "titolo" not in str(e.value)
    assert dest.read_bytes() == b"vecchio" and residui(tmp_path) == ["c.m4a", "c.wav", "falso.cmd"]


def test_ffmpeg_che_dice_ok_ma_non_crea_il_file(ff, tmp_path):
    """Python al posto di FFmpeg: `-hide_banner` è letto come `-h`, stampa l'aiuto ed esce con 0 senza creare niente."""
    finto = Ffmpeg(Path(sys.executable), ff.ffprobe, "finto", "lgpl", frozenset())
    wav = scrivi_wav(tmp_path / "c.wav")
    with pytest.raises(CodificaFallita, match="non è valido"):
        comprimi_wav(finto, wav, tmp_path / "c.m4a")
    assert residui(tmp_path) == ["c.wav"]


@pytest.mark.parametrize("codice, errore, atteso", [
    (1, "av_interleaved_write_frame(): No space left on device", "spazio su disco"),
    (1, "Error opening output file x: Permission denied", "scrivere il file"),
    (1, "Access is denied.", "scrivere il file"),
    (1, "x.wav: Invalid data found when processing input", "WAV non è valido"),
    (1, "x.wav: No such file or directory", "non si trova"),
    (7, "qualcosa di sconosciuto con il titolo «Il vecchio»", "codice 7"),
])
def test_classificazione_degli_errori(codice, errore, atteso):
    motivo = classifica_errore(codice, errore)
    assert atteso in motivo and "titolo" not in motivo and "x.wav" not in motivo


def test_destinazione_impossibile(ff, tmp_path):
    wav = scrivi_wav(tmp_path / "c.wav")
    (tmp_path / "file.txt").write_bytes(b"x")                                            # una «cartella» che è un file
    with pytest.raises(CodificaFallita, match="cartella di destinazione"):
        comprimi_wav(ff, wav, tmp_path / "file.txt" / "u.m4a")


def test_spazio_insufficiente(ff, tmp_path, monkeypatch):
    wav = scrivi_wav(tmp_path / "c.wav")
    monkeypatch.setattr(modulo.shutil, "disk_usage", lambda p: type("U", (), {"free": 100})())
    with pytest.raises(CodificaFallita, match="spazio su disco insufficiente"):
        comprimi_wav(ff, wav, tmp_path / "u.m4a")
    assert not (tmp_path / "u.m4a").exists() and residui(tmp_path) == ["c.wav"]


# ---------- annullamento e tempo massimo ----------

def test_annullamento_ferma_il_processo_e_non_lascia_niente(ff, lungo, tmp_path):
    inizio = time.monotonic()
    with pytest.raises(CodificaAnnullata):
        comprimi_wav(ff, lungo, tmp_path / "u.m4a", annulla=lambda: time.monotonic() - inizio > 0.3)
    assert time.monotonic() - inizio < 5 and residui(tmp_path) == []


def test_tempo_scaduto(ff, lungo, tmp_path):
    with pytest.raises(CodificaFallita, match="troppo lento"):
        comprimi_wav(ff, lungo, tmp_path / "u.opus", Opzioni("opus"), timeout_s=0.001)
    assert residui(tmp_path) == []


def test_annullo_prima_di_cominciare(ff, tmp_path):
    wav = scrivi_wav(tmp_path / "c.wav", secondi=2)
    with pytest.raises(CodificaAnnullata):
        comprimi_wav(ff, wav, tmp_path / "u.m4a", annulla=lambda: True)
    assert residui(tmp_path) == ["c.wav"]


# ---------- il controllo del risultato ----------

class Sonda:
    """Sostituisce `esegui` per far credere che il file prodotto sia sbagliato in un punto preciso."""

    def __init__(self, vera, **dati):
        self.vera, self.dati = vera, dati

    def __call__(self, comando, timeout):
        if "-show_entries" in comando:
            codice, uscita, err = self.vera(comando, timeout)
            d = json.loads(uscita)
            d["streams"][0].update({k: v for k, v in self.dati.items() if k in ("codec_name", "channels", "sample_rate")})
            if "durata" in self.dati:
                d["format"]["duration"] = str(self.dati["durata"])
            return (self.dati.get("codice", codice), "non json" if self.dati.get("rotto") else json.dumps(d), err)
        if "null" in comando and "decodifica" in self.dati:
            return 0, "", self.dati["decodifica"]
        return self.vera(comando, timeout)


@pytest.mark.parametrize("dati, messaggio", [
    ({"codec_name": "mp3"}, "non è valido"),
    ({"channels": 2}, "non è valido"),
    ({"rotto": True}, "non è valido"),
    ({"codice": 1}, "non è valido"),
    ({"sample_rate": "44100"}, "frequenza diversa"),
    ({"durata": 9.0}, "durata diversa"),
    ({"decodifica": "[aac] Number of bands exceeds limit"}, "non si decodifica"),
])
def test_un_risultato_sbagliato_si_scarta(ff, tmp_path, monkeypatch, dati, messaggio):
    wav = scrivi_wav(tmp_path / "c.wav", secondi=4)
    monkeypatch.setattr(modulo, "esegui", Sonda(modulo.esegui, **dati))
    dest = tmp_path / "c.m4a"
    dest.write_bytes(b"vecchio")
    with pytest.raises(CodificaFallita, match=messaggio):
        comprimi_wav(ff, wav, dest)
    assert dest.read_bytes() == b"vecchio" and residui(tmp_path) == ["c.m4a", "c.wav"]


def test_con_opus_la_frequenza_non_si_controlla(ff, tmp_path, monkeypatch):
    wav = scrivi_wav(tmp_path / "c.wav", secondi=4, frequenza=22050)
    comprimi_wav(ff, wav, tmp_path / "c.opus", Opzioni("opus"))                        # 48 kHz in uscita, da 22.050 in ingresso
    assert int(sonda(ff, tmp_path / "c.opus")[0]["sample_rate"]) == 48000
