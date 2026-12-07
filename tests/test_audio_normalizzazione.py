# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Test del passo 5e: normalizzazione opzionale del volume (loudnorm in due passate). FFmpeg vero per la parte che lo usa."""
import json
import math
import subprocess
import time
import wave
from pathlib import Path

import numpy as np
import pytest

from messaggi import t

import audio.codifica as cod
import audio.m4b as m4b
import audio.normalizzazione as modulo
from audio import (CodificaAnnullata, CodificaFallita, FfmpegMancante, FfmpegNonAdatto, FfmpegNonParte, ImpostazioneAudioNonValida, Normalizzazione,
                   Opzioni, Tag, comprimi_wav, normalizza_copertina, trova_ffmpeg)
from audio.codifica import FORMATI, SUFFISSO_TEMPORANEO, comando_codifica
from audio.m4b import CapitoloM4b, TagLibro, crea_m4b
from audio.normalizzazione import (EsitoNormalizzazione, MisuraLoudnorm, catena_applica, controlla_volume, filtro_applica,
                                   filtro_misura, interpreta_misura, misura_volume, modo_usato, _blocco_json)

N = Normalizzazione()                                     # -18 LUFS, -1,5 dBTP, 11 LU
FREQ = 24000


@pytest.fixture(scope="module")
def ff():
    try:
        return trova_ffmpeg()
    except (FfmpegMancante, FfmpegNonAdatto, FfmpegNonParte):
        pytest.skip("FFmpeg non trovato: prova saltata")


def forma_parlato(secondi, seme=1, frequenza=FREQ, picchi=False):
    """Rumore a banda limitata (300-3000 Hz) con inviluppo sillabico e pause: somiglia al parlato per volume e picchi."""
    rng = np.random.default_rng(seme)
    n = int(secondi * frequenza)
    spettro = np.fft.rfft(rng.standard_normal(n))
    f = np.fft.rfftfreq(n, 1 / frequenza)
    spettro[(f < 300) | (f > 3000)] = 0
    x = np.fft.irfft(spettro, n)
    t = np.arange(n) / frequenza
    x = x * np.abs(np.sin(2 * np.pi * 3.5 * t)) ** 1.5 * (np.sin(2 * np.pi * 0.5 * t) > -0.6)
    x /= np.max(np.abs(x))
    if picchi:                                            # pochi picchi alti su un parlato più basso: come Piper e Kokoro (picchi 17-19 dB sopra)
        x *= 0.12
        x[(np.linspace(0.2, 0.9, 6) * n).astype(int)] = 0.95
    return x


def scrivi_wav(percorso, x, frequenza=FREQ):
    Path(percorso).parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(percorso), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(frequenza)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
    return Path(percorso)


def parlato_a(ff, percorso, lufs, secondi=12, seme=1, frequenza=FREQ, picchi=False):
    """Un WAV simile al parlato al volume integrato richiesto (due scritture: la prima per misurare)."""
    x = forma_parlato(secondi, seme, frequenza, picchi)
    prova = scrivi_wav(Path(percorso).with_suffix(".prova.wav"), x * 0.5, frequenza)
    volume, _ = misura_volume(ff, prova)
    guadagno = 10 ** ((lufs - volume + 20 * math.log10(0.5)) / 20)
    assert np.max(np.abs(x * guadagno)) <= 0.999, "il livello richiesto fa saturare l'audio di prova"
    prova.unlink()
    return scrivi_wav(percorso, x * guadagno, frequenza)


def residui(cartella):
    return sorted(p.name for p in Path(cartella).iterdir())


# ---------- la parte pura ----------

def test_predefiniti_e_validazione():
    assert (N.obiettivo_lufs, N.picco_dbtp, N.lra) == (-18.0, -1.5, 11.0)
    Normalizzazione(-30, -9, 1), Normalizzazione(-10, 0, 20), Normalizzazione(-16.0)
    for brutto in (dict(obiettivo_lufs=-31), dict(obiettivo_lufs=-9.9), dict(picco_dbtp=0.1), dict(picco_dbtp=-9.1), dict(lra=0.9), dict(lra=20.1),
                   dict(obiettivo_lufs=float("nan")), dict(picco_dbtp=float("inf")), dict(lra="11"), dict(obiettivo_lufs=True)):
        with pytest.raises(ImpostazioneAudioNonValida):
            Normalizzazione(**brutto)


def test_filtri():
    assert filtro_misura(N) == "loudnorm=I=-18.00:TP=-1.50:LRA=11.00:print_format=json"
    m = MisuraLoudnorm(-21.37, -2.2, 3.8, -31.5, -0.13)
    assert filtro_applica(N, m) == ("loudnorm=I=-18.00:TP=-1.50:LRA=11.00:measured_I=-21.37:measured_TP=-2.20:measured_LRA=3.80:"
                                    "measured_thresh=-31.50:offset=-0.13:linear=true:print_format=json")


def test_catena_della_seconda_passata():
    m = MisuraLoudnorm(-21.37, -2.2, 3.8, -31.5, -0.13)
    assert catena_applica(N, m, 24000) == filtro_applica(N, m) + ",aresample=24000,asetpts=N/SR/TB"
    assert catena_applica(N, m, 48000).endswith(",aresample=48000,asetpts=N/SR/TB")


USCITA_BUONA = '''[Parsed_loudnorm_0 @ 000001] \n{\n\t"input_i" : "-21.37",\n\t"input_tp" : "-2.20",\n\t"input_lra" : "3.80",\n\t"input_thresh" : "-31.52",
\t"output_i" : "-18.10",\n\t"output_tp" : "-1.50",\n\t"output_lra" : "3.80",\n\t"output_thresh" : "-28.10",\n\t"normalization_type" : "dynamic",
\t"target_offset" : "0.10"\n}\n'''


def test_misura_letta_dall_uscita_di_ffmpeg():
    m = interpreta_misura("riga di log { non json }\n" + USCITA_BUONA)
    assert m == MisuraLoudnorm(-21.37, -2.2, 3.8, -31.52, 0.1)
    assert modo_usato(USCITA_BUONA) == "dynamic" and modo_usato(USCITA_BUONA.replace("dynamic", "linear")) == "linear"
    assert modo_usato(USCITA_BUONA.replace("dynamic", "strano")) is None and modo_usato("niente") is None


@pytest.mark.parametrize("modifica", [
    lambda t: t.replace('"-21.37"', '"-inf"'),                 # muto o troppo breve
    lambda t: t.replace('"0.10"', '"inf"'),
    lambda t: t.replace('"-21.37"', '"-70.00"'),               # esattamente sulla soglia
    lambda t: t.replace('"-21.37"', '"-85.00"'),               # sotto la soglia assoluta
    lambda t: t.replace('"-2.20"', '"nan"'),
    lambda t: t.replace('"input_lra"', '"altro"'),
    lambda t: t.replace('"3.80"', '"non numero"', 1),
    lambda t: "",
    lambda t: "{ rotto",
    lambda t: "[1, 2, 3]",
])
def test_audio_non_misurabile_o_uscita_illeggibile(modifica):
    assert interpreta_misura(modifica(USCITA_BUONA)) is None


def test_ultimo_blocco_json():
    assert _blocco_json('{"a": 1}\nlog\n{"b": 2}\n') == {"b": 2}
    assert _blocco_json("niente") is None and _blocco_json("}{") is None


def test_controllo_del_volume_prodotto():
    assert controlla_volume((-18.0, -2.0), N) == (-18.0, -2.0) and controlla_volume((-17.1, -0.6), N) == (-17.1, -0.6)
    assert controlla_volume((-18.9, -1.5), N) == (-18.9, -1.5) and controlla_volume((-18.0, 2.0), N) == (-18.0, 2.0)          # un picco alto NON è un errore
    for misurato, motivo in (((-19.2, -2.0), "non è quello atteso"), ((-16.9, -2.0), "non è quello atteso"), (None, "non riesco a misurare")):
        with pytest.raises(ValueError, match=motivo):
            controlla_volume(misurato, N)


def test_comando_con_filtro_forza_la_frequenza(ff, tmp_path):
    base = comando_codifica(ff, tmp_path / "a.wav", tmp_path / "u.parziale", FORMATI["m4a"], 64)
    assert "-af" not in base and "-ar" not in base and base[base.index("-loglevel") + 1] == "error"          # senza filtro: il comando del 5b
    c = comando_codifica(ff, tmp_path / "a.wav", tmp_path / "u.parziale", FORMATI["m4a"], 64, filtro="loudnorm=I=-18", frequenza_uscita=22050, log="info")
    assert c[c.index("-af") + 1] == "loudnorm=I=-18" and c[c.index("-ar") + 1] == "22050" and c[c.index("-loglevel") + 1] == "info"
    assert c.index("-af") < c.index("-c:a")


# ---------- con FFmpeg vero ----------

@pytest.mark.ffmpeg
def test_misura_volume_di_un_file(ff, tmp_path):
    w = parlato_a(ff, tmp_path / "a.wav", -24.0)
    i, tp = misura_volume(ff, w)
    assert abs(i - (-24.0)) < 0.3 and -12 < tp < 0
    assert misura_volume(ff, tmp_path / "non_c_e.wav") is None


@pytest.mark.ffmpeg
@pytest.mark.parametrize("formato", ["m4a", "opus"])
@pytest.mark.parametrize("livello", [-30.0, -24.0, -16.0])
def test_il_volume_arriva_al_bersaglio(ff, tmp_path, formato, livello):
    w = parlato_a(ff, tmp_path / "a.wav", livello, secondi=14)
    r = comprimi_wav(ff, w, tmp_path / ("a" + FORMATI[formato].estensione), Opzioni(formato), normalizza=N)
    i, tp = misura_volume(ff, r.percorso)
    assert abs(i - N.obiettivo_lufs) <= 1.0 and tp <= N.picco_dbtp + 1.0                          # EBU: entro 1 LU; picco entro 1 dB dalla richiesta
    e = r.normalizzazione
    assert e.normalizzato and abs(e.prima_lufs - livello) < 0.5 and abs(e.dopo_lufs - i) < 0.2 and e.modo in ("linear", "dynamic") and e.motivo == ""
    assert abs(r.durata_s - 14.0) <= 0.05                                                         # la normalizzazione non cambia la durata


@pytest.mark.ffmpeg
@pytest.mark.parametrize("frequenza", [24000, 22050])
def test_la_frequenza_resta_quella_originale(ff, tmp_path, frequenza):
    """loudnorm scrive a 192 kHz se non si forza `-ar`: il controllo del 5b la rifiuterebbe, ma qui si verifica che non succeda."""
    w = scrivi_wav(tmp_path / "a.wav", forma_parlato(10, frequenza=frequenza) * 0.2, frequenza)
    r = comprimi_wav(ff, w, tmp_path / "a.m4a", normalizza=N)
    d = json.loads(subprocess.run([str(ff.ffprobe), "-v", "error", "-show_entries", "stream=sample_rate", "-of", "json", str(r.percorso)],
                                  capture_output=True, text=True).stdout)
    assert int(d["streams"][0]["sample_rate"]) == frequenza and r.normalizzazione.normalizzato


@pytest.mark.ffmpeg
@pytest.mark.parametrize("formato", ["m4a", "opus"])
@pytest.mark.parametrize("secondi", [10.0961, 10.0500, 10.0999, 10.0001])
def test_la_durata_non_si_arrotonda_ai_100_ms(ff, tmp_path, formato, secondi):
    """Regressione trovata con il capitolo vero di Nicola (+96 ms): in modalità «dynamic» loudnorm lavora a blocchi da 100 ms e senza `asetpts`
    il contenitore dichiarava una durata arrotondata per eccesso (in «linear» no: un segnale senza picchi alti NON riproduce il difetto, e il
    primo tentativo di questo test passava anche col difetto). Per questo si usa un segnale a picchi sparsi, come Piper e Kokoro, e si verifica
    che la modalità sia davvero «dynamic»; le durate sono scelte perché il resto della divisione per 100 ms sia grande."""
    w = scrivi_wav(tmp_path / "a.wav", forma_parlato(secondi, picchi=True))
    r = comprimi_wav(ff, w, tmp_path / ("a" + FORMATI[formato].estensione), Opzioni(formato), normalizza=N)
    assert r.normalizzazione.normalizzato and r.normalizzazione.modo == "dynamic"
    assert abs(r.durata_s - r.durata_wav_s) <= (0.02 if formato == "m4a" else 0.03), (r.durata_s, r.durata_wav_s)


@pytest.mark.ffmpeg
def test_con_picchi_alti_si_passa_a_dynamic(ff, tmp_path):
    """Come Piper e Kokoro: pochi picchi molto sopra il volume medio, quindi il solo guadagno non basta e FFmpeg limita i picchi."""
    w = scrivi_wav(tmp_path / "p.wav", forma_parlato(12, picchi=True))
    prima = misura_volume(ff, w)
    assert prima[1] > prima[0] + 14                                                                # il picco è molto sopra il volume medio
    r = comprimi_wav(ff, w, tmp_path / "p.m4a", normalizza=N)
    assert r.normalizzazione.modo == "dynamic" and abs(misura_volume(ff, r.percorso)[0] - N.obiettivo_lufs) <= 1.0


@pytest.mark.ffmpeg
def test_un_audio_piu_forte_del_bersaglio_si_abbassa(ff, tmp_path):
    w = parlato_a(ff, tmp_path / "f.wav", -16.0, secondi=12)                     # più in alto il segnale di prova satura
    e = comprimi_wav(ff, w, tmp_path / "f.m4a", normalizza=N).normalizzazione
    assert e.normalizzato and e.prima_lufs > e.dopo_lufs + 1.5


@pytest.mark.ffmpeg
def test_audio_non_misurabile_si_codifica_com_e(ff, tmp_path):
    scrivi_wav(tmp_path / "muto.wav", np.zeros(5 * FREQ))
    scrivi_wav(tmp_path / "breve.wav", forma_parlato(0.2) * 0.3)
    scrivi_wav(tmp_path / "quasi.wav", forma_parlato(6) * 0.0001)                                  # circa -80 dBFS
    for nome in ("muto", "breve", "quasi"):
        r = comprimi_wav(ff, tmp_path / f"{nome}.wav", tmp_path / f"{nome}.m4a", normalizza=N)
        assert r.percorso.is_file() and r.normalizzazione == EsitoNormalizzazione(False, motivo=t("audio_norm_non_misurabile"))
        assert r.byte > 0 and abs(r.durata_s - r.durata_wav_s) <= 0.05


@pytest.mark.ffmpeg
def test_senza_normalizza_non_c_e_nessuna_passata_in_piu(ff, tmp_path, monkeypatch):
    w = parlato_a(ff, tmp_path / "a.wav", -24.0, secondi=6)
    chiamate = []
    originale = cod._lancia
    monkeypatch.setattr(cod, "_lancia", lambda comando, *a, **k: chiamate.append(comando) or originale(comando, *a, **k))
    r = comprimi_wav(ff, w, tmp_path / "a.m4a")
    assert len(chiamate) == 1 and "-af" not in chiamate[0] and r.normalizzazione is None
    chiamate.clear()
    comprimi_wav(ff, w, tmp_path / "b.m4a", normalizza=N)
    assert len(chiamate) == 2 and "loudnorm" in chiamate[0][chiamate[0].index("-af") + 1]               # misura, poi codifica


@pytest.mark.ffmpeg
@pytest.mark.parametrize("formato", ["m4a", "opus"])
def test_con_tag_e_copertina_il_resto_non_cambia(ff, tmp_path, formato):
    sorgente = tmp_path / "s.jpg"
    subprocess.run([str(ff.ffmpeg), "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=600x900", "-frames:v", "1", "-pix_fmt", "yuvj420p", "-q:v", "3",
                    str(sorgente)], check=True)
    cop = tmp_path / "c.jpg"
    normalizza_copertina(ff, sorgente.read_bytes(), cop)
    w = parlato_a(ff, tmp_path / "a.wav", -26.0, secondi=10)
    r = comprimi_wav(ff, w, tmp_path / ("a" + FORMATI[formato].estensione), Opzioni(formato), tag=Tag("Il vecchio", "Libro", "Autore", 3, 12, "it"),
                     copertina=cop, normalizza=N)
    assert r.con_copertina and r.normalizzazione.normalizzato and abs(misura_volume(ff, r.percorso)[0] - N.obiettivo_lufs) <= 1.0


# ---------- il controllo e gli errori ----------

@pytest.mark.ffmpeg
@pytest.mark.parametrize("finto, motivo", [((-26.0, -3.0), "non è quello atteso"), (None, "non riesco a misurare")])
def test_volume_sbagliato_si_scarta(ff, tmp_path, monkeypatch, finto, motivo):
    w = parlato_a(ff, tmp_path / "a.wav", -24.0, secondi=6)
    monkeypatch.setattr(cod, "misura_volume", lambda *a, **k: finto)
    dest = tmp_path / "a.m4a"
    dest.write_bytes(b"vecchio")
    with pytest.raises(CodificaFallita, match=motivo):
        comprimi_wav(ff, w, dest, normalizza=N)
    assert dest.read_bytes() == b"vecchio" and residui(tmp_path) == ["a.m4a", "a.wav"]


@pytest.mark.ffmpeg
def test_un_picco_alto_dopo_la_codifica_non_scarta_il_file_ma_si_segnala(ff, tmp_path, monkeypatch):
    w = parlato_a(ff, tmp_path / "a.wav", -24.0, secondi=6)
    monkeypatch.setattr(cod, "misura_volume", lambda *a, **k: (-18.0, 2.0))                  # picco +2 dBTP: 3,5 dB sopra la richiesta
    r = comprimi_wav(ff, w, tmp_path / "a.m4a", normalizza=N)
    assert r.percorso.is_file() and r.normalizzazione.picco_oltre_il_limite and r.normalizzazione.picco_dopo_dbtp == 2.0
    monkeypatch.setattr(cod, "misura_volume", lambda *a, **k: (-18.0, -0.9))                 # entro la tolleranza di 1 dB: nessuna segnalazione
    r = comprimi_wav(ff, w, tmp_path / "b.m4a", normalizza=N)
    assert not r.normalizzazione.picco_oltre_il_limite and r.normalizzazione.picco_dopo_dbtp == -0.9


@pytest.mark.ffmpeg
def test_annullamento_e_tempo_scaduto_con_la_normalizzazione(ff, tmp_path):
    w = scrivi_wav(tmp_path / "lungo.wav", np.tile(forma_parlato(60), 10) * 0.3)                    # 10 minuti
    inizio = time.monotonic()
    with pytest.raises(CodificaAnnullata):
        comprimi_wav(ff, w, tmp_path / "u.m4a", normalizza=N, annulla=lambda: time.monotonic() - inizio > 0.3)
    with pytest.raises(CodificaFallita, match="troppo lento"):
        comprimi_wav(ff, w, tmp_path / "u.m4a", normalizza=N, timeout_s=0.001)
    assert residui(tmp_path) == ["lungo.wav"]


@pytest.mark.ffmpeg
def test_misura_che_fallisce_non_mostra_l_errore_grezzo(ff, tmp_path):
    from audio.ffmpeg import Ffmpeg
    from audio import CodificaFallita as CF
    falso = tmp_path / "falso.cmd"
    falso.write_text("@echo Unknown option con il titolo del libro 1>&2" + chr(13) + chr(10) + "@exit /b 2" + chr(13) + chr(10))
    finto = Ffmpeg(falso, ff.ffprobe, "finto", "lgpl", frozenset())
    w = parlato_a(ff, tmp_path / "a.wav", -24.0, secondi=4)
    with pytest.raises(CF) as e:
        comprimi_wav(finto, w, tmp_path / "a.m4a", normalizza=N)
    assert "codice 2" in str(e.value) and "Unknown option" not in str(e.value) and "titolo" not in str(e.value)


# ---------- il M4B ----------

def segmento(ff, file, inizio_s, durata_s, destinazione):
    subprocess.run([str(ff.ffmpeg), "-v", "error", "-y", "-ss", f"{inizio_s:.3f}", "-t", f"{durata_s:.3f}", "-i", str(file), "-ac", "1", str(destinazione)],
                   check=True)
    return destinazione


@pytest.fixture
def tre_capitoli(ff, tmp_path):
    livelli = [-30.0, -24.0, -20.0]
    wavs = [parlato_a(ff, tmp_path / "w" / f"c{i}.wav", lv, secondi=10, seme=i + 1) for i, lv in enumerate(livelli, 1)]
    return livelli, [CapitoloM4b(w, f"Capitolo {i}") for i, w in enumerate(wavs, 1)]


@pytest.mark.ffmpeg
def test_m4b_normalizzato_come_un_solo_flusso(ff, tmp_path, tre_capitoli):
    livelli, capitoli = tre_capitoli
    r = crea_m4b(ff, capitoli, tmp_path / "libro.m4b", TagLibro("Libro", "Autore", "it"), normalizza=N)
    i, tp = misura_volume(ff, r.percorso)
    assert abs(i - N.obiettivo_lufs) <= 1.0 and tp <= N.picco_dbtp + 1.0 and r.normalizzazione.normalizzato
    assert abs(r.durata_s - 30.0) <= 0.05
    # i capitoli restano al loro posto (la durata non cambia). In modalità «dynamic» FFmpeg riduce in parte le differenze di volume tra
    # capitoli (alza di più i passaggi bassi): misurato su questo audio, un intervallo di 10 LU è diventato circa 3,6 LU. Si verifica che
    # le differenze non aumentino e che l'ordine resti lo stesso.
    volumi = [misura_volume(ff, segmento(ff, r.percorso, 10.0 * k + 1, 8.0, tmp_path / f"s{k}.wav"))[0] for k in range(3)]
    assert max(volumi) - min(volumi) <= max(livelli) - min(livelli) and volumi == sorted(volumi), (volumi, livelli)
    ch = json.loads(subprocess.run([str(ff.ffprobe), "-v", "error", "-show_chapters", "-of", "json", str(r.percorso)], capture_output=True, text=True).stdout)
    assert [round(float(c["start_time"])) for c in ch["chapters"]] == [0, 10, 20]


@pytest.mark.ffmpeg
def test_m4b_senza_normalizzazione_resta_come_prima(ff, tmp_path, tre_capitoli):
    r = crea_m4b(ff, tre_capitoli[1], tmp_path / "libro.m4b", TagLibro("Libro"))
    assert r.normalizzazione is None


@pytest.mark.ffmpeg
def test_m4b_muto_si_fa_senza_normalizzare(ff, tmp_path):
    muto = scrivi_wav(tmp_path / "m.wav", np.zeros(4 * FREQ))
    r = crea_m4b(ff, [CapitoloM4b(muto, "A"), CapitoloM4b(muto, "B")], tmp_path / "libro.m4b", TagLibro("Libro"), normalizza=N)
    assert r.percorso.is_file() and r.normalizzazione == EsitoNormalizzazione(False, motivo=t("audio_norm_non_misurabile"))


@pytest.mark.ffmpeg
def test_m4b_avanzamento_con_la_misura_prima_della_codifica(ff, tmp_path):
    cap = [CapitoloM4b(scrivi_wav(tmp_path / "w" / f"{i}.wav", np.tile(forma_parlato(60, seme=i), 1) * 0.3), f"T{i}") for i in range(10)]   # 10 minuti
    visti = []
    r = crea_m4b(ff, cap, tmp_path / "libro.m4b", TagLibro("Libro"), normalizza=N, avanzamento=visti.append)
    assert visti and visti[-1] == 1.0 and visti == sorted(visti) and all(0.0 <= v <= 1.0 for v in visti)
    assert any(v < 0.6 for v in visti) and r.normalizzazione.normalizzato                      # la misura occupa la prima parte della barra


@pytest.mark.ffmpeg
def test_m4b_annullamento_durante_la_misura(ff, tmp_path):
    cap = [CapitoloM4b(scrivi_wav(tmp_path / "w" / f"{i}.wav", np.tile(forma_parlato(60, seme=i), 1) * 0.3), f"T{i}") for i in range(10)]
    inizio = time.monotonic()
    with pytest.raises(CodificaAnnullata):
        crea_m4b(ff, cap, tmp_path / "libro.m4b", TagLibro("Libro"), normalizza=N, annulla=lambda: time.monotonic() - inizio > 0.3)
    assert residui(tmp_path) == ["w"]
