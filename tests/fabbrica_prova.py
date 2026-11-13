# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fabbrica del motore di prova per i test del processo di conversione (`--fabbrica fabbrica_prova:crea`).

Gira DENTRO il processo vero, quindi si comanda con variabili d'ambiente:
- AUDISLATE_PROVA_CARTELLA: cartella di lavoro dei test (obbligatoria); ogni chiamata del motore aggiunge una riga
  «pid indice» a `chiamate.txt` lì dentro, così i test contano le sintesi anche fra processi diversi;
- AUDISLATE_PROVA_ATTESA_S: secondi di attesa per ogni spezzone (per avere il tempo di dare i comandi);
- AUDISLATE_PROVA_BLOCCA_SU: indice (0-based, nel processo) dello spezzone su cui il motore si blocca per sempre;
- AUDISLATE_PROVA_FALLISCI_SU: indice dello spezzone su cui il motore fallisce, con un errore che contiene il testo;
- AUDISLATE_PROVA_ERRORE_CREAZIONE: la creazione del motore fallisce con un messaggio che contiene un testo riservato.
"""
import os
import time
from pathlib import Path

from motore_finto import MotoreFinto, crea_cartella_modello

SEGRETO_CREAZIONE = "TESTO-RISERVATO-DELLA-CREAZIONE"


def _intero(nome):
    valore = os.environ.get(nome)
    return int(valore) if valore else None


class MotoreProva(MotoreFinto):
    def _sintetizza(self, testo, voce):
        indice = len(self.chiamate)  # la base lo incrementa dentro super()._sintetizza
        with open(Path(os.environ["AUDISLATE_PROVA_CARTELLA"]) / "chiamate.txt", "a", encoding="utf-8") as f:
            f.write(f"{os.getpid()} {indice}\n")
        attesa = float(os.environ.get("AUDISLATE_PROVA_ATTESA_S", "0"))
        if attesa:
            time.sleep(attesa)
        if _intero("AUDISLATE_PROVA_BLOCCA_SU") == indice:
            time.sleep(3600)
        if _intero("AUDISLATE_PROVA_FALLISCI_SU") == indice:
            raise RuntimeError(f"guasto con il testo del libro: {testo}")
        return super()._sintetizza(testo, voce)


def crea(libro, cartella_modelli):
    if os.environ.get("AUDISLATE_PROVA_ERRORE_CREAZIONE"):
        raise RuntimeError(f"non posso creare il motore: {SEGRETO_CREAZIONE}")
    cartella = crea_cartella_modello(Path(os.environ["AUDISLATE_PROVA_CARTELLA"]) / "modello")
    return MotoreProva(cartella)
