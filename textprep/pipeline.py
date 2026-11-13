# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Preparazione del testo: 2a quali capitoli leggere, pulizia di base e omoglifi, 2b rimozioni prudenti, 2c abbreviazioni, 2d numeri,
2e punteggiatura (anche punto mancante e titolo parlato), 2f spezzoni.

Le regole successive si aggiungono qui come passi separati.
Il capitolo originale non viene mai modificato.
"""
from __future__ import annotations

from extractors.modelli import Book, Chapter

from .base import in_paragrafi, normalizza_unicode
from .md import md_a_testo
from .abbreviazioni import espandi_abbreviazioni
from .modelli import Opzioni, PreparedBook, PreparedChapter, Rapporto
from .omoglifi import sostituisci_omoglifi
from .numeri import espandi_numeri
from .punteggiatura import normalizza_punteggiatura
from .rimozioni import rimuovi_prudente
from .spezzoni import spezza


def _decidi_se_leggere(c: Chapter, opzioni: Opzioni) -> tuple[bool, str]:
    if c.ordine in opzioni.sovrascrivi:
        scelta = opzioni.sovrascrivi[c.ordine]
        return scelta, "" if scelta else "Escluso per scelta"
    if not c.testo.strip():
        return False, "Capitolo senza testo"
    if c.tipo in opzioni.tipi_esclusi:
        return False, f"Capitolo di tipo «{c.tipo}»: non si legge"
    return True, ""


def _titolo_parlato(titolo: str, opzioni: Opzioni) -> str:
    """Il titolo come si legge: passa dagli stessi passi del testo (abbreviazioni, numeri, punteggiatura) e, essendo
    da solo, prende il punto finale se manca. I conteggi si scartano: non fanno parte dei conti del testo."""
    r = Rapporto()
    t = " ".join(normalizza_unicode(titolo, r).split())
    if not t:
        return ""
    d = opzioni.regole_disattive
    t = sostituisci_omoglifi([t], r, d)[0]
    parti = espandi_abbreviazioni([t], r, d)
    parti = espandi_numeri(parti, r, d, opzioni.romani_come)
    parti = normalizza_punteggiatura(parti, r, d, opzioni.parentesi_come)
    return " ".join(parti)


def prepara_capitolo(c: Chapter, opzioni: Opzioni | None = None) -> PreparedChapter:
    opzioni = opzioni or Opzioni()
    rapporto = Rapporto()
    letto, motivo = _decidi_se_leggere(c, opzioni)
    paragrafi: list[str] = []
    if letto:
        testo = normalizza_unicode(c.testo, rapporto)
        if c.origine.startswith("md:"):  # l'estrattore MD lascia il Markdown grezzo
            prima = testo
            testo = md_a_testo(testo, rapporto)
            rapporto.misura(prima, testo)
        paragrafi = sostituisci_omoglifi(in_paragrafi(testo, rapporto), rapporto, opzioni.regole_disattive)
        if not paragrafi:
            letto, motivo = False, "Capitolo senza testo"
        else:
            paragrafi = rimuovi_prudente(paragrafi, rapporto, opzioni.regole_disattive, c.titolo)
            if not paragrafi:
                letto, motivo = False, "Dopo le rimozioni non resta testo"
            else:
                paragrafi = espandi_abbreviazioni(paragrafi, rapporto, opzioni.regole_disattive)
                paragrafi = espandi_numeri(paragrafi, rapporto, opzioni.regole_disattive, opzioni.romani_come)
                paragrafi = normalizza_punteggiatura(paragrafi, rapporto, opzioni.regole_disattive, opzioni.parentesi_come)
    return PreparedChapter(
        titolo=c.titolo, ordine=c.ordine, origine=c.origine, tipo=c.tipo, incerto=c.incerto, letto=letto,
        motivo_esclusione=motivo, paragrafi=paragrafi, rapporto=rapporto, car_originali=len(c.testo),
        titolo_parlato=_titolo_parlato(c.titolo, opzioni) if letto else "",
        spezzoni=spezza(paragrafi, opzioni.limite_spezzone, opzioni.non_tagliare_dopo, rapporto) if letto else [],
    )


def prepara_libro(book: Book, opzioni: Opzioni | None = None) -> PreparedBook:
    opzioni = opzioni or Opzioni()
    capitoli = [prepara_capitolo(c, opzioni) for c in book.capitoli]
    avvisi = list(book.avvisi)
    esclusi = [c for c in capitoli if not c.letto]
    if esclusi:
        avvisi.append(f"Capitoli che non si leggono: {len(esclusi)} su {len(capitoli)}.")
    return PreparedBook(book.titolo, book.autore, book.lingua, capitoli, avvisi)
