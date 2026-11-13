# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 2g, punto 2: come Piper e Kokoro (eSpeak-ng) trattano i caratteri dubbi che compaiono nei libri reali.
Strumento di prova, non prodotto. Le frasi sono sintetiche (nessun testo di libri).

Uso (dal .venv del progetto, dalla cartella del progetto):
    .venv\\Scripts\\python.exe -I fase2g\\caratteri.py piper|kokoro [--voce sara|nicola] [--ripetizioni 3] [--a-secco]

Per ogni carattere: una frase con il carattere e la stessa frase di controllo (lettera base o senza il segno).
Misure: durata per carattere non spazio (normale 0,043-0,055 s/car con Piper; sopra 0,07 il motore spella il segno),
rapporto con il controllo, avvisi del motore (stderr). Mediana su più ripetizioni (Piper non è ripetibile).
La durata rivela lo spelling, NON dice se la pronuncia è giusta: per quello servono le coppie WAV da ascoltare.
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RADICE))
sys.path.insert(0, str(RADICE / "fase0"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np  # noqa: E402

from ascolto import VOCI_KOKORO, Motore  # noqa: E402  (stesso motore delle prove di ascolto)
from bench_tts import write_wav  # noqa: E402

USCITA = Path(__file__).resolve().parent
CIRILLICA = "о"  # «о» cirillica, uguale alla «o» latina a vista

# (id, descrizione, frase con il carattere, frase di controllo)
CASI = [
    ("u_dieresi", "ü (nomi tedeschi)", "Il signor Müller arrivò da Zürich con la moglie.",
     "Il signor Muller arrivò da Zurich con la moglie."),
    ("o_dieresi", "ö", "Il signor Schönberg suonava ogni sera in salotto.",
     "Il signor Schonberg suonava ogni sera in salotto."),
    ("e_dieresi", "ë", "Il cane si chiamava Chloë e dormiva sul divano.",
     "Il cane si chiamava Chloe e dormiva sul divano."),
    ("c_cediglia", "ç", "Il suo comportamento era una façade di cortesia.",
     "Il suo comportamento era una facade di cortesia."),
    ("eszett", "ß", "Abitava in una casa di Hauptstraße vicino alla stazione.",
     "Abitava in una casa di Hauptstrasse vicino alla stazione."),
    ("o_acuta", "ó", "Il poeta Różewicz scrisse quella poesia nel quaranta.",
     "Il poeta Rozewicz scrisse quella poesia nel quaranta."),
    ("punto_elenco", "• a inizio paragrafo", "• Prima voce dell'elenco, con un breve commento.",
     "Prima voce dell'elenco, con un breve commento."),
    ("o_cirillica", "о cirillica dentro una parola italiana", f"Il vecchio sped{CIRILLICA} la lettera domani mattina.",
     "Il vecchio spedo la lettera domani mattina."),
    ("virgoletta_alta", "‘ apertura singola", "Disse ‘basta’ e uscì dalla stanza senza voltarsi.",
     "Disse 'basta' e uscì dalla stanza senza voltarsi."),
]


def non_spazi(s: str) -> int:
    return sum(1 for c in s if not c.isspace())


class CatturaStderr:
    """Cattura lo stderr del livello C (i messaggi di sherpa-onnx/eSpeak-ng non passano da sys.stderr)."""

    def __enter__(self):
        sys.stderr.flush()
        self.file = tempfile.TemporaryFile(mode="w+b")
        self.vecchio = os.dup(2)
        os.dup2(self.file.fileno(), 2)
        return self

    def __exit__(self, *exc):
        os.dup2(self.vecchio, 2)
        os.close(self.vecchio)
        self.file.seek(0)
        self.testo = self.file.read().decode("utf-8", errors="replace")
        self.file.close()

    def righe(self) -> list[str]:
        return [r.strip() for r in self.testo.splitlines() if r.strip()]


def sintetizza_misurando(motore: Motore, testo: str, ripetizioni: int):
    durate, avvisi, ultimo = [], [], None
    for _ in range(ripetizioni):
        with CatturaStderr() as cat:
            x = motore.sintetizza(testo, 1, 1)
        durate.append(len(x) / motore.sr)
        avvisi += cat.righe()
        ultimo = x
    return durate, sorted(set(avvisi)), ultimo


def main():
    sys.stdout.reconfigure(encoding="utf-8")  # il terminale di Windows è cp1252: non stampa ż ö ë
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("motore", choices=["piper", "kokoro"])
    ap.add_argument("--voce", choices=sorted(VOCI_KOKORO), default="sara")
    ap.add_argument("--ripetizioni", type=int, default=3)
    ap.add_argument("--a-secco", action="store_true", help="mostra le frasi senza generare audio")
    a = ap.parse_args()

    if a.a_secco:
        for id_, desc, con, senza in CASI:
            print(f"{id_}: {desc}\n   con:      {con}\n   controllo: {senza}")
        return

    etichetta = a.motore if a.motore == "piper" else f"{a.motore}_{a.voce}"
    risultati = {"motore": a.motore, "voce": "paola" if a.motore == "piper" else a.voce,
                 "ripetizioni": a.ripetizioni, "casi": []}
    motore = Motore(a.motore, a.voce)
    for id_, desc, con, senza in CASI:
        riga = {"id": id_, "descrizione": desc}
        for nome, testo in (("con", con), ("controllo", senza)):
            durate, avvisi, audio = sintetizza_misurando(motore, testo, a.ripetizioni)
            mediana = statistics.median(durate)
            riga[nome] = {"testo": testo, "caratteri_non_spazio": non_spazi(testo),
                          "durate_s": [round(d, 2) for d in durate], "mediana_s": round(mediana, 2),
                          "s_per_car": round(mediana / non_spazi(testo), 4), "avvisi": avvisi}
            percorso = USCITA / "wav" / "caratteri" / etichetta / f"{id_}__{nome}.wav"
            percorso.parent.mkdir(parents=True, exist_ok=True)
            write_wav(percorso, audio, motore.sr)
        riga["rapporto_con_su_controllo"] = round(riga["con"]["mediana_s"] / riga["controllo"]["mediana_s"], 3)
        risultati["casi"].append(riga)
        print(f"{id_:16} con {riga['con']['s_per_car']:.4f} s/car, controllo {riga['controllo']['s_per_car']:.4f} s/car, "
              f"rapporto {riga['rapporto_con_su_controllo']:.3f}, avvisi {len(riga['con']['avvisi'])}", flush=True)
    (USCITA / "risultati").mkdir(parents=True, exist_ok=True)
    (USCITA / "risultati" / f"caratteri_{etichetta}.json").write_text(
        json.dumps(risultati, indent=2, ensure_ascii=False), encoding="utf-8")
    print("Fatto.")


if __name__ == "__main__":
    main()
