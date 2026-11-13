# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 4c-2: blocco esclusivo del sistema operativo su un file del progetto (solo libreria standard, solo Windows).

Dice se un processo di conversione è vivo senza dipendere dal battito (che ritarda dopo una sospensione del computer) né
dal numero del processo (che Windows può riusare): il blocco vale finché il processo è vivo e si libera da solo quando
muore, per qualunque ragione. `msvcrt.locking` blocca un byte del file; un secondo tentativo, anche dallo stesso
processo con un altro handle, fallisce.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

if sys.platform == "win32":
    import msvcrt
else:  # pragma: no cover - l'app è per Windows
    msvcrt = None

NOME_FILE = "lavoratore.lock"


class BloccoOccupato(Exception):
    pass


class Blocco:
    def __init__(self, percorso: str | Path):
        self.percorso = Path(percorso)
        self._fd: int | None = None

    @property
    def preso(self) -> bool:
        return self._fd is not None

    def prendi(self) -> bool:
        """Prova a prendere il blocco senza aspettare. True se è nostro."""
        if msvcrt is None:
            raise NotImplementedError("Il blocco dei processi è disponibile solo su Windows.")
        if self._fd is not None:
            return True
        fd = os.open(self.percorso, os.O_RDWR | os.O_CREAT)
        try:
            if os.fstat(fd).st_size == 0:
                os.write(fd, b"x")  # il byte da bloccare deve esistere
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        except OSError:
            os.close(fd)
            return False
        self._fd = fd
        return True

    def rilascia(self) -> None:
        if self._fd is None:
            return
        try:
            os.lseek(self._fd, 0, os.SEEK_SET)
            msvcrt.locking(self._fd, msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
        finally:
            os.close(self._fd)
            self._fd = None

    def __enter__(self) -> "Blocco":
        if not self.prendi():
            raise BloccoOccupato()
        return self

    def __exit__(self, *exc) -> None:
        self.rilascia()


def occupato(percorso: str | Path) -> bool:
    """Un altro processo (o un altro oggetto Blocco) tiene il blocco."""
    b = Blocco(percorso)
    if b.prendi():
        b.rilascia()
        return False
    return True
