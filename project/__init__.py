# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 4: coda e stato del libro (SQLite), processo di elaborazione separato, pausa e ripresa."""
from .db import (Configurazione, Progetto, RigaCapitolo, RigaLavoro, RigaLibro, RigaSpezzone, cartella_progetti,
                 percorso_capitolo, percorso_spezzone)
from .stima import PianoConversione, Stima, calcola_stima, formatta_durata, formatta_stima, piano_prossimi
from .controllore import Conversione, lavoratore_vivo, prepara_ripresa
from .compressione import (EsitoCapitolo, EsitoM4b, OpzioniCompressione, OpzioniM4b, RiepilogoLibro, comprimi_capitolo,
                           comprimi_libro, crea_m4b_libro, da_rifare, prepara_copertina)
from .condivisione import EsitoEsportazione, esporta_cartella, esporta_m4b, esporta_zip, nome_zip, leggi_testo_capitolo
from .errori import (CapitoloSconosciuto, CompressioneObsoleta, EsportazioneAnnullata, EsportazioneIncompleta, EsportazioneNonValida,
                     LibroIncompleto, ErroreProgetto, ImpostazioneProgettoNonValida, LavoroGiaAttivo,
                     NienteDaConvertire, ProgettoCorrotto, ProgettoGiaEsistente, ProgettoNonTrovato, StatoNonValido, VersioneNonSupportata)

__all__ = [
    "Configurazione", "Progetto", "RigaCapitolo", "RigaLavoro", "RigaLibro", "RigaSpezzone", "cartella_progetti",
    "percorso_capitolo", "percorso_spezzone", "CapitoloSconosciuto", "ErroreProgetto", "ImpostazioneProgettoNonValida",
    "LavoroGiaAttivo", "ProgettoCorrotto", "ProgettoGiaEsistente", "ProgettoNonTrovato", "StatoNonValido",
    "VersioneNonSupportata", "Conversione", "lavoratore_vivo", "prepara_ripresa", "NienteDaConvertire", "PianoConversione",
    "EsitoCapitolo", "EsitoM4b", "OpzioniCompressione", "OpzioniM4b", "RiepilogoLibro", "comprimi_capitolo", "comprimi_libro",
    "crea_m4b_libro", "da_rifare", "prepara_copertina", "CompressioneObsoleta", "LibroIncompleto",
    "EsitoEsportazione", "esporta_cartella", "esporta_m4b", "esporta_zip", "nome_zip", "leggi_testo_capitolo", "EsportazioneAnnullata",
    "EsportazioneIncompleta", "EsportazioneNonValida",
    "Stima", "calcola_stima", "formatta_durata", "formatta_stima", "piano_prossimi",
]
