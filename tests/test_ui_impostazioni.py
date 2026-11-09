"""Fase 7e-2: pagina Impostazioni (Qt «offscreen», scarico con un server locale)."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import threading  # noqa: E402
import time  # noqa: E402

import pytest  # noqa: E402

pytest.importorskip("PySide6")

from gui import crea_applicazione  # noqa: E402
from engines.scarico import modello_presente  # noqa: E402
from project.errori import ErroreProgetto  # noqa: E402
from project.impostazioni import Impostazioni, leggi  # noqa: E402
from test_engines_scarico import crea_archivio, pubblica, server  # noqa: E402,F401
from ui import testi  # noqa: E402
from ui.finestra import FinestraPrincipale  # noqa: E402
from ui.impostazioni import PaginaImpostazioni  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return crea_applicazione(["prova"])


def aspetta(app, condizione, timeout=30.0):
    fine = time.time() + timeout
    while time.time() < fine:
        app.processEvents()
        if condizione():
            return
        time.sleep(0.01)
    raise AssertionError("condizione non raggiunta in tempo")


@pytest.fixture
def banco(tmp_path):
    archivio, d = crea_archivio()
    modelli = tmp_path / "modelli"
    file = tmp_path / "impostazioni.json"
    salva_modelli = Impostazioni(cartella_modelli=str(modelli))
    from project.impostazioni import salva
    salva(salva_modelli, file)
    return archivio, d, file, modelli


def pagina(banco, server=None, **kw):
    archivio, d, file, _ = banco
    url = None
    if server is not None:
        pubblica(server, archivio)
        url = server.url()
    return PaginaImpostazioni(file, catalogo=(d,), url_scarico=lambda _d: url, **kw)


def test_mostra_i_valori_salvati_e_il_catalogo(app, banco):
    p = pagina(banco)
    assert p.voce.count() == 1 and p.voce.currentData() == "finto_voce"
    assert p.formato.currentData() == "m4a" and not p.normalizza.isChecked()
    r = p.righe["finto"]
    assert "Da scaricare" in r.stato.text() and not r.pulsante.isHidden() and r.barra.isHidden()
    assert p.cartelle["cartella_progetti"][0].text() == testi.IMPOSTAZIONI_CARTELLA_PREDEFINITA
    assert p.cartelle["cartella_modelli"][0].text() == str(banco[3])


def test_ogni_modifica_si_salva_subito(app, banco):
    p = pagina(banco)
    emesse = []
    p.cambiate.connect(emesse.append)
    p.formato.setCurrentIndex(p.formato.findData("opus"))
    p.normalizza.setChecked(True)
    letta = leggi(banco[2]).impostazioni
    assert letta.formato == "opus" and letta.normalizza and len(emesse) == 2 and emesse[-1] == letta


def test_voce_nuova_dal_catalogo_vera(app, tmp_path):
    f = tmp_path / "i.json"
    p = PaginaImpostazioni(f)
    ids = [p.voce.itemData(i) for i in range(p.voce.count())]
    assert ids == ["kokoro_if_sara", "kokoro_im_nicola", "piper_paola"]
    p.voce.setCurrentIndex(2)
    assert leggi(f).impostazioni.voce == "piper_paola"


def test_cartella_scelta_e_ripristino(app, banco, tmp_path):
    p = pagina(banco)
    scelta = tmp_path / "miei_progetti"
    p._scegli_cartella = lambda: str(scelta)
    p._cambia_cartella("cartella_progetti")
    assert leggi(banco[2]).impostazioni.cartella_progetti == str(scelta)
    etichetta, ripristina, _ = p.cartelle["cartella_progetti"]
    assert etichetta.text() == str(scelta) and not ripristina.isHidden()
    ripristina.click()
    assert leggi(banco[2]).impostazioni.cartella_progetti == "" and ripristina.isHidden()
    p._scegli_cartella = lambda: ""  # finestra chiusa senza scegliere
    p._cambia_cartella("cartella_progetti")
    assert leggi(banco[2]).impostazioni.cartella_progetti == ""


def test_mostra_cartella_la_crea_e_la_apre(app, banco):
    aperte = []
    p = pagina(banco, esplora=aperte.append)
    p.cartelle["cartella_modelli"][2].click()
    assert aperte == [banco[3]] and banco[3].is_dir()


def test_file_rovinato_mostra_l_avviso(app, tmp_path):
    f = tmp_path / "i.json"
    f.write_text("{rotto", encoding="utf-8")
    p = PaginaImpostazioni(f)
    assert not p.messaggio.isHidden() and "predefiniti" in p.messaggio.text()


def test_scarico_completo(app, banco, server):
    p = pagina(banco, server)
    r = p.righe["finto"]
    r.pulsante.click()
    assert p.scarico_in_corso() and r.pulsante.text() == testi.IMPOSTAZIONI_ANNULLA and not r.barra.isHidden()
    aspetta(app, lambda: not p.scarico_in_corso())
    assert modello_presente(banco[1], banco[3]) and r.stato.text() == testi.IMPOSTAZIONI_MODELLO_PRESENTE
    assert r.pulsante.isHidden() and r.barra.isHidden() and p.messaggio.isHidden()


def test_annullamento_e_ripresa(app, banco, server):
    archivio, d, file, modelli = banco
    dentro = threading.Event()
    rilascia = threading.Event()
    from engines.scarico import scarica_modello

    def lenta(definizione, radice, **kw):
        base = kw["avanzamento"]

        def passo(a):
            base(a)
            dentro.set()
            rilascia.wait(10)

        return scarica_modello(definizione, radice, **{**kw, "avanzamento": passo})

    p = pagina(banco, server, scarica=lenta)
    r = p.righe["finto"]
    r.pulsante.click()
    aspetta(app, dentro.is_set)
    r.pulsante.click()  # Annulla
    rilascia.set()
    aspetta(app, lambda: not p.scarico_in_corso())
    assert not modello_presente(d, modelli) and p.messaggio.text() == testi.IMPOSTAZIONI_SCARICO_ANNULLATO
    assert "Da scaricare" in r.stato.text() and r.pulsante.text() == testi.IMPOSTAZIONI_SCARICA
    assert list(modelli.glob("*.part"))  # il parziale resta
    p._scarica = scarica_modello
    r.pulsante.click()
    aspetta(app, lambda: not p.scarico_in_corso())
    assert modello_presente(d, modelli) and p.messaggio.isHidden()


def test_scarico_fallito_da_messaggio_in_italiano(app, banco):
    p = pagina(banco)  # nessun server: l'indirizzo vero non esiste per il modello finto
    archivio, d, file, modelli = banco
    p._url_scarico = lambda _d: "http://127.0.0.1:1/modello-finto.tar.bz2"
    p.righe["finto"].pulsante.click()
    aspetta(app, lambda: not p.scarico_in_corso())
    assert not p.messaggio.isHidden() and p.messaggio.text()
    assert "Da scaricare" in p.righe["finto"].stato.text() and p.righe["finto"].pulsante.isEnabled()


def test_errore_inatteso_mostra_solo_il_tipo(app, banco):
    def guasta(*a, **kw):
        raise RuntimeError("TESTO-RISERVATO")

    p = pagina(banco, scarica=guasta)
    p.righe["finto"].pulsante.click()
    aspetta(app, lambda: not p.scarico_in_corso())
    assert "RuntimeError" in p.messaggio.text() and "TESTO-RISERVATO" not in p.messaggio.text()


def test_salvataggio_fallito_ripristina_e_avvisa(app, banco, monkeypatch):
    p = pagina(banco)

    def rifiuta(*a, **kw):
        raise ErroreProgetto("Non riesco a salvare le impostazioni.")

    monkeypatch.setattr("ui.impostazioni.salva", rifiuta)
    p.formato.setCurrentIndex(p.formato.findData("opus"))
    assert p.messaggio.text() == "Non riesco a salvare le impostazioni." and p.formato.currentData() == "m4a"
    assert p.impostazioni.formato == "m4a"


def test_la_finestra_ha_la_pagina_impostazioni(app, tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    f = FinestraPrincipale()
    assert isinstance(f.impostazioni, PaginaImpostazioni) and f.pagine.widget(2) is f.impostazioni


# ---------------------------------------------------------------- 7g-2: riga «Strumenti» (FFmpeg)

def _ffmpeg_mancante(*a, **kw):
    from audio.errori import FfmpegMancante
    raise FfmpegMancante()


def test_ffmpeg_presente_nasconde_il_pulsante(app, banco):
    p = pagina(banco, trova_ffmpeg=lambda: object())
    r = p.riga_ffmpeg
    assert r.stato.text() == testi.IMPOSTAZIONI_MODELLO_PRESENTE and r.pulsante.isHidden()


def test_ffmpeg_mancante_mostra_il_pulsante_con_la_dimensione(app, banco):
    p = pagina(banco, trova_ffmpeg=_ffmpeg_mancante)
    r = p.riga_ffmpeg
    assert "Da scaricare" in r.stato.text() and "MB" in r.stato.text() and not r.pulsante.isHidden()
    assert r.pulsante.text() == testi.IMPOSTAZIONI_SCARICA


def test_scarico_ffmpeg_riuscito(app, banco):
    stato = {"scaricato": False}

    def trova():
        if not stato["scaricato"]:
            _ffmpeg_mancante()

    def scarica(**kw):
        stato["scaricato"] = True

    p = pagina(banco, trova_ffmpeg=trova, scarica_ffmpeg=scarica)
    p.riga_ffmpeg.pulsante.click()
    aspetta(app, lambda: not p.scarico_in_corso())
    r = p.riga_ffmpeg
    assert r.stato.text() == testi.IMPOSTAZIONI_MODELLO_PRESENTE and r.pulsante.isHidden() and p.messaggio.isHidden()


def test_scarico_ffmpeg_annullato_e_blocca_i_modelli(app, banco):
    from engines.errori import ScaricoAnnullato
    dentro = threading.Event()

    def scarica(*, avanzamento, annulla, **kw):
        dentro.set()
        while not annulla():
            time.sleep(0.01)
        raise ScaricoAnnullato()

    p = pagina(banco, trova_ffmpeg=_ffmpeg_mancante, scarica_ffmpeg=scarica)
    r = p.riga_ffmpeg
    r.pulsante.click()
    aspetta(app, dentro.is_set)
    assert r.pulsante.text() == testi.IMPOSTAZIONI_ANNULLA and not p.righe["finto"].pulsante.isEnabled()
    r.pulsante.click()
    aspetta(app, lambda: not p.scarico_in_corso())
    assert p.messaggio.text() == testi.IMPOSTAZIONI_SCARICO_ANNULLATO
    assert "Da scaricare" in r.stato.text() and p.righe["finto"].pulsante.isEnabled()


def test_scarico_modello_blocca_ffmpeg(app, banco, server):
    dentro, rilascia = threading.Event(), threading.Event()
    from engines.scarico import scarica_modello

    def lenta(definizione, radice, **kw):
        base = kw["avanzamento"]

        def passo(a):
            base(a)
            dentro.set()
            rilascia.wait(10)

        return scarica_modello(definizione, radice, **{**kw, "avanzamento": passo})

    p = pagina(banco, server, scarica=lenta, trova_ffmpeg=_ffmpeg_mancante)
    p.righe["finto"].pulsante.click()
    aspetta(app, dentro.is_set)
    assert not p.riga_ffmpeg.pulsante.isEnabled()
    rilascia.set()
    aspetta(app, lambda: not p.scarico_in_corso())
    assert p.riga_ffmpeg.pulsante.isEnabled()


def test_scarico_ffmpeg_fallito_in_italiano_senza_percorsi(app, banco):
    from audio.errori import FfmpegNonAdatto

    def scarica(**kw):
        raise FfmpegNonAdatto("mancano i codificatori aac")

    p = pagina(banco, trova_ffmpeg=_ffmpeg_mancante, scarica_ffmpeg=scarica)
    p.riga_ffmpeg.pulsante.click()
    aspetta(app, lambda: not p.scarico_in_corso())
    assert p.messaggio.text() == "Questo FFmpeg non va bene: mancano i codificatori aac."
    assert p.riga_ffmpeg.pulsante.isEnabled()
