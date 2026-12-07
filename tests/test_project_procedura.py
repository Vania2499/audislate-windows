# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 7h-1: procedura guidata (Voce → Documento → Testo e capitoli → Conversione + compressione automatica).
FFmpeg e il processo di conversione sono finti; il testo si genera nel test e non compare mai nei messaggi."""
from pathlib import Path

import pytest

from audio.errori import FfmpegMancante
from engines.modelli import trova_voce
from project import procedura
from project.azioni import EsitoCompressione
from project.errori import ErroreProgetto
from project.procedura import Procedura

VOCE = "piper_paola"
SEGRETO = "ZxQuasimodoSegreto"


@pytest.fixture
def modelli(tmp_path) -> Path:
    modello, _ = trova_voce(VOCE)
    c = tmp_path / "modelli" / modello.cartella
    for f in modello.file_attesi:
        (c / f).parent.mkdir(parents=True, exist_ok=True)
        (c / f).write_text("x")
    return tmp_path / "modelli"


def documento(tmp_path) -> Path:
    p = tmp_path / "libro.txt"
    p.write_text(f"Il mio libro\n\nCapitolo 1\n\nC'era una volta {SEGRETO}. Poi finì.\n", encoding="utf-8")
    return p


def nuova(tmp_path, modelli, **kw) -> Procedura:
    return Procedura(radice=tmp_path / "lib", modelli=modelli, cerca_ffmpeg=kw.pop("cerca_ffmpeg", lambda: object()), **kw)


def test_voce_senza_modello_scaricato_da_errore_chiaro(tmp_path):
    with pytest.raises(ErroreProgetto, match="non è ancora scaricato"):
        Procedura(modelli=tmp_path / "vuota").scegli_voce(VOCE)


def test_documento_prima_della_voce_non_si_apre(tmp_path, modelli):
    with pytest.raises(ErroreProgetto, match="Scegli prima la voce"):
        nuova(tmp_path, modelli).apri_documento(documento(tmp_path))


def test_ffmpeg_mancante_blocca_prima_di_creare_il_progetto(tmp_path, modelli):
    def manca():
        raise FfmpegMancante()
    pr = nuova(tmp_path, modelli, cerca_ffmpeg=manca)
    pr.scegli_voce(VOCE)
    with pytest.raises(FfmpegMancante):
        pr.apri_documento(documento(tmp_path))
    assert not (tmp_path / "lib").exists() and pr.cartella is None


def test_il_progetto_usa_la_voce_scelta_e_mostra_i_capitoli(tmp_path, modelli):
    from project.db import Progetto
    pr = nuova(tmp_path, modelli)
    pr.scegli_voce(VOCE)
    libro = pr.apri_documento(documento(tmp_path))
    assert libro.capitoli >= 1 and pr.cartella == libro.cartella
    with Progetto.apri(libro.cartella) as p:
        assert p.libro().configurazione.voce == VOCE
    assert len(pr.capitoli()) == libro.capitoli


def test_documento_non_valido_da_errore_in_italiano_senza_testo(tmp_path, modelli):
    vuoto = tmp_path / "vuoto.txt"
    vuoto.write_text("   \n", encoding="utf-8")
    pr = nuova(tmp_path, modelli)
    pr.scegli_voce(VOCE)
    with pytest.raises(ErroreProgetto) as e:
        pr.apri_documento(vuoto)
    assert SEGRETO not in str(e.value) and pr.cartella is None


def test_avvia_senza_documento_o_senza_capitoli(tmp_path, modelli):
    pr = nuova(tmp_path, modelli)
    with pytest.raises(ErroreProgetto, match="Scegli prima il documento"):
        pr.avvia([0])
    pr.scegli_voce(VOCE)
    pr.apri_documento(documento(tmp_path))
    with pytest.raises(ErroreProgetto, match="almeno un capitolo"):
        pr.avvia([])


def test_avvia_lancia_la_conversione_dei_capitoli_scelti(tmp_path, modelli):
    chiamate = []

    class Finta:
        def __init__(self, cartella, **kw):
            chiamate.append(("nuova", Path(cartella), kw))

        def avvia(self, ordini):
            chiamate.append(("avvia", ordini))
            return 1

    pr = nuova(tmp_path, modelli, fabbrica=Finta)
    pr.scegli_voce(VOCE)
    libro = pr.apri_documento(documento(tmp_path))
    assert pr.avvia([0]) is pr.conversione
    assert chiamate[0][1] == libro.cartella and chiamate[0][2]["modelli"] == modelli
    assert chiamate[1] == ("avvia", [0])


@pytest.mark.parametrize("stato", ["annullato", "errore", "interrotto", "in_pausa"])
def test_senza_conversione_completata_non_si_comprime(tmp_path, modelli, monkeypatch, stato):
    monkeypatch.setattr(procedura, "comprimi_libro_azione", lambda *a, **k: pytest.fail("non doveva comprimere"))
    pr = nuova(tmp_path, modelli)
    pr.scegli_voce(VOCE)
    pr.apri_documento(documento(tmp_path))
    assert pr.concludi(stato) == procedura.EsitoProcedura(stato)


@pytest.mark.parametrize("m4b", [False, True])
def test_conversione_completata_comprime_da_sola(tmp_path, modelli, monkeypatch, m4b):
    visti = {}

    def finta(cartella, **k):
        visti.update(k, cartella=cartella)
        return EsitoCompressione(fatti=1)

    monkeypatch.setattr(procedura, "comprimi_libro_azione", finta)
    ff = object()
    pr = nuova(tmp_path, modelli, cerca_ffmpeg=lambda: ff)
    pr.scegli_voce(VOCE)
    libro = pr.apri_documento(documento(tmp_path))
    pr.m4b = m4b
    esito = pr.concludi("completato")
    assert esito.compressione == EsitoCompressione(fatti=1) and not esito.errore_compressione
    assert visti["cartella"] == libro.cartella and visti["m4b"] is m4b and visti["ffmpeg"] is ff


def test_compressione_fallita_lascia_l_errore_in_italiano(tmp_path, modelli, monkeypatch):
    def rotta(*a, **k):
        raise ErroreProgetto("Il libro non è finito.")

    monkeypatch.setattr(procedura, "comprimi_libro_azione", rotta)
    pr = nuova(tmp_path, modelli)
    pr.scegli_voce(VOCE)
    pr.apri_documento(documento(tmp_path))
    esito = pr.concludi("completato")
    assert esito.stato == "completato" and esito.compressione is None and esito.errore_compressione == "Il libro non è finito."


def test_compressione_senza_ffmpeg_e_disco_pieno(tmp_path, modelli, monkeypatch):
    pr = nuova(tmp_path, modelli)
    pr.scegli_voce(VOCE)
    pr.apri_documento(documento(tmp_path))

    def manca():
        raise FfmpegMancante()
    pr._cerca_ffmpeg = manca
    assert "FFmpeg non è stato trovato" in pr.concludi("completato").errore_compressione

    pr._cerca_ffmpeg = lambda: object()

    def pieno(*a, **k):
        raise OSError(28, "No space")
    monkeypatch.setattr(procedura, "comprimi_libro_azione", pieno)
    assert "disco pieno" in pr.concludi("completato").errore_compressione


def test_riprendi_salta_voce_e_documento_e_controlla_ffmpeg(tmp_path, modelli):
    chiamate = []

    class Finta:
        def __init__(self, cartella, **kw):
            chiamate.append(("nuova", Path(cartella)))

        def avvia(self, ordini):
            chiamate.append(("avvia", ordini))

    def manca():
        raise FfmpegMancante()

    from project import Configurazione, Progetto
    from test_project_db import libro_preparato
    Progetto.crea(tmp_path / "libro", libro_preparato(), Configurazione("kokoro_if_sara")).chiudi()
    pr = nuova(tmp_path, modelli, fabbrica=Finta)
    assert pr.riprendi(tmp_path / "libro", [1, 2]) is pr.conversione
    assert pr.cartella == tmp_path / "libro" and chiamate == [("nuova", tmp_path / "libro"), ("avvia", [1, 2])]
    with pytest.raises(FfmpegMancante):
        nuova(tmp_path, modelli, cerca_ffmpeg=manca, fabbrica=Finta).riprendi(tmp_path / "libro", [1])
    assert len(chiamate) == 2  # senza FFmpeg non parte nessuna conversione
    with pytest.raises(ErroreProgetto):
        nuova(tmp_path, modelli, fabbrica=Finta).riprendi(tmp_path / "libro", [])


# ---------------------------------------------------------------- voci Google (9e-2)
GOOGLE_VOCE = "it-IT-Neural2-A"


def test_voce_google_senza_chiave_da_errore_e_non_cambia_voce(tmp_path, modelli):
    pr = nuova(tmp_path, modelli, ha_chiave=lambda: False)
    with pytest.raises(ErroreProgetto, match="Manca la chiave Google"):
        pr.scegli_voce(GOOGLE_VOCE)
    assert pr.voce is None


def test_voce_google_con_chiave_non_chiede_modello_scaricato(tmp_path):
    pr = Procedura(modelli=tmp_path / "vuota", ha_chiave=lambda: True)
    pr.scegli_voce(GOOGLE_VOCE)
    assert pr.voce == GOOGLE_VOCE


def test_deposito_chiavi_che_non_risponde_vale_nessuna_chiave(tmp_path):
    from project.chiave_google import ErroreChiave

    def guasto():
        raise ErroreChiave("x")
    pr = Procedura(modelli=tmp_path / "vuota", ha_chiave=guasto)
    assert pr.chiave_google_salvata() is False
    with pytest.raises(ErroreProgetto, match="Manca la chiave Google"):
        pr.scegli_voce(GOOGLE_VOCE)


def test_quota_prevista_conta_i_caratteri_dei_capitoli_scelti(tmp_path, modelli):
    from project import quote
    from project.db import Progetto
    pr = nuova(tmp_path, modelli, ha_chiave=lambda: True,
               leggi_uso=lambda: quote.UsoMese("2026-11", {quote.NEURAL: 999_990}))
    pr.scegli_voce(GOOGLE_VOCE)
    pr.apri_documento(documento(tmp_path))
    ordini = [c.ordine for c in pr.capitoli()]
    with Progetto.apri(pr.cartella) as p:
        attesi = p.da_fare(ordini)[2]
    e = pr.quota_prevista(ordini)
    assert e.caratteri == attesi > 10 and e.residuo == 10
    assert e.eccedenza == attesi - 10 and not e.basta
    assert pr.quota_prevista([]).caratteri == 0 and pr.quota_prevista([]).basta


def test_quota_prevista_e_none_per_voce_locale(tmp_path, modelli):
    pr = nuova(tmp_path, modelli)
    pr.scegli_voce(VOCE)
    pr.apri_documento(documento(tmp_path))
    assert pr.quota_prevista([1]) is None


def test_avvia_attiva_i_capitoli_esclusi_scelti_con_il_solo_titolo(tmp_path, modelli):
    from project import Configurazione, Progetto
    from test_project_db import libro_preparato
    avviate = []

    class Finta:
        def __init__(self, cartella, **kw):
            pass

        def avvia(self, ordini):
            avviate.append(ordini)

    Progetto.crea(tmp_path / "libro", libro_preparato(), Configurazione("kokoro_if_sara")).chiudi()
    pr = nuova(tmp_path, modelli, fabbrica=Finta)
    pr.riprendi(tmp_path / "libro", [1, 3])  # il 3 è «Vuoto»: escluso, senza testo
    with Progetto.apri(tmp_path / "libro") as p:
        assert p.capitolo(3).stato == "da_fare" and p.capitolo(1).stato == "da_fare"
        s = p.spezzoni(3)
        assert [(x.ruolo, x.testo) for x in s] == [("titolo", "Vuoto.")] or [x.ruolo for x in s] == ["titolo"]
        assert p.capitolo(3).caratteri_totali == len(s[0].testo) and p.capitolo(3).spezzoni_totali == 1
        assert p.capitolo(0).stato == "escluso"  # non scelto: resta escluso
    assert avviate == [[1, 3]]


def test_avvia_senza_niente_da_leggere_non_cambia_nulla(tmp_path, modelli):
    from project import Configurazione, Progetto
    from test_project_db import libro_preparato
    Progetto.crea(tmp_path / "libro", libro_preparato(), Configurazione("kokoro_if_sara", leggi_titolo=False)).chiudi()
    pr = nuova(tmp_path, modelli)
    with pytest.raises(ErroreProgetto, match="né titolo né testo"):
        pr.riprendi(tmp_path / "libro", [1, 3])
    with Progetto.apri(tmp_path / "libro") as p:
        assert p.capitolo(3).stato == "escluso" and p.capitolo(1).stato == "da_fare"


def test_la_quota_google_conta_il_titolo_dei_capitoli_senza_testo(tmp_path, modelli):
    from project import Configurazione, Progetto
    from project.azioni import caratteri_titoli_esclusi
    from test_project_db import libro_preparato
    Progetto.crea(tmp_path / "libro", libro_preparato(), Configurazione("kokoro_if_sara")).chiudi()
    assert caratteri_titoli_esclusi(tmp_path / "libro", [1, 2]) == 0
    assert caratteri_titoli_esclusi(tmp_path / "libro", [1, 3]) == len("Vuoto.")
