# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Passo 2a, omoglifi: lettere cirilliche identiche a vista a una latina dentro una parola latina.

Perché: Piper e Kokoro (eSpeak-ng) spellano le lettere cirilliche (prova di fase2g/caratteri.py: una «о» cirillica
allunga la frase di 1,1 s con Piper e 0,4 s con Kokoro). In un libro italiano compaiono per errori di scansione o di
conversione («С» cirillica attaccata a lettere latine).

Regola `omoglifi` (disattivabile con `Opzioni.regole_disattive`):
- una parola che ha lettere latine e cirilliche, tutte le cirilliche con un omoglifo latino (о а е р с х у і e le
  maiuscole А В Е К М Н О Р С Т Х І), diventa latina: 1 carattere per 1 (nessun conto di caratteri cambia);
- una parola mista con una cirillica senza omoglifo (per esempio «ж») resta com'è, ed è una nota in `da_rivedere`;
- una lettera cirillica isolata (parola di 1 carattere) resta com'è, ed è una nota: potrebbe essere un «o» italiano
  scritto male, ma non si indovina; i motori la spellano;
- una parola tutta cirillica di 2+ lettere (testo russo vero) non si tocca e non fa nota.
Nel rapporto: `omoglifi_sostituiti` (lettere), `omoglifi_miste_lasciate`, `omoglifi_isolati_lasciati`.
I testi delle note non si stampano nei log.
"""
from __future__ import annotations

import re

from .modelli import Nota, Rapporto

REGOLA = "omoglifi"

_OMOGLIFI = {
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "х": "x", "у": "y", "і": "i",
    "А": "A", "В": "B", "Е": "E", "К": "K", "М": "M", "Н": "H", "О": "O", "Р": "P", "С": "C", "Т": "T", "Х": "X",
    "І": "I",
}
_CIRILLICO = re.compile("[Ѐ-ӿ]")
_LATINO = re.compile("[A-Za-zÀ-ɏḀ-ỿ]")
_PAROLA = re.compile(r"\w+")


def _sistema_parola(m: re.Match, indice: int, rapporto: Rapporto) -> str:
    parola = m.group()
    cirilliche = _CIRILLICO.findall(parola)
    if not cirilliche:
        return parola
    if not _LATINO.search(parola):
        if len(parola) == 1:  # lettera isolata: si lascia, ma resta visibile
            rapporto.conta("omoglifi_isolati_lasciati")
            rapporto.da_rivedere.append(Nota(REGOLA, indice, parola))
        return parola  # parola tutta cirillica (testo russo): non si tocca
    if all(c in _OMOGLIFI for c in cirilliche):
        rapporto.conta("omoglifi_sostituiti", len(cirilliche))
        return "".join(_OMOGLIFI.get(c, c) for c in parola)
    rapporto.conta("omoglifi_miste_lasciate")
    rapporto.da_rivedere.append(Nota(REGOLA, indice, parola))
    return parola


def sostituisci_omoglifi(paragrafi: list[str], rapporto: Rapporto, disattive: frozenset[str] = frozenset()) -> list[str]:
    if REGOLA in disattive:
        return paragrafi
    return [_PAROLA.sub(lambda m, i=i: _sistema_parola(m, i, rapporto), p) if _CIRILLICO.search(p) else p
            for i, p in enumerate(paragrafi)]
