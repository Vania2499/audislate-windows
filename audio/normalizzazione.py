# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 5e: normalizzazione opzionale del volume (EBU R128) con il filtro `loudnorm` di FFmpeg in due passate.

Passata 1: `loudnorm` misura (volume integrato, picco reale, intervallo, soglia) senza scrivere niente. Passata 2: lo stesso filtro con i
valori misurati, DENTRO la codifica (nessun file temporaneo), con `linear=true`: FFmpeg passa da sé a «dynamic» quando il bersaglio
richiede più guadagno di quanto i picchi consentano (con il parlato sintetico di Piper e Kokoro succede sempre: i picchi sono
17-19 dB sopra il volume medio, quindi arrivare a -16 o -18 LUFS vuol dire limitare i picchi).
Predefinito -18 LUFS (scelta dell'utente dopo le misure: Kokoro Sara è già a -18,2, Piper a -21,4 e Nicola a -22,7; meno limitazione dei
picchi che a -16), picco massimo -1,5 dBTP, intervallo 11 LU.
Tre insidie provate: `loudnorm` scrive a 192 kHz se non si forza la frequenza con `-ar` (qui si forza sempre); i tempi dell'uscita vengono
arrotondati ai 100 ms superiori e il contenitore dichiara una durata sbagliata (si rigenerano con `asetpts`); con audio muto, più basso di
-70 LUFS o più breve di 0,4 s la misura dà `-inf` e la seconda passata fallisce («Result too large»): questi casi si riconoscono e si saltano.
"""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from pathlib import Path

from .errori import ImpostazioneAudioNonValida
from .ffmpeg import Ffmpeg, esegui

OBIETTIVO_PREDEFINITO = -18.0
PICCO_PREDEFINITO = -1.5
LRA_PREDEFINITO = 11.0
SOGLIA_ASSOLUTA_LUFS = -70.0  # sotto questa soglia EBU R128 non misura
TOLLERANZA_VOLUME_LU = 1.0  # il volume del file prodotto deve stare entro 1 LU dal bersaglio
TOLLERANZA_PICCO_DB = 1.0  # la codifica AAC/Opus aggiunge un po' di picco: oltre 1 dB sopra quello richiesto si segnala (non si scarta)
MOTIVO_NON_MISURABILE = "audio troppo silenzioso o troppo breve per misurarne il volume"


@dataclass(frozen=True)
class Normalizzazione:
    obiettivo_lufs: float = OBIETTIVO_PREDEFINITO
    picco_dbtp: float = PICCO_PREDEFINITO
    lra: float = LRA_PREDEFINITO

    def __post_init__(self):
        for nome, valore, minimo, massimo in (("Il volume", self.obiettivo_lufs, -30.0, -10.0), ("Il picco", self.picco_dbtp, -9.0, 0.0),
                                              ("L'intervallo", self.lra, 1.0, 20.0)):
            if isinstance(valore, bool) or not isinstance(valore, (int, float)) or not math.isfinite(valore) or not minimo <= valore <= massimo:
                raise ImpostazioneAudioNonValida(f"{nome} per la normalizzazione deve essere un numero tra {minimo:g} e {massimo:g}.")


@dataclass(frozen=True)
class MisuraLoudnorm:
    input_i: float
    input_tp: float
    input_lra: float
    input_thresh: float
    target_offset: float


@dataclass(frozen=True)
class EsitoNormalizzazione:
    normalizzato: bool
    prima_lufs: float | None = None  # volume misurato prima
    dopo_lufs: float | None = None  # volume misurato sul file prodotto
    modo: str | None = None  # «linear» o «dynamic» (come l'ha deciso FFmpeg)
    motivo: str = ""  # perché è stata saltata
    picco_dopo_dbtp: float | None = None  # picco reale del file prodotto
    picco_oltre_il_limite: bool = False  # il picco supera di più di 1 dB quello richiesto (la codifica AAC/Opus lo alza un po')


def _blocco_json(testo: str) -> dict | None:
    """L'ultimo oggetto JSON nell'uscita di FFmpeg (il filtro lo stampa in fondo)."""
    fine = testo.rfind("}")
    inizio = testo.rfind("{", 0, fine + 1) if fine != -1 else -1
    if inizio == -1:
        return None
    try:
        d = json.loads(testo[inizio:fine + 1])
    except ValueError:
        return None
    return d if isinstance(d, dict) else None


def interpreta_misura(uscita: str) -> MisuraLoudnorm | None:
    """None se l'audio non è misurabile (muto, troppo breve, sotto -70 LUFS) o l'uscita non si legge: allora non si normalizza."""
    d = _blocco_json(uscita)
    if d is None:
        return None
    try:
        m = MisuraLoudnorm(float(d["input_i"]), float(d["input_tp"]), float(d["input_lra"]), float(d["input_thresh"]), float(d["target_offset"]))
    except (KeyError, ValueError, TypeError):
        return None
    if not all(math.isfinite(v) for v in (m.input_i, m.input_tp, m.input_lra, m.input_thresh, m.target_offset)) or m.input_i <= SOGLIA_ASSOLUTA_LUFS:
        return None
    return m


def modo_usato(uscita: str) -> str | None:
    """«linear» o «dynamic», dal JSON della seconda passata."""
    d = _blocco_json(uscita)
    modo = d.get("normalization_type") if d else None
    return modo if modo in ("linear", "dynamic") else None


def filtro_misura(n: Normalizzazione) -> str:
    return f"loudnorm=I={n.obiettivo_lufs:.2f}:TP={n.picco_dbtp:.2f}:LRA={n.lra:.2f}:print_format=json"


def filtro_applica(n: Normalizzazione, m: MisuraLoudnorm) -> str:
    return (f"loudnorm=I={n.obiettivo_lufs:.2f}:TP={n.picco_dbtp:.2f}:LRA={n.lra:.2f}:measured_I={m.input_i:.2f}:measured_TP={m.input_tp:.2f}:"
            f"measured_LRA={m.input_lra:.2f}:measured_thresh={m.input_thresh:.2f}:offset={m.target_offset:.2f}:linear=true:print_format=json")


def catena_applica(n: Normalizzazione, m: MisuraLoudnorm, frequenza_uscita: int) -> str:
    """La seconda passata completa: loudnorm, ritorno alla frequenza voluta e tempi rigenerati contando i campioni. Senza `asetpts` il
    contenitore MP4 dichiara una durata arrotondata ai 100 ms superiori (loudnorm lavora a blocchi da 100 ms): con i capitoli veri di
    Nicola, Sara e Piper +96, +16 e +1,7 ms; i campioni erano esatti, i tempi no."""
    return f"{filtro_applica(n, m)},aresample={frequenza_uscita},asetpts=N/SR/TB"


def misura_volume(ffmpeg: Ffmpeg, file: str | Path, timeout_s: float = 600) -> tuple[float, float] | None:
    """(volume integrato in LUFS, picco reale in dBTP) di un file, con ebur128. None se non si riesce a misurare."""
    codice, _, errori = esegui([str(ffmpeg.ffmpeg), "-hide_banner", "-nostats", "-nostdin", "-i", str(file), "-af", "ebur128=peak=true", "-f", "null", "-"],
                               timeout_s)
    sommario = errori[errori.rfind("Summary:"):] if "Summary:" in errori else ""
    i = re.search(r"I:\s+(-?[\d.]+) LUFS", sommario)
    tp = re.search(r"Peak:\s+(-?[\d.]+) dBFS", sommario)
    if codice != 0 or not i or not tp:
        return None
    return float(i.group(1)), float(tp.group(1))


def controlla_volume(misurato: tuple[float, float] | None, n: Normalizzazione) -> tuple[float, float]:
    """Il volume del file prodotto è quello atteso? Restituisce (LUFS, picco) misurati o solleva ValueError con il motivo (senza dati del
    libro). Un volume sbagliato è un guasto: il file si scarta. Un picco un po' alto NO: la codifica AAC/Opus lo alza (circa 0,4 dB sui
    capitoli veri, di più con picchi isolati di un solo campione) e scartare il capitolo sarebbe sproporzionato: si segnala nell'esito."""
    if misurato is None:
        raise ValueError("non riesco a misurare il volume del file prodotto")
    i, tp = misurato
    if abs(i - n.obiettivo_lufs) > TOLLERANZA_VOLUME_LU:
        raise ValueError("il volume del file prodotto non è quello atteso")
    return i, tp
