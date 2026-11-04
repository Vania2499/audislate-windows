"""Dati della preparazione del testo (Fase 2)."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

# Tipi di capitolo che non si sintetizzano di default (restano nel libro, con il motivo).
TIPI_ESCLUSI = frozenset({"indice", "copertina", "frontespizio", "note"})


def non_spazi(s: str) -> int:
    return sum(1 for c in s if not c.isspace())


@dataclass
class Rapporto:
    """Cosa è stato fatto al testo di un capitolo. Solo conteggi: il testo del libro non finisce nei rapporti."""
    contatori: Counter = field(default_factory=Counter)
    car_tolti: int = 0  # caratteri non spazio rimossi o fusi (per quadrare i conti con il testo originale)
    car_aggiunti: int = 0  # caratteri non spazio aggiunti (per esempio legature sciolte)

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


@dataclass
class Opzioni:
    tipi_esclusi: frozenset[str] = TIPI_ESCLUSI
    # Scelta capitolo per capitolo (chiave: `ordine` del capitolo): True = leggi, False = non leggere.
    sovrascrivi: dict[int, bool] = field(default_factory=dict)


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
