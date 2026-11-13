# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Passo 2f: spezzoni. Il testo preparato (paragrafi) si divide in pezzi da dare al motore vocale, uno alla volta.

Principi:
- Mai attraverso un confine di paragrafo: dopo l'ultimo spezzone di un paragrafo c'è una pausa più lunga
  (`Spezzone.fine_paragrafo`).
- Si divide in frasi (dopo . ! ? … più eventuali chiusure » ” ) ], se segue una maiuscola, una cifra o un'apertura)
  e si impacchettano frasi intere fino al limite (`Opzioni.limite_spezzone`, predefinito 300 caratteri: da
  verificare per motore, vedi CLAUDE.md).
- Una frase più lunga del limite si taglia su uno spazio, nell'ordine di preferenza: dopo «;» o «:» o dopo un « – »
  (il trattino chiude il pezzo che precede, come è risultato meglio all'ascolto), poi dopo la virgola, infine su un qualunque spazio; sempre l'ultimo taglio possibile entro il limite e, se c'è, non
  più vicino all'inizio di un terzo del limite (per non fare pezzi minuscoli). Una parola più lunga del limite resta
  intera (spezzone oltre il limite, contato).
- Non si perde e non si aggiunge nessun carattere: unendo gli spezzoni di un paragrafo con uno spazio si ritrova il
  paragrafo.
- Dopo un'iniziale («K.») e dopo le abbreviazioni dell'elenco `non_tagliare_dopo` (vuoto per ora, da riempire con i
  casi che si troveranno) la frase non finisce.
Nel rapporto: `spz_spezzoni`, `spz_frasi_lunghe`, `spz_taglio_forte`, `spz_taglio_virgola`, `spz_taglio_spazio`,
`spz_oltre_limite`.
"""
from __future__ import annotations

import re

from .modelli import Rapporto, Spezzone

LIMITE_MINIMO = 20

_FINE_FRASE = re.compile(r'([.!?…]+["»”)\]]*)\s+(?=[«“"(\[–—\-\s]*[A-ZÀ-ÖØ-Þ0-9])')
_INIZIALE = re.compile(r"^\(?[A-ZÀ-ÖØ-Þ]\.$")
_ULTIMA_PAROLA = re.compile(r"(\S+)$")


def _frasi(testo: str, non_tagliare_dopo: frozenset[str]) -> list[str]:
    frasi: list[str] = []
    inizio = 0
    for m in _FINE_FRASE.finditer(testo):
        parola = _ULTIMA_PAROLA.search(testo[:m.end(1)])
        parola = parola.group(1) if parola else ""
        if _INIZIALE.match(parola) or parola.lower() in non_tagliare_dopo:
            continue
        frasi.append(testo[inizio:m.end(1)].strip())
        inizio = m.end(1)
    frasi.append(testo[inizio:].strip())
    return [f for f in frasi if f]


def _classe_del_taglio(frase: str, i: int) -> str:
    """Classe del taglio sullo spazio in posizione i: forte (dopo ; : o dopo un « – » isolato), virgola, spazio."""
    if frase[i - 1] in ";:" or (frase[i - 1] == "–" and frase[i - 2:i - 1] == " "):
        return "forte"
    if frase[i - 1] == ",":
        return "virgola"
    return "spazio"


def _miglior_taglio(frase: str, limite: int) -> tuple[str, int] | None:
    spazi = [i for i in range(1, min(limite, len(frase) - 1) + 1) if frase[i] == " "]
    classi = {i: _classe_del_taglio(frase, i) for i in spazi}
    for minimo in (max(1, limite // 3), 1):
        for classe in ("forte", "virgola", "spazio"):
            candidati = [i for i in spazi if classi[i] == classe and i >= minimo]
            if candidati:
                return classe, max(candidati)
    return None


def _taglia_frase(frase: str, limite: int, rapporto: Rapporto) -> list[str]:
    pezzi: list[str] = []
    while len(frase) > limite:
        taglio = _miglior_taglio(frase, limite)
        if taglio is not None:
            classe, i = taglio
            rapporto.conta({"forte": "spz_taglio_forte", "virgola": "spz_taglio_virgola",
                            "spazio": "spz_taglio_spazio"}[classe])
        else:  # nessuno spazio entro il limite: la parola resta intera, si taglia al primo spazio dopo
            i = frase.find(" ")
            if i == -1:
                break
            rapporto.conta("spz_taglio_spazio")
        pezzi.append(frase[:i].rstrip())
        frase = frase[i + 1:].lstrip()
    pezzi.append(frase)
    return pezzi


def _spezza_paragrafo(testo: str, limite: int, non_tagliare_dopo: frozenset[str], rapporto: Rapporto) -> list[str]:
    unita: list[str] = []
    for frase in _frasi(testo, non_tagliare_dopo):
        if len(frase) > limite:
            rapporto.conta("spz_frasi_lunghe")
            unita += _taglia_frase(frase, limite, rapporto)
        else:
            unita.append(frase)
    spezzoni: list[str] = []
    corrente = ""
    for u in unita:
        if corrente and len(corrente) + 1 + len(u) <= limite:
            corrente += " " + u
        else:
            if corrente:
                spezzoni.append(corrente)
            corrente = u
    if corrente:
        spezzoni.append(corrente)
    return spezzoni


def spezza(paragrafi: list[str], limite: int = 300, non_tagliare_dopo: frozenset[str] = frozenset(),
           rapporto: Rapporto | None = None) -> list[Spezzone]:
    if limite < LIMITE_MINIMO:
        raise ValueError(f"limite_spezzone deve essere almeno {LIMITE_MINIMO} caratteri, non {limite}")
    rapporto = rapporto if rapporto is not None else Rapporto()
    non_tagliare_dopo = frozenset(a.lower() for a in non_tagliare_dopo)
    out: list[Spezzone] = []
    for i, p in enumerate(paragrafi):
        pezzi = _spezza_paragrafo(" ".join(p.split()), limite, non_tagliare_dopo, rapporto)
        for j, t in enumerate(pezzi):
            out.append(Spezzone(t, i, j == len(pezzi) - 1))
            if len(t) > limite:
                rapporto.conta("spz_oltre_limite")
    rapporto.conta("spz_spezzoni", len(out))
    return out
