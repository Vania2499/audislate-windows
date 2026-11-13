# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Regola `uno`: il «1» davanti a una parola prende «un», «una», «un'» solo dove il contesto è chiaro.

Chiaro: un sostantivo di genere noto (elenco corto: «un anno», «una volta», «un'ora»), una parola che non è un
sostantivo («1 su 4», «1 e 2») o nessuna parola («il numero 1.»). Altrimenti «uno», e la voce va in
`Rapporto.da_rivedere` (regola `uno_incerto`): non conosco il genere di un sostantivo qualunque.
"""
from __future__ import annotations

from ._base import Contesto, parola_dopo

_MASCHILI = {"anno", "giorno", "mese", "minuto", "secondo", "metro", "chilometro", "grammo", "chilo", "litro",
             "euro", "dollaro", "uomo", "libro", "momento", "punto", "passo", "caso", "tipo", "altro", "capitolo",
             "paragrafo", "centimetro", "millimetro", "chilogrammo", "secolo", "decennio", "milione", "miliardo",
             "studio", "esempio", "modo", "lato", "posto", "pezzo"}
_FEMMINILI = {"settimana", "volta", "persona", "donna", "cosa", "parte", "lira", "sterlina", "notte", "sera",
              "mattina", "stagione", "pagina", "riga", "frase", "parola", "lettera", "storia", "sezione", "figura",
              "tabella"}
_FEMMINILI_CON_VOCALE = {"ora", "idea", "ipotesi", "area"}  # «un'ora»
# Parole che seguono un «1» senza essere un sostantivo: «uno» è la lettura corretta, nessun dubbio.
_NON_SOSTANTIVI = {"e", "o", "ed", "su", "di", "a", "per", "in", "con", "da", "tra", "fra", "del", "dello", "della",
                   "dei", "degli", "delle", "nel", "nello", "nella", "nei", "sul", "sulla", "al", "alla", "allo",
                   "dal", "dalla", "ma", "se", "che", "come", "poi", "anche", "solo", "è", "era", "sono", "fu",
                   "più", "meno", "mi", "ti", "si", "lo", "la", "il", "non", "ne", "ci", "vi", "pure"}
_MESI = {"gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre",
         "novembre", "dicembre"}


def leggi_uno(testo: str, fine: int, ctx: Contesto) -> str:
    """La lettura del «1» che finisce alla posizione `fine`: «un», «una», «un'», «primo» o «uno»."""
    parola = parola_dopo(testo, fine)
    p = parola.lower()
    if not p or p in _NON_SOSTANTIVI:
        return ctx.registra("uno", "1", "uno")
    if p in _MESI:
        return ctx.registra("uno", "1", "primo")
    if p in _MASCHILI:
        return ctx.registra("uno", "1", "un")
    if p in _FEMMINILI_CON_VOCALE:
        return ctx.registra("uno", "1", "un'")
    if p in _FEMMINILI:
        return ctx.registra("uno", "1", "una")
    ctx.nota("uno_incerto", f"1 {parola}")
    return ctx.registra("uno_incerto", "1", "uno")
