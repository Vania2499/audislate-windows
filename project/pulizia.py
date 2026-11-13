# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 4c: pulizia dopo un annullamento. Sta a parte perché la usano sia il processo di conversione (annullamento
cooperativo) sia il controllore (annullamento con processo terminato) e perché è sicura da ripetere."""
from __future__ import annotations

from .db import STATI_LAVORO_ATTIVI, Progetto
from .sintesi import pulisci_temporanei


def pulisci_dopo_annullamento(progetto: Progetto, id_lavoro: int) -> list[int]:
    """Azzera i capitoli del lavoro rimasti a metà (spezzoni e file cancellati, tornano da fare), cancella i
    `.parziale` e porta il lavoro ad «annullato» se era ancora attivo. I capitoli completati restano. Si può
    ripetere senza danni. Restituisce gli ordini dei capitoli azzerati."""
    lavoro = progetto.lavoro(id_lavoro)
    azzerati = []
    for ordine in lavoro.capitoli:
        if progetto.capitolo(ordine).stato == "in_corso":
            progetto.azzera_capitolo(ordine)
            azzerati.append(ordine)
        pulisci_temporanei(progetto, ordine)
    if lavoro.stato in STATI_LAVORO_ATTIVI:
        progetto.aggiorna_lavoro(id_lavoro, "annullato")
    return azzerati
