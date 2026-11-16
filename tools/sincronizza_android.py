# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Copia nell'app Android i pacchetti lingua e i vettori di prova (Fase A2).

Uso:  .venv\Scripts\python.exe tools/sincronizza_android.py <cartella-del-progetto-android> [--controlla]
Prima rigenera i vettori con tools/genera_vettori_lingue.py. Con --controlla non copia: elenca i file diversi (esce con 1).
Pacchetti: textprep/lingue/dati/*.json -> app/src/main/assets/lingue/;  vettori: tests/vettori/*.json -> app/src/test/resources/vettori/.
"""
from __future__ import annotations

import sys
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
COPIE = (("textprep/lingue/dati", "app/src/main/assets/lingue"), ("tests/vettori", "app/src/test/resources/vettori"))


def _lf(p: Path) -> bytes:
    return p.read_bytes().replace(b"\r\n", b"\n")


def main(argv: list[str]) -> int:
    args = [a for a in argv if not a.startswith("--")]
    if len(args) != 1:
        print(__doc__)
        return 2
    android = Path(args[0])
    if not (android / "app").is_dir():
        print("La cartella indicata non sembra il progetto Android (manca «app»).")
        return 2
    controlla = "--controlla" in argv
    diversi = 0
    for da, a in COPIE:
        for sorgente in sorted((RADICE / da).glob("*.json")):
            destinazione = android / a / sorgente.name
            if destinazione.is_file() and _lf(destinazione) == _lf(sorgente):
                continue
            diversi += 1
            print(f"{'DIVERSO' if controlla else 'copiato'}: {a}/{sorgente.name}")
            if not controlla:
                destinazione.parent.mkdir(parents=True, exist_ok=True)
                destinazione.write_bytes(_lf(sorgente))
    if not diversi:
        print("Tutto allineato.")
    return 1 if (controlla and diversi) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
