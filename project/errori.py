# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Errori del pacchetto project: sempre in italiano e mai con testo del libro (solo numeri e nomi di stato)."""
from __future__ import annotations

from messaggi import t


_NOMI_STATO = {
    "da_fare": "prj_nome_da_fare", "in_corso": "prj_nome_in_corso", "completato": "prj_nome_completato", "errore": "prj_nome_errore",
    "escluso": "prj_nome_escluso", "in_attesa": "prj_nome_in_attesa", "in_pausa": "prj_nome_in_pausa", "annullato": "prj_nome_annullato",
    "interrotto": "prj_nome_interrotto",
}


def nome_stato(stato: str) -> str:
    """Il nome di uno stato (di capitolo o di conversione) nella lingua attiva, per i messaggi."""
    return t(_NOMI_STATO[stato])


class ErroreProgetto(Exception):
    """Base degli errori di project."""


class ProgettoNonTrovato(ErroreProgetto):
    def __init__(self):
        super().__init__(t("prj_non_trovato"))


class ProgettoCorrotto(ErroreProgetto):
    def __init__(self, dettaglio: str):
        super().__init__(t("prj_corrotto", dettaglio=dettaglio))


class VersioneNonSupportata(ErroreProgetto):
    def __init__(self, trovata: int, supportata: int):
        super().__init__(t("prj_versione_nuova", trovata=trovata, supportata=supportata))


class ProgettoGiaEsistente(ErroreProgetto):
    def __init__(self):
        super().__init__(t("prj_gia_esistente"))


class ImpostazioneProgettoNonValida(ErroreProgetto):
    pass


class CapitoloSconosciuto(ErroreProgetto):
    def __init__(self, ordine: int):
        super().__init__(t("prj_capitolo_sconosciuto", ordine=ordine))


class StatoNonValido(ErroreProgetto):
    """Un'operazione non è permessa nello stato attuale (per esempio completare un capitolo con spezzoni mancanti)."""


class LavoroGiaAttivo(ErroreProgetto):
    def __init__(self):
        super().__init__(t("prj_lavoro_attivo"))


class NienteDaConvertire(ErroreProgetto):
    def __init__(self):
        super().__init__(t("prj_niente_da_convertire"))


class CompressioneObsoleta(ErroreProgetto):
    """Un file compresso già fatto non corrisponde più a audio, opzioni, tag o copertina (o non c'è più). Non si rifà da
    solo: il chiamante lo segnala all'utente e, se conferma, richiama con `rifai`. `obsoleti` è una lista di
    project.db.Obsoleto (capitolo, formato, motivo)."""

    def __init__(self, obsoleti: list):
        self.obsoleti = list(obsoleti)
        n = len(self.obsoleti)
        super().__init__(t("prj_obsoleto_uno") if n == 1 else t("prj_obsoleti_molti", n=n))


class LibroIncompleto(ErroreProgetto):
    """Il M4B si crea solo a libro finito: tutti i capitoli letti devono essere completati."""

    def __init__(self, mancanti: list[int], letti: int):
        self.mancanti = list(mancanti)
        if not letti:
            super().__init__(t("prj_m4b_nessun_letto"))
        else:
            ordini = ", ".join(str(o) for o in self.mancanti[:10]) + ("…" if len(self.mancanti) > 10 else "")
            super().__init__(t("prj_m4b_mancanti", n=len(self.mancanti), ordini=ordini))


class EsportazioneNonValida(ErroreProgetto):
    """L'esportazione non si può fare (nessun capitolo, destinazione occupata o non scrivibile, spazio insufficiente...)."""


class EsportazioneIncompleta(ErroreProgetto):
    """Mancano capitoli da esportare: non si salta niente in silenzio."""

    def __init__(self, mancanti: list[int], totale: int):
        self.mancanti = list(mancanti)
        self.totale = totale
        ordini = ", ".join(str(o) for o in self.mancanti[:10]) + ("…" if len(self.mancanti) > 10 else "")
        super().__init__(t("prj_export_incompleta", n=len(self.mancanti), totale=totale, ordini=ordini))


class ImportazioneNonValida(ErroreProgetto):
    """La sorgente da importare non è valida o non è sicura (messaggi senza testo del libro né percorsi)."""


class EsportazioneAnnullata(ErroreProgetto):
    def __init__(self):
        super().__init__(t("prj_export_annullata"))


class ImportazioneAnnullata(ErroreProgetto):
    def __init__(self):
        super().__init__(t("prj_import_annullata"))
