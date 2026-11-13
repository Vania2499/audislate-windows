# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Contesto condiviso dalle regole sui numeri: registrazione delle modifiche nel rapporto."""
from __future__ import annotations

import re
from dataclasses import dataclass

from ..modelli import Nota, Rapporto

# Separatori di parola: una cifra attaccata a una lettera o a un apostrofo fa parte di una sigla o di un codice.
NON_ALFANUMERICO_PRIMA = r"(?<![^\W_])"
NON_ALFANUMERICO_DOPO = r"(?![^\W_])"


@dataclass
class Contesto:
    rapporto: Rapporto
    paragrafo: int = 0  # indice del paragrafo (per le voci «da rivedere»)
    romani_come: str = "ordinale"

    def registra(self, nome: str, vecchio: str, nuovo: str, quanti: int = 1) -> str:
        """Conta la conversione `num_<nome>`, registra i caratteri cambiati e restituisce il testo nuovo."""
        self.rapporto.conta(f"num_{nome}", quanti)
        self.rapporto.misura(vecchio, nuovo)
        return nuovo

    def nota(self, regola: str, testo: str) -> None:
        self.rapporto.da_rivedere.append(Nota(regola, self.paragrafo, testo))


def parola_dopo(testo: str, fine: int) -> str:
    """La prima parola (solo lettere) che segue la posizione `fine`, dopo degli spazi; stringa vuota se non c'è."""
    m = re.match(r"\s+([A-Za-zÀ-ÿ]+)", testo[fine:])
    return m.group(1) if m else ""


def parola_che_contiene(testo: str, inizio: int, fine: int) -> str:
    """La parola delimitata da spazi che contiene l'intervallo [inizio, fine)."""
    a, b = inizio, fine
    while a > 0 and not testo[a - 1].isspace():
        a -= 1
    while b < len(testo) and not testo[b].isspace():
        b += 1
    return testo[a:b]


def in_indirizzo(testo: str, inizio: int, fine: int) -> bool:
    """Il pezzo è dentro un indirizzo web o una email."""
    p = parola_che_contiene(testo, inizio, fine).lower()
    return "@" in p or "://" in p or p.startswith("www.")
