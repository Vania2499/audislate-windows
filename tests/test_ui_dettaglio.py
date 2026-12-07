# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 7c: pagina Dettaglio libro (Qt «offscreen»)."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

pytest.importorskip("PySide6")

from gui import crea_applicazione  # noqa: E402
from project import Configurazione, Progetto  # noqa: E402
from project.azioni import EsitoCopertina  # noqa: E402
from project.errori import ErroreProgetto  # noqa: E402
from test_project_db import libro_preparato  # noqa: E402
from ui import testi  # noqa: E402
from ui.dettaglio import PaginaDettaglio, leggi_dettaglio  # noqa: E402
from ui.finestra import SezioneLibreria  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return crea_applicazione(["prova"])


@pytest.fixture
def cartella(tmp_path):
    Progetto.crea(tmp_path / "a", libro_preparato(), Configurazione("kokoro_if_sara")).chiudi()
    return tmp_path / "a"


def test_legge_il_dettaglio(cartella):
    d = leggi_dettaglio(cartella)
    assert d.titolo == "Libro di prova" and d.voce == "kokoro_if_sara" and not d.solo_audio
    assert len(d.capitoli) == 5 and d.completati == 0
    assert all(c.stato in testi.STATI_CAPITOLO for c in d.capitoli)


def test_cartella_rovinata_da_errore_in_italiano(tmp_path):
    (tmp_path / "rotta").mkdir()
    with pytest.raises(ErroreProgetto):
        leggi_dettaglio(tmp_path / "rotta")


def test_pagina_selezione(app, cartella):
    p = PaginaDettaglio()
    p.carica(cartella)
    assert p.elenco.count() == 5 and not p.scorciatoie.isHidden()
    ordini = [c.ordine for c in p.dettaglio.capitoli]
    da_fare = [c.ordine for c in p.dettaglio.capitoli if c.stato == "da_fare"]
    p._seleziona(lambda s: False)
    assert p.selezionati() == []
    p._seleziona(lambda s: True)
    assert p.selezionati() == ordini
    p._seleziona(lambda s: s == "da_fare")
    assert p.selezionati() == da_fare


def test_pagina_illeggibile_mostra_messaggio(app, tmp_path):
    (tmp_path / "rotta").mkdir()
    p = PaginaDettaglio()
    p.carica(tmp_path / "rotta")
    assert p.dettaglio is None and not p.messaggio.isHidden()


def test_durata_testo():
    assert testi.durata_testo(None) == "" and testi.durata_testo(65) == "1:05" and testi.durata_testo(3725) == "1:02:05"


def test_sezione_apre_e_chiude(app, cartella):
    s = SezioneLibreria()
    s.apri_libro(str(cartella))
    assert s.currentWidget() is s.dettaglio
    s.dettaglio.torna.click()
    assert s.currentWidget() is s.libreria


# ---------------------------------------------------------------- 7g-4: Comprimi, Esporta, Mostra in Esplora file

def _pagina_con_completati(monkeypatch, cartella, quanti, **iniettati):
    """Pagina con `quanti` capitoli completati (gli altri da fare), senza toccare il database."""
    from dataclasses import replace

    import ui.dettaglio as modulo
    vero = modulo.leggi_dettaglio(cartella)
    capitoli = tuple(replace(c, stato="completato" if i < quanti else "da_fare") for i, c in enumerate(vero.capitoli))
    monkeypatch.setattr(modulo, "leggi_dettaglio", lambda c: replace(vero, capitoli=capitoli))
    p = PaginaDettaglio(**iniettati)
    p.carica(cartella)
    return p


def _aspetta(app, p):
    import time
    fine = time.time() + 30
    while p.al_lavoro() and time.time() < fine:
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()
    assert not p.al_lavoro()


def test_senza_capitoli_completati_esporta_e_spento(app, cartella):
    p = PaginaDettaglio()
    p.carica(cartella)
    assert not p.esporta.isEnabled() and not hasattr(p, "comprimi") and not hasattr(p, "m4b")


def test_elimina_emette_cartella_e_titolo(app, cartella):
    p = PaginaDettaglio()
    p.carica(cartella)
    ricevuti = []
    p.elimina_richiesto.connect(lambda c, t: ricevuti.append((c, t)))
    assert p.elimina.text() == testi.LIBRERIA_ELIMINA and p.elimina.isEnabled()
    p.elimina.click()
    assert ricevuti == [(str(cartella), "Libro di prova")]


def test_elimina_spento_se_il_libro_non_si_legge(app, tmp_path):
    (tmp_path / "rotta").mkdir()
    p = PaginaDettaglio()
    p.carica(tmp_path / "rotta")
    assert not p.elimina.isEnabled()


def test_elimina_spento_durante_l_esportazione(app, cartella, monkeypatch):
    import threading
    via, fermo = threading.Event(), threading.Event()

    def lento(c, dest, solo_pronti, avanzamento, annulla):
        via.set()
        fermo.wait(10)
        from project.azioni import EsitoEsportazioneLibro
        return EsitoEsportazioneLibro(None, annullato=True)

    p = _pagina_con_completati(monkeypatch, cartella, 5, esporta=lento, scegli_file=lambda pr: "x.zip")
    p.esporta.click()
    assert via.wait(10) and p.al_lavoro() and not p.elimina.isEnabled()
    fermo.set()
    _aspetta(app, p)
    assert p.elimina.isEnabled()


def test_sezione_elimina_il_libro_aperto_e_torna_alla_libreria(app, cartella):
    s = SezioneLibreria()
    tolte = []
    s.libreria._conferma = lambda t: True
    s.libreria._elimina = lambda c, radice=None: tolte.append(c)
    s.apri_libro(str(cartella))
    s.dettaglio.elimina.click()
    assert tolte == [str(cartella)] and s.currentWidget() is s.libreria


def test_sezione_senza_conferma_resta_nel_dettaglio(app, cartella):
    s = SezioneLibreria()
    tolte = []
    s.libreria._conferma = lambda t: False
    s.libreria._elimina = lambda c, radice=None: tolte.append(c)
    s.apri_libro(str(cartella))
    s.dettaglio.elimina.click()
    assert tolte == [] and s.currentWidget() is s.dettaglio


def test_riprendi_si_vede_solo_se_restano_capitoli(app, cartella, monkeypatch):
    p = _pagina_con_completati(monkeypatch, cartella, 3)
    assert p.converti.text() == testi.DETTAGLIO_RIPRENDI and not p.converti.isHidden() and p.dettaglio.rimasti == 2
    assert _pagina_con_completati(monkeypatch, cartella, 5).converti.isHidden()


def test_esporta_chiede_dove_salvare_e_senza_scelta_non_parte(app, cartella, monkeypatch):
    chiamate = []
    p = _pagina_con_completati(monkeypatch, cartella, 5, esporta=lambda *a: chiamate.append(a), scegli_file=lambda proposto: "")
    p.esporta.click()
    assert not p.al_lavoro() and chiamate == []


def test_esporta_zip_dice_l_esito_e_mostra_il_file(app, cartella, monkeypatch, tmp_path):
    from project.azioni import EsitoEsportazioneLibro
    from project.condivisione import EsitoEsportazione
    destinazione = tmp_path / "x.zip"
    proposti, aperti, chiamate = [], [], []

    def finto(c, dest, solo_pronti, avanzamento, annulla):
        chiamate.append((c, dest, solo_pronti))
        return EsitoEsportazioneLibro(EsitoEsportazione(Path(dest), 5))

    from pathlib import Path
    p = _pagina_con_completati(monkeypatch, cartella, 5, esporta=finto,
                               scegli_file=lambda pr: proposti.append(pr) or str(destinazione), mostra=aperti.append)
    p.esporta.click()
    _aspetta(app, p)
    assert proposti[0].endswith("_audiolibro.zip") and chiamate == [(cartella, str(destinazione), False)]
    assert p.esito.text() == testi.DETTAGLIO_ESPORTATO.format(n=5)
    p.mostra.click()
    assert aperti == [destinazione]


def test_esporta_con_capitoli_non_pronti_li_lascia_fuori_e_lo_dice(app, cartella, monkeypatch, tmp_path):
    from pathlib import Path

    from project.azioni import EsitoEsportazioneLibro
    from project.condivisione import EsitoEsportazione
    chiamate = []

    def finto(c, dest, solo_pronti, avanzamento, annulla):
        chiamate.append(solo_pronti)
        return EsitoEsportazioneLibro(EsitoEsportazione(Path(dest), 2, saltati=[3, 4, 5]))

    p = _pagina_con_completati(monkeypatch, cartella, 2, esporta=finto, scegli_file=lambda pr: str(tmp_path / "y.zip"))
    p.esporta.click()
    _aspetta(app, p)
    assert chiamate == [True]
    assert p.esito.text() == testi.DETTAGLIO_ESPORTATO_SALTATI.format(n=2, saltati=3)


def test_libro_solo_audio_ha_solo_esporta(app, tmp_path):
    from dataclasses import replace

    import ui.dettaglio as modulo
    Progetto.crea(tmp_path / "b", libro_preparato(), Configurazione("kokoro_if_sara")).chiudi()
    vero = modulo.leggi_dettaglio(tmp_path / "b")
    righe = tuple(replace(c, stato=None) for c in vero.capitoli)
    p = PaginaDettaglio()
    import pytest as _p
    with _p.MonkeyPatch.context() as m:
        m.setattr(modulo, "leggi_dettaglio", lambda c: replace(vero, solo_audio=True, capitoli=righe))
        p.carica(tmp_path / "b")
    assert p.converti.isHidden() and p.dettaglio.rimasti == 0
    assert not p.esporta.isHidden() and p.esporta.isEnabled()


def test_dialogo_testo_modificabile_salva(app, cartella):
    from project.condivisione import leggi_testo_capitolo
    from ui.testo_capitolo import DialogoTestoCapitolo
    with Progetto.apri(cartella) as p:
        o = [c.ordine for c in p.capitoli() if c.stato == "da_fare"][0]
    d = DialogoTestoCapitolo(cartella, o)
    assert not d.editor.isReadOnly() and d.salva is not None and d.editor.toPlainText()
    d.editor.setPlainText("Testo corretto.")
    d._salva()
    assert d.salvato
    with Progetto.apri(cartella) as p:
        assert leggi_testo_capitolo(p, o) == "Testo corretto."


def test_dialogo_testo_vuoto_salva_solo_il_titolo(app, cartella):
    from ui.testo_capitolo import DialogoTestoCapitolo
    with Progetto.apri(cartella) as p:
        o = [c.ordine for c in p.capitoli() if c.stato == "da_fare"][0]
    d = DialogoTestoCapitolo(cartella, o)
    d.editor.setPlainText("   ")
    d._salva()
    assert d.salvato and d.errore.isHidden()
    with Progetto.apri(cartella) as p:
        assert [x.ruolo for x in p.spezzoni(o)] == ["titolo"]


def test_dialogo_testo_completato_e_in_sola_lettura(app, cartella):
    from ui.testo_capitolo import DialogoTestoCapitolo
    with Progetto.apri(cartella) as p:
        o = [c.ordine for c in p.capitoli() if c.stato == "da_fare"][0]
        p._con.execute("UPDATE capitolo SET stato = 'completato' WHERE ordine = ?", (o,))
    d = DialogoTestoCapitolo(cartella, o)
    assert d.editor.isReadOnly() and d.salva is None and d.editor.toPlainText()


def test_doppio_clic_apre_il_dialogo_e_errore_senza_testo_del_libro(app, cartella, monkeypatch):
    import ui.dettaglio as modulo
    chiamate = []
    monkeypatch.setattr(modulo, "apri_testo_capitolo", lambda c, o, parent: chiamate.append(o) or "Non si legge.")
    p = PaginaDettaglio()
    p.carica(cartella)
    p._apri_testo(p.elenco.item(1))
    assert chiamate == [p.dettaglio.capitoli[1].ordine]
    assert p.messaggio.text() == "Non si legge." and not p.messaggio.isHidden()


def test_suggerimento_doppio_clic_nel_dettaglio(app, cartella):
    p = PaginaDettaglio()
    p.carica(cartella)
    assert p.suggerimento.text() == testi.TESTO_CAPITOLO_SUGGERIMENTO and not p.scorciatoie.isHidden()


# ---------------------------------------------------------------- «Scegli copertina»

def test_scegli_copertina_visibile_solo_senza_copertina(app, cartella, tmp_path):
    p = PaginaDettaglio()
    p.carica(cartella)
    assert not p.scegli_copertina.isHidden() and p.scegli_copertina.text() == testi.DETTAGLIO_COPERTINA
    Progetto.crea(tmp_path / "b", libro_preparato(), Configurazione("kokoro_if_sara"),
                  copertina=bytes.fromhex("89504e470d0a1a0a") + b"\0" * 5).chiudi()  # non valida: il libro resta senza copertina
    p.carica(tmp_path / "b")
    assert not p.scegli_copertina.isHidden()


def test_scegli_copertina_collega_il_file_e_nasconde_il_pulsante(app, cartella):
    chiamate = []

    def finto(c, immagine, **kw):
        chiamate.append((c, immagine))
        (c / "copertina_utente.jpg").write_bytes(b"x")
        with Progetto.apri(c) as pr:
            pr.imposta_copertina("copertina_utente.jpg")
        return EsitoCopertina()

    p = PaginaDettaglio(scegli_immagine=lambda: "foto.png", imposta_copertina=finto)
    p.carica(cartella)
    p.scegli_copertina.click()
    _aspetta(app, p)
    assert chiamate == [(cartella, "foto.png")]
    assert p.scegli_copertina.isHidden() and p.dettaglio.copertina.name == "copertina_utente.jpg"
    assert p.esito.text() == testi.DETTAGLIO_COPERTINA_FATTA and p.barra.isHidden()
    assert p.torna.isEnabled() and p.elimina.isEnabled()


def test_scegli_copertina_annullata_non_fa_niente(app, cartella):
    chiamate = []
    p = PaginaDettaglio(scegli_immagine=lambda: "", imposta_copertina=lambda *a: chiamate.append(a))
    p.carica(cartella)
    p.scegli_copertina.click()
    assert chiamate == [] and not p.al_lavoro() and p.esito.isHidden()


def test_scegli_copertina_errore_in_italiano_e_pulsante_resta(app, cartella):
    def rotto(c, immagine, **kw):
        raise ErroreProgetto("La copertina deve essere un'immagine JPEG o PNG.")

    p = PaginaDettaglio(scegli_immagine=lambda: "x.jpg", imposta_copertina=rotto)
    p.carica(cartella)
    p.scegli_copertina.click()
    _aspetta(app, p)
    assert p.esito.text() == "La copertina deve essere un'immagine JPEG o PNG."
    assert not p.scegli_copertina.isHidden() and p.scegli_copertina.isEnabled() and p.torna.isEnabled()


def _aspetta_finto(app, p, cond):
    import time
    t = time.time()
    while not cond() and time.time() - t < 5:
        app.processEvents()
        time.sleep(0.01)
    assert cond()


def test_scegli_copertina_barra_determinata_e_annulla(app, cartella):
    import threading
    via, fermo, visti = threading.Event(), threading.Event(), []

    def finto(c, immagine, avanzamento=None, annulla=None):
        avanzamento(1, 4)
        via.set()
        while not annulla():
            fermo.wait(0.01)
        visti.append("annullato")
        return EsitoCopertina(annullato=True)

    p = PaginaDettaglio(scegli_immagine=lambda: "x.png", imposta_copertina=finto)
    p.carica(cartella)
    p.scegli_copertina.click()
    _aspetta_finto(app, p, via.is_set)
    _aspetta_finto(app, p, lambda: p.barra.value() == 250)
    assert p.barra.maximum() == 1000
    assert p.scegli_copertina.text() == testi.DETTAGLIO_COPERTINA_ANNULLA and p.scegli_copertina.isEnabled()
    assert not p.torna.isEnabled()
    p.scegli_copertina.click()  # «Annulla»
    _aspetta(app, p)
    assert visti == ["annullato"]
    assert p.esito.text() == testi.DETTAGLIO_COPERTINA_INTERROTTA
    assert p.scegli_copertina.text() == testi.DETTAGLIO_COPERTINA and p.torna.isEnabled()


@pytest.mark.parametrize("esito,testo", [
    (EsitoCopertina(), testi.DETTAGLIO_COPERTINA_FATTA),
    (EsitoCopertina(aggiornati=[1, 2, None]), testi.DETTAGLIO_COPERTINA_FATTA_FILE.format(n=3)),
    (EsitoCopertina(aggiornati=[1], da_rifare=2), testi.DETTAGLIO_COPERTINA_DA_RIFARE.format(n=2)),
])
def test_scegli_copertina_messaggio_finale(app, cartella, esito, testo):
    p = PaginaDettaglio(scegli_immagine=lambda: "x.png", imposta_copertina=lambda c, i, **kw: esito)
    p.carica(cartella)
    p.scegli_copertina.click()
    _aspetta(app, p)
    assert p.esito.text() == testo


def test_pannello_testo_escluso_si_riempie_e_salva(app, cartella):
    from project.condivisione import leggi_testo_capitolo
    from ui.testo_capitolo import PannelloTestoCapitolo
    with Progetto.apri(cartella) as p:
        o = [c.ordine for c in p.capitoli() if c.stato == "escluso"][0]
    pannello = PannelloTestoCapitolo()
    assert pannello.editor.isReadOnly() and pannello.salva.isHidden() and not pannello.modificato()
    visti = []
    pannello.salvato.connect(visti.append)
    pannello.carica(cartella, o)
    assert not pannello.editor.isReadOnly() and not pannello.salva.isHidden() and not pannello.modificato()
    pannello.editor.setPlainText("Testo nuovo.")
    assert pannello.modificato()
    assert pannello.salva_testo() and visti == [o] and not pannello.modificato()
    with Progetto.apri(cartella) as p:
        assert leggi_testo_capitolo(p, o) == "Testo nuovo." and p.capitolo(o).stato == "da_fare"
    pannello.svuota()
    assert pannello.ordine is None and pannello.editor.isReadOnly()


def test_pannello_testo_vuoto_in_un_escluso_lo_lascia_escluso(app, cartella):
    from ui.testo_capitolo import PannelloTestoCapitolo
    with Progetto.apri(cartella) as p:
        o = [c.ordine for c in p.capitoli() if c.stato == "escluso"][0]
    pannello = PannelloTestoCapitolo()
    pannello.carica(cartella, o)
    pannello.editor.setPlainText("  ")
    assert pannello.salva_testo() and pannello.errore.isHidden()
    with Progetto.apri(cartella) as p:
        assert p.capitolo(o).stato == "escluso"
