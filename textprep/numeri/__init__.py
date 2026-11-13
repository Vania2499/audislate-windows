# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Passo 2d: numeri letti in lettere. Un modulo per regola, ognuno disattivabile (`Opzioni.regole_disattive`) e con le
sue voci nel rapporto (`num_<nome>`). Ordine di applicazione: romani, date, ordinali, orari, valute, intervalli,
cardinali (con `uno`), residui.

Garanzia: dopo il passo non resta nessuna cifra nel testo (se la regola `residui` è attiva) e ogni gruppo di cifre
ha lasciato una voce nel rapporto.
"""
from __future__ import annotations

from collections.abc import Callable

from ..modelli import Rapporto
from . import cardinali, date, intervalli, ordinali, orari, residui, romani, valute
from ._base import Contesto
from .lettere import MAX_CARDINALE, cardinale, cifre, ordinale
from .romani import da_romano

# (nome della regola, funzione). `uno` è una sottoregola dei cardinali: si disattiva a parte.
_ORDINE: list[tuple[str, Callable[[str, Contesto], str]]] = [
    ("romani", romani.applica),
    ("date", date.applica),
    ("ordinali", ordinali.applica),
    ("orari", orari.applica),
    ("valute", valute.applica),
    ("intervalli", intervalli.applica),
    ("cardinali", cardinali.applica),
    ("residui", residui.applica),
]
REGOLE = tuple(nome for nome, _ in _ORDINE) + ("uno",)


def espandi_numeri(paragrafi: list[str], rapporto: Rapporto, disattive: frozenset[str] = frozenset(),
                   romani_come: str = "ordinale") -> list[str]:
    """Restituisce i paragrafi con i numeri in lettere; le modifiche sono nel rapporto."""
    out = []
    for i, p in enumerate(paragrafi):
        ctx = Contesto(rapporto, i, romani_come)
        for nome, f in _ORDINE:
            if nome in disattive:
                continue
            p = cardinali.applica(p, ctx, con_uno="uno" not in disattive) if nome == "cardinali" else f(p, ctx)
        out.append(p)
    return out


__all__ = ["REGOLE", "espandi_numeri", "cardinale", "ordinale", "cifre", "da_romano", "MAX_CARDINALE"]
