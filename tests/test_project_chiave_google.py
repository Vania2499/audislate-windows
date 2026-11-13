# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 9b: chiave Google nel deposito credenziali (backend finto in memoria: mai il Credential Manager vero)."""
import keyring
import pytest
from keyring.backend import KeyringBackend
from keyring.backends import fail
from keyring.errors import KeyringError, PasswordDeleteError

from project.chiave_google import (ErroreChiave, elimina_chiave, ha_chiave, leggi_chiave, salva_chiave)

FINTA = "chiave-finta-per-prove"


class DepositoFinto(KeyringBackend):
    priority = 1

    def __init__(self):
        self.dati = {}

    def set_password(self, servizio, utente, password):
        self.dati[(servizio, utente)] = password

    def get_password(self, servizio, utente):
        return self.dati.get((servizio, utente))

    def delete_password(self, servizio, utente):
        if (servizio, utente) not in self.dati:
            raise PasswordDeleteError("manca")
        del self.dati[(servizio, utente)]


class DepositoRotto(DepositoFinto):
    def set_password(self, *a):
        raise KeyringError(f"dettaglio con {FINTA}")

    def get_password(self, *a):
        raise KeyringError("x")

    def delete_password(self, *a):
        raise KeyringError("x")


@pytest.fixture
def deposito():
    precedente = keyring.get_keyring()
    d = DepositoFinto()
    keyring.set_keyring(d)
    yield d
    keyring.set_keyring(precedente)


def test_salva_leggi_elimina(deposito):
    assert leggi_chiave() is None and not ha_chiave()
    salva_chiave(f"  {FINTA}\n")
    assert leggi_chiave() == FINTA and ha_chiave()
    elimina_chiave()
    assert leggi_chiave() is None


def test_elimina_senza_chiave_non_e_errore(deposito):
    elimina_chiave()


@pytest.mark.parametrize("brutta", ["", "   ", "due parole", None])
def test_chiave_non_valida(deposito, brutta):
    with pytest.raises(ErroreChiave):
        salva_chiave(brutta)
    assert deposito.dati == {}


def test_senza_deposito_errore_chiaro():
    precedente = keyring.get_keyring()
    keyring.set_keyring(fail.Keyring())
    try:
        for f in (lambda: salva_chiave(FINTA), leggi_chiave, elimina_chiave):
            with pytest.raises(ErroreChiave, match="deposito"):
                f()
    finally:
        keyring.set_keyring(precedente)


def test_errori_del_deposito_non_rivelano_la_chiave():
    precedente = keyring.get_keyring()
    keyring.set_keyring(DepositoRotto())
    try:
        with pytest.raises(ErroreChiave) as e:
            salva_chiave(FINTA)
        assert FINTA not in str(e.value)
        with pytest.raises(ErroreChiave):
            leggi_chiave()
        with pytest.raises(ErroreChiave):
            elimina_chiave()
    finally:
        keyring.set_keyring(precedente)
