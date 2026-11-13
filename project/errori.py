# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Errori del pacchetto project: sempre in italiano e mai con testo del libro (solo numeri e nomi di stato)."""
from __future__ import annotations


class ErroreProgetto(Exception):
    """Base degli errori di project."""


class ProgettoNonTrovato(ErroreProgetto):
    def __init__(self):
        super().__init__("Il progetto non esiste: non c'è il file di stato.")


class ProgettoCorrotto(ErroreProgetto):
    def __init__(self, dettaglio: str):
        super().__init__(f"Il file di stato del progetto non è leggibile ({dettaglio}).")


class VersioneNonSupportata(ErroreProgetto):
    def __init__(self, trovata: int, supportata: int):
        super().__init__(f"Il progetto è stato creato da una versione più nuova dell'app (formato {trovata}, "
                         f"questa legge fino al {supportata}). Aggiorna l'app.")


class ProgettoGiaEsistente(ErroreProgetto):
    def __init__(self):
        super().__init__("In questa cartella c'è già un progetto.")


class ImpostazioneProgettoNonValida(ErroreProgetto):
    pass


class CapitoloSconosciuto(ErroreProgetto):
    def __init__(self, ordine: int):
        super().__init__(f"Il capitolo {ordine} non esiste in questo progetto.")


class StatoNonValido(ErroreProgetto):
    """Un'operazione non è permessa nello stato attuale (per esempio completare un capitolo con spezzoni mancanti)."""


class LavoroGiaAttivo(ErroreProgetto):
    def __init__(self):
        super().__init__("C'è già una conversione in corso per questo libro.")


class NienteDaConvertire(ErroreProgetto):
    def __init__(self):
        super().__init__("Non ci sono capitoli da convertire: sono già tutti fatti o esclusi.")


class CompressioneObsoleta(ErroreProgetto):
    """Un file compresso già fatto non corrisponde più a audio, opzioni, tag o copertina (o non c'è più). Non si rifà da
    solo: il chiamante lo segnala all'utente e, se conferma, richiama con `rifai`. `obsoleti` è una lista di
    project.db.Obsoleto (capitolo, formato, motivo)."""

    def __init__(self, obsoleti: list):
        self.obsoleti = list(obsoleti)
        n = len(self.obsoleti)
        super().__init__("C'è 1 file compresso da rifare: conferma per rifarlo." if n == 1
                         else f"Ci sono {n} file compressi da rifare: conferma per rifarli.")


class LibroIncompleto(ErroreProgetto):
    """Il M4B si crea solo a libro finito: tutti i capitoli letti devono essere completati."""

    def __init__(self, mancanti: list[int], letti: int):
        self.mancanti = list(mancanti)
        if not letti:
            super().__init__("Non ci sono capitoli letti: il M4B non si può creare.")
        else:
            ordini = ", ".join(str(o) for o in self.mancanti[:10]) + ("…" if len(self.mancanti) > 10 else "")
            super().__init__(f"Mancano {len(self.mancanti)} capitoli da completare ({ordini}): il M4B si crea a libro finito.")


class EsportazioneNonValida(ErroreProgetto):
    """L'esportazione non si può fare (nessun capitolo, destinazione occupata o non scrivibile, spazio insufficiente...)."""


class EsportazioneIncompleta(ErroreProgetto):
    """Mancano capitoli da esportare: non si salta niente in silenzio."""

    def __init__(self, mancanti: list[int], totale: int):
        self.mancanti = list(mancanti)
        self.totale = totale
        ordini = ", ".join(str(o) for o in self.mancanti[:10]) + ("…" if len(self.mancanti) > 10 else "")
        super().__init__(f"Mancano {len(self.mancanti)} capitoli su {totale} ({ordini}): convertili e comprimili prima di "
                         "esportare, oppure esporta solo quelli pronti.")


class ImportazioneNonValida(ErroreProgetto):
    """La sorgente da importare non è valida o non è sicura (messaggi senza testo del libro né percorsi)."""


class EsportazioneAnnullata(ErroreProgetto):
    def __init__(self):
        super().__init__("Esportazione annullata: nessun file è stato creato.")


class ImportazioneAnnullata(ErroreProgetto):
    def __init__(self):
        super().__init__("Importazione annullata: nessun libro è stato creato.")
