# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Dati della preparazione del testo (Fase 2)."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

# Tipi di capitolo che non si sintetizzano di default (restano nel libro, con il motivo).
TIPI_ESCLUSI = frozenset({"indice", "copertina", "frontespizio", "note"})


def non_spazi(s: str) -> int:
    return sum(1 for c in s if not c.isspace())


@dataclass
class Rimozione:
    """Un pezzo di testo tolto da una regola. Si conserva per poterlo rivedere o ripristinare."""
    regola: str
    paragrafo: int  # indice nel testo prima della rimozione
    testo: str


@dataclass
class Nota:
    """Una conversione incerta da rivedere (per esempio una cifra letta cifra per cifra, un «uno» di genere
    ignoto). `testo` è il pezzo originale: non va stampato nei log."""
    regola: str
    paragrafo: int  # indice nel testo del passo in cui compare
    testo: str


@dataclass
class Rapporto:
    """Cosa è stato fatto al testo di un capitolo. I contatori sono solo numeri; i testi tolti sono in `rimossi`
    e le conversioni incerte in `da_rivedere` (da non stampare nei log)."""
    contatori: Counter = field(default_factory=Counter)
    car_tolti: int = 0  # caratteri non spazio rimossi o fusi (per quadrare i conti con il testo originale)
    car_aggiunti: int = 0  # caratteri non spazio aggiunti (per esempio legature sciolte)
    rimossi: list[Rimozione] = field(default_factory=list)
    da_rivedere: list[Nota] = field(default_factory=list)

    def conta(self, regola: str, n: int = 1) -> None:
        if n:
            self.contatori[regola] += n

    def misura(self, prima: str, dopo: str) -> None:
        """Registra la differenza di caratteri non spazio tra due versioni del testo."""
        d = non_spazi(dopo) - non_spazi(prima)
        if d < 0:
            self.car_tolti -= d
        else:
            self.car_aggiunti += d

    def somma(self, altro: "Rapporto") -> None:
        self.contatori.update(altro.contatori)
        self.car_tolti += altro.car_tolti
        self.car_aggiunti += altro.car_aggiunti
        self.rimossi += altro.rimossi
        self.da_rivedere += altro.da_rivedere


@dataclass
class Opzioni:
    tipi_esclusi: frozenset[str] = TIPI_ESCLUSI
    # Regole da non applicare (nomi in textprep.rimozioni.REGOLE, abbreviazioni.GRUPPI, numeri.REGOLE, "omoglifi").
    regole_disattive: frozenset[str] = frozenset()
    # Numeri romani di capitolo, parte, libro, secolo...: "ordinale" («capitolo quattordicesimo») o "cardinale"
    # («capitolo quattordici»). Predefinito ordinale come l'app Android; da decidere all'ascolto.
    romani_come: str = "ordinale"
    # Parentesi tonde brevi (incisi): "trattini" («a (b) c» → «a – b – c», predefinito: scelto all'ascolto con Piper e
    # Kokoro Sara), "virgole" («a, b, c») o "lascia" (non cambia nulla). Vedi textprep.punteggiatura.
    parentesi_come: str = "trattini"
    # Lunghezza massima di uno spezzone (pezzo di testo dato al motore vocale), in caratteri. Da verificare per motore.
    limite_spezzone: int = 300
    # Abbreviazioni (minuscole, con il punto, per esempio "trad.") dopo le quali una frase non finisce. Per ora vuoto.
    non_tagliare_dopo: frozenset[str] = frozenset()
    # Scelta capitolo per capitolo (chiave: `ordine` del capitolo): True = leggi, False = non leggere.
    sovrascrivi: dict[int, bool] = field(default_factory=dict)
    # Lingua del testo (quella della voce scelta): "it" usa i passi italiani di sempre; le altre lingue usano il pacchetto
    # incorporato (abbreviazioni, romani, numeri). Senza pacchetto: errore, mai le regole italiane al suo posto.
    lingua: str = "it"


@dataclass
class Spezzone:
    """Un pezzo di testo da dare al motore vocale. Non attraversa mai un confine di paragrafo."""
    testo: str
    paragrafo: int  # indice in PreparedChapter.paragrafi
    fine_paragrafo: bool  # ultimo spezzone del paragrafo: dopo c'è una pausa più lunga


@dataclass
class PreparedChapter:
    titolo: str
    ordine: int
    origine: str
    tipo: str
    incerto: bool
    letto: bool  # False: non va sintetizzato (tipo escluso o senza testo)
    motivo_esclusione: str
    paragrafi: list[str]
    rapporto: Rapporto
    car_originali: int  # lunghezza del testo originale, in caratteri
    # Il titolo come si legge ad alta voce (numeri in lettere, punto finale): vuoto se il capitolo non si legge.
    # `titolo` resta quello originale.
    titolo_parlato: str = ""
    spezzoni: list[Spezzone] = field(default_factory=list)  # il testo diviso in pezzi per il motore (passo 2f)

    @property
    def testo(self) -> str:
        return "\n\n".join(self.paragrafi)


@dataclass
class PreparedBook:
    titolo: str
    autore: str
    lingua: str
    capitoli: list[PreparedChapter]
    avvisi: list[str] = field(default_factory=list)

    @property
    def rapporto(self) -> Rapporto:
        tot = Rapporto()
        for c in self.capitoli:
            tot.somma(c.rapporto)
        return tot
