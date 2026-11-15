# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Motore delle abbreviazioni guidato da un pacchetto lingua (Fase L3a).

Copia il comportamento di `textprep/abbreviazioni.py` (italiano) per i tipi di docs/storico/lingue-formato.md §4.1.
Dal pacchetto arrivano solo valori letterali: ogni sigla passa da `re.escape`, nessuna regex viene dal file.

Regole fisse, uguali per tutte le lingue:
- il punto finale fa parte dell'abbreviazione: senza punto («Mr Darcy») non si tocca nulla;
- si espandono solo le sigle in elenco: iniziali isolate («J. Austen») e sigle non elencate restano come sono;
- la sigla si confronta ignorando la maiuscola della prima lettera (a meno di `maiuscole: true`);
  il resto della sigla è esatto;
- la prima lettera maiuscola dell'abbreviazione passa all'espansione;
- le sigle con punti interni («e.g.») sono ammesse solo nel tipo `fissa`: il punto finale si toglie sempre.
"""
from __future__ import annotations

import re
from collections.abc import Callable

from ..modelli import Rapporto
from .validazione import PacchettoLingua

_APERTURE = "«\"“‘(—–"
_NUMERO = r"(?=\s*\d)"
_NUMERO_O_ROMANO = r"(?=\s*(?:\d|[IVXLCDM]{1,6}\b))"  # romano solo maiuscolo: «ch. IV» sì, «ch. of» no


def _con_caso(originale: str, parola: str) -> str:
    return parola[:1].upper() + parola[1:] if originale[:1].isupper() else parola


def _dopo(m: re.Match) -> str:
    return m.string[m.end():].lstrip()


def _punto_se_chiude_la_frase(m: re.Match) -> str:
    s = _dopo(m)
    return "." if (not s or s[0].isupper() or s[0] in _APERTURE) else ""


def _sigla_regex(sigla: str, maiuscole: bool) -> str:
    """Regex letterale della sigla (senza il punto finale). I punti interni ammettono uno spazio dopo."""
    c = sigla[0]
    testa = re.escape(c) if maiuscole or c.lower() == c.upper() else f"[{c.lower()}{c.upper()}]"
    resto = "".join(r"\.\s?" if ch == "." else re.escape(ch) for ch in sigla[1:])
    # «(?<![\w.])» e non «\b»: così «x.e.g.» non scatta a metà di un'altra sigla
    return rf"(?<![\w.])(?P<t>{testa}{resto})\."


def _compila(pacchetto: PacchettoLingua) -> list[tuple[str, re.Pattern, Callable[[re.Match], str]]]:
    regole: list[tuple[str, re.Pattern, Callable[[re.Match], str]]] = []
    for ab in pacchetto.abbreviazioni:
        tipo = ab["tipo"]
        maiusc = bool(ab.get("maiuscole", False))
        base = _sigla_regex(ab["sigla"], maiusc)

        if tipo == "fissa":
            esp = ab["espansione"]
            regole.append((tipo, re.compile(base), lambda m, e=esp: _con_caso(m["t"], e)))
        elif tipo == "chiude_frase":
            esp = ab["espansione"]
            regole.append((tipo, re.compile(base),
                           lambda m, e=esp: _con_caso(m["t"], e) + _punto_se_chiude_la_frase(m)))
        elif tipo == "titolo":
            davanti, sola = ab["davanti_nome"], ab["sola"]

            def titolo(m: re.Match, davanti=davanti, sola=sola) -> str:
                s = _dopo(m)
                if s[:1].isupper():
                    return _con_caso(m["t"], davanti)
                if sola is None:
                    return m.group()  # senza un nome non è chiaro: non si tocca
                return _con_caso(m["t"], sola) + ("." if not s else "")
            if ab.get("punto") == "facoltativo":
                # «Mme Bovary» senza punto: si espande solo davanti a un nome (maiuscola dopo uno spazio);
                # con il punto vale la regola di sempre.
                def titolo_senza_punto(m: re.Match, davanti=davanti, con_punto=titolo) -> str:
                    if m["p"]:
                        return con_punto(m)
                    resto = m.string[m.end():]
                    if m["t"][:1].isupper() and resto[:1].isspace() and resto.lstrip()[:1].isupper():
                        return _con_caso(m["t"], davanti)
                    return m.group()
                rx = re.compile(base[:-2] + r"(?:(?P<p>\.)|(?!\w))")  # base finisce con «\.»: lo rende facoltativo
                regole.append((tipo, rx, titolo_senza_punto))
            else:
                regole.append((tipo, re.compile(base), titolo))
        elif tipo == "riferimento":
            indizio = _NUMERO if ab["indizio"] == "numero" else _NUMERO_O_ROMANO
            forme = [(ab["sigla"], ab["espansione"])]
            if "plurale" in ab:
                forme.append((ab["plurale"]["sigla"], ab["plurale"]["espansione"]))
            for sigla, esp in forme:
                regole.append((tipo, re.compile(_sigla_regex(sigla, maiusc) + indizio),
                               lambda m, e=esp: _con_caso(m["t"], e)))
        else:  # solo_prima_di_minuscola_o_cifra
            esp = ab["espansione"]

            def condizionata(m: re.Match, e=esp) -> str:
                s = _dopo(m)
                if s and (s[0].islower() or s[0].isdigit()) and m.string[m.end():m.end() + 1].isspace():
                    return _con_caso(m["t"], e)
                return m.group()
            regole.append((tipo, re.compile(base), condizionata))
    return regole


def espandi_abbreviazioni_lingua(paragrafi: list[str], pacchetto: PacchettoLingua, rapporto: Rapporto,
                                 disattive: frozenset[str] = frozenset()) -> list[str]:
    """Paragrafi con le abbreviazioni del pacchetto espanse. Conta ogni espansione come `abb_<tipo>`.
    `disattive` contiene nomi di tipo («fissa», «titolo», …)."""
    def con_conto(tipo: str, f: Callable[[re.Match], str]) -> Callable[[re.Match], str]:
        def g(m: re.Match) -> str:
            nuovo = f(m)
            if nuovo != m.group():
                rapporto.conta(f"abb_{tipo}")
                rapporto.misura(m.group(), nuovo)
            return nuovo
        return g

    regole = [(t, rx, f) for t, rx, f in _compila(pacchetto) if t not in disattive]
    out = []
    for p in paragrafi:
        for tipo, rx, f in regole:
            p = rx.sub(con_conto(tipo, f), p)
        out.append(p)
    return out
