# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Lettura e modifica del testo di un capitolo (project/azioni.py e Progetto.sostituisci_testo_capitolo)."""
import pytest

from project import Configurazione, Progetto
from project.azioni import leggi_capitolo_azione, salva_testo_capitolo_azione
from project.blocco import NOME_FILE, Blocco
from project.condivisione import leggi_testo_capitolo
from project.errori import ErroreProgetto, StatoNonValido
from test_project_db import libro_preparato


@pytest.fixture
def cartella(tmp_path):
    Progetto.crea(tmp_path / "a", libro_preparato(), Configurazione("kokoro_if_sara")).chiudi()
    return tmp_path / "a"


def _ordine_da_fare(cartella):
    with Progetto.apri(cartella) as p:
        return [c.ordine for c in p.capitoli() if c.stato == "da_fare"][0]


def test_legge_il_testo_e_dice_che_e_modificabile(cartella):
    o = _ordine_da_fare(cartella)
    t = leggi_capitolo_azione(cartella, o)
    with Progetto.apri(cartella) as p:
        assert t.testo == leggi_testo_capitolo(p, o) and t.testo
    assert t.modificabile and t.motivo == ""


def test_capitolo_escluso_e_modificabile_con_testo_vuoto(cartella):
    with Progetto.apri(cartella) as p:
        o = [c.ordine for c in p.capitoli() if c.stato == "escluso"][0]
    t = leggi_capitolo_azione(cartella, o)
    assert t.modificabile and t.motivo == "" and t.testo == ""


def test_testo_in_un_capitolo_escluso_lo_rende_da_fare(cartella):
    with Progetto.apri(cartella) as p:
        o = [c.ordine for c in p.capitoli() if c.stato == "escluso"][0]
    n = salva_testo_capitolo_azione(cartella, o, "Un po' di testo.\n\nEcco un secondo paragrafo.")
    with Progetto.apri(cartella) as p:
        cap = p.capitolo(o)
        assert cap.stato == "da_fare" and cap.motivo == ""
        assert cap.spezzoni_totali == n and cap.caratteri_totali > 0
        assert leggi_testo_capitolo(p, o) == "Un po' di testo.\n\nEcco un secondo paragrafo."


def test_testo_vuoto_in_un_capitolo_escluso_lo_lascia_escluso(cartella):
    with Progetto.apri(cartella) as p:
        o = [c.ordine for c in p.capitoli() if c.stato == "escluso"][0]
    assert salva_testo_capitolo_azione(cartella, o, "  \n\n ") == 0
    with Progetto.apri(cartella) as p:
        assert p.capitolo(o).stato == "escluso" and not p.spezzoni(o)


def test_titolo_modificato_di_un_capitolo_escluso_resta_escluso(cartella):
    with Progetto.apri(cartella) as p:
        o = [c.ordine for c in p.capitoli() if c.stato == "escluso"][0]
    salva_testo_capitolo_azione(cartella, o, "", titolo="Capitolo  14")
    with Progetto.apri(cartella) as p:
        assert p.capitolo(o).titolo == "Capitolo 14" and p.capitolo(o).stato == "escluso"


def test_testo_in_un_escluso_porta_anche_il_titolo_parlato(cartella):
    with Progetto.apri(cartella) as p:
        o = [c.ordine for c in p.capitoli() if c.stato == "escluso"][0]
    salva_testo_capitolo_azione(cartella, o, "Un testo.", titolo="Capitolo XIV")
    with Progetto.apri(cartella) as p:
        s = p.spezzoni(o)
        assert p.capitolo(o).titolo == "Capitolo XIV" and p.capitolo(o).stato == "da_fare"
        assert [x.ruolo for x in s] == ["titolo", "testo"] and "quattordic" in s[0].testo.lower()


def test_titolo_modificato_aggiorna_titolo_parlato_e_totali(cartella):
    o = _ordine_da_fare(cartella)
    salva_testo_capitolo_azione(cartella, o, "Nuovo testo.", titolo="Il capitolo 3")
    with Progetto.apri(cartella) as p:
        s = p.spezzoni(o)
        cap = p.capitolo(o)
        assert cap.titolo == "Il capitolo 3" and s[0].ruolo == "titolo" and "tre" in s[0].testo
        assert cap.caratteri_totali == sum(len(x.testo) for x in s)


def test_titolo_vuoto_o_troppo_lungo_e_rifiutato(cartella):
    o = _ordine_da_fare(cartella)
    with pytest.raises(StatoNonValido):
        salva_testo_capitolo_azione(cartella, o, "Testo.", titolo="   ")
    with pytest.raises(ErroreProgetto):
        salva_testo_capitolo_azione(cartella, o, "Testo.", titolo="x" * 201)


def test_capitolo_completato_e_in_sola_lettura_e_non_si_salva(cartella):
    o = _ordine_da_fare(cartella)
    with Progetto.apri(cartella) as p:
        prima = leggi_testo_capitolo(p, o)
        p._con.execute("UPDATE capitolo SET stato = 'completato' WHERE ordine = ?", (o,))
    t = leggi_capitolo_azione(cartella, o)
    assert not t.modificabile and t.testo == prima
    with pytest.raises(StatoNonValido):
        salva_testo_capitolo_azione(cartella, o, "Altro testo.")
    with Progetto.apri(cartella) as p:
        assert leggi_testo_capitolo(p, o) == prima


def test_salva_sostituisce_testo_e_aggiorna_i_totali(cartella):
    o = _ordine_da_fare(cartella)
    nuovo = "Primo paragrafo nuovo.\n\nSecondo paragrafo, più corto."
    n = salva_testo_capitolo_azione(cartella, o, nuovo)
    with Progetto.apri(cartella) as p:
        assert leggi_testo_capitolo(p, o) == nuovo
        cap = p.capitolo(o)
        sp = p.spezzoni(o)
        assert cap.stato == "da_fare" and cap.spezzoni_totali == len(sp)
        assert cap.caratteri_totali == sum(len(s.testo) for s in sp)
        assert [s.indice for s in sp] == list(range(len(sp)))
        assert sp[-1].pausa_dopo_s == 0.0 and len([s for s in sp if s.ruolo == "testo"]) == n


def test_il_titolo_parlato_resta(cartella):
    with Progetto.apri(cartella) as p:
        o = [c.ordine for c in p.capitoli() if c.stato == "da_fare"][0]
        titoli = [s.testo for s in p.spezzoni(o) if s.ruolo == "titolo"]
    salva_testo_capitolo_azione(cartella, o, "Solo questo.")
    with Progetto.apri(cartella) as p:
        assert [s.testo for s in p.spezzoni(o) if s.ruolo == "titolo"] == titoli
        assert p.spezzoni(o)[0].ruolo == ("titolo" if titoli else "testo")


def test_testo_lungo_si_rispezza_entro_il_limite(cartella):
    o = _ordine_da_fare(cartella)
    salva_testo_capitolo_azione(cartella, o, " ".join(f"Frase numero {i} del capitolo." for i in range(60)))
    with Progetto.apri(cartella) as p:
        sp = [s for s in p.spezzoni(o) if s.ruolo == "testo"]
    assert len(sp) > 1 and all(len(s.testo) <= 300 for s in sp)


def test_testo_vuoto_con_titolo_da_leggere_legge_solo_il_titolo(cartella):
    o = _ordine_da_fare(cartella)
    for vuoto in ("", "  \n\n  "):
        salva_testo_capitolo_azione(cartella, o, vuoto)
        with Progetto.apri(cartella) as p:
            assert [x.ruolo for x in p.spezzoni(o)] == ["titolo"] and p.capitolo(o).stato == "da_fare"


def test_senza_titolo_da_leggere_il_testo_vuoto_e_rifiutato(tmp_path):
    Progetto.crea(tmp_path / "b", libro_preparato(), Configurazione("kokoro_if_sara", leggi_titolo=False)).chiudi()
    o = _ordine_da_fare(tmp_path / "b")
    with pytest.raises(StatoNonValido):
        salva_testo_capitolo_azione(tmp_path / "b", o, "  ")
    with Progetto.apri(tmp_path / "b") as p:
        assert leggi_testo_capitolo(p, o)


def test_con_conversione_in_corso_non_si_modifica(cartella):
    o = _ordine_da_fare(cartella)
    blocco = Blocco(cartella / NOME_FILE)
    assert blocco.prendi()
    try:
        assert not leggi_capitolo_azione(cartella, o).modificabile
        with pytest.raises(ErroreProgetto):
            salva_testo_capitolo_azione(cartella, o, "Altro.")
    finally:
        blocco.rilascia()


def test_capitolo_inesistente(cartella):
    with pytest.raises(ErroreProgetto):
        leggi_capitolo_azione(cartella, 999)
