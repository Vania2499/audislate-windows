# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Errori dei motori vocali. Messaggi sempre in italiano, brevi, mai con il testo del libro.

Regola di progetto: se un pezzo di testo non viene sintetizzato si solleva un errore chiaro. Mai un'altra voce, mai
silenzio al suo posto.
"""
from __future__ import annotations


class ErroreMotore(Exception):
    """Base di tutti gli errori dei motori."""


class ImpostazioneNonValida(ErroreMotore):
    """Una impostazione (thread, provider, voce) non è accettabile."""


class ModelloMancante(ErroreMotore):
    """Il modello non è stato scaricato (o è incompleto)."""

    def __init__(self, nome_modello: str):
        self.nome_modello = nome_modello
        super().__init__(f"Il modello «{nome_modello}» non è scaricato. Scaricalo prima di avviare la conversione.")


class ModelloCorrotto(ErroreMotore):
    """Il file scaricato non corrisponde allo SHA-256 atteso, oppure mancano file dopo l'estrazione."""

    def __init__(self, nome_modello: str, dettaglio: str):
        self.nome_modello = nome_modello
        super().__init__(f"Il modello «{nome_modello}» non è integro: {dettaglio}. Riscaricalo.")


class StrumentoCorrotto(ModelloCorrotto):
    """Come ModelloCorrotto, ma per uno strumento scaricato (per esempio FFmpeg): stesso significato, testo adatto."""

    def __init__(self, nome: str, dettaglio: str):
        ErroreMotore.__init__(self, f"Lo strumento «{nome}» non è integro: {dettaglio}. Riscaricalo.")
        self.nome_modello = nome


class CaricamentoFallito(ErroreMotore):
    """Il motore non si è caricato (configurazione non valida, memoria, file illeggibile)."""

    def __init__(self, nome_modello: str, motivo: str):
        self.nome_modello = nome_modello
        super().__init__(f"Non riesco a caricare «{nome_modello}»: {motivo}.")


class ErroreScarico(ErroreMotore):
    """Il download del modello non è riuscito (rete, spazio, server). I dati scaricati si conservano per riprendere."""


class ScaricoAnnullato(ErroreMotore):
    """L'utente ha annullato lo scarico. Il file parziale resta, così si può riprendere."""

    def __init__(self):
        super().__init__("Scarico annullato. Potrai riprenderlo da dove era arrivato.")


class SintesiAnnullata(ErroreMotore):
    """La sintesi di un capitolo è stata annullata dall'utente. Non resta nessun file parziale."""

    def __init__(self):
        super().__init__("Sintesi annullata.")


class CapitoloNonLetto(ErroreMotore):
    """Il capitolo non si legge ad alta voce (tipo escluso, senza testo)."""

    def __init__(self, motivo: str):
        self.motivo = motivo
        super().__init__(f"Questo capitolo non si legge ad alta voce: {motivo or 'senza testo'}.")


class ProviderNonDisponibile(ErroreMotore):
    """Il provider richiesto (per esempio la GPU) non è disponibile: non si passa in silenzio alla CPU."""

    def __init__(self, provider: str, dettaglio: str = ""):
        self.provider = provider
        extra = f" {dettaglio}" if dettaglio else ""
        super().__init__(f"Il provider «{provider}» non è disponibile su questo computer.{extra} "
                         "Scegli la CPU nelle impostazioni.")


class SintesiFallita(ErroreMotore):
    """Un pezzo di testo non è stato sintetizzato. Porta solo indice e lunghezza, mai il testo."""

    def __init__(self, motivo: str, indice: int | None = None, totale: int | None = None, caratteri: int | None = None):
        self.motivo, self.indice, self.totale, self.caratteri = motivo, indice, totale, caratteri
        dove = ""
        if indice is not None:
            dove = f" (spezzone {indice}" + (f" di {totale}" if totale is not None else "") + ")"
        quanti = f", {caratteri} caratteri" if caratteri is not None else ""
        super().__init__(f"Sintesi non riuscita{dove}{quanti}: {motivo}. Mi fermo senza cambiare voce.")
