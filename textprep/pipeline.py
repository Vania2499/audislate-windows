# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Preparazione del testo: 2a quali capitoli leggere, pulizia di base e omoglifi, 2b rimozioni prudenti, 2c abbreviazioni, 2d numeri,
2e punteggiatura (anche punto mancante e titolo parlato), 2f spezzoni.

Le regole successive si aggiungono qui come passi separati.
Il capitolo originale non viene mai modificato.
"""
from __future__ import annotations

from extractors.modelli import Book, Chapter
from messaggi import t

from .base import in_paragrafi, normalizza_unicode
from .md import md_a_testo
from .abbreviazioni import espandi_abbreviazioni
from .lingue import PacchettoLingua, carica_incorporato
from .lingue.abbreviazioni import espandi_abbreviazioni_lingua
from .lingue.numeri import espandi_numeri_lingua
from .modelli import Opzioni, PreparedBook, PreparedChapter, Rapporto
from .omoglifi import sostituisci_omoglifi
from .numeri import espandi_numeri
from .punteggiatura import normalizza_punteggiatura
from .rimozioni import rimuovi_prudente
from .spezzoni import spezza


def _decidi_se_leggere(c: Chapter, opzioni: Opzioni) -> tuple[bool, str]:
    if c.ordine in opzioni.sovrascrivi:
        scelta = opzioni.sovrascrivi[c.ordine]
        return scelta, "" if scelta else t("testo_escluso_per_scelta")
    if not c.testo.strip():
        return False, t("extr_m_senza_testo")
    if c.tipo in opzioni.tipi_esclusi:
        return False, t("testo_tipo_non_letto", tipo=c.tipo)
    return True, ""


def _pacchetto(opzioni: Opzioni) -> PacchettoLingua | None:
    """Il pacchetto lingua per le opzioni; None per l'italiano (passi italiani). Lingua senza pacchetto: PacchettoLinguaError."""
    return None if opzioni.lingua == "it" else carica_incorporato(opzioni.lingua)


def _abbreviazioni_e_numeri(paragrafi: list[str], rapporto: Rapporto, opzioni: Opzioni,
                            pacchetto: PacchettoLingua | None) -> list[str]:
    """Abbreviazioni e numeri nella lingua delle opzioni. `romani_come` vale solo per l'italiano."""
    d = opzioni.regole_disattive
    if pacchetto is None:
        paragrafi = espandi_abbreviazioni(paragrafi, rapporto, d)
        return espandi_numeri(paragrafi, rapporto, d, opzioni.romani_come)
    paragrafi = espandi_abbreviazioni_lingua(paragrafi, pacchetto, rapporto, d)
    return espandi_numeri_lingua(paragrafi, pacchetto, rapporto, d)


def _titolo_parlato(titolo: str, opzioni: Opzioni, pacchetto: PacchettoLingua | None = None) -> str:
    """Il titolo come si legge: passa dagli stessi passi del testo (abbreviazioni, numeri, punteggiatura) e, essendo
    da solo, prende il punto finale se manca. I conteggi si scartano: non fanno parte dei conti del testo."""
    r = Rapporto()
    testo = " ".join(normalizza_unicode(titolo, r).split())
    if not testo:
        return ""
    d = opzioni.regole_disattive
    testo = sostituisci_omoglifi([testo], r, d)[0]
    parti = _abbreviazioni_e_numeri([testo], r, opzioni, pacchetto)
    parti = normalizza_punteggiatura(parti, r, d, opzioni.parentesi_come)
    return " ".join(parti)


def titolo_parlato(titolo: str, opzioni: Opzioni | None = None) -> str:
    """Il titolo come si legge, nella lingua delle opzioni (per un titolo cambiato dall'utente dopo la preparazione)."""
    opzioni = opzioni or Opzioni()
    return _titolo_parlato(titolo, opzioni, _pacchetto(opzioni))


def prepara_capitolo(c: Chapter, opzioni: Opzioni | None = None) -> PreparedChapter:
    opzioni = opzioni or Opzioni()
    pacchetto = _pacchetto(opzioni)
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
            letto, motivo = False, t("extr_m_senza_testo")
        else:
            paragrafi = rimuovi_prudente(paragrafi, rapporto, opzioni.regole_disattive, c.titolo)
            if not paragrafi:
                letto, motivo = False, t("testo_dopo_rimozioni")
            else:
                paragrafi = _abbreviazioni_e_numeri(paragrafi, rapporto, opzioni, pacchetto)
                paragrafi = normalizza_punteggiatura(paragrafi, rapporto, opzioni.regole_disattive, opzioni.parentesi_come)
    return PreparedChapter(
        titolo=c.titolo, ordine=c.ordine, origine=c.origine, tipo=c.tipo, incerto=c.incerto, letto=letto,
        motivo_esclusione=motivo, paragrafi=paragrafi, rapporto=rapporto, car_originali=len(c.testo),
        titolo_parlato=_titolo_parlato(c.titolo, opzioni, pacchetto) if letto else "",
        spezzoni=spezza(paragrafi, opzioni.limite_spezzone, opzioni.non_tagliare_dopo, rapporto) if letto else [],
    )


def prepara_libro(book: Book, opzioni: Opzioni | None = None) -> PreparedBook:
    opzioni = opzioni or Opzioni()
    _pacchetto(opzioni)  # lingua senza pacchetto: errore subito, anche se il libro non ha capitoli
    capitoli = [prepara_capitolo(c, opzioni) for c in book.capitoli]
    avvisi = list(book.avvisi)
    esclusi = [c for c in capitoli if not c.letto]
    if esclusi:
        avvisi.append(t("testo_capitoli_non_letti", n=len(esclusi), totale=len(capitoli)))
    return PreparedBook(book.titolo, book.autore, book.lingua, capitoli, avvisi)
