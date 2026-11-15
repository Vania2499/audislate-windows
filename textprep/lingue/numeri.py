# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Numeri in lettere dai pacchetti lingua (Fase L4a: cardinali, famiglia «germanica»).

Le tabelle sono nel pacchetto; qui c'è solo l'algoritmo. num2words non è una dipendenza: serve solo come oracolo nei test.
"""
from __future__ import annotations

from .validazione import PacchettoLingua

FAMIGLIE_IMPLEMENTATE = ("germanica",)


class NumeroNonSupportatoError(ValueError):
    """Numero fuori dall'intervallo gestito dalle tabelle, o famiglia non ancora implementata. Messaggio in italiano."""


def _sotto_mille(n: int, t: dict) -> str:
    """1 <= n <= 999, senza «and» iniziale."""
    parti: list[str] = []
    centinaia, resto = divmod(n, 100)
    if centinaia:
        parti.append(f"{t['unita'][centinaia]} {t['cento']}")
    if resto:
        if centinaia and t.get("e"):
            parti.append(t["e"])
        parti.append(_sotto_cento(resto, t))
    return " ".join(parti)


def _sotto_cento(n: int, t: dict) -> str:
    if n < 20:
        return t["unita"][n]
    decina, unita = divmod(n, 10)
    nome = t["decine"][decina - 2]
    return nome if unita == 0 else f"{nome}{t['legame_decine']}{t['unita'][unita]}"


def cardinale(n: int, tabelle: dict) -> str:
    """Numero intero in lettere, secondo le tabelle `numeri.cardinali` di un pacchetto già validato."""
    if type(n) is not int:
        raise TypeError("cardinale() vuole un intero")
    famiglia = tabelle.get("famiglia")
    if famiglia not in FAMIGLIE_IMPLEMENTATE:
        raise NumeroNonSupportatoError("Numeri in lettere non ancora disponibili per questa famiglia di lingue.")
    if n < 0:
        return f"{tabelle['meno']} {cardinale(-n, tabelle)}"
    if n < 20:
        return tabelle["unita"][n]
    scale = tabelle["scale"]
    if n >= 1000 ** (len(scale) + 1):
        raise NumeroNonSupportatoError("Numero troppo grande per essere letto in lettere.")
    gruppi: list[tuple[int, int]] = []  # (valore del gruppo, indice di scala; 0 = unità)
    resto = n
    for i in range(len(scale), 0, -1):
        gruppo, resto = divmod(resto, 1000 ** i)
        if gruppo:
            gruppi.append((gruppo, i))
    if resto:
        gruppi.append((resto, 0))
    parti: list[str] = []
    for gruppo, i in gruppi:
        if i == 0:
            # «and» davanti all'ultimo gruppo se è sotto 100 e c'è qualcosa prima (one thousand and one)
            if tabelle.get("e") and gruppo < 100 and parti:
                parti.append(tabelle["e"])
            parti.append(_sotto_mille(gruppo, tabelle))
        else:
            parti.append(f"{_sotto_mille(gruppo, tabelle)} {scale[i - 1]}")
    return " ".join(parti)


def ordinale(n: int, pacchetto: PacchettoLingua) -> str:
    """Ordinale in lettere (n >= 0): il cardinale con l'ultima parola sostituita dalla tabella `numeri.ordinali.ultima_parola`."""
    if type(n) is not int:
        raise TypeError("ordinale() vuole un intero")
    if n < 0:
        raise NumeroNonSupportatoError("Un numero ordinale non può essere negativo.")
    tabelle = pacchetto.numeri.get("ordinali")
    if not tabelle:
        raise NumeroNonSupportatoError("Questo pacchetto lingua non ha le tabelle degli ordinali.")
    testo = cardinale_di_pacchetto(n, pacchetto)
    legame = pacchetto.numeri["cardinali"]["legame_decine"]
    # l'ultima parola è dopo l'ultimo spazio o legame (twenty-one, one hundred and one)
    inizio = max(testo.rfind(" ") + 1, testo.rfind(legame) + len(legame) if legame and legame in testo else 0)
    ultima = testo[inizio:]
    try:
        sostituita = tabelle["ultima_parola"][ultima]
    except KeyError:
        raise NumeroNonSupportatoError("Ordinale non disponibile: la tabella del pacchetto è incompleta.") from None
    return testo[:inizio] + sostituita


def cardinale_di_pacchetto(n: int, pacchetto: PacchettoLingua) -> str:
    tabelle = pacchetto.numeri.get("cardinali")
    if not tabelle:
        raise NumeroNonSupportatoError("Questo pacchetto lingua non ha le tabelle dei numeri.")
    return cardinale(n, tabelle)
