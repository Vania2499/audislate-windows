# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Punto di ingresso di Audislate per Windows."""
import sys


def main(argv: list[str]) -> int:
    # Il processo di conversione è lo stesso exe con `--lavoratore`: si smista prima di caricare Qt.
    if len(argv) > 1 and argv[1] == "--lavoratore":
        from project.lavoratore import principale
        return principale(argv[2:])
    from project.registro import configura_registro, registro
    configura_registro()
    registro().info("Avvio dell'applicazione")
    from engines.scarico import rimuovi_modelli_superati
    registro().info("Modelli superati rimossi: %d", rimuovi_modelli_superati())
    from gui import esegui
    codice = esegui(argv)
    registro().info("Chiusura dell'applicazione (codice %s)", codice)
    return codice


if __name__ == "__main__":
    sys.exit(main(sys.argv))
