# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Divisione del testo in frammenti lunghi (come ora) e corti (una frase alla volta)."""
import re
import sys
from pathlib import Path

FASE0 = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(FASE0))
from bench_tts import chunk_text  # noqa: E402  (solo lettura, bench_tts.py non viene modificato)

LIMITE_LUNGO = 300
LIMITE_CORTO = 120
_FINE_FRASE = r"(?<=[.!?»])\s+(?=[A-ZÀ-Ý«])"


def frammenti_lunghi(testo):
    return chunk_text(testo, LIMITE_LUNGO)


def _divide_vicino_al_centro(s):
    """Divide s alla virgola (poi ; : poi spazio) più vicina alla metà."""
    mid = len(s) / 2
    for pattern in (r",\s", r"[;:]\s", r"\s"):
        punti = [m.end() for m in re.finditer(pattern, s) if 0 < m.end() < len(s)]
        if punti:
            cut = min(punti, key=lambda p: abs(p - mid))
            return s[:cut].strip(), s[cut:].strip()
    return None


def _spezza(s):
    if len(s) <= LIMITE_CORTO:
        return [s]
    parti = _divide_vicino_al_centro(s)
    if parti is None:
        return [s]
    return _spezza(parti[0]) + _spezza(parti[1])


def frammenti_corti(testo):
    out = []
    for par in re.split(r"\n\s*\n", testo):
        par = " ".join(par.split())
        if not par:
            continue
        for frase in re.split(_FINE_FRASE, par):
            out.extend(_spezza(frase))
    return out


def serie(nome, testo):
    return frammenti_lunghi(testo) if nome == "lunghi" else frammenti_corti(testo)
