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
