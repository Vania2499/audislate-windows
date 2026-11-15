# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fixture comuni. I modelli vocali veri si cercano nella cartella dati dell'utente e, se non ci sono, in quella di
Fase 0 (fase0/modelli, ignorata da git). Se non si trovano, le prove che li usano si saltano."""
from pathlib import Path

import pytest

from engines import KOKORO_MULTILINGUA, PIPER_PAOLA, PIPER_THORSTEN
from engines.scarico import cartella_modello, modello_presente

RADICE = Path(__file__).resolve().parent.parent
FASE0 = RADICE / "fase0" / "modelli"
CARTELLE_FASE0 = {
    PIPER_PAOLA.id: FASE0 / "piper_fp32",
    KOKORO_MULTILINGUA.id: FASE0 / "kokoro",
}


def trova_cartella_modello(definizione):
    """Cartella con il modello già pronto, o None."""
    if modello_presente(definizione):
        return cartella_modello(definizione)
    radice = CARTELLE_FASE0.get(definizione.id)
    if radice is not None and modello_presente(definizione, radice):
        return radice / definizione.cartella
    return None


def _fixture_modello(definizione):
    cartella = trova_cartella_modello(definizione)
    if cartella is None:
        pytest.skip(f"Modello «{definizione.nome}» non trovato: prova saltata")
    return cartella


@pytest.fixture(scope="session")
def cartella_piper():
    return _fixture_modello(PIPER_PAOLA)


@pytest.fixture(scope="session")
def cartella_kokoro():
    return _fixture_modello(KOKORO_MULTILINGUA)


@pytest.fixture(scope="session")
def cartella_thorsten():
    return _fixture_modello(PIPER_THORSTEN)
