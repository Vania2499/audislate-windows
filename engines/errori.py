# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Errori dei motori vocali. Messaggi sempre in italiano, brevi, mai con il testo del libro.

Regola di progetto: se un pezzo di testo non viene sintetizzato si solleva un errore chiaro. Mai un'altra voce, mai
silenzio al suo posto.
"""
from __future__ import annotations

from messaggi import t


class ErroreMotore(Exception):
    """Base di tutti gli errori dei motori."""


class ImpostazioneNonValida(ErroreMotore):
    """Una impostazione (thread, provider, voce) non è accettabile."""


class ModelloMancante(ErroreMotore):
    """Il modello non è stato scaricato (o è incompleto)."""

    def __init__(self, nome_modello: str):
        self.nome_modello = nome_modello
        super().__init__(t("modello_mancante", nome=nome_modello))


class ModelloCorrotto(ErroreMotore):
    """Il file scaricato non corrisponde allo SHA-256 atteso, oppure mancano file dopo l'estrazione."""

    def __init__(self, nome_modello: str, dettaglio: str):
        self.nome_modello = nome_modello
        super().__init__(t("modello_corrotto", nome=nome_modello, dettaglio=dettaglio))


class StrumentoCorrotto(ModelloCorrotto):
    """Come ModelloCorrotto, ma per uno strumento scaricato (per esempio FFmpeg): stesso significato, testo adatto."""

    def __init__(self, nome: str, dettaglio: str):
        ErroreMotore.__init__(self, t("strumento_corrotto", nome=nome, dettaglio=dettaglio))
        self.nome_modello = nome


class CaricamentoFallito(ErroreMotore):
    """Il motore non si è caricato (configurazione non valida, memoria, file illeggibile)."""

    def __init__(self, nome_modello: str, motivo: str):
        self.nome_modello = nome_modello
        super().__init__(t("caricamento_fallito", nome=nome_modello, motivo=motivo))


class ErroreScarico(ErroreMotore):
    """Il download del modello non è riuscito (rete, spazio, server). I dati scaricati si conservano per riprendere."""


class ScaricoAnnullato(ErroreMotore):
    """L'utente ha annullato lo scarico. Il file parziale resta, così si può riprendere."""

    def __init__(self):
        super().__init__(t("scarico_annullato"))


class SintesiAnnullata(ErroreMotore):
    """La sintesi di un capitolo è stata annullata dall'utente. Non resta nessun file parziale."""

    def __init__(self):
        super().__init__(t("sintesi_annullata"))


class CapitoloNonLetto(ErroreMotore):
    """Il capitolo non si legge ad alta voce (tipo escluso, senza testo)."""

    def __init__(self, motivo: str):
        self.motivo = motivo
        super().__init__(t("capitolo_non_letto", motivo=motivo or t("capitolo_senza_testo")))


class ProviderNonDisponibile(ErroreMotore):
    """Il provider richiesto (per esempio la GPU) non è disponibile: non si passa in silenzio alla CPU."""

    def __init__(self, provider: str, dettaglio: str = ""):
        self.provider = provider
        extra = f" {dettaglio}" if dettaglio else ""
        super().__init__(t("provider_non_disponibile", provider=provider, extra=extra))


class SintesiFallita(ErroreMotore):
    """Un pezzo di testo non è stato sintetizzato. Porta solo indice e lunghezza, mai il testo."""

    def __init__(self, motivo: str, indice: int | None = None, totale: int | None = None, caratteri: int | None = None):
        self.motivo, self.indice, self.totale, self.caratteri = motivo, indice, totale, caratteri
        dove = ""
        if indice is not None:
            dove = t("sintesi_dove", indice=indice) if totale is None else t("sintesi_dove_di", indice=indice, totale=totale)
        quanti = t("sintesi_caratteri", n=caratteri) if caratteri is not None else ""
        super().__init__(t("sintesi_fallita", dove=dove, quanti=quanti, motivo=motivo))
