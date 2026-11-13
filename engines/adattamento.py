# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Passo 3e: adattamento del testo preparato al motore, applicato a ogni spezzone subito prima della sintesi.

`textprep` resta neutro (forma tipografica: «…», « » senza spazi interni). Le preferenze dei motori, emerse
all'ascolto in Fase 2g (una persona, una esecuzione per clip), stanno qui:
- Kokoro: spazi dentro le virgolette caporali, «Ciao» → « Ciao » (Sara: «con spazi» meglio; Nicola non ascoltato: la
  regola vale per tutto Kokoro). I puntini restano «…».
- Piper: «…» → «...» (molto simili all'ascolto; si sceglie «...»). Le virgolette restano com'erano (uguali all'ascolto).
Fuori da questo passo: gli incisi (differenza «appena»; le parentesi sono già un'opzione di textprep).

Garanzia (provata dai test su testi sintetici e sui libri reali): l'adattamento cambia solo spazi e «…»/«...»,
mai lettere o cifre. Gli spezzoni possono crescere di qualche carattere (2 per ogni virgoletta o puntino) oltre
`Opzioni.limite_spezzone`: per i motori il limite non è rigido (nessun troncamento osservato oltre 1.000 caratteri).
Il testo originale, i conteggi dei caratteri di textprep e le pause non cambiano.
"""
from __future__ import annotations

import re
from dataclasses import replace

from textprep.modelli import Spezzone

from .modelli import GOOGLE, KOKORO, PIPER

REGOLE = ("spazi_virgolette", "puntini")

_APERTURA = re.compile(r"«(?=\S)")
_CHIUSURA = re.compile(r"(?<=\S)»")


def adatta_testo(testo: str, motore: str, disattive: frozenset[str] = frozenset()) -> str:
    """`motore` è PIPER, KOKORO o GOOGLE (engines.modelli). Un motore sconosciuto non si adatta in silenzio: errore.
    Google non ha adattamenti: nessuna regola ascoltata per le sue voci, il testo passa com'è."""
    if motore not in (PIPER, KOKORO, GOOGLE):
        raise ValueError(f"Motore sconosciuto per l'adattamento: «{motore}».")
    if motore == KOKORO and "spazi_virgolette" not in disattive:
        testo = _CHIUSURA.sub(" »", _APERTURA.sub("« ", testo))
    if motore == PIPER and "puntini" not in disattive:
        testo = testo.replace("…", "...")
    return testo


def adatta_spezzoni(spezzoni: list[Spezzone], motore: str,
                    disattive: frozenset[str] = frozenset()) -> list[Spezzone]:
    """Gli stessi spezzoni (stesso paragrafo, stessa pausa a fine paragrafo) con il testo adattato."""
    return [replace(s, testo=adatta_testo(s.testo, motore, disattive)) for s in spezzoni]
