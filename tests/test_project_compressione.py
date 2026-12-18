# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Test del passo 5f-2: compressione dei capitoli e M4B dentro il progetto (FFmpeg vero, nessun motore TTS)."""
import json
import subprocess
import wave
from pathlib import Path

import numpy as np
import pytest

import project.compressione as modulo
from audio import (CodificaAnnullata, CodificaFallita, FfmpegMancante, FfmpegNonAdatto, FfmpegNonParte, Normalizzazione,
                   trova_ffmpeg)
from extractors.modelli import Book, Chapter
from audio.copertina import valida_copertina
from project import (CompressioneObsoleta, Configurazione, LibroIncompleto, OpzioniCompressione, OpzioniM4b, Progetto,
                     StatoNonValido, comprimi_capitolo, comprimi_libro, crea_m4b_libro, da_rifare, percorso_capitolo,
                     percorso_spezzone, prepara_copertina)
from textprep import prepara_libro

pytestmark = pytest.mark.ffmpeg

SEGRETO = "FRASE-RISERVATA-DEL-LIBRO"  # non deve mai comparire nei messaggi
TESTO = "Era una sera d'autunno e la città dormiva già. Lui camminava lungo il fiume."
FREQUENZA = 24000


@pytest.fixture(scope="module")
def ff():
    try:
        return trova_ffmpeg()
    except (FfmpegMancante, FfmpegNonAdatto, FfmpegNonParte):
        pytest.skip("FFmpeg non trovato: prova saltata")


def scrivi_wav(percorso, secondi=2.0, frequenza=FREQUENZA, hz=440.0, ampiezza=0.3):
    n = int(secondi * frequenza)
    t = np.arange(n) / frequenza
    onda = (ampiezza * np.sin(2 * np.pi * hz * t) * 32767).astype("<i2")
    Path(percorso).parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(percorso), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(frequenza)
        w.writeframes(onda.tobytes())
    return percorso


def jpeg(ff, cartella, nome="cop", larghezza=1200, altezza=1800):
    f = Path(cartella) / f"{nome}.jpg"
    subprocess.run([str(ff.ffmpeg), "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=s={larghezza}x{altezza}", "-frames:v", "1",
                    "-pix_fmt", "yuvj420p", "-q:v", "3", str(f)], check=True)
    return f


def sonda(ff, file):
    r = subprocess.run([str(ff.ffprobe), "-v", "error", "-show_format", "-show_streams", "-show_chapters", "-of", "json", str(file)],
                       capture_output=True, text=True, encoding="utf-8", check=True)
    return json.loads(r.stdout)


def tag_di(ff, file):
    d = sonda(ff, file)
    tag = {k.lower(): v for k, v in d["format"].get("tags", {}).items()}
    for s in d["streams"]:
        if s["codec_type"] == "audio":
            for k, v in s.get("tags", {}).items():  # Opus tiene i commenti nel flusso, M4A nel contenitore
                tag["stream_" + k.lower()] = v
                tag.setdefault(k.lower(), v)
    return tag


def libro(titolo="Libro SEGRETO-DEL-LIBRO"):
    capitoli = [
        Chapter("Copertina", "Immagine", 0, "epub:c.xhtml", tipo="copertina"),
        Chapter("Il vecchio", f"Il vecchio\n\n{TESTO}", 1, "epub:a.xhtml"),
        Chapter("Perché è così", f"{TESTO}\n\n{TESTO}", 2, "epub:b.xhtml"),
        Chapter("Vuoto", "", 3, "epub:v.xhtml"),
        Chapter("La fine", f"{TESTO}", 4, "epub:f.xhtml"),
    ]
    return prepara_libro(Book(titolo, "Autrice", "it", capitoli=capitoli))


def completa(p, ordine, secondi=2.0, hz=440.0, frequenza=FREQUENZA, ampiezza=0.3):
    """Dà al capitolo un WAV vero e lo porta a «completato» senza motore."""
    scrivi_wav(p.percorso(percorso_capitolo(ordine)), secondi, frequenza, hz, ampiezza)
    for s in p.spezzoni(ordine):
        rel = percorso_spezzone(ordine, s.indice)
        f = p.percorso(rel)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b"RIFF")
        p.segna_spezzone(ordine, s.indice, rel, 0.5, "aa", 0.1)
    p.completa_capitolo(ordine, percorso_capitolo(ordine), secondi)


def completa_tutto(p):
    for ordine, hz in ((1, 300.0), (2, 500.0), (4, 700.0)):
        completa(p, ordine, 2.0, hz)


@pytest.fixture
def progetto(tmp_path):
    p = Progetto.crea(tmp_path / "p", libro(), Configurazione("kokoro_if_sara"))
    yield p
    p.chiudi()


@pytest.fixture
def pronto(progetto):
    completa_tutto(progetto)
    return progetto


@pytest.fixture
def conta_codifiche(monkeypatch):
    """Conta le chiamate a FFmpeg per codificare (capitoli e M4B)."""
    chiamate = {"capitoli": 0, "m4b": 0}
    vera_c, vera_m = modulo.comprimi_wav, modulo.crea_m4b

    def c(*a, **k):
        chiamate["capitoli"] += 1
        return vera_c(*a, **k)

    def m(*a, **k):
        chiamate["m4b"] += 1
        return vera_m(*a, **k)

    monkeypatch.setattr(modulo, "comprimi_wav", c)
    monkeypatch.setattr(modulo, "crea_m4b", m)
    return chiamate


def messaggi(eccezione):
    return f"{eccezione} {getattr(eccezione, 'obiettivi', '')} " + " ".join(getattr(o, "motivo", "") for o in getattr(eccezione, "obsoleti", []))


# ---------- un capitolo ----------

def test_capitolo_m4a_nome_tag_e_registrazione(ff, pronto):
    e = comprimi_capitolo(pronto, ff, 2)
    assert e.riusato is False and e.percorso == pronto.percorso("audio/03_Perch____cos_.m4a")
    assert e.percorso.is_file()
    d = sonda(ff, e.percorso)
    assert d["streams"][0]["codec_name"] == "aac" and abs(e.durata_s - 2.0) < 0.1
    t = tag_di(ff, e.percorso)
    assert t["title"] == "Perché è così" and t["album"] == "Libro SEGRETO-DEL-LIBRO" and t["artist"] == "Autrice"
    assert t["track"] == "2/3"  # secondo dei tre capitoli letti, anche se l'ordine è 2
    assert t["stream_language"] == "ita"
    riga = pronto.compresso(2, "m4a")
    assert riga.file == "audio/03_Perch____cos_.m4a" and riga.bitrate_kbps == 64 and riga.byte == e.byte and riga.normalizzato is False


def test_traccia_conta_i_capitoli_letti_non_l_ordine(ff, pronto):
    e = comprimi_capitolo(pronto, ff, 4)
    assert e.percorso.name == "05_La_fine.m4a"
    assert tag_di(ff, e.percorso)["track"] == "3/3"


def test_capitolo_opus(ff, pronto):
    e = comprimi_capitolo(pronto, ff, 1, OpzioniCompressione("opus"))
    assert e.percorso.name == "02_Il_vecchio.opus"
    d = sonda(ff, e.percorso)
    assert d["streams"][0]["codec_name"] == "opus"
    t = tag_di(ff, e.percorso)
    assert t["title"] == "Il vecchio" and t["album"] == "Libro SEGRETO-DEL-LIBRO"
    assert pronto.compresso(1, "opus").bitrate_kbps == 32 and pronto.compresso(1, "m4a") is None


def test_m4a_e_opus_dello_stesso_capitolo_convivono(ff, pronto):
    comprimi_capitolo(pronto, ff, 1)
    comprimi_capitolo(pronto, ff, 1, OpzioniCompressione("opus"))
    assert [(r.capitolo, r.formato) for r in pronto.compressi()] == [(1, "m4a"), (1, "opus")]
    assert pronto.verifica_compressi() == []


def test_capitolo_non_completato_o_escluso_errore_chiaro_senza_ffmpeg(ff, progetto, conta_codifiche):
    completa(progetto, 1)
    for ordine in (2, 0, 3):  # da_fare, escluso, escluso
        with pytest.raises(StatoNonValido) as e:
            comprimi_capitolo(progetto, ff, ordine)
        assert SEGRETO not in str(e.value)
    assert conta_codifiche["capitoli"] == 0 and progetto.compressi() == []


def test_wav_sparito_errore_chiaro(ff, pronto):
    pronto.percorso(percorso_capitolo(1)).unlink()
    with pytest.raises(StatoNonValido, match="rifai il capitolo"):
        comprimi_capitolo(pronto, ff, 1)


def test_opzioni_non_valide_prima_di_toccare_niente(ff, pronto):
    from audio import ImpostazioneAudioNonValida
    with pytest.raises(ImpostazioneAudioNonValida):
        comprimi_capitolo(pronto, ff, 1, OpzioniCompressione("mp3"))
    with pytest.raises(ImpostazioneAudioNonValida):
        comprimi_capitolo(pronto, ff, 1, OpzioniCompressione("m4a", 500))
    assert pronto.compressi() == [] and not (pronto.cartella / "audio").exists()


# ---------- riuso e obsoleti ----------

def test_file_valido_si_riusa_senza_chiamare_ffmpeg(ff, pronto, conta_codifiche):
    primo = comprimi_capitolo(pronto, ff, 1)
    secondo = comprimi_capitolo(pronto, ff, 1)
    assert secondo.riusato is True and conta_codifiche["capitoli"] == 1
    assert secondo.percorso == primo.percorso and secondo.byte == primo.byte and secondo.secondi_lavoro == 0.0


def prova_obsoleto(ff, p, cambia, motivo_atteso="cambiati", **argomenti):
    """Registra un M4A, cambia qualcosa, e controlla: eccezione, file e riga intatti, poi `rifai=True` lo rifà."""
    primo = comprimi_capitolo(p, ff, 1, argomenti.get("prima", OpzioniCompressione()), copertina=argomenti.get("cop_prima"))
    contenuto, riga = primo.percorso.read_bytes(), p.compresso(1, "m4a")
    cambia()
    with pytest.raises(CompressioneObsoleta) as e:
        comprimi_capitolo(p, ff, 1, argomenti.get("dopo", OpzioniCompressione()), copertina=argomenti.get("cop_dopo"))
    assert [(o.capitolo, o.formato) for o in e.value.obsoleti] == [(1, "m4a")] and motivo_atteso in e.value.obsoleti[0].motivo
    assert SEGRETO not in messaggi(e.value)
    if primo.percorso.exists():
        assert primo.percorso.read_bytes() == contenuto
    assert p.compresso(1, "m4a") == riga  # segnalato, non toccato
    nuovo = comprimi_capitolo(p, ff, 1, argomenti.get("dopo", OpzioniCompressione()), copertina=argomenti.get("cop_dopo"), rifai=True)
    assert nuovo.riusato is False and p.compresso(1, "m4a").impronta != riga.impronta
    assert p.compresso_valido(1, "m4a", p.compresso(1, "m4a").impronta)
    return nuovo


def test_obsoleto_se_cambia_il_bitrate(ff, pronto):
    nuovo = prova_obsoleto(ff, pronto, lambda: None, dopo=OpzioniCompressione("m4a", 96))
    assert pronto.compresso(1, "m4a").bitrate_kbps == 96 and nuovo.percorso.is_file()


def test_obsoleto_se_cambia_la_normalizzazione(ff, pronto):
    prova_obsoleto(ff, pronto, lambda: None, dopo=OpzioniCompressione("m4a", None, Normalizzazione()))
    assert pronto.compresso(1, "m4a").normalizzato is True


def test_obsoleto_se_il_wav_viene_rifatto(ff, pronto):
    prova_obsoleto(ff, pronto, lambda: scrivi_wav(pronto.percorso(percorso_capitolo(1)), 3.0))
    assert abs(pronto.compresso(1, "m4a").durata_s - 3.0) < 0.1


def test_obsoleto_se_cambia_il_titolo(ff, pronto):
    def cambia():
        with pronto._scrittura() as con:
            con.execute("UPDATE capitolo SET titolo = 'Titolo nuovo' WHERE ordine = 1")
    vecchio = pronto.percorso("audio/02_Il_vecchio.m4a")
    nuovo = prova_obsoleto(ff, pronto, cambia)
    assert nuovo.percorso.name == "02_Titolo_nuovo.m4a" and not vecchio.exists()  # nome nuovo, vecchio tolto a cose fatte
    assert tag_di(ff, nuovo.percorso)["title"] == "Titolo nuovo"


def test_obsoleto_se_cambia_la_copertina(ff, pronto, tmp_path):
    a, b = jpeg(ff, tmp_path, "a", 300, 400), jpeg(ff, tmp_path, "b", 400, 300)
    prova_obsoleto(ff, pronto, lambda: None, cop_prima=a, cop_dopo=b)


def test_obsoleto_se_il_file_e_sparito(ff, pronto):
    primo = comprimi_capitolo(pronto, ff, 1)
    primo.percorso.unlink()
    with pytest.raises(CompressioneObsoleta) as e:
        comprimi_capitolo(pronto, ff, 1)
    assert "non c'è più" in e.value.obsoleti[0].motivo
    assert comprimi_capitolo(pronto, ff, 1, rifai=True).percorso.is_file()


def test_se_la_rifacitura_fallisce_il_vecchio_file_resta(ff, pronto, monkeypatch):
    primo = comprimi_capitolo(pronto, ff, 1)
    riga, contenuto = pronto.compresso(1, "m4a"), primo.percorso.read_bytes()

    def rotto(*a, **k):
        raise CodificaFallita("prova")

    monkeypatch.setattr(modulo, "comprimi_wav", rotto)
    with pytest.raises(CodificaFallita):
        comprimi_capitolo(pronto, ff, 1, OpzioniCompressione("m4a", 96), rifai=True)
    assert pronto.compresso(1, "m4a") == riga and primo.percorso.read_bytes() == contenuto


def test_rifai_senza_obsoleto_non_rifa_niente(ff, pronto, conta_codifiche):
    comprimi_capitolo(pronto, ff, 1)
    e = comprimi_capitolo(pronto, ff, 1, rifai=True)
    assert e.riusato is True and conta_codifiche["capitoli"] == 1


# ---------- normalizzazione ----------

def test_normalizzazione_porta_il_capitolo_al_bersaglio_e_lo_registra(ff, progetto):
    completa(progetto, 1, 6.0, 300.0, ampiezza=0.05)  # parecchio sotto -18 LUFS
    e = comprimi_capitolo(progetto, ff, 1, OpzioniCompressione("m4a", None, Normalizzazione()))
    assert e.normalizzazione.normalizzato and abs(e.normalizzazione.dopo_lufs + 18.0) < 1.0
    riga = progetto.compresso(1, "m4a")
    assert riga.normalizzato is True and abs(riga.lufs_dopo + 18.0) < 1.0


def test_audio_non_misurabile_si_comprime_com_e_e_lo_dice(ff, progetto):
    completa(progetto, 1, 0.2, 300.0)  # più breve di 0,4 s: non misurabile
    e = comprimi_capitolo(progetto, ff, 1, OpzioniCompressione("m4a", None, Normalizzazione()))
    assert e.percorso.is_file() and e.normalizzazione.normalizzato is False and e.normalizzazione.motivo
    assert progetto.compresso(1, "m4a").normalizzato is False and progetto.compresso(1, "m4a").lufs_dopo is None


# ---------- copertina ----------

def test_senza_copertina_prepara_copertina_la_predefinita(ff, progetto):
    f = prepara_copertina(progetto, ff)
    info = valida_copertina(f.read_bytes())
    assert f.name.startswith("copertina_predefinita_") and info.tipo == "jpeg" and info.larghezza == info.altezza == 800
    assert progetto.copertina() is None  # non diventa la copertina «scelta» del libro (il pulsante «Scegli copertina» resta)
    assert prepara_copertina(progetto, ff) == f  # una volta sola


def test_copertina_ridotta_una_volta_e_incorporata(ff, tmp_path, monkeypatch):
    originale = jpeg(ff, tmp_path, "grande", 2000, 3000)
    p = Progetto.crea(tmp_path / "c", libro(), Configurazione("kokoro_if_sara"), copertina=originale.read_bytes())
    completa_tutto(p)
    ridotta = prepara_copertina(p, ff)
    assert ridotta == p.cartella / "copertina_800.jpg" and ridotta.is_file()
    d = sonda(ff, ridotta)["streams"][0]
    assert max(d["width"], d["height"]) == 800
    modificata = ridotta.stat().st_mtime_ns
    chiamate = []
    vera = modulo.normalizza_copertina
    monkeypatch.setattr(modulo, "normalizza_copertina", lambda *a, **k: chiamate.append(1) or vera(*a, **k))
    assert prepara_copertina(p, ff) == ridotta and chiamate == [] and ridotta.stat().st_mtime_ns == modificata  # riusata
    r = comprimi_libro(p, ff)
    assert r.fatti == [1, 2, 4] and r.avvisi == [] and chiamate == []
    for riga in p.compressi():
        video = [s for s in sonda(ff, p.percorso(riga.file))["streams"] if s["codec_type"] == "video"]
        assert len(video) == 1 and video[0]["disposition"]["attached_pic"] == 1
    p.chiudi()


def test_copertina_che_non_si_riduce_si_dice_e_i_file_escono_senza(ff, tmp_path, monkeypatch):
    originale = jpeg(ff, tmp_path, "c", 300, 400)
    p = Progetto.crea(tmp_path / "c", libro(), Configurazione("kokoro_if_sara"), copertina=originale.read_bytes())
    completa_tutto(p)
    from audio import CopertinaNonValida

    def rotta(*a, **k):
        raise CopertinaNonValida("prova")

    monkeypatch.setattr(modulo, "normalizza_copertina", rotta)
    r = comprimi_libro(p, ff)
    assert r.fatti == [1, 2, 4] and len(r.avvisi) == 1 and "copertina" in r.avvisi[0]
    assert not [s for s in sonda(ff, p.percorso(p.compressi()[0].file))["streams"] if s["codec_type"] == "video"]
    p.chiudi()


# ---------- il libro ----------

def test_libro_comprime_i_capitoli_letti_e_completati(ff, pronto, conta_codifiche):
    avanza = []
    r = comprimi_libro(pronto, ff, avanzamento=lambda i, n: avanza.append((i, n)))
    assert (r.fatti, r.riusati, r.obsoleti, r.non_pronti) == ([1, 2, 4], [], [], [])
    assert avanza == [(0, 3), (1, 3), (2, 3), (3, 3)]
    assert sorted(f.name for f in (pronto.cartella / "audio").iterdir()) == ["02_Il_vecchio.m4a", "03_Perch____cos_.m4a", "05_La_fine.m4a"]
    r2 = comprimi_libro(pronto, ff)
    assert (r2.fatti, r2.riusati) == ([], [1, 2, 4]) and conta_codifiche["capitoli"] == 3


def test_libro_con_capitoli_non_pronti_li_dice(ff, progetto):
    completa(progetto, 1)
    completa(progetto, 4)
    r = comprimi_libro(progetto, ff)
    assert r.fatti == [1, 4] and r.non_pronti == [2]  # gli esclusi (0 e 3) non compaiono


def test_libro_non_tocca_gli_obsoleti_e_fa_il_resto(ff, pronto, conta_codifiche):
    comprimi_libro(pronto, ff)
    vecchio = pronto.compresso(2, "m4a")
    contenuto = pronto.percorso(vecchio.file).read_bytes()
    scrivi_wav(pronto.percorso(percorso_capitolo(2)), 3.0)  # capitolo 2 rifatto
    pronto.percorso(pronto.compresso(4, "m4a").file).unlink()  # capitolo 4: file sparito
    prima = conta_codifiche["capitoli"]
    r = comprimi_libro(pronto, ff)
    assert r.riusati == [1] and r.fatti == [] and sorted((o.capitolo, o.formato) for o in r.obsoleti) == [(2, "m4a"), (4, "m4a")]
    assert conta_codifiche["capitoli"] == prima
    assert pronto.compresso(2, "m4a") == vecchio and pronto.percorso(vecchio.file).read_bytes() == contenuto
    r2 = comprimi_libro(pronto, ff, rifai_obsoleti=True)
    assert r2.fatti == [2, 4] and r2.riusati == [1] and r2.obsoleti == []


def test_libro_annullato_tiene_i_capitoli_fatti(ff, pronto):
    stato = {"annulla": False}

    def avanzamento(fatti, totale):
        if fatti == 1:  # il primo capitolo è finito, sta per cominciare il secondo
            stato["annulla"] = True

    with pytest.raises(CodificaAnnullata):
        comprimi_libro(pronto, ff, annulla=lambda: stato["annulla"], avanzamento=avanzamento)
    assert [r.capitolo for r in pronto.compressi()] == [1]
    assert list((pronto.cartella / "audio").glob("*.parziale")) == []
    assert comprimi_libro(pronto, ff).riusati == [1]


def test_annullo_vale_anche_quando_i_capitoli_sono_gia_fatti(ff, pronto, conta_codifiche):
    comprimi_libro(pronto, ff)
    with pytest.raises(CodificaAnnullata):  # tutti riusati: FFmpeg non parte, il controllo è quello del libro
        comprimi_libro(pronto, ff, annulla=lambda: True)
    assert conta_codifiche["capitoli"] == 3


def test_primo_errore_ferma_tutto_senza_testo_del_libro(ff, pronto, monkeypatch):
    vera = modulo.comprimi_wav
    n = {"c": 0}

    def a_tratti(*a, **k):
        n["c"] += 1
        if n["c"] == 2:
            raise CodificaFallita("prova")
        return vera(*a, **k)

    monkeypatch.setattr(modulo, "comprimi_wav", a_tratti)
    with pytest.raises(CodificaFallita) as e:
        comprimi_libro(pronto, ff)
    assert SEGRETO not in str(e.value)
    assert [r.capitolo for r in pronto.compressi()] == [1] and n["c"] == 2  # il terzo non è stato nemmeno provato


def test_libro_opzioni_sbagliate_errore_subito(ff, pronto):
    from audio import ImpostazioneAudioNonValida
    with pytest.raises(ImpostazioneAudioNonValida):
        comprimi_libro(pronto, ff, OpzioniCompressione("flac"))
    assert not (pronto.cartella / "audio").exists()


# ---------- M4B ----------

def test_m4b_con_un_capitolo_mancante_errore_prima_di_ffmpeg(ff, progetto, conta_codifiche):
    completa(progetto, 1)
    completa(progetto, 4)  # manca il 2
    with pytest.raises(LibroIncompleto) as e:
        crea_m4b_libro(progetto, ff)
    assert e.value.mancanti == [2] and "1 capitoli" in str(e.value) and SEGRETO not in str(e.value)
    assert conta_codifiche["m4b"] == 0 and progetto.m4b() is None and not (progetto.cartella / "audio").exists()


def test_m4b_senza_capitoli_letti(ff, tmp_path):
    p = Progetto.crea(tmp_path / "v", prepara_libro(Book("Vuoto", "A", "it", capitoli=[Chapter("Copertina", "x", 0, "o", tipo="copertina")])),
                      Configurazione("kokoro_if_sara"))
    with pytest.raises(LibroIncompleto, match="Non ci sono capitoli letti"):
        crea_m4b_libro(p, ff)
    p.chiudi()


def test_m4b_capitoli_titoli_e_durata(ff, pronto):
    e = crea_m4b_libro(pronto, ff)
    assert e.riusato is False and e.percorso == pronto.percorso("audio/Libro_SEGRETO-DEL-LIBRO.m4b") and e.capitoli == 3
    assert abs(e.durata_s - 6.0) < 0.2
    d = sonda(ff, e.percorso)
    assert [c["tags"]["title"] for c in d["chapters"]] == ["Il vecchio", "Perché è così", "La fine"]
    assert [round(float(c["start_time"])) for c in d["chapters"]] == [0, 2, 4]
    t = tag_di(ff, e.percorso)
    assert t["title"] == "Libro SEGRETO-DEL-LIBRO" and t["artist"] == "Autrice"
    riga = pronto.m4b()
    assert riga.capitoli == 3 and riga.file == "audio/Libro_SEGRETO-DEL-LIBRO.m4b" and riga.bitrate_kbps == 64
    assert pronto.verifica_compressi() == []


def test_m4b_si_riusa_e_si_rifa_solo_dopo_conferma(ff, pronto, conta_codifiche):
    primo = crea_m4b_libro(pronto, ff)
    assert crea_m4b_libro(pronto, ff).riusato is True and conta_codifiche["m4b"] == 1
    contenuto = primo.percorso.read_bytes()
    with pytest.raises(CompressioneObsoleta) as e:
        crea_m4b_libro(pronto, ff, OpzioniM4b(96))
    assert [(o.capitolo, o.formato) for o in e.value.obsoleti] == [(None, "m4b")]
    assert primo.percorso.read_bytes() == contenuto and pronto.m4b().bitrate_kbps == 64
    nuovo = crea_m4b_libro(pronto, ff, OpzioniM4b(96), rifai=True)
    assert nuovo.riusato is False and pronto.m4b().bitrate_kbps == 96 and conta_codifiche["m4b"] == 2


def test_m4b_obsoleto_se_cambia_un_wav_o_manca_il_file(ff, pronto):
    e = crea_m4b_libro(pronto, ff)
    scrivi_wav(pronto.percorso(percorso_capitolo(2)), 3.0, hz=500.0)
    with pytest.raises(CompressioneObsoleta):
        crea_m4b_libro(pronto, ff)
    e2 = crea_m4b_libro(pronto, ff, rifai=True)
    assert abs(e2.durata_s - 7.0) < 0.2
    e2.percorso.unlink()
    with pytest.raises(CompressioneObsoleta) as x:
        crea_m4b_libro(pronto, ff)
    assert "non c'è più" in x.value.obsoleti[0].motivo and e.percorso == e2.percorso


def test_m4b_con_wav_sparito_errore_chiaro(ff, pronto):
    pronto.percorso(percorso_capitolo(2)).unlink()
    with pytest.raises(StatoNonValido, match="rifai il capitolo"):
        crea_m4b_libro(pronto, ff)


def test_m4b_normalizzato_come_un_solo_flusso(ff, progetto):
    for ordine, ampiezza in ((1, 0.04), (2, 0.08), (4, 0.06)):
        completa(progetto, ordine, 4.0, 300.0 + ordine * 100, ampiezza=ampiezza)
    e = crea_m4b_libro(progetto, ff, OpzioniM4b(None, Normalizzazione()))
    assert e.normalizzazione.normalizzato and abs(e.normalizzazione.dopo_lufs + 18.0) < 1.0
    riga = progetto.m4b()
    assert riga.normalizzato is True and abs(riga.lufs_dopo + 18.0) < 1.0


def test_m4b_annullato_non_registra_niente(ff, pronto):
    with pytest.raises(CodificaAnnullata):
        crea_m4b_libro(pronto, ff, annulla=lambda: True)
    assert pronto.m4b() is None and not list((pronto.cartella / "audio").glob("*.m4b"))


# ---------- cosa va rifatto ----------

def test_da_rifare_vuoto_se_tutto_coincide(ff, pronto):
    comprimi_libro(pronto, ff)
    crea_m4b_libro(pronto, ff)
    assert da_rifare(pronto, ff, m4b=OpzioniM4b()) == []


def test_da_rifare_segnala_opzioni_cambiate_senza_toccare(ff, pronto):
    comprimi_libro(pronto, ff)
    righe = pronto.compressi()
    o = da_rifare(pronto, ff, OpzioniCompressione("m4a", 96))
    assert [(x.capitolo, x.formato) for x in o] == [(1, "m4a"), (2, "m4a"), (4, "m4a")]
    assert all("cambiati" in x.motivo for x in o) and SEGRETO not in " ".join(x.motivo for x in o)
    assert pronto.compressi() == righe
    assert da_rifare(pronto, ff, OpzioniCompressione("opus")) == []  # nessun Opus registrato: niente da rifare


def test_da_rifare_wav_cambiato_file_sparito_e_m4b(ff, pronto):
    comprimi_libro(pronto, ff)
    crea_m4b_libro(pronto, ff)
    scrivi_wav(pronto.percorso(percorso_capitolo(1)), 3.0, hz=300.0)
    pronto.percorso(pronto.compresso(4, "m4a").file).unlink()
    o = da_rifare(pronto, ff, m4b=OpzioniM4b())
    assert [(x.capitolo, x.formato) for x in o] == [(1, "m4a"), (4, "m4a"), (None, "m4b")]
    assert da_rifare(pronto, ff) and [(x.capitolo, x.formato) for x in da_rifare(pronto, ff)] == [(1, "m4a"), (4, "m4a")]  # il M4B solo se si danno le sue opzioni
    assert "non c'è più" in o[1].motivo


def test_da_rifare_capitolo_azzerato_e_segnalato_dal_progetto(ff, pronto):
    comprimi_libro(pronto, ff)
    crea_m4b_libro(pronto, ff)
    pronto.azzera_capitolo(2)
    o = da_rifare(pronto, ff)
    assert [(x.capitolo, x.formato) for x in o] == [(None, "m4b")]  # i compressi del capitolo 2 sono andati con il suo WAV
