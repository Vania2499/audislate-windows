"""Fase 7d-2: pagina Converti (Qt «offscreen», processi veri con il motore di prova)."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

pytest.importorskip("PySide6")

from gui import crea_applicazione  # noqa: E402
from project import Progetto  # noqa: E402
from test_project_controllore import aspetta, banco, fatti, SEGRETO  # noqa: E402,F401
from ui import testi  # noqa: E402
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


def test_la_finestra_apre_la_pagina_converti_all_avvio(app, banco):
    f = FinestraPrincipale()
    f.converti._fabbrica = lambda cartella: banco.crea(AUDISLATE_PROVA_ATTESA_S="0.3")
    f.libreria.converti_richiesto.emit(str(banco.cartella), [1, 2])
    assert f.pagine.currentIndex() == 1 and f.converti.conversione is not None
    f.converti._conferma_annulla = lambda: True
    f.converti.annulla.click()
