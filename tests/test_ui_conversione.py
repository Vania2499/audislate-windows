# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 7d-1: avanzamento della conversione (solo database, senza processi né Qt)."""
import pytest

from project import Configurazione, Progetto
from project.errori import ErroreProgetto
from test_project_stima import completa, nuovo, segna
from ui.conversione import leggi_avanzamento


@pytest.fixture
def cartella(tmp_path):
    nuovo(tmp_path).chiudi()
    return tmp_path / "p"


def test_senza_lavoro_attivo_da_none(cartella):
    assert leggi_avanzamento(cartella) is None


def test_lavoro_appena_creato(cartella):
    with Progetto.apri(cartella) as p:
        ordini = [c.ordine for c in p.capitoli()][:2]
        idl = p.nuovo_lavoro(ordini)
    a = leggi_avanzamento(cartella)
    assert a.id_lavoro == idl and a.stato == "in_attesa" and a.attivo
    assert a.capitoli_totali == 2 and a.capitoli_fatti == 0 and a.spezzoni_fatti == 0
    assert a.capitolo_corrente is None and a.titolo_corrente == "" and a.frazione == 0.0
    assert a.spezzoni_totali > 0
    assert not a.stima_misurata and "non ancora misurata" in a.tempo_restante


def test_avanza_e_conta_i_capitoli_fatti(cartella):
    with Progetto.apri(cartella) as p:
        o1, o2 = [c.ordine for c in p.capitoli()][:2]
        idl = p.nuovo_lavoro([o1, o2])
        p.aggiorna_lavoro(idl, "in_corso")
        completa(p, o1)
        p.aggiorna_avanzamento(idl, o2, "rete")
        segna(p, o2, 0)
        titolo = p.capitolo(o2).titolo
    a = leggi_avanzamento(cartella)
    assert a.stato == "in_corso" and a.capitoli_fatti == 1 and a.capitolo_corrente == o2
    assert a.titolo_corrente == titolo and a.alimentazione == "rete"
    assert 0 < a.frazione < 1 and a.secondi_restanti > 0


def test_stima_misurata_dopo_abbastanza_spezzoni(cartella):
    with Progetto.apri(cartella) as p:
        o1, o2 = [c.ordine for c in p.capitoli()][:2]
        idl = p.nuovo_lavoro([o1, o2])
        completa(p, o1)
    a = leggi_avanzamento(cartella, idl)
    assert a.stima_misurata and a.tempo_restante and "non ancora" not in a.tempo_restante


def test_lavoro_finito_per_id_senza_stima(cartella):
    with Progetto.apri(cartella) as p:
        o1 = p.capitoli()[0].ordine
        idl = p.nuovo_lavoro([o1])
        completa(p, o1)
        p.aggiorna_lavoro(idl, "completato")
    assert leggi_avanzamento(cartella) is None
    a = leggi_avanzamento(cartella, idl)
    assert a.stato == "completato" and not a.attivo and a.frazione == 1.0
    assert a.secondi_restanti is None and a.tempo_restante == ""


def test_errore_del_lavoro_arriva_alla_pagina(cartella):
    with Progetto.apri(cartella) as p:
        idl = p.nuovo_lavoro([p.capitoli()[0].ordine])
        p.aggiorna_lavoro(idl, "errore", errore="Motore non disponibile.")
    assert leggi_avanzamento(cartella, idl).errore == "Motore non disponibile."


def test_cartella_rovinata_da_errore_in_italiano(tmp_path):
    (tmp_path / "rotta").mkdir()
    with pytest.raises(ErroreProgetto):
        leggi_avanzamento(tmp_path / "rotta")
