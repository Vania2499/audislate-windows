# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Passo 2 della valutazione delle altre lingue: trascrizione automatica degli audio A e B e confronto con il testo atteso.

Uso: python -I trascrivi.py <cartella_out_di_confronta> <cartella_modello_whisper> [modello]
Riferimento = testo B (numeri in lettere): è ciò che il motore dovrebbe dire. Le cifre eventuali nella trascrizione si
convertono con lo stesso convertitore, così Whisper che scrive «27» non è penalizzato. Misura se si capisce il numero,
NON se suona naturale; Whisper sbaglia a sua volta. Le abbreviazioni non hanno un riferimento affidabile.
"""
from __future__ import annotations

import csv
import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from convertitore import Registro, converti  # noqa: E402


def parole(t: str) -> list[str]:
    t = unicodedata.normalize("NFC", t.lower())
    t = re.sub(r"[-‐‑–—]", " ", t)
    t = re.sub(r"[^\w\s]", " ", t)
    return t.split()


def distanza(a: list[str], b: list[str]) -> int:
    prec = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prec[j] + 1, cur[j - 1] + 1, prec[j - 1] + (x != y)))
        prec = cur
    return prec[-1]


def main() -> None:
    out, radice = Path(sys.argv[1]), Path(sys.argv[2])
    nome = sys.argv[3] if len(sys.argv) > 3 else "base"
    from faster_whisper import WhisperModel

    modello = WhisperModel(nome, device="cpu", compute_type="int8", download_root=str(radice))
    righe = list(csv.DictReader(open(out / "risultati.tsv", encoding="utf-8"), delimiter="\t"))
    risultato = ["lingua\tid\tcategoria\tcambiato\terr_A\terr_B\tparole\ttrascr_A\ttrascr_B\triferimento"]
    for r in righe:
        rif = parole(r["B"])
        trascr, err = {}, {}
        for suff in ("A", "B"):
            if suff == "B" and r["cambiato"] == "no":
                trascr["B"], err["B"] = trascr["A"], err["A"]
                continue
            segmenti, _ = modello.transcribe(str(out / r["lingua"] / f"{r['id']}_{r['categoria']}_{suff}.wav"),
                                             language=r["lingua"], beam_size=5, temperature=0.0)
            t = " ".join(s.text.strip() for s in segmenti)
            t = converti(t, r["lingua"], Registro())  # cifre eventuali in lettere
            trascr[suff] = t
            err[suff] = distanza(rif, parole(t))
        risultato.append("\t".join([r["lingua"], r["id"], r["categoria"], r["cambiato"], str(err["A"]), str(err["B"]),
                                    str(len(rif)), trascr["A"], trascr["B"], r["B"]]))
    (out / "trascrizioni.tsv").write_text("\n".join(risultato) + "\n", encoding="utf-8")
    print("scritto trascrizioni.tsv:", len(righe), "righe")


if __name__ == "__main__":
    main()
