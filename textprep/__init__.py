"""Fase 2: preparazione del testo per la sintesi vocale (italiano)."""
from .modelli import Opzioni, PreparedBook, PreparedChapter, Rapporto, Rimozione, Spezzone, TIPI_ESCLUSI
from .pipeline import prepara_capitolo, prepara_libro

__all__ = [
    "Opzioni", "PreparedBook", "PreparedChapter", "Rapporto", "Rimozione", "Spezzone", "TIPI_ESCLUSI", "prepara_capitolo",
    "prepara_libro",
]
