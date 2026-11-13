# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 4e: misure con i motori veri sul processo di conversione separato. Strumento di prova, non prodotto.

Uso (dal .venv del progetto, dalla cartella del progetto):
    .venv\\Scripts\\python.exe -I fase4e\\misure.py FILE.epub [--capitoli 6] [--min 1500] [--max 3500] [--solo stima,criterio,latenza,ascolto]
        [--anche-a-batteria]

Prende dal libro i primi N capitoli letti di 1.500-3.500 caratteri (cambiabili con --min e --max) e scrive in fase4e/risultati/misure.json SOLO numeri
(nessun testo del libro, nessun titolo). I progetti di prova stanno in una cartella temporanea e si cancellano alla fine.
- stima: precisione di project.stima contro il tempo reale, con Piper e Kokoro Sara (stima iniziale, dopo 5 spezzoni,
  a un quarto, a metà, a tre quarti).
- criterio: chiusura a metà del secondo capitolo (normale e crollo) con Piper e ripresa: il primo capitolo e gli
  spezzoni già salvati non devono essere rifatti.
- latenza: secondi tra il comando «pausa» e lo stato «in pausa», e tra «annulla» e la fine del processo, 5 volte per motore.
- ascolto: due WAV dello stesso capitolo con Kokoro Sara (intero e ripreso a metà) in fase4e/wav/, con il punto della
  giunzione. L'ascolto è di chi prova.
Le misure valgono solo con il computer a corrente (project.energia): prima e dopo ogni prova si controlla; senza
`--anche-a-batteria` lo script si ferma se non c'è la rete.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import shutil
import statistics
import sys
import tempfile
import time
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RADICE))
sys.path.insert(0, str(RADICE / "tests"))

from conftest import CARTELLE_FASE0  # noqa: E402
from engines import KOKORO_MULTILINGUA, PIPER_PAOLA  # noqa: E402
from engines.scarico import modello_presente  # noqa: E402
from extractor import extract  # noqa: E402
from project import Configurazione, Conversione, Progetto, calcola_stima, prepara_ripresa  # noqa: E402
from project.energia import RETE, alimentazione  # noqa: E402
from textprep import prepara_libro  # noqa: E402
from textprep.modelli import PreparedBook  # noqa: E402

USCITA = RADICE / "fase4e" / "risultati" / "misure.json"
MOTORI = {"piper": ("piper_paola", PIPER_PAOLA), "kokoro": ("kokoro_if_sara", KOKORO_MULTILINGUA)}
temporanee: list[Path] = []


def radice_modelli(definizione):
    if modello_presente(definizione):
        return None
    r = CARTELLE_FASE0[definizione.id]
    if modello_presente(definizione, r):
        return r
    raise SystemExit(f"Modello «{definizione.nome}» non trovato.")


def scegli_libro(file: str, n: int, minimo: int, massimo: int) -> PreparedBook:
    pb = prepara_libro(extract(file))
    scelti = [c for c in pb.capitoli if c.letto and c.spezzoni and minimo <= sum(len(x) for x in c.paragrafi) <= massimo][:n]
    if len(scelti) < n:
        raise SystemExit(f"Nel libro ci sono solo {len(scelti)} capitoli adatti ({minimo}-{massimo} caratteri).")
    return PreparedBook(pb.titolo, pb.autore, pb.lingua, scelti, [])


def nuovo_progetto(libro: PreparedBook, voce: str) -> Path:
    cartella = Path(tempfile.mkdtemp(prefix="audislate_4e_"))
    temporanee.append(cartella)
    Progetto.crea(cartella / "p", libro, Configurazione(voce)).chiudi()
    return cartella / "p"


def aspetta(condizione, timeout, passo=0.01):
    fine = time.time() + timeout
    while time.time() < fine:
        if condizione():
            return True
        time.sleep(passo)
    raise TimeoutError("condizione non raggiunta in tempo")


def fatti(cartella: Path, ordine: int) -> int:
    with Progetto.apri(cartella) as p:
        return p.avanzamento_capitolo(ordine)[0]


def righe(p: Progetto, ordine: int):
    return p._con.execute("SELECT indice, impronta, durata_s, lavoro_s, fatto_il FROM spezzone WHERE capitolo = ? "
                          "ORDER BY indice", (ordine,)).fetchall()


def sha(percorso: Path) -> str:
    return hashlib.sha256(percorso.read_bytes()).hexdigest()


def controlla_rete(anche_a_batteria: bool, dove: str) -> str:
    a = alimentazione()
    if a != RETE and not anche_a_batteria:
        raise SystemExit(f"Il computer non è a corrente ({a}) prima di «{dove}»: misure non valide, mi fermo.")
    return a


# ---------------------------------------------------------------------------------------------------- stima
def misura_stima(libro, nome, anche):
    voce, definizione = MOTORI[nome]
    radice = radice_modelli(definizione)
    cartella = nuovo_progetto(libro, voce)
    prima = controlla_rete(anche, f"stima {nome}")
    with Progetto.apri(cartella) as p:
        iniziale = calcola_stima(p)
        caratteri = iniziale.caratteri
    c = Conversione(cartella, modelli=radice)
    t0 = time.perf_counter()
    c.avvia_prossimi(None)
    serie = []
    while True:
        time.sleep(0.5)
        with Progetto.apri(cartella) as p:
            s = calcola_stima(p)
            stato = p.lavoro(c.id_lavoro).stato
        t = time.perf_counter() - t0
        if stato in ("completato", "errore", "interrotto", "annullato"):
            totale = t
            break
        serie.append((t, s.secondi_lavoro, s.livello, s.campioni))
    c.attendi(30)
    dopo = alimentazione()
    if stato != "completato":
        raise SystemExit(f"La conversione di prova {nome} è finita in «{stato}».")

    def punto(t, stima, livello, campioni):
        reale = totale - t
        return {"t_s": round(t, 1), "livello": livello, "campioni": campioni, "stima_s": round(stima, 1),
                "reale_restante_s": round(reale, 1), "errore_pct": round(100 * (stima - reale) / reale, 1) if reale > 1 else None}

    misurata = next((x for x in serie if x[2] == "misurata"), None)
    punti = {"iniziale (all'avvio)": punto(0.0, iniziale.secondi_lavoro, iniziale.livello, 0)}
    if misurata:
        punti["dopo 5 spezzoni"] = punto(*misurata)
    for quota in (0.25, 0.5, 0.75):
        x = min((x for x in serie if x[2] == "misurata"), key=lambda y: abs(y[0] - quota * totale), default=None)
        if x:
            punti[f"a {int(quota * 100)}% del tempo"] = punto(*x)
    with Progetto.apri(cartella) as p:
        lavoro_misurato = sum(s.lavoro_s for c_ in p.capitoli() for s in p.spezzoni(c_.ordine) if s.lavoro_s)
        audio = sum(c_.durata_s or 0 for c_ in p.capitoli())
    r = {"motore": nome, "caratteri": caratteri, "tempo_totale_s": round(totale, 1),
         "lavoro_di_sintesi_s": round(lavoro_misurato, 1), "audio_s": round(audio, 1),
         "rtf_complessivo": round(totale / audio, 3), "punti": punti,
         "batteria_prima": prima, "batteria_dopo": dopo, "valida": prima == dopo == RETE}
    print(f"[stima {nome}] {caratteri} car, {totale:.0f} s totali (RTF {r['rtf_complessivo']}), valida {r['valida']}", flush=True)
    for k, v in punti.items():
        print(f"   {k}: stima {v['stima_s']} s, reale {v['reale_restante_s']} s, errore {v['errore_pct']}%", flush=True)
    return r


# ---------------------------------------------------------------------------------------------------- criterio
def prova_criterio(libro, nome, chiusura, anche):
    voce, definizione = MOTORI[nome]
    radice = radice_modelli(definizione)
    cartella = nuovo_progetto(libro, voce)
    controlla_rete(anche, f"criterio {nome} {chiusura}")
    o1, o2, o3 = (c.ordine for c in libro.capitoli[:3])
    altri = [c.ordine for c in libro.capitoli]
    c = Conversione(cartella, modelli=radice)
    t0 = time.perf_counter()
    c.avvia_prossimi(None)
    with Progetto.apri(cartella) as p:
        n2 = p.capitolo(o2).spezzoni_totali
        aspetta(lambda: p.avanzamento_capitolo(o2)[0] >= max(2, n2 // 2), 300)
        if chiusura == "chiudi":
            ok_chiusura = c.chiudi(120) and c.controlla().stato == "interrotto"
        else:
            c.processo.kill()
            c.processo.wait(timeout=30)
            ok_chiusura = c.controlla().stato == "errore"
        ch1 = p.capitolo(o1)
        hash1, righe1 = sha(p.percorso(ch1.file)), righe(p, o1)
        righe2 = righe(p, o2)
        salvati = [r for r in righe2 if r[1] is not None]
        completati_prima = [x for x in altri if p.capitolo(x).stato == "completato"]
        d = Conversione(cartella, modelli=radice)
        da_fare = prepara_ripresa(cartella)
        t1 = time.perf_counter()
        d.avvia_prossimi(None)
        d.attendi(600)
        fine = d.controlla().stato
        dopo = {r[0]: r for r in righe(p, o2)}
        r = {"motore": nome, "chiusura": chiusura, "spezzoni_capitolo_2": n2, "spezzoni_salvati_alla_chiusura": len(salvati),
             "capitoli_completati_alla_chiusura": len(completati_prima), "capitoli_da_fare_alla_ripresa": len(da_fare),
             "chiusura_riuscita": ok_chiusura, "lavoro_finito": fine == "completato",
             "capitolo_1_intatto": p.capitolo(o1) == ch1 and sha(p.percorso(ch1.file)) == hash1 and righe(p, o1) == righe1,
             "spezzoni_salvati_non_rifatti": all(dopo[x[0]] == x for x in salvati),
             "tutti_completati": all(p.capitolo(x).stato == "completato" for x in altri),
             "tempo_fino_alla_chiusura_s": round(t1 - t0, 1), "tempo_ripresa_s": round(time.perf_counter() - t1, 1)}
    print(f"[criterio {nome} {chiusura}] " + ", ".join(f"{k}={v}" for k, v in r.items() if isinstance(v, bool)), flush=True)
    return r


# ---------------------------------------------------------------------------------------------------- latenza
def misura_latenza(libro, nome, anche, ripetizioni=5):
    voce, definizione = MOTORI[nome]
    radice = radice_modelli(definizione)
    cartella = nuovo_progetto(libro, voce)
    controlla_rete(anche, f"latenza {nome}")
    primo = libro.capitoli[0].ordine
    rnd = random.Random(4)
    pause, annulli, terminati = [], [], []
    for _ in range(ripetizioni):
        c = Conversione(cartella, modelli=radice)
        c.avvia_prossimi(None)
        aspetta(lambda: fatti(cartella, primo) >= 1, 300, 0.02)
        time.sleep(rnd.uniform(0, 1.5))                       # il comando arriva a un punto qualunque dello spezzone
        t = time.perf_counter()
        c.pausa()
        aspetta(lambda: c.stato().stato == "in_pausa", 120, 0.005)
        pause.append(time.perf_counter() - t)
        time.sleep(0.5)
        c.riprendi()
        base = fatti(cartella, primo)
        aspetta(lambda: fatti(cartella, primo) > base, 300, 0.02)   # la ripresa ha fatto altro lavoro
        t = time.perf_counter()
        c.annulla(attesa_s=2.0)
        annulli.append(time.perf_counter() - t)
        terminati.append(c.processo.returncode != 0)
    r = {"motore": nome, "ripetizioni": ripetizioni,
         "pausa_s": {"min": round(min(pause), 2), "mediana": round(statistics.median(pause), 2), "max": round(max(pause), 2),
                     "tutte": [round(x, 2) for x in pause]},
         "annulla_s": {"min": round(min(annulli), 2), "mediana": round(statistics.median(annulli), 2),
                       "max": round(max(annulli), 2), "tutte": [round(x, 2) for x in annulli]},
         "annulla_con_terminazione": sum(terminati)}
    print(f"[latenza {nome}] pausa min/mediana/max {r['pausa_s']['min']}/{r['pausa_s']['mediana']}/{r['pausa_s']['max']} s; "
          f"annulla {r['annulla_s']['min']}/{r['annulla_s']['mediana']}/{r['annulla_s']['max']} s "
          f"({sum(terminati)} su {ripetizioni} con terminazione)", flush=True)
    return r


# ---------------------------------------------------------------------------------------------------- ascolto
def prepara_ascolto(libro, anche):
    voce, definizione = MOTORI["kokoro"]
    radice = radice_modelli(definizione)
    candidati = [c for c in libro.capitoli if len(c.spezzoni) >= 6] or libro.capitoli
    scelto = min(candidati, key=lambda c: sum(len(x) for x in c.paragrafi))  # il più corto con abbastanza spezzoni
    uno = PreparedBook(libro.titolo, libro.autore, libro.lingua, [scelto], [])
    uscita = RADICE / "fase4e" / "wav"
    uscita.mkdir(parents=True, exist_ok=True)
    controlla_rete(anche, "ascolto")
    # intero: in un colpo solo
    a = nuovo_progetto(uno, voce)
    c = Conversione(a, modelli=radice)
    c.avvia_prossimi(None)
    assert c.attendi(600) and c.controlla().stato == "completato"
    with Progetto.apri(a) as p:
        cap = p.capitolo(scelto.ordine)
        shutil.copyfile(p.percorso(cap.file), uscita / "kokoro_capitolo_intero.wav")
        durata_intero = cap.durata_s
    # ripreso: chiuso a metà e ripreso
    b = nuovo_progetto(uno, voce)
    c = Conversione(b, modelli=radice)
    c.avvia_prossimi(None)
    with Progetto.apri(b) as p:
        n = p.capitolo(scelto.ordine).spezzoni_totali
        aspetta(lambda: p.avanzamento_capitolo(scelto.ordine)[0] >= n // 2, 300)
        assert c.chiudi(120)
        fatti_prima = [s for s in p.spezzoni(scelto.ordine) if s.impronta]
        d = Conversione(b, modelli=radice)
        d.avvia_prossimi(None)
        assert d.attendi(600) and d.controlla().stato == "completato"
        cap = p.capitolo(scelto.ordine)
        shutil.copyfile(p.percorso(cap.file), uscita / "kokoro_capitolo_ripreso.wav")
        giunzione = sum(s.durata_s + s.pausa_dopo_s for s in p.spezzoni(scelto.ordine) if s.indice < len(fatti_prima))
        r = {"spezzoni": n, "spezzoni_prima_della_ripresa": len(fatti_prima), "durata_intero_s": round(durata_intero, 1),
             "durata_ripreso_s": round(cap.durata_s, 1), "giunzione_a_circa_s": round(giunzione, 1),
             "file": ["fase4e/wav/kokoro_capitolo_intero.wav", "fase4e/wav/kokoro_capitolo_ripreso.wav"]}
    print(f"[ascolto] {n} spezzoni; il ripreso si ricongiunge a circa {r['giunzione_a_circa_s']} s; "
          f"durate {r['durata_intero_s']} e {r['durata_ripreso_s']} s", flush=True)
    return r


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--capitoli", type=int, default=6)
    ap.add_argument("--min", type=int, default=1500)
    ap.add_argument("--max", type=int, default=3500)
    ap.add_argument("--solo", default="stima,criterio,latenza,ascolto")
    ap.add_argument("--anche-a-batteria", action="store_true")
    a = ap.parse_args()
    sezioni = a.solo.split(",")
    libro = scegli_libro(a.file, a.capitoli, a.min, a.max)
    nspz = [len(c.spezzoni) for c in libro.capitoli]
    print(f"{len(libro.capitoli)} capitoli, {sum(sum(len(x) for x in c.paragrafi) for c in libro.capitoli)} caratteri, "
          f"spezzoni per capitolo {nspz}", flush=True)
    risultati = json.loads(USCITA.read_text(encoding="utf-8")) if USCITA.exists() else {}
    risultati.update({"capitoli": len(libro.capitoli), "spezzoni_per_capitolo": nspz})
    try:
        if "criterio" in sezioni:
            risultati["criterio"] = [prova_criterio(libro, "piper", ch, a.anche_a_batteria) for ch in ("chiudi", "crollo")]
        if "latenza" in sezioni:
            risultati["latenza"] = [misura_latenza(libro, m, a.anche_a_batteria) for m in ("piper", "kokoro")]
        if "stima" in sezioni:
            risultati["stima"] = [misura_stima(libro, m, a.anche_a_batteria) for m in ("piper", "kokoro")]
        if "ascolto" in sezioni:
            risultati["ascolto"] = prepara_ascolto(libro, a.anche_a_batteria)
    finally:
        USCITA.parent.mkdir(parents=True, exist_ok=True)
        USCITA.write_text(json.dumps(risultati, indent=2, ensure_ascii=False), encoding="utf-8")
        for t in temporanee:
            shutil.rmtree(t, ignore_errors=True)
        print("scritto", USCITA.relative_to(RADICE), flush=True)


if __name__ == "__main__":
    main()
