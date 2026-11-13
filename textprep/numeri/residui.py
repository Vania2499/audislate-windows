# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Regola `residui`: ultima passata. Ogni cifra rimasta (codici, sigle, formule, indirizzi, numeri non leggibili) si legge
cifra per cifra, mai si salta in silenzio: ogni gruppo di cifre è contato (`num_cifre_a_una_a_una`) e la parola che lo
contiene va in `Rapporto.da_rivedere`, con la categoria nel nome della regola (`codice`, `indirizzo`, `altro`).
«A4» → «A quattro»; «H2O» → «H due O»; «mp3» → «mp tre».
"""
from __future__ import annotations

import re

from ._base import Contesto, in_indirizzo, parola_che_contiene
from .lettere import cifre

_CIFRE = re.compile(r"\d+")


def applica(testo: str, ctx: Contesto) -> str:
    def sost(m: re.Match) -> str:
        parola = parola_che_contiene(m.string, m.start(), m.end())
        if in_indirizzo(m.string, m.start(), m.end()):
            categoria = "indirizzo"
        elif re.search(r"[^\W\d_]", parola):
            categoria = "codice"
        else:
            categoria = "altro"
        ctx.nota(f"cifre_{categoria}", parola)
        prima = " " if m.start() > 0 and m.string[m.start() - 1].isalpha() else ""
        dopo = " " if m.end() < len(m.string) and m.string[m.end()].isalpha() else ""
        return ctx.registra("cifre_a_una_a_una", m.group(), prima + cifre(m.group()) + dopo)

    return _CIFRE.sub(sost, testo)
