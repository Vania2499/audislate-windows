# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 4d: stima del tempo restante e piano di «Converti i prossimi N capitoli».

La stima si basa sulla velocità MISURATA su questo computer: i secondi di lavoro per carattere sono la mediana degli
ultimi 20 spezzoni sintetizzati (almeno 40 caratteri ciascuno, quelli corti hanno un costo fisso che falserebbe il
conto). La mediana regge a uno spezzone anomalo (per esempio rallentato da una sospensione del computer) e la finestra
scorre: se si stacca il caricabatterie e i tempi raddoppiano, la stima si adegua dopo circa 20 spezzoni. Con meno di 5
spezzoni misurati la stima è «iniziale»: parte da valori misurati sul computer di sviluppo (vedi INIZIALE) e va dichiarata
«non ancora misurata su questo computer».

Non include il caricamento del modello (circa 2 s) né l'assemblaggio del capitolo; non prevede una sospensione del
computer né un cambio di alimentazione futuro.
"""
from __future__ import annotations

import math
import statistics
from dataclasses import dataclass

from engines.modelli import GOOGLE, KOKORO, PIPER, trova_voce

from . import energia, quote
from .db import Progetto, RigaCapitolo
from messaggi import t

from .errori import ImpostazioneProgettoNonValida

FINESTRA = 20  # spezzoni recenti da cui si misura la velocità
MIN_CARATTERI = 40  # sotto questa lunghezza uno spezzone non entra nella misura
MIN_CAMPIONI = 5  # spezzoni misurati per passare da «iniziale» a «misurata»

# Stima iniziale, ricalibrata nel passo 4e sul computer di sviluppo (CPU Intel i7-1165G7, 4 thread, a corrente): lavoro di
# sintesi misurato su un libro vero (6 capitoli, 16.068 caratteri, processo di conversione completo): Piper 68,4 s e Kokoro
# 578,0 s, cioè 0,0043 e 0,0360 s per carattere. Prima di questa prova le costanti venivano dalla Fase 3 (RTF 0,074 e 0,559
# per 0,05 e 0,0525 s di audio per carattere, un solo capitolo): sottostimavano di circa il 17-19%. Valgono per UN solo
# libro e UN solo computer: con un testo molto diverso o un'altra CPU possono sbagliare ancora. I secondi di audio per
# carattere (solo parlato) sono quelli osservati in Fase 3 e NON sono stati ricalibrati né verificati nel 4e.
INIZIALE = {PIPER: (0.0043, 0.05), KOKORO: (0.0360, 0.0525),
            # Google (9e-1): valori PROVVISORI, mai misurati (nessuna chiamata vera ancora): il lavoro è un ordine di
            # grandezza per la rete (una richiesta ogni spezzone), l'audio è quello di Piper (stessa lingua). La stima
            # «iniziale» lo dice già; dopo 5 spezzoni si passa alla misura vera.
            GOOGLE: (0.005, 0.05)}  # motore: (lavoro, audio) per carattere
FATTORE_BATTERIA = 2.0  # a batteria i tempi raddoppiano (misurato in Fase 2g, circa)

NESSUNA, INIZIALE_LIVELLO, MISURATA = "nessuna", "iniziale", "misurata"


@dataclass(frozen=True)
class Stima:
    livello: str  # nessuna (niente da fare), iniziale (non misurata su questo computer), misurata
    capitoli: int  # capitoli ancora da fare nel perimetro
    spezzoni: int
    caratteri: int
    secondi_lavoro: float  # tempo di lavoro restante
    secondi_audio: float  # audio che si otterrà, pause comprese
    campioni: int = 0  # spezzoni usati per la misura
    secondi_per_carattere: float | None = None
    a_batteria: bool = False  # solo per la stima iniziale: il fattore batteria è stato applicato


@dataclass(frozen=True)
class PianoConversione:
    capitoli: list[RigaCapitolo]  # i capitoli scelti, in ordine
    stima: Stima


def calcola_stima(progetto: Progetto, capitoli: list[int] | None = None, *, alimentazione: str | None = None) -> Stima:
    """Tempo e audio restanti per `capitoli` (o per tutti quelli ancora da fare)."""
    n_cap, spezzoni, caratteri, pausa = progetto.da_fare(capitoli)
    if spezzoni == 0:
        return Stima(NESSUNA, n_cap, 0, 0, 0.0, 0.0)
    campioni = progetto.velocita_recente(FINESTRA, MIN_CARATTERI)
    if len(campioni) >= MIN_CAMPIONI:
        lavoro = statistics.median(l / c for c, l, _ in campioni)
        audio = statistics.median(d / c for c, _, d in campioni)
        return Stima(MISURATA, n_cap, spezzoni, caratteri, caratteri * lavoro, caratteri * audio + pausa,
                     len(campioni), lavoro)
    lavoro, audio = INIZIALE[progetto.libro().motore]
    batteria = (alimentazione if alimentazione is not None else energia.alimentazione()) == energia.BATTERIA
    if batteria:
        lavoro *= FATTORE_BATTERIA
    return Stima(INIZIALE_LIVELLO, n_cap, spezzoni, caratteri, caratteri * lavoro, caratteri * audio + pausa,
                 len(campioni), lavoro, a_batteria=batteria)


@dataclass(frozen=True)
class EsitoQuota:
    """Confronto tra i caratteri da inviare a Google e la quota gratuita residua del mese (contatore locale)."""
    famiglia: str
    caratteri: int  # da inviare
    residuo: int  # caratteri gratuiti rimasti prima di questa conversione
    limite: int
    eccedenza: int  # caratteri oltre la soglia gratuita (0 se bastano)

    @property
    def basta(self) -> bool:
        return self.eccedenza == 0


def controlla_quota(caratteri: int, id_voce: str, uso: quote.UsoMese | None = None) -> EsitoQuota:
    """Quanti dei `caratteri` stanno nella quota gratuita della famiglia della voce Google. Di sola lettura: non conta e
    non blocca (oltre la soglia Google potrebbe addebitare: lo dice l'interfaccia). Voce non Google o famiglia non
    riconosciuta: ErroreQuota."""
    if isinstance(caratteri, bool) or not isinstance(caratteri, int) or caratteri < 0:
        raise ValueError("Il numero di caratteri non è valido.")
    if trova_voce(id_voce)[0].motore != GOOGLE:
        raise quote.ErroreQuota(t("quo_solo_google"))
    famiglia = quote.famiglia_da_voce(id_voce)
    uso = uso or quote.leggi_uso()
    residuo = uso.residuo(famiglia)
    return EsitoQuota(famiglia, caratteri, residuo, quote.LIMITI_GRATUITI[famiglia], max(0, caratteri - residuo))


def piano_prossimi(progetto: Progetto, n: int | None, *, alimentazione: str | None = None) -> PianoConversione:
    """Cosa si convertirebbe con «Converti i prossimi N capitoli» (N = None: tutti quelli rimasti) e quanto ci vuole.
    Di sola lettura: non cambia nulla."""
    ordini = scegli_prossimi(progetto, n)
    return PianoConversione([progetto.capitolo(o) for o in ordini], calcola_stima(progetto, ordini, alimentazione=alimentazione))


def scegli_prossimi(progetto: Progetto, n: int | None) -> list[int]:
    if n is not None and n < 1:
        raise ImpostazioneProgettoNonValida(t("sti_capitoli_minimo"))
    return progetto.prossimi(n if n is not None else 10 ** 9)


def formatta_durata(secondi: float) -> str:
    """Una durata in italiano, breve e arrotondata: «meno di un minuto», «circa 12 minuti», «circa 2 ore e 10 minuti»."""
    if secondi < 0 or math.isnan(secondi) or math.isinf(secondi):
        raise ValueError("La durata deve essere un numero non negativo.")
    if secondi < 60:
        return t("sti_meno_di_un_minuto")
    minuti = math.floor(secondi / 60 + 0.5)
    if minuti < 60:
        return t("sti_minuto") if minuti == 1 else t("sti_minuti", n=minuti)
    minuti = 5 * math.floor(minuti / 5 + 0.5)  # da un'ora in su basta al cinque minuti
    ore, resto = divmod(minuti, 60)
    if ore == 1:
        return t("sti_ora_e_minuti", resto=resto) if resto else t("sti_ora")
    return t("sti_ore_e_minuti", ore=ore, resto=resto) if resto else t("sti_ore", ore=ore)


def formatta_stima(s: Stima) -> str:
    """Il tempo di lavoro restante per l'utente; la stima iniziale lo dice. Vuota se non c'è niente da fare."""
    if s.livello == NESSUNA:
        return ""
    testo = formatta_durata(s.secondi_lavoro)
    if s.livello == INIZIALE_LIVELLO:
        testo += " (stima non ancora misurata su questo computer" + (", a batteria" if s.a_batteria else "") + ")"
    return testo
