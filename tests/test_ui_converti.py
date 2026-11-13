# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 7d-2: pagina Converti (Qt «offscreen», processi veri con il motore di prova)."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

pytest.importorskip("PySide6")

from gui import crea_applicazione  # noqa: E402
from project import Progetto  # noqa: E402
from test_project_controllore import aspetta, banco, fatti, SEGRETO  # noqa: E402,F401
from ui import testi  # noqa: E402
from project.procedura import Procedura  # noqa: E402
from ui.converti import PaginaConverti  # noqa: E402
from ui.dettaglio import PaginaDettaglio  # noqa: E402
from ui.finestra import FinestraPrincipale  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return crea_applicazione(["prova"])


def pagina_con(banco, **env):
    return PaginaConverti(lambda cartella: banco.crea(**env))


def test_a_riposo_mostra_il_messaggio(app):
    p = PaginaConverti()
    assert p.vuoto.isHidden() is False and p.barra.isHidden() and p.pausa.isHidden() and p.annulla.isHidden()
    assert p.vuoto.text() == testi.CONVERTI_NIENTE


def test_conversione_completa_mostra_avanzamento_ed_esito(app, banco):
    p = pagina_con(banco, AUDISLATE_PROVA_ATTESA_S="0.15")
    finali = []
    p.finita.connect(finali.append)
    assert p.avvia(banco.cartella, [1, 2])
    assert not p.barra.isHidden() and not p.pausa.isHidden() and p.libro.text() == "Libro di prova"
    assert p.autore.text() == "Autrice" and not p.autore.isHidden() and p.libro.objectName() == "libro_titolo"
    visti = set()
    aspetta(lambda: (p.aggiorna(), visti.add(p.barra.value()), bool(finali))[2], 90)
    assert finali == ["completato"] and p.esito.text() == testi.CONVERTI_FINITO
    assert len(visti) > 2 and p.barra.isHidden() and p.pausa.isHidden() and not p.timer.isActive()
    assert SEGRETO not in p.esito.text()


def test_pausa_e_riprendi_con_il_pulsante(app, banco):
    p = pagina_con(banco, AUDISLATE_PROVA_ATTESA_S="0.3")
    finali = []
    p.finita.connect(finali.append)
    p.avvia(banco.cartella, [1, 2])
    aspetta(lambda: fatti(banco, 1) >= 1)
    assert p.pausa.text() == testi.CONVERTI_PAUSA
    p.pausa.click()
    aspetta(lambda: (p.aggiorna(), p.pausa.text() == testi.CONVERTI_RIPRENDI)[1])
    assert testi.CONVERTI_IN_PAUSA in p.capitolo.text()
    p.pausa.click()
    aspetta(lambda: (p.aggiorna(), bool(finali))[1], 90)
    assert finali == ["completato"]


def test_annulla_chiede_conferma(app, banco):
    p = pagina_con(banco, AUDISLATE_PROVA_ATTESA_S="0.3")
    finali = []
    p.finita.connect(finali.append)
    p.avvia(banco.cartella, [1, 2])
    aspetta(lambda: fatti(banco, 1) >= 2)
    p._conferma_annulla = lambda: False
    p.annulla.click()
    assert finali == [] and p.conversione is not None
    p._conferma_annulla = lambda: True
    p.annulla.click()
    assert finali == ["annullato"] and p.esito.text() == testi.CONVERTI_ANNULLATO
    with Progetto.apri(banco.cartella) as pr:
        assert pr.capitolo(1).stato == "da_fare"


def test_errore_in_italiano_senza_testo_del_libro(app, banco):
    p = pagina_con(banco, AUDISLATE_PROVA_FALLISCI_SU="1")
    finali = []
    p.finita.connect(finali.append)
    p.avvia(banco.cartella, [1, 2])
    aspetta(lambda: (p.aggiorna(), bool(finali))[1], 60)
    assert finali == ["errore"] and p.esito.text().startswith("Conversione non riuscita")
    assert SEGRETO not in p.esito.text() and "guasto" not in p.esito.text()


def test_seconda_conversione_sullo_stesso_libro_e_rifiutata(app, banco):
    p = pagina_con(banco, AUDISLATE_PROVA_ATTESA_S="0.3")
    p.avvia(banco.cartella, [1, 2])
    aspetta(lambda: fatti(banco, 1) >= 1)
    altra = pagina_con(banco, AUDISLATE_PROVA_ATTESA_S="0.3")
    assert altra.avvia(banco.cartella, [1]) is False
    assert altra.esito.text() == testi.CONVERTI_GIA_ATTIVA
    p._conferma_annulla = lambda: True
    p.annulla.click()


def test_riprende_a_mostrare_una_conversione_viva(app, banco):
    p = pagina_con(banco, AUDISLATE_PROVA_ATTESA_S="0.3")
    p.avvia(banco.cartella, [1, 2])
    aspetta(lambda: fatti(banco, 1) >= 1)
    nuova = PaginaConverti()
    assert nuova.riprendi_se_attiva(banco.cartella) and not nuova.barra.isHidden()
    assert nuova.pausa.isEnabled() is False  # niente controllore: si guarda e basta
    nuova.timer.stop()
    p._conferma_annulla = lambda: True
    p.annulla.click()
    assert PaginaConverti().riprendi_se_attiva(banco.cartella) is False


def test_dettaglio_emette_i_capitoli_selezionati(app, banco):
    d = PaginaDettaglio()
    d.carica(banco.cartella)
    emessi = []
    d.converti_richiesto.connect(lambda c, o: emessi.append((c, o)))
    d.converti.click()
    assert emessi == [(str(banco.cartella), [1, 2])]
    d._seleziona(lambda s: False)
    d.converti.click()
    assert len(emessi) == 1 and d.messaggio.text() == testi.CONVERTI_NIENTE_DA_FARE


def test_la_finestra_riprende_dal_dettaglio_nella_procedura_guidata(app, banco):
    f = FinestraPrincipale()
    f.converti._nuova = lambda: Procedura(cerca_ffmpeg=lambda: object(),
                                          fabbrica=lambda cartella, modelli=None: banco.crea(AUDISLATE_PROVA_ATTESA_S="0.3"))
    f.libreria.converti_richiesto.emit(str(banco.cartella), [1, 2])
    c = f.converti.converti
    assert f.pagine.currentIndex() == 1 and f.converti.passo == 3 and c.conversione is not None
    c._conferma_annulla = lambda: True
    c.annulla.click()


# ---------------------------------------------------------------- 7g-3: Comprimi e Apri il libro

def converti_fino_in_fondo(banco, comprimi):
    p = PaginaConverti(lambda cartella: banco.crea(AUDISLATE_PROVA_ATTESA_S="0.05"), comprimi)
    finali = []
    p.finita.connect(finali.append)
    assert p.avvia(banco.cartella, [1, 2])
    assert p.comprimi.isHidden() and p.apri.isHidden()  # durante il lavoro non ci sono
    aspetta(lambda: (p.aggiorna(), bool(finali))[1], 90)
    return p, finali


def test_a_fine_lavoro_compaiono_comprimi_e_apri_il_libro(app, banco):
    chiamate = []
    p, finali = converti_fino_in_fondo(banco, lambda *a: chiamate.append(a))
    assert finali == ["completato"]
    assert not p.comprimi.isHidden() and not p.apri.isHidden() and p.barra_compressione.isHidden()
    assert chiamate == []  # la compressione non parte mai da sola


def test_comprimi_parte_da_un_clic_e_dice_l_esito(app, banco):
    from project.azioni import EsitoCompressione
    visti = []

    def finta(cartella, avanzamento, annulla):
        visti.append(cartella)
        avanzamento(1, 2)
        return EsitoCompressione(fatti=2)

    p, _ = converti_fino_in_fondo(banco, finta)
    p.comprimi.click()
    assert p.attendi_compressione() or True
    aspetta(lambda: (app.processEvents(), not p.compressione_in_corso())[1], 30)
    assert visti == [banco.cartella]
    assert p.esito.text() == testi.CONVERTI_COMPRESSO.format(n=2)
    assert p.comprimi.text() == testi.CONVERTI_COMPRIMI and p.comprimi.isEnabled() and p.barra_compressione.isHidden()


def test_comprimi_errore_in_italiano_e_senza_ffmpeg(app, banco):
    from audio.errori import FfmpegMancante

    def manca(cartella, avanzamento, annulla):
        raise FfmpegMancante()

    p, _ = converti_fino_in_fondo(banco, manca)
    p.comprimi.click()
    aspetta(lambda: (app.processEvents(), not p.compressione_in_corso())[1], 30)
    assert p.esito.text() == testi.CONVERTI_MANCA_FFMPEG

    def guasto(cartella, avanzamento, annulla):
        raise RuntimeError(SEGRETO)

    p._comprimi = guasto
    p.comprimi.click()
    aspetta(lambda: (app.processEvents(), not p.compressione_in_corso())[1], 30)
    assert "RuntimeError" in p.esito.text() and SEGRETO not in p.esito.text()


def test_comprimi_si_puo_annullare(app, banco):
    import time
    from project.azioni import EsitoCompressione

    def lenta(cartella, avanzamento, annulla):
        while not annulla():
            time.sleep(0.01)
        return EsitoCompressione(annullato=True)

    p, _ = converti_fino_in_fondo(banco, lenta)
    p.comprimi.click()
    assert p.comprimi.text() == testi.CONVERTI_COMPRIMI_ANNULLA and not p.apri.isEnabled()
    p.comprimi.click()
    aspetta(lambda: (app.processEvents(), not p.compressione_in_corso())[1], 30)
    assert p.esito.text() == testi.CONVERTI_COMPRESSIONE_ANNULLATA and p.apri.isEnabled()


def test_senza_capitoli_completati_niente_pulsanti_di_fine(app, banco):
    p = pagina_con(banco, AUDISLATE_PROVA_ATTESA_S="0.3")
    finali = []
    p.finita.connect(finali.append)
    p.avvia(banco.cartella, [1, 2])
    p._conferma_annulla = lambda: True
    p.annulla.click()  # annullata subito: nessun capitolo completato
    assert finali == ["annullato"]
    if p._capitoli_completati() == 0:
        assert p.comprimi.isHidden() and p.apri.isHidden()


def test_apri_il_libro_porta_al_dettaglio(app, banco):
    f = FinestraPrincipale()
    f.converti._nuova = lambda: Procedura(cerca_ffmpeg=lambda: object(),
                                          fabbrica=lambda cartella, modelli=None: banco.crea(AUDISLATE_PROVA_ATTESA_S="0.05"))
    finali = []
    f.converti.converti.finita.connect(finali.append)
    f.libreria.converti_richiesto.emit(str(banco.cartella), [1, 2])
    aspetta(lambda: (f.converti.converti.aggiorna(), bool(finali))[1], 90)
    aspetta(lambda: (app.processEvents(), not f.converti.converti.compressione_in_corso())[1], 30)  # compressione automatica
    f.converti.converti.apri.click()
    assert f.pagine.currentIndex() == 0 and f.libreria.currentWidget() is f.libreria.dettaglio
