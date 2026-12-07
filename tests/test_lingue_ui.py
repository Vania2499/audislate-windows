# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Lingue dell'interfaccia: ogni lingua ha le stesse chiavi e gli stessi segnaposto dell'italiano."""
import importlib
import string

import pytest

from ui import testi
from ui.lingue import BASE, NOMI, lingua_di_sistema, lingue_disponibili


def _segnaposto(valore) -> object:
    if isinstance(valore, str):
        return sorted(n for _, n, _, _ in string.Formatter().parse(valore) if n)
    if isinstance(valore, dict):
        return {k: _segnaposto(v) for k, v in valore.items()}
    if isinstance(valore, tuple):
        return [_segnaposto(v) for v in valore]
    return None


def _testi(codice: str) -> dict:
    modulo = importlib.import_module(f"ui.lingue.{codice}")
    return {k: v for k, v in vars(modulo).items() if not k.startswith("_") and k.isupper()}


@pytest.fixture(autouse=True)
def _ripristina():
    yield
    testi.imposta_lingua(BASE)


def test_base_e_nomi_coerenti():
    assert BASE in lingue_disponibili()
    assert all(NOMI[c].strip() for c in NOMI)


@pytest.mark.parametrize("codice", lingue_disponibili())
def test_stesse_chiavi_e_segnaposto_dell_italiano(codice):
    base, altra = _testi(BASE), _testi(codice)
    assert set(altra) == set(base), (set(base) ^ set(altra))
    for chiave, valore in base.items():
        assert type(altra[chiave]) is type(valore), chiave
        assert _segnaposto(altra[chiave]) == _segnaposto(valore), chiave
        if isinstance(valore, dict):
            assert set(altra[chiave]) == set(valore), chiave
        if isinstance(valore, tuple):
            assert len(altra[chiave]) == len(valore), chiave


@pytest.mark.parametrize("codice", lingue_disponibili())
def test_capitoli_testo_esiste(codice):
    testi.imposta_lingua(codice)
    assert testi.capitoli_testo(1) and testi.capitoli_testo(3)


def test_italiano_invariato():
    testi.imposta_lingua("it")
    assert testi.lingua_attiva == "it"
    assert testi.NAV_LIBRERIA == "Libreria"
    assert testi.capitoli_testo(1) == "1 capitolo"
    assert testi.capitoli_testo(5) == "5 capitoli"
    assert testi.durata_testo(3725) == "1:02:05"


def test_lingua_sconosciuta_alza_errore():
    with pytest.raises(ValueError, match="non disponibile"):
        testi.imposta_lingua("xx")
    assert testi.lingua_attiva == BASE


def test_lingua_di_sistema_e_una_disponibile():
    assert lingua_di_sistema() in lingue_disponibili()


def test_applica_lingua_dalle_impostazioni(tmp_path, monkeypatch):
    import gui
    from project.impostazioni import Impostazioni, salva
    f = tmp_path / "i.json"
    salva(Impostazioni(lingua="it"), f)
    monkeypatch.setattr("project.impostazioni.percorso_impostazioni", lambda: f)
    gui.applica_lingua()
    assert testi.lingua_attiva == "it"
