# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 2g: prove di ascolto delle varianti del testo preparato. Strumento di prova, non prodotto.

Uso (dal .venv del progetto, dalla cartella del progetto):
    .venv\\Scripts\\python.exe -I fase2g\\ascolto.py piper|kokoro [--voce sara|nicola] [--solo p1,p3,...]
        [--passo-reale FILE --capitolo N --paragrafi A-B] [--a-secco]

Ogni coppia (o terna) di varianti produce clip WAV brevi in fase2g/wav/<motore>/, con i tempi in
fase2g/risultati/. Le frasi di prova sono scritte qui sotto; il passo reale si indica da riga di comando (file,
ordine del capitolo, intervallo di paragrafi del testo già preparato) e il suo testo non si stampa mai.

Piper: Paola float32, noise_scale 0,5, noise_scale_w 0,6, 2 thread (scelta di Fase 0). Kokoro: Sara (o Nicola),
4 thread. CPU, senza debug. Se uno spezzone non viene sintetizzato il programma si ferma con un errore chiaro
(mai un'altra voce).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import dataclass
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RADICE))
sys.path.insert(0, str(RADICE / "fase0"))

import numpy as np  # noqa: E402
import sherpa_onnx as so  # noqa: E402

from bench_tts import PeakMemory, write_wav  # noqa: E402  (fase0, solo lettura)
from extractor import extract  # noqa: E402
from extractors.modelli import Chapter  # noqa: E402
from textprep import Opzioni, Spezzone, prepara_capitolo, prepara_libro  # noqa: E402
from textprep.spezzoni import spezza  # noqa: E402

MODELLI = RADICE / "fase0" / "modelli"
USCITA = RADICE / "fase2g"
PAUSA_SPEZZONE = 0.25  # secondi di silenzio tra due spezzoni dello stesso paragrafo
PAUSA_PARAGRAFO = 0.70  # secondi dopo la fine di un paragrafo (valori scelti, non misurati: li decide l'ascolto)
VOCI_KOKORO = {"sara": 35, "nicola": 36}


# ---------- varianti ----------

@dataclass
class Coppia:
    id: str
    descrizione: str
    varianti: dict[str, list[Spezzone]]
    reale: bool = False  # il testo viene da un libro: non si stampa


def prepara(testo: str, titolo: str = "Prova", **opzioni):
    return prepara_capitolo(Chapter(titolo=titolo, testo=testo, ordine=1, origine="txt"), Opzioni(**opzioni))


def sposta_trattino(spezzoni: list[Spezzone]) -> list[Spezzone]:
    """Variante del taglio: un trattino a inizio spezzone passa in fondo a quello prima (stesso paragrafo)."""
    out = [Spezzone(s.testo, s.paragrafo, s.fine_paragrafo) for s in spezzoni]
    for i in range(1, len(out)):
        if out[i].testo.startswith("– ") and out[i - 1].paragrafo == out[i].paragrafo:
            out[i - 1].testo += " –"
            out[i].testo = out[i].testo[2:]
    return out


def coppie_sintetiche() -> list[Coppia]:
    out = []

    p = prepara("Non so, forse hai ragione... ma non ne sono sicuro. Aspettò un momento, poi disse piano: "
                "«Vedremo... domani.» E tacque...")
    out.append(Coppia("p1_puntini", "puntini: un solo carattere «…» contro tre punti «...»", {
        "un_carattere": p.spezzoni,
        "tre_punti": spezza([x.replace("…", "...") for x in p.paragrafi]),
    }))

    testo = ("Il vecchio gatto (quello nero del vicino) dormiva sul muro. "
             "La casa (che era molto antica) aveva un grande giardino, e nessuno ci andava da anni.")
    out.append(Coppia("p2_parentesi", "parentesi: lasciate, come virgole, come trattini", {
        come: prepara(testo, parentesi_come=come).spezzoni for come in ("lascia", "virgole", "trattini")
    }))

    p = prepara("«Dove vai?» chiese la donna. «A casa» rispose lui, «ma tornerò presto».")
    out.append(Coppia("p3_virgolette", "virgolette: «Ciao» contro « Ciao » (spazi dentro)", {
        "senza_spazi": p.spezzoni,
        "con_spazi": spezza([x.replace("«", "« ").replace("»", " »") for x in p.paragrafi]),
    }))

    p = prepara("Il treno – lo sapevano tutti – arrivava sempre in ritardo. "
                "La stazione – piccola e fredda – era quasi vuota.")
    out.append(Coppia("p4_incisi", "incisi: trattino «–» contro virgole", {
        "trattino": p.spezzoni,
        "virgole": spezza([x.replace(" – ", ", ") for x in p.paragrafi]),
    }))

    testo = "Nel capitolo XIV il narratore ricorda il secolo XIX e il regno di Carlo V."
    out.append(Coppia("p5_romani", "numeri romani: ordinali contro cardinali", {
        come: prepara(testo, romani_come=come).spezzoni for come in ("ordinale", "cardinale")
    }))

    p = prepara("Era una mattina di novembre e pioveva da giorni.", titolo="Capitolo XIV")
    out.append(Coppia("p6_titolo", "titolo letto: con il punto finale contro senza", {
        "con_punto": spezza([p.titolo_parlato] + p.paragrafi),
        "senza_punto": spezza([p.titolo_parlato.rstrip(".")] + p.paragrafi),
    }))

    p = prepara("Quella sera il vecchio maestro uscì di casa senza dire una parola a nessuno – nemmeno alla moglie "
                "che lo aspettava da ore – e camminò fino al fiume.", limite_spezzone=100)
    out.append(Coppia("p7_taglio_trattino", "taglio vicino a «–»: il trattino apre il pezzo dopo contro chiude il pezzo prima", {
        "trattino_apre": p.spezzoni,
        "trattino_chiude": sposta_trattino(p.spezzoni),
    }))
    return out


def coppia_limiti(file: str, capitolo: int, paragrafi: str) -> Coppia:
    a, b = (int(x) for x in paragrafi.split("-"))
    libro = prepara_libro(extract(file))
    cap = next((c for c in libro.capitoli if c.ordine == capitolo and c.letto), None)
    if cap is None or b >= len(cap.paragrafi):
        raise SystemExit(f"Capitolo {capitolo} non trovato o paragrafi {paragrafi} fuori dal capitolo.")
    par = cap.paragrafi[a:b + 1]
    return Coppia("p8_limiti", f"passo reale (capitolo {capitolo}, paragrafi {paragrafi}, {sum(map(len, par))} caratteri): "
                  "limite degli spezzoni 200, 300, 400",
                  {f"limite_{n}": spezza(par, n) for n in (200, 300, 400)}, reale=True)


# ---------- motori ----------

class Motore:
    def __init__(self, nome: str, voce: str):
        self.nome, self.voce = nome, voce
        if nome == "piper":
            d = MODELLI / "piper_fp32" / "vits-piper-it_IT-paola-medium"
            vits = so.OfflineTtsVitsModelConfig(model=str(next(d.glob("*.onnx"))), tokens=str(d / "tokens.txt"),
                                                data_dir=str(d / "espeak-ng-data"),
                                                noise_scale=0.5, noise_scale_w=0.6, length_scale=1.0)
            mc = so.OfflineTtsModelConfig(vits=vits, num_threads=2, debug=False, provider="cpu")
            self.sid = 0
        else:
            d = MODELLI / "kokoro" / "kokoro-multi-lang-v1_0"
            kokoro = so.OfflineTtsKokoroModelConfig(
                model=str(d / "model.onnx"), voices=str(d / "voices.bin"), tokens=str(d / "tokens.txt"),
                data_dir=str(d / "espeak-ng-data"), dict_dir=str(d / "dict"),
                lexicon=f"{d / 'lexicon-us-en.txt'},{d / 'lexicon-zh.txt'}", lang="it")
            mc = so.OfflineTtsModelConfig(kokoro=kokoro, num_threads=4, debug=False, provider="cpu")
            self.sid = VOCI_KOKORO[voce]
        cfg = so.OfflineTtsConfig(model=mc)
        if not cfg.validate():
            raise SystemExit("Configurazione del motore non valida.")
        self.tts = so.OfflineTts(cfg)
        self.sr = self.tts.sample_rate

    def sintetizza(self, testo: str, indice: int, totale: int) -> np.ndarray:
        a = self.tts.generate(testo, sid=self.sid, speed=1.0)
        if len(a.samples) == 0 and any(c.isalnum() for c in testo):
            raise RuntimeError(f"Spezzone {indice}/{totale} ({len(testo)} caratteri) non sintetizzato: mi fermo.")
        return np.asarray(a.samples, dtype=np.float32)


def genera_clip(motore: Motore, spezzoni: list[Spezzone], percorso: Path) -> dict:
    sr = motore.sr
    parti, parlato = [], 0
    t0 = time.perf_counter()
    for i, s in enumerate(spezzoni, 1):
        x = motore.sintetizza(s.testo, i, len(spezzoni))
        parlato += len(x)
        parti.append(x)
        if i < len(spezzoni):
            parti.append(np.zeros(int(sr * (PAUSA_PARAGRAFO if s.fine_paragrafo else PAUSA_SPEZZONE)), dtype=np.float32))
    sintesi = time.perf_counter() - t0
    totale = np.concatenate(parti)
    percorso.parent.mkdir(parents=True, exist_ok=True)
    write_wav(percorso, totale, sr)
    return {"spezzoni": len(spezzoni), "caratteri": sum(len(s.testo) for s in spezzoni),
            "sintesi_s": round(sintesi, 1), "parlato_s": round(parlato / sr, 1), "audio_s": round(len(totale) / sr, 1),
            "rtf": round(sintesi / (parlato / sr), 3) if parlato else None, "file": percorso.name}


# ---------- programma ----------

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("motore", choices=["piper", "kokoro"])
    ap.add_argument("--voce", choices=sorted(VOCI_KOKORO), default="sara")
    ap.add_argument("--solo", help="id delle coppie da fare, separati da virgola (per esempio p1,p3)")
    ap.add_argument("--passo-reale", help="file del libro da cui prendere il passo")
    ap.add_argument("--capitolo", type=int, help="ordine del capitolo del passo reale")
    ap.add_argument("--paragrafi", help="intervallo di paragrafi del testo già preparato, per esempio 24-31")
    ap.add_argument("--a-secco", action="store_true", help="mostra gli spezzoni di ogni variante senza generare audio")
    a = ap.parse_args()

    coppie = coppie_sintetiche()
    if a.passo_reale:
        if a.capitolo is None or not a.paragrafi:
            raise SystemExit("Con --passo-reale servono anche --capitolo e --paragrafi.")
        coppie.append(coppia_limiti(a.passo_reale, a.capitolo, a.paragrafi))
    if a.solo:
        scelti = {x.strip() for x in a.solo.split(",")}
        coppie = [c for c in coppie if any(c.id.startswith(s) for s in scelti)]

    if a.a_secco:
        for c in coppie:
            print(f"\n== {c.id}: {c.descrizione}")
            for nome, sp in c.varianti.items():
                lunghezze = [len(s.testo) for s in sp]
                print(f"  - {nome}: {len(sp)} spezzoni, caratteri {sum(lunghezze)}, massimo {max(lunghezze)}")
                if not c.reale:
                    for s in sp:
                        print(f"      [{s.paragrafo}{'¶' if s.fine_paragrafo else ' '}] {s.testo}")
        return

    etichetta = a.motore if a.motore == "piper" else f"{a.motore}_{a.voce}"
    risultati = {"motore": a.motore, "voce": "paola" if a.motore == "piper" else a.voce,
                 "pausa_spezzone_s": PAUSA_SPEZZONE, "pausa_paragrafo_s": PAUSA_PARAGRAFO, "coppie": []}
    with PeakMemory() as mem:
        t0 = time.perf_counter()
        motore = Motore(a.motore, a.voce)
        risultati["caricamento_s"] = round(time.perf_counter() - t0, 1)
        for c in coppie:
            print(f"{c.id}: {c.descrizione}", flush=True)
            voci = {}
            for nome, sp in c.varianti.items():
                voci[nome] = genera_clip(motore, sp, USCITA / "wav" / etichetta / f"{c.id}__{nome}.wav")
                voci[nome]["testo_in_chiaro"] = None if c.reale else [s.testo for s in sp]
                print(f"  {nome}: {voci[nome]['spezzoni']} spezzoni, sintesi {voci[nome]['sintesi_s']} s, "
                      f"audio {voci[nome]['audio_s']} s, RTF {voci[nome]['rtf']}", flush=True)
            risultati["coppie"].append({"id": c.id, "descrizione": c.descrizione, "varianti": voci})
    risultati["memoria_max_mb"] = round(mem.peak / 1048576)
    (USCITA / "risultati").mkdir(parents=True, exist_ok=True)
    (USCITA / "risultati" / f"{etichetta}.json").write_text(json.dumps(risultati, indent=2, ensure_ascii=False),
                                                           encoding="utf-8")
    print(f"Fatto. Memoria massima {risultati['memoria_max_mb']} MB.")


if __name__ == "__main__":
    main()
