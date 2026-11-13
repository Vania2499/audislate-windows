# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 9a (Google Cloud TTS): contatore mensile dei caratteri inviati a Google, per famiglia di voci. Senza Qt.

Google non dice quanto resta: è un contatore LOCALE, come nell'app Android (che però salva in un suo file: qui il file è
indipendente, perché telefono e PC contano ciascuno per conto suo). File: <radice dati>\\quote_google.json, una riga per
mese («yyyy-MM»). Si somma solo dopo una sintesi riuscita (`aggiungi_caratteri`).

Le soglie gratuite sono quelle del codice Android (GoogleTtsRepository.kt): DA VERIFICARE con il listino di Google.
Una voce di famiglia non riconosciuta alza un errore (non si indovina). Un file rovinato alza un errore: non si azzera
in silenzio il conteggio. Errori in italiano, mai con testo del libro né chiavi."""
from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from percorsi import radice_dati

from .errori import ErroreProgetto

NOME_FILE = "quote_google.json"

NEURAL = "neural"  # Neural2, WaveNet, Journey, Polyglot (come nell'Android)
CHIRP = "chirp"
STANDARD = "standard"
STUDIO = "studio"
FAMIGLIE = (NEURAL, CHIRP, STANDARD, STUDIO)

# Soglie gratuite mensili, in caratteri (dal codice Android; da verificare con Google).
LIMITI_GRATUITI = {NEURAL: 1_000_000, CHIRP: 1_000_000, STANDARD: 4_000_000, STUDIO: 100_000}


class ErroreQuota(ErroreProgetto):
    """Errore del contatore delle quote (voce non riconosciuta, file non leggibile, valore non valido)."""


def percorso_quote() -> Path:
    return radice_dati() / NOME_FILE


def mese_corrente(oggi: date | None = None) -> str:
    return (oggi or date.today()).strftime("%Y-%m")


def famiglia_da_voce(nome_voce: str) -> str:
    """Famiglia della quota dal nome della voce (es. «it-IT-Neural2-A»). Voce non riconosciuta: errore."""
    if not isinstance(nome_voce, str) or not nome_voce.strip():
        raise ErroreQuota("Manca il nome della voce Google: non so a quale quota contare i caratteri.")
    n = nome_voce.lower()
    if "chirp" in n:
        return CHIRP
    if "studio" in n:
        return STUDIO
    if "standard" in n:
        return STANDARD
    if any(s in n for s in ("neural", "wavenet", "journey", "polyglot")):
        return NEURAL
    raise ErroreQuota("Non riconosco la famiglia di questa voce Google: non posso contare i caratteri nella quota.")


@dataclass(frozen=True)
class UsoMese:
    """Caratteri usati in un mese, per famiglia."""
    mese: str
    usati: dict  # famiglia -> caratteri (tutte le famiglie presenti)

    def usati_famiglia(self, famiglia: str) -> int:
        _controlla_famiglia(famiglia)
        return self.usati.get(famiglia, 0)

    def residuo(self, famiglia: str) -> int:
        """Caratteri gratuiti rimasti (mai sotto zero)."""
        return max(0, LIMITI_GRATUITI[famiglia] - self.usati_famiglia(famiglia))

    def frazione_usata(self, famiglia: str) -> float:
        """Da 0 a 1 (oltre la soglia resta 1), per la barra."""
        return min(1.0, self.usati_famiglia(famiglia) / LIMITI_GRATUITI[famiglia])

    @property
    def totale(self) -> int:
        return sum(self.usati.values())


def _controlla_famiglia(famiglia: str) -> None:
    if famiglia not in FAMIGLIE:
        raise ErroreQuota("Famiglia di voci non valida.")


def _leggi_tutto(percorso: Path) -> dict:
    """{mese: {famiglia: caratteri}}. Senza file: vuoto. File rovinato o con valori non validi: errore."""
    if not percorso.exists():
        return {}
    try:
        dati = json.loads(percorso.read_text(encoding="utf-8"))
        mesi = dati["mesi"]
        if not isinstance(mesi, dict):
            raise ValueError
        for mese, righe in mesi.items():
            if not isinstance(righe, dict):
                raise ValueError
            for famiglia, n in righe.items():
                if famiglia not in FAMIGLIE or isinstance(n, bool) or not isinstance(n, int) or n < 0:
                    raise ValueError
        return mesi
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise ErroreQuota("Il file delle quote Google non è leggibile: non lo cancello e non conto altri caratteri. "
                          "Controllalo o eliminalo tu per ripartire da zero.") from e


def _scrivi_tutto(mesi: dict, percorso: Path) -> None:
    """Scrittura atomica (file temporaneo e sostituzione)."""
    try:
        percorso.parent.mkdir(parents=True, exist_ok=True)
        fd, nome = tempfile.mkstemp(dir=percorso.parent, prefix=".quote_", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump({"mesi": mesi}, f, indent=2, ensure_ascii=False)
            os.replace(nome, percorso)
        except BaseException:
            Path(nome).unlink(missing_ok=True)
            raise
    except OSError as e:
        raise ErroreQuota("Non riesco a salvare il conteggio delle quote Google.") from e


def leggi_uso(mese: str | None = None, percorso: str | Path | None = None) -> UsoMese:
    """Uso del mese (predefinito: quello corrente); un mese senza riga vale zero per tutte le famiglie."""
    percorso = Path(percorso) if percorso else percorso_quote()
    mese = mese or mese_corrente()
    righe = _leggi_tutto(percorso).get(mese, {})
    return UsoMese(mese, {f: righe.get(f, 0) for f in FAMIGLIE})


def aggiungi_caratteri(famiglia: str, caratteri: int, mese: str | None = None,
                       percorso: str | Path | None = None) -> UsoMese:
    """Somma i caratteri inviati (da chiamare solo dopo una sintesi riuscita) e salva. Ritorna l'uso aggiornato."""
    _controlla_famiglia(famiglia)
    if isinstance(caratteri, bool) or not isinstance(caratteri, int) or caratteri < 0:
        raise ErroreQuota("Il numero di caratteri da contare non è valido.")
    percorso = Path(percorso) if percorso else percorso_quote()
    mese = mese or mese_corrente()
    mesi = _leggi_tutto(percorso)
    riga = dict(mesi.get(mese, {}))
    riga[famiglia] = riga.get(famiglia, 0) + caratteri
    mesi[mese] = riga
    _scrivi_tutto(mesi, percorso)
    return UsoMese(mese, {f: riga.get(f, 0) for f in FAMIGLIE})
