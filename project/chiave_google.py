# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 9b (Google Cloud TTS): la chiave API sta nel Credential Manager di Windows (libreria `keyring`). Senza Qt.

La chiave non finisce mai in un file del progetto, nelle impostazioni, nei registri né nei messaggi d'errore. Se il
Credential Manager non è disponibile si alza un errore chiaro: non si ripiega mai su un file in chiaro."""
from __future__ import annotations

import keyring
from keyring.backends import fail
from keyring.errors import KeyringError

SERVIZIO = "Audislate"
UTENTE = "google-tts"


class ErroreChiave(Exception):
    """Errore sulla chiave API, sempre in italiano e senza la chiave."""


def _controlla_deposito() -> None:
    if isinstance(keyring.get_keyring(), fail.Keyring):
        raise ErroreChiave("Il deposito delle credenziali di Windows non è disponibile: la chiave non può essere salvata.")


def _pulisci(chiave: str) -> str:
    chiave = (chiave or "").strip()
    if not chiave:
        raise ErroreChiave("La chiave è vuota.")
    if any(c.isspace() for c in chiave):
        raise ErroreChiave("La chiave non deve contenere spazi.")
    return chiave


def salva_chiave(chiave: str) -> None:
    chiave = _pulisci(chiave)
    _controlla_deposito()
    try:
        keyring.set_password(SERVIZIO, UTENTE, chiave)
    except KeyringError as e:
        raise ErroreChiave(f"Impossibile salvare la chiave nel deposito di Windows ({type(e).__name__}).") from None


def leggi_chiave() -> str | None:
    """La chiave salvata, o None se non c'è."""
    _controlla_deposito()
    try:
        return keyring.get_password(SERVIZIO, UTENTE)
    except KeyringError as e:
        raise ErroreChiave(f"Impossibile leggere la chiave dal deposito di Windows ({type(e).__name__}).") from None


def ha_chiave() -> bool:
    return bool(leggi_chiave())


def elimina_chiave() -> None:
    """Toglie la chiave; se non c'era non è un errore."""
    _controlla_deposito()
    try:
        keyring.delete_password(SERVIZIO, UTENTE)
    except keyring.errors.PasswordDeleteError:
        pass
    except KeyringError as e:
        raise ErroreChiave(f"Impossibile eliminare la chiave dal deposito di Windows ({type(e).__name__}).") from None
