# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Test del passo 3b: scarico dei modelli (server HTTP locale, archivi finti: nessun download vero)."""
import hashlib
import io
import os
import tarfile
import threading
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from engines import (DefinizioneModello, DefinizioneVoce, ErroreScarico, ModelloCorrotto, ScaricoAnnullato,
                     KOKORO_MULTILINGUA, PIPER_PAOLA)
from engines import scarico
from engines.scarico import Avanzamento, cartella_dati, cartella_modello, modello_presente, scarica_modello


# ---------- archivio finto e server ----------

def crea_archivio(radice="modello-finto", file_extra=(), membri_extra=(), dim=300_000):
    """Restituisce (byte dell'archivio, definizione coerente con l'archivio). Dati casuali: non si comprimono, così il
    download è fatto di più blocchi."""
    contenuto = {f"{radice}/modello.onnx": os.urandom(dim), f"{radice}/tokens.txt": b"a b c\n",
                 f"{radice}/dati/uno.bin": b"1" * 100}
    for nome, dati in file_extra:
        contenuto[nome] = dati
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:bz2") as t:
        for nome, dati in contenuto.items():
            ti = tarfile.TarInfo(nome)
            ti.size = len(dati)
            t.addfile(ti, io.BytesIO(dati))
        for ti in membri_extra:
            t.addfile(ti, io.BytesIO(b"x" * ti.size) if ti.size else None)
    dati = buf.getvalue()
    d = DefinizioneModello(
        id="finto", nome="Modello finto", motore="piper", cartella="modello-finto", file_modello="modello.onnx",
        file_attesi=("modello.onnx", "tokens.txt", "dati"), sha256_archivio=hashlib.sha256(dati).hexdigest(),
        byte_archivio=len(dati), byte_estratti=sum(len(v) for v in contenuto.values()),
        voci=(DefinizioneVoce("finto_voce", "Voce", "femminile", 0),))
    return dati, d


class Stato:
    def __init__(self):
        self.dati = {}
        self.range_ok = True
        self.forza_416 = False
        self.taglia_dopo = None  # una sola volta: invia solo N byte e chiude la connessione
        self.richieste = []  # (percorso, intestazione Range)


class Gestore(BaseHTTPRequestHandler):
    def do_GET(self):
        st = self.server.stato
        richiesto = self.headers.get("Range")
        st.richieste.append((self.path, richiesto))
        dati = st.dati.get(self.path)
        if dati is None:
            self.send_error(404)
            return
        inizio, codice = 0, 200
        if richiesto and st.forza_416:
            self.send_response(416)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if richiesto and st.range_ok:
            inizio = int(richiesto.split("=")[1].rstrip("-"))
            codice = 206
        corpo = dati[inizio:]
        self.send_response(codice)
        self.send_header("Content-Length", str(len(corpo)))
        if codice == 206:
            self.send_header("Content-Range", f"bytes {inizio}-{len(dati) - 1}/{len(dati)}")
        self.end_headers()
        if st.taglia_dopo is not None:
            n, st.taglia_dopo = st.taglia_dopo, None
            self.wfile.write(corpo[:n])
            self.wfile.flush()
            self.close_connection = True
            return
        self.wfile.write(corpo)

    def log_message(self, *a):
        pass


@pytest.fixture
def server():
    s = ThreadingHTTPServer(("127.0.0.1", 0), Gestore)
    s.stato = Stato()
    t = threading.Thread(target=lambda: s.serve_forever(poll_interval=0.02), daemon=True)
    t.start()
    s.url = lambda nome="modello-finto.tar.bz2": f"http://127.0.0.1:{s.server_address[1]}/{nome}"
    yield s
    s.shutdown()
    s.server_close()


def pubblica(server, archivio, nome="modello-finto.tar.bz2"):
    server.stato.dati["/" + nome] = archivio


# ---------- percorsi e presenza ----------

def test_cartella_dati_usa_localappdata(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert cartella_dati() == tmp_path / "Audislate" / "modelli"
    assert cartella_modello(KOKORO_MULTILINGUA) == tmp_path / "Audislate" / "modelli" / "kokoro-multi-lang-v1_0"


def test_modello_presente(tmp_path):
    _, d = crea_archivio()
    assert not modello_presente(d, tmp_path)
    c = tmp_path / d.cartella
    (c / "dati").mkdir(parents=True)
    (c / "modello.onnx").write_bytes(b"x")
    assert not modello_presente(d, tmp_path)  # manca tokens.txt
    (c / "tokens.txt").write_bytes(b"x")
    assert modello_presente(d, tmp_path)


# ---------- scarico completo ----------

def test_scarico_completo(server, tmp_path):
    archivio, d = crea_archivio()
    pubblica(server, archivio)
    eventi = []
    c = scarica_modello(d, tmp_path, url=server.url(), avanzamento=eventi.append)
    assert c == tmp_path / "modello-finto" and modello_presente(d, tmp_path)
    assert (c / "tokens.txt").read_bytes() == b"a b c\n"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["modello-finto"]  # niente .part né cartella temporanea
    fasi = [e.fase for e in eventi]
    assert fasi[0] == "scarico" and fasi[-1] == "estrazione" and fasi.index("verifica") > fasi.index("scarico")
    assert [e for e in eventi if e.fase == "scarico"][-1].fatti == d.byte_archivio
    assert all(isinstance(e, Avanzamento) for e in eventi)


def test_modello_gia_presente_non_scarica(server, tmp_path):
    archivio, d = crea_archivio()
    pubblica(server, archivio)
    scarica_modello(d, tmp_path, url=server.url())
    server.stato.richieste.clear()
    assert scarica_modello(d, tmp_path, url=server.url()) == tmp_path / "modello-finto"
    assert server.stato.richieste == []


def test_cartella_incompleta_viene_sostituita(server, tmp_path):
    archivio, d = crea_archivio()
    pubblica(server, archivio)
    vecchia = tmp_path / "modello-finto"
    vecchia.mkdir()
    (vecchia / "avanzo.txt").write_bytes(b"x")
    scarica_modello(d, tmp_path, url=server.url())
    assert modello_presente(d, tmp_path) and not (vecchia / "avanzo.txt").exists()


# ---------- SHA-256 ----------

def test_sha_sbagliato_cancella_il_parziale(server, tmp_path):
    archivio, d = crea_archivio()
    pubblica(server, archivio)
    with pytest.raises(ModelloCorrotto, match="SHA-256"):
        scarica_modello(replace(d, sha256_archivio="0" * 64), tmp_path, url=server.url())
    assert list(tmp_path.iterdir()) == []  # né .part né modello


def test_archivio_piu_grande_del_previsto(server, tmp_path):
    archivio, d = crea_archivio()
    pubblica(server, archivio)
    with pytest.raises(ModelloCorrotto, match="più grande"):
        scarica_modello(replace(d, byte_archivio=d.byte_archivio - 10), tmp_path, url=server.url())
    assert list(tmp_path.iterdir()) == []


# ---------- ripresa, interruzioni, annullamento ----------

def test_interruzione_e_ripresa_con_range(server, tmp_path):
    archivio, d = crea_archivio()
    pubblica(server, archivio)
    server.stato.taglia_dopo = 100_000
    with pytest.raises(ErroreScarico, match="riprenderà"):
        scarica_modello(d, tmp_path, url=server.url())
    parziale = tmp_path / "modello-finto.tar.bz2.part"
    assert 0 < parziale.stat().st_size < d.byte_archivio
    scaricati = parziale.stat().st_size
    server.stato.richieste.clear()
    scarica_modello(d, tmp_path, url=server.url())
    assert server.stato.richieste == [("/modello-finto.tar.bz2", f"bytes={scaricati}-")]
    assert modello_presente(d, tmp_path) and not parziale.exists()


def test_server_senza_ripresa_si_riparte_e_lo_dice(server, tmp_path):
    archivio, d = crea_archivio()
    pubblica(server, archivio)
    server.stato.range_ok = False
    server.stato.taglia_dopo = 100_000
    with pytest.raises(ErroreScarico):
        scarica_modello(d, tmp_path, url=server.url())
    eventi = []
    scarica_modello(d, tmp_path, url=server.url(), avanzamento=eventi.append)
    assert any("non supporta la ripresa" in e.messaggio for e in eventi)
    assert modello_presente(d, tmp_path)


def test_416_si_riparte(server, tmp_path):
    archivio, d = crea_archivio()
    pubblica(server, archivio)
    (tmp_path / "modello-finto.tar.bz2.part").write_bytes(archivio[:1000])
    server.stato.forza_416 = True
    eventi = []
    scarica_modello(d, tmp_path, url=server.url(), avanzamento=eventi.append)
    assert any("non accetta la ripresa" in e.messaggio for e in eventi)
    assert [r[1] for r in server.stato.richieste] == ["bytes=1000-", None]
    assert modello_presente(d, tmp_path)


def test_parziale_di_un_altro_file_da_sha_errato_poi_si_riprova(server, tmp_path):
    # un .part rimasto da un archivio diverso: la ripresa dà un file sbagliato, lo SHA lo scopre, il .part sparisce
    archivio, d = crea_archivio()
    pubblica(server, archivio)
    (tmp_path / "modello-finto.tar.bz2.part").write_bytes(os.urandom(5000))
    with pytest.raises(ModelloCorrotto, match="SHA-256"):
        scarica_modello(d, tmp_path, url=server.url())
    assert not (tmp_path / "modello-finto.tar.bz2.part").exists()
    scarica_modello(d, tmp_path, url=server.url())  # al secondo tentativo riparte pulito
    assert modello_presente(d, tmp_path)


def test_parziale_gia_completo_si_verifica_senza_scaricare(server, tmp_path):
    archivio, d = crea_archivio()
    (tmp_path / "modello-finto.tar.bz2.part").write_bytes(archivio)
    scarica_modello(d, tmp_path, url=server.url())
    assert server.stato.richieste == [] and modello_presente(d, tmp_path)


def test_parziale_piu_grande_del_previsto_si_scarta(server, tmp_path):
    archivio, d = crea_archivio()
    pubblica(server, archivio)
    (tmp_path / "modello-finto.tar.bz2.part").write_bytes(archivio + b"extra")
    scarica_modello(d, tmp_path, url=server.url())
    assert [r[1] for r in server.stato.richieste] == [None] and modello_presente(d, tmp_path)


def test_annullamento_lascia_il_parziale(server, tmp_path):
    archivio, d = crea_archivio()
    pubblica(server, archivio)
    visti = []
    annulla = lambda: len(visti) >= 2  # noqa: E731
    with pytest.raises(ScaricoAnnullato, match="riprenderlo"):
        scarica_modello(d, tmp_path, url=server.url(), avanzamento=visti.append, annulla=annulla)
    parziale = tmp_path / "modello-finto.tar.bz2.part"
    assert parziale.exists() and 0 < parziale.stat().st_size < d.byte_archivio
    assert not modello_presente(d, tmp_path)


# ---------- errori di rete e di spazio ----------

def test_404(server, tmp_path):
    _, d = crea_archivio()
    with pytest.raises(ErroreScarico, match="404"):
        scarica_modello(d, tmp_path, url=server.url())


def test_connessione_rifiutata(tmp_path):
    _, d = crea_archivio()
    with pytest.raises(ErroreScarico, match="Connessione non riuscita"):
        scarica_modello(d, tmp_path, url="http://127.0.0.1:9/x.tar.bz2", timeout=2)


def test_spazio_insufficiente(server, tmp_path, monkeypatch):
    archivio, d = crea_archivio()
    pubblica(server, archivio)
    monkeypatch.setattr(scarico.shutil, "disk_usage", lambda p: type("U", (), {"free": 1000})())
    with pytest.raises(ErroreScarico, match="Spazio insufficiente"):
        scarica_modello(d, tmp_path, url=server.url())
    assert server.stato.richieste == []


# ---------- estrazione sicura ----------

def _scarica_con(server, tmp_path, archivio, d):
    pubblica(server, archivio)
    return scarica_modello(d, tmp_path, url=server.url())


def test_percorso_con_punto_punto_rifiutato(server, tmp_path):
    archivio, d = crea_archivio(file_extra=[("modello-finto/../fuori.txt", b"cattivo")])
    with pytest.raises(ModelloCorrotto, match="fuori dalla cartella|non ammessi"):
        _scarica_con(server, tmp_path, archivio, d)
    assert not (tmp_path / "fuori.txt").exists() and not modello_presente(d, tmp_path)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["modello-finto.tar.bz2.part"]


def test_percorso_assoluto_rifiutato(server, tmp_path):
    archivio, d = crea_archivio(file_extra=[("/tmp/assoluto.txt", b"cattivo")])
    with pytest.raises(ModelloCorrotto, match="non ammessi"):
        _scarica_con(server, tmp_path, archivio, d)


def test_percorso_con_backslash_o_unita_rifiutato(server, tmp_path):
    for i, nome in enumerate(("modello-finto\\..\\x.txt", "C:evil.txt")):
        radice = tmp_path / str(i)  # una cartella per archivio: il .part di uno non si mescola con l'altro
        archivio, d = crea_archivio(file_extra=[(nome, b"cattivo")])
        with pytest.raises(ModelloCorrotto, match="non ammessi"):
            _scarica_con(server, radice, archivio, d)


def test_link_simbolico_rifiutato(server, tmp_path):
    link = tarfile.TarInfo("modello-finto/collegamento")
    link.type, link.linkname = tarfile.SYMTYPE, "../../fuori"
    archivio, d = crea_archivio(membri_extra=[link])
    with pytest.raises(ModelloCorrotto, match="elementi non ammessi"):
        _scarica_con(server, tmp_path, archivio, d)
    assert not modello_presente(d, tmp_path)


def test_cartella_radice_sbagliata_rifiutata(server, tmp_path):
    archivio, d = crea_archivio(radice="altra-cartella")
    with pytest.raises(ModelloCorrotto, match="fuori dalla cartella prevista"):
        _scarica_con(server, tmp_path, archivio, d)


def test_file_attesi_mancanti_dopo_l_estrazione(server, tmp_path):
    archivio, d = crea_archivio()
    d = replace(d, file_attesi=d.file_attesi + ("voices.bin",))
    with pytest.raises(ModelloCorrotto, match="voices.bin"):
        _scarica_con(server, tmp_path, archivio, d)
    assert not (tmp_path / "modello-finto").exists()  # niente modello a metà
    assert not (tmp_path / ".estrazione-modello-finto").exists()


def test_archivio_che_si_espande_troppo_rifiutato(server, tmp_path):
    archivio, d = crea_archivio()
    with pytest.raises(ModelloCorrotto, match="si espande più del previsto"):
        _scarica_con(server, tmp_path, archivio, replace(d, byte_estratti=1000))
    assert not (tmp_path / ".estrazione-modello-finto").exists()


def test_modelli_veri_hanno_i_byte_estratti_del_catalogo():
    assert KOKORO_MULTILINGUA.byte_estratti == 401_239_297 and PIPER_PAOLA.byte_estratti == 81_222_020


def test_rimuove_solo_i_modelli_superati(tmp_path):
    from engines.scarico import CARTELLE_SUPERATE, rimuovi_modelli_superati
    attuali = [PIPER_PAOLA.cartella, "kokoro-multi-lang-v1_0", "vits-piper-de_DE-thorsten-medium-v2"]
    for nome in (*CARTELLE_SUPERATE, *attuali):
        (tmp_path / nome).mkdir()
        (tmp_path / nome / "file").write_bytes(b"x")
    assert rimuovi_modelli_superati(tmp_path) == 2
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted(attuali)
    assert rimuovi_modelli_superati(tmp_path) == 0
