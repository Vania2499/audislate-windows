# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Test del passo 5a: FFmpeg (trovarlo, controllarlo, scaricarlo) e scarico di archivi zip. Le prove con il programma vero si saltano
se non c'è."""
import hashlib
import io
import os
import stat
import sys
import zipfile
from dataclasses import replace

import pytest

import audio.ffmpeg as modulo
from audio import (FFMPEG_9_0_2, FfmpegMancante, FfmpegNonAdatto, FfmpegNonParte, DefinizioneStrumento, scarica_ffmpeg,
                   trova_ffmpeg, verifica_ffmpeg)
from audio.ffmpeg import GPL, LGPL, esegui, leggi_licenza, leggi_nomi, leggi_versione
from engines.errori import ErroreScarico, ScaricoAnnullato, StrumentoCorrotto
from engines.scarico import modello_presente, scarica_archivio
from test_engines_scarico import pubblica, server  # noqa: F401  (fixture del server locale)

CONFIG_LGPL = "configuration: --prefix=/ffbuild/prefix --enable-version3 --disable-debug --enable-libopus --enable-libmp3lame"
VERSIONE = "ffmpeg version n9.0.2-48-gd4070a14ce-20261107 Copyright (c) 2000-2026 the FFmpeg developers"
CODIFICATORI = (" A....D aac                  AAC (Advanced Audio Coding)\n"
                " A....D libopus             libopus Opus (codec opus)\n A....D pcm_s16le           PCM signed 16-bit little-endian\n")
FILTRI = " T.C loudnorm          A->A       EBU R128 loudness normalization\n ... ebur128            A->N       EBU R128 scanner\n"


# ---------- lettura dell'output ----------

def test_versione():
    assert leggi_versione(VERSIONE + "\nbuilt with gcc") == "n9.0.2-48-gd4070a14ce-20261107"
    with pytest.raises(FfmpegNonAdatto, match="versione"):
        leggi_versione("qualcos'altro")


@pytest.mark.parametrize("config, atteso", [
    (CONFIG_LGPL, LGPL),
    ("configuration: --enable-gpl --enable-version3 --enable-libx264", GPL),
    ("configuration: --enable-version3", LGPL),                       # version3 da solo è LGPL v3
])
def test_licenza(config, atteso):
    assert leggi_licenza(VERSIONE + "\n" + config) == atteso


def test_nonfree_si_rifiuta_e_senza_configurazione_non_si_riconosce():
    with pytest.raises(FfmpegNonAdatto, match="nonfree"):
        leggi_licenza("configuration: --enable-gpl --enable-nonfree --enable-libfdk-aac")
    with pytest.raises(FfmpegNonAdatto, match="configurazione"):
        leggi_licenza(VERSIONE)


def test_nomi_di_codificatori_e_filtri():
    assert {"aac", "libopus", "pcm_s16le"} <= leggi_nomi(CODIFICATORI)
    assert {"loudnorm", "ebur128"} <= leggi_nomi(FILTRI)
    assert leggi_nomi("Encoders:\n V..... = Video\n ------\n") == set()   # l'intestazione non è un nome


# ---------- verifica con un esecutore finto ----------

class Finto:
    """Un FFmpeg finto: risponde come le build vere, e può guastarsi in un punto preciso."""

    def __init__(self, config=CONFIG_LGPL, codificatori=CODIFICATORI, filtri=FILTRI, versione_ok=True, prova_ko=None):
        self.config, self.codificatori, self.filtri, self.versione_ok, self.prova_ko = config, codificatori, filtri, versione_ok, prova_ko
        self.chiamate = []

    def __call__(self, comando, timeout):
        self.chiamate.append(comando)
        if "-version" in comando:
            return (0, VERSIONE + "\n" + self.config + "\n", "") if self.versione_ok else (1, "", "")
        if "-encoders" in comando:
            return 0, self.codificatori, ""
        if "-filters" in comando:
            return 0, self.filtri, ""
        if "anullsrc=r=24000:cl=mono" in comando:
            codec = comando[comando.index("-c:a") + 1]
            return (1, "", "errore") if codec == self.prova_ko else (0, "", "")
        raise AssertionError(f"comando inatteso: {comando}")


@pytest.fixture
def cartella_finta(tmp_path):
    b = tmp_path / "ffmpeg-finto" / "bin"
    b.mkdir(parents=True)
    (b / "ffmpeg.exe").write_bytes(b"x")
    (b / "ffprobe.exe").write_bytes(b"y")
    return tmp_path, b / "ffmpeg.exe"


def test_verifica_buona(cartella_finta):
    _, exe = cartella_finta
    f = Finto()
    r = verifica_ffmpeg(exe, esecutore=f)
    assert (r.versione, r.licenza, r.distribuibile) == ("n9.0.2-48-gd4070a14ce-20261107", LGPL, True)
    assert r.filtri == {"loudnorm", "ebur128"} and r.ffprobe == exe.with_name("ffprobe.exe")
    provati = [c[c.index("-c:a") + 1] for c in f.chiamate if "-c:a" in c]
    assert provati == ["aac", "libopus"]                                 # una codifica vera per ogni codificatore


def test_verifica_gpl_va_ma_non_si_distribuisce(cartella_finta):
    r = verifica_ffmpeg(cartella_finta[1], esecutore=Finto(config="configuration: --enable-gpl --enable-libx264"))
    assert r.licenza == GPL and not r.distribuibile


def test_verifica_senza_filtri_utili_va_lo_stesso(cartella_finta):
    assert verifica_ffmpeg(cartella_finta[1], esecutore=Finto(filtri="")).filtri == frozenset()


@pytest.mark.parametrize("finto, messaggio", [
    (Finto(config="configuration: --enable-nonfree"), "nonfree"),
    (Finto(codificatori=" A....D aac  AAC\n"), "libopus"),
    (Finto(codificatori=" A....D libopus  Opus\n"), "aac"),
    (Finto(prova_ko="libopus"), "libopus"),
    (Finto(prova_ko="aac"), "aac"),
])
def test_verifica_cattiva(cartella_finta, finto, messaggio):
    with pytest.raises(FfmpegNonAdatto, match=messaggio):
        verifica_ffmpeg(cartella_finta[1], esecutore=finto)


def test_verifica_programma_che_non_parte(cartella_finta):
    with pytest.raises(FfmpegNonParte, match="codice 1"):
        verifica_ffmpeg(cartella_finta[1], esecutore=Finto(versione_ok=False))


def test_verifica_mancano_i_file(tmp_path):
    with pytest.raises(FfmpegNonAdatto, match="mancano"):
        verifica_ffmpeg(tmp_path / "non_c_e.exe", esecutore=Finto())
    (tmp_path / "ffmpeg.exe").write_bytes(b"x")                          # c'è ffmpeg ma non ffprobe
    with pytest.raises(FfmpegNonAdatto, match="mancano"):
        verifica_ffmpeg(tmp_path / "ffmpeg.exe", esecutore=Finto())


# ---------- dove si cerca ----------

@pytest.fixture
def senza_strumenti(tmp_path, monkeypatch):
    """Nessuna cartella di strumenti e niente nel PATH, così i test non trovano il FFmpeg vero della macchina."""
    monkeypatch.setattr(modulo, "RADICE_APP", tmp_path / "app")
    monkeypatch.setattr(modulo, "cartella_strumenti", lambda: tmp_path / "dati")
    monkeypatch.setattr(modulo.shutil, "which", lambda nome: None)
    return tmp_path


def test_nessun_ffmpeg(senza_strumenti):
    with pytest.raises(FfmpegMancante, match="non è stato trovato"):
        trova_ffmpeg(esecutore=Finto())


def test_trova_nella_cartella_indicata_e_in_quella_predefinita(senza_strumenti):
    def installa(radice, nome):
        b = radice / nome / "bin"
        b.mkdir(parents=True)
        (b / "ffmpeg.exe").write_bytes(b"x")
        (b / "ffprobe.exe").write_bytes(b"y")
        return b / "ffmpeg.exe"

    dati = installa(senza_strumenti / "dati", FFMPEG_9_0_2.cartella)
    assert trova_ffmpeg(esecutore=Finto()).ffmpeg == dati
    altro = installa(senza_strumenti / "mio", "ffmpeg-qualunque")
    assert trova_ffmpeg(extra=(senza_strumenti / "mio",), esecutore=Finto()).ffmpeg == altro     # l'indicato vince
    app = installa(senza_strumenti / "app" / "strumenti", "ffmpeg-altro")
    assert app.is_file()


def test_un_candidato_che_non_va_non_nasconde_quello_buono(senza_strumenti):
    for radice in ("mio", "dati"):
        b = senza_strumenti / radice / "ffmpeg-x" / "bin"
        b.mkdir(parents=True)
        (b / "ffmpeg.exe").write_bytes(b"x")
        (b / "ffprobe.exe").write_bytes(b"y")

    class Alterno:
        """Il primo programma provato ha un solo codificatore, il secondo va bene."""

        def __init__(self):
            self.n = 0

        def __call__(self, comando, timeout):
            if "-version" in comando:
                self.n += 1
            return (Finto() if self.n > 1 else Finto(codificatori=" A....D aac  AAC\n"))(comando, timeout)

    r = trova_ffmpeg(extra=(senza_strumenti / "mio",), esecutore=Alterno())
    assert r.ffmpeg.parent.parent.parent.name == "dati"


def test_se_nessuno_va_bene_si_dice_perche(senza_strumenti):
    b = senza_strumenti / "dati" / "ffmpeg-x" / "bin"
    b.mkdir(parents=True)
    (b / "ffmpeg.exe").write_bytes(b"x")
    (b / "ffprobe.exe").write_bytes(b"y")
    with pytest.raises(FfmpegNonAdatto, match="nonfree"):
        trova_ffmpeg(esecutore=Finto(config="configuration: --enable-nonfree"))


def test_cerca_anche_nel_path(senza_strumenti, monkeypatch):
    b = senza_strumenti / "bin_di_sistema"
    b.mkdir()
    (b / "ffmpeg.exe").write_bytes(b"x")
    (b / "ffprobe.exe").write_bytes(b"y")
    monkeypatch.setattr(modulo.shutil, "which", lambda nome: str(b / "ffmpeg.exe"))
    assert trova_ffmpeg(esecutore=Finto()).ffmpeg == b / "ffmpeg.exe"


def test_cartella_strumenti_usa_localappdata(monkeypatch, tmp_path):
    monkeypatch.undo()
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert modulo.cartella_strumenti() == tmp_path / "Audislate" / "strumenti"


# ---------- lanciare i programmi ----------

def test_esegui_restituisce_codice_e_uscita():
    codice, out, err = esegui([sys.executable, "-c", "import sys; print('ciao'); print('errore', file=sys.stderr); sys.exit(3)"], 30)
    assert (codice, out.strip(), err.strip()) == (3, "ciao", "errore")


def test_esegui_tempo_scaduto_e_programma_inesistente(tmp_path):
    with pytest.raises(FfmpegNonParte, match="troppo lento"):
        esegui([sys.executable, "-c", "import time; time.sleep(30)"], 0.5)
    with pytest.raises(FfmpegNonParte, match="FileNotFoundError"):
        esegui([str(tmp_path / "non_c_e.exe")], 5)


# ---------- scarico di un archivio zip ----------

def cifra_voce(dati, nome):
    """Mette a 1 il bit «cifrato» di una voce, nell'intestazione locale e nell'elenco centrale (writestr lo azzera)."""
    b = bytearray(dati)
    with zipfile.ZipFile(io.BytesIO(dati)) as z:
        b[z.getinfo(nome).header_offset + 6] |= 1
    i = 0
    while (i := dati.find(b"PK", i)) != -1:
        lunghezza = int.from_bytes(dati[i + 28:i + 30], "little")
        if dati[i + 46:i + 46 + lunghezza].decode() == nome:
            b[i + 8] |= 1
        i += 4
    return bytes(b)


def crea_zip(radice="strumento-finto", extra=(), dim=300_000, senza=(), modifica=None, **kw):
    """(byte dello zip, definizione coerente). Dati casuali: non si comprimono, così il download è fatto di più blocchi."""
    contenuto = {f"{radice}/bin/ffmpeg.exe": os.urandom(dim), f"{radice}/bin/ffprobe.exe": b"p" * 200, f"{radice}/LICENSE.txt": b"LGPL\n"}
    for s in senza:
        del contenuto[f"{radice}/{s}"]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
        for nome, dati in contenuto.items():
            z.writestr(nome, dati)
        for info, dati in extra:
            z.writestr(info, dati)
    dati = buf.getvalue()
    if modifica:
        dati = modifica(dati)
    d = DefinizioneStrumento(id="finto", nome="Strumento finto", url="http://non-usato/x.zip", sha256_archivio=hashlib.sha256(dati).hexdigest(),
                             byte_archivio=len(dati), byte_estratti=sum(len(v) for v in contenuto.values()) + sum(len(v) for _, v in extra),
                             cartella="strumento-finto", file_attesi=("bin/ffmpeg.exe", "bin/ffprobe.exe"))
    return dati, replace(d, **kw)


def voce_zip(nome, attr=0o100644, flag=0):
    z = zipfile.ZipInfo(nome)
    z.external_attr = attr << 16
    z.flag_bits = flag
    return z


def scarica(server, tmp_path, dati, d, **kw):
    pubblica(server, dati, "strumento-finto.zip")
    return scarica_archivio(d, tmp_path, url=server.url("strumento-finto.zip"), **kw)


def residui(tmp_path):
    return sorted(p.name for p in tmp_path.iterdir() if p.name != "strumento-finto")


def test_zip_scaricato_verificato_ed_estratto(server, tmp_path):
    dati, d = crea_zip()
    eventi = []
    c = scarica(server, tmp_path, dati, d, avanzamento=eventi.append)
    assert c == tmp_path / "strumento-finto" and modello_presente(d, tmp_path) and (c / "LICENSE.txt").read_bytes() == b"LGPL\n"
    assert {e.fase for e in eventi} == {"scarico", "verifica", "estrazione"} and eventi[-1].fatti == d.byte_estratti
    assert residui(tmp_path) == []                                      # né .part né cartella temporanea


def test_zip_gia_presente_non_scarica(server, tmp_path):
    dati, d = crea_zip()
    scarica(server, tmp_path, dati, d)
    server.stato.richieste.clear()
    assert scarica(server, tmp_path, dati, d) == tmp_path / "strumento-finto" and server.stato.richieste == []


def test_zip_con_sha_sbagliato(server, tmp_path):
    dati, d = crea_zip()
    with pytest.raises(StrumentoCorrotto, match="Lo strumento «Strumento finto» non è integro"):
        scarica(server, tmp_path, dati, replace(d, sha256_archivio="0" * 64))
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("nome, attr, flag, messaggio", [
    ("strumento-finto/../fuori.txt", 0o100644, 0, "non ammessi|fuori dalla cartella"),   # risalita
    ("/assoluto.txt", 0o100644, 0, "non ammessi"),
    ("C:/win.txt", 0o100644, 0, "non ammessi"),
    ("strumento-finto\\..\\..\\fuori3.txt", 0o100644, 0, "non ammessi|fuori dalla cartella"),   # su Windows la barra rovesciata vale /
    ("altra-cartella/x.txt", 0o100644, 0, "fuori dalla cartella"),
    ("strumento-finto/collegamento", 0o120777, 0, "link o file speciali"),
    ("strumento-finto/dispositivo", 0o020644, 0, "link o file speciali"),
])
def test_zip_con_elementi_non_ammessi(server, tmp_path, nome, attr, flag, messaggio):
    dati, d = crea_zip(extra=[(voce_zip(nome, attr, flag), b"x")])
    with pytest.raises(StrumentoCorrotto, match=messaggio):
        scarica(server, tmp_path, dati, d)
    assert list(tmp_path.iterdir()) == [tmp_path / "strumento-finto.zip.part"] or list(tmp_path.iterdir()) == []
    assert not (tmp_path / "strumento-finto").exists() and not (tmp_path.parent / "fuori.txt").exists()


def test_zip_con_un_file_cifrato(server, tmp_path):
    dati, d = crea_zip(extra=[(voce_zip("strumento-finto/segreto.bin"), b"x")],
                       modifica=lambda b: cifra_voce(b, "strumento-finto/segreto.bin"))
    with pytest.raises(StrumentoCorrotto, match="cifrato"):
        scarica(server, tmp_path, dati, d)
    assert not (tmp_path / "strumento-finto").exists()


def test_zip_che_si_espande_piu_del_previsto(server, tmp_path):
    dati, d = crea_zip()
    with pytest.raises(StrumentoCorrotto, match="si espande più del previsto"):
        scarica(server, tmp_path, dati, replace(d, byte_estratti=d.byte_estratti - 1))
    assert not (tmp_path / "strumento-finto").exists() and not (tmp_path / ".estrazione-strumento-finto").exists()


def test_zip_senza_i_file_attesi(server, tmp_path):
    dati, d = crea_zip(senza=("bin/ffprobe.exe",))
    with pytest.raises(StrumentoCorrotto, match="mancano file dopo l'estrazione: bin/ffprobe.exe"):
        scarica(server, tmp_path, dati, d)
    assert not (tmp_path / "strumento-finto").exists()


def test_zip_illeggibile_con_sha_giusto(server, tmp_path):
    dati = os.urandom(5000)
    d = DefinizioneStrumento("finto", "Strumento finto", "x", hashlib.sha256(dati).hexdigest(), len(dati), 10_000, "strumento-finto",
                             ("bin/ffmpeg.exe",))
    with pytest.raises(StrumentoCorrotto, match="non si legge"):
        scarica(server, tmp_path, dati, d)


def test_zip_annullato_a_meta_lascia_il_parziale(server, tmp_path):
    dati, d = crea_zip(dim=2_000_000)
    n = {"c": 0}

    def annulla():
        n["c"] += 1
        return n["c"] > 3

    with pytest.raises(ScaricoAnnullato):
        scarica(server, tmp_path, dati, d, annulla=annulla)
    assert (tmp_path / "strumento-finto.zip.part").exists() and not (tmp_path / "strumento-finto").exists()


def test_il_percorso_non_esce_dalla_cartella_anche_con_collegamenti_di_windows(server, tmp_path):
    dati, d = crea_zip(extra=[(voce_zip("strumento-finto/ok/../../fuori2.txt"), b"x")])
    with pytest.raises(StrumentoCorrotto):
        scarica(server, tmp_path, dati, d)
    assert not (tmp_path / "fuori2.txt").exists()


def test_scarica_ffmpeg_arriva_alla_verifica(server, tmp_path):
    dati, d = crea_zip()
    pubblica(server, dati, "strumento-finto.zip")
    with pytest.raises(FfmpegNonParte):                                 # lo «strumento» finto non è un eseguibile vero
        scarica_ffmpeg(tmp_path, definizione=d, url=server.url("strumento-finto.zip"))
    assert (tmp_path / "strumento-finto" / "bin" / "ffmpeg.exe").is_file()   # scaricato ed estratto, poi respinto


def test_i_modelli_restano_come_prima():
    from engines import KOKORO_MULTILINGUA
    assert getattr(KOKORO_MULTILINGUA, "formato", "tar.bz2") == "tar.bz2" and getattr(KOKORO_MULTILINGUA, "tipo", "modello") == "modello"


def test_definizione_vera_coerente():
    d = FFMPEG_9_0_2
    assert d.url.startswith("https://github.com/BtbN/FFmpeg-Builds/releases/download/autobuild-") and d.url.endswith(".zip")
    assert len(d.sha256_archivio) == 64 and d.sha256_archivio == d.sha256_archivio.lower() and d.formato == "zip"
    assert d.cartella in d.url and d.tipo == "strumento" and d.byte_estratti > d.byte_archivio


# ---------- con il FFmpeg vero (si saltano se non c'è) ----------

@pytest.fixture(scope="module")
def ffmpeg_vero():
    try:
        return trova_ffmpeg()
    except (FfmpegMancante, FfmpegNonAdatto, FfmpegNonParte):
        pytest.skip("FFmpeg non trovato: prova saltata")


@pytest.mark.ffmpeg
def test_ffmpeg_vero_e_adatto(ffmpeg_vero):
    assert ffmpeg_vero.licenza in (LGPL, GPL) and ffmpeg_vero.ffmpeg.is_file() and ffmpeg_vero.ffprobe.is_file()
    assert ffmpeg_vero.versione and {"loudnorm", "ebur128"} <= ffmpeg_vero.filtri


@pytest.mark.ffmpeg
def test_verifica_vera_e_in_cache(ffmpeg_vero, monkeypatch):
    def vietato(*a, **k):
        raise AssertionError("la seconda verifica doveva usare la cache")
    monkeypatch.setattr(modulo.subprocess, "run", vietato)                # se ci prova, il test fallisce
    assert verifica_ffmpeg(ffmpeg_vero.ffmpeg) is ffmpeg_vero


@pytest.mark.ffmpeg
def test_ffmpeg_vero_non_distribuibile_se_gpl(ffmpeg_vero):
    assert ffmpeg_vero.distribuibile == (ffmpeg_vero.licenza == LGPL)
