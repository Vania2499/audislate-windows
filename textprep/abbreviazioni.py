# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Passo 2c: abbreviazioni espanse nel parlato («ecc.» → «eccetera», «Dott. Rossi» → «Dottor Rossi»).

Principi:
- Il punto di un'abbreviazione non è un punto di fine frase. Si toglie, tranne quando l'abbreviazione chiude
  davvero la frase («ecc. Poi» → «eccetera. Poi»): davanti a una maiuscola, a un'apertura o a fine paragrafo.
- Una abbreviazione ambigua si espande solo con un indizio chiaro: «cap.», «pag.», «art.», «n.», «p.», «fig.»
  solo davanti a un numero (arabo, o romano maiuscolo per cap./vol./sez./sec.); «es.» solo prima di minuscola o
  cifra; i titoli («Dott.», «Prof.») cambiano forma se segue un nome.
- Mai toccate: iniziali isolate («K.», «S. Francesco»), sigle («S.p.A.»), «Tab.» davanti a una maiuscola.
- La maiuscola iniziale si conserva. Ogni espansione è contata nel rapporto (gruppo `abb_<nome>`).
"""
from __future__ import annotations

import re
from collections.abc import Callable

from .modelli import Rapporto

# Nomi dei gruppi (Opzioni.regole_disattive).
GRUPPI = ("eccetera", "titoli", "riferimenti", "esempio", "confronta", "circa", "secolo", "era")

_APERTURE = "«\"“‘(—–"
_NUMERO = r"(?=\s*\d)"
_NUMERO_O_ROMANO = r"(?=\s*(?:\d|(?-i:[IVXLCDM]{1,6}\b)))"  # romano solo maiuscolo: «cap. IV» sì, «cap. di» no

# Titoli: (forma davanti a un nome, forma da sola). Le ultime quattro solo davanti a un nome.
_TITOLI = {
    "dott": ("dottor", "dottore"), "prof": ("professor", "professore"), "sig": ("signor", "signore"),
    "ing": ("ingegner", "ingegnere"), "avv": ("avvocato", "avvocato"),
    "rag": ("ragionier", "ragioniere"), "mons": ("monsignor", "monsignore"),
    "arch": ("architetto", "architetto"), "geom": ("geometra", "geometra"),
}
_SOLO_DAVANTI_A_UN_NOME = {"rag", "mons", "arch", "geom"}
_TITOLI_FISSI = {  # forme che non cambiano
    r"dott\.ssa": "dottoressa", r"prof\.ssa": "professoressa", r"sig\.ra": "signora", r"sig\.na": "signorina",
    r"sigg\.": "signori",
}
# Riferimenti: abbreviazione → parola; l'indizio è il numero che segue.
_RIFERIMENTI = [
    ("capp", "capitoli", _NUMERO_O_ROMANO), ("cap", "capitolo", _NUMERO_O_ROMANO),
    ("voll", "volumi", _NUMERO_O_ROMANO), ("vol", "volume", _NUMERO_O_ROMANO),
    ("secc", "secoli", _NUMERO_O_ROMANO), ("sec", "secolo", _NUMERO_O_ROMANO),
    ("sez", "sezione", _NUMERO_O_ROMANO),
    ("artt", "articoli", _NUMERO), ("art", "articolo", _NUMERO), ("par", "paragrafo", _NUMERO),
    ("figg", "figure", _NUMERO), ("fig", "figura", _NUMERO), ("tab", "tabella", _NUMERO), ("tav", "tavola", _NUMERO),
    ("pagg", "pagine", _NUMERO), ("pag", "pagina", _NUMERO), ("pp", "pagine", _NUMERO), ("p", "pagina", _NUMERO),
    ("nn", "numeri", _NUMERO), ("n", "numero", _NUMERO),
]


def _con_caso(originale: str, parola: str) -> str:
    """La parola espansa prende la maiuscola iniziale dell'abbreviazione («Dott.» → «Dottor»)."""
    return parola[:1].upper() + parola[1:] if originale[:1].isupper() else parola


def _dopo(m: re.Match) -> str:
    return m.string[m.end():].lstrip()


def _punto_se_chiude_la_frase(m: re.Match) -> str:
    """«.» solo se l'abbreviazione chiude la frase: fine del paragrafo, maiuscola o apertura dopo."""
    s = _dopo(m)
    return "." if (not s or s[0].isupper() or s[0] in _APERTURE) else ""


def _regole() -> list[tuple[str, re.Pattern, Callable[[re.Match], str]]]:
    r: list[tuple[str, re.Pattern, Callable[[re.Match], str]]] = []

    # eccetera: «ecc. Poi» → «eccetera. Poi»; «ecc., pere» → «eccetera, pere»
    r.append(("eccetera", re.compile(r"\b(?P<t>ecc|etc)\.", re.I),
              lambda m: _con_caso(m["t"], "eccetera") + _punto_se_chiude_la_frase(m)))

    # titoli
    for sigla, parola in _TITOLI_FISSI.items():
        r.append(("titoli", re.compile(rf"\b{sigla}", re.I), lambda m, p=parola: _con_caso(m.group(), p)))

    def titolo(m: re.Match) -> str:
        s = _dopo(m)
        davanti, sola = _TITOLI[m["t"].lower()]
        if s[:1].isupper():  # c'è un nome: «Dott. Rossi» → «Dottor Rossi»
            return _con_caso(m["t"], davanti)
        if m["t"].lower() in _SOLO_DAVANTI_A_UN_NOME:
            return m.group()  # senza un nome non è chiaro: non si tocca
        return _con_caso(m["t"], sola) + ("." if not s else "")  # «chiamò il dott.» → «dottore.»
    r.append(("titoli", re.compile(r"\b(?P<t>" + "|".join(_TITOLI) + r")\.", re.I), titolo))

    # riferimenti: solo con il numero dopo
    for sigla, parola, indizio in _RIFERIMENTI:
        r.append(("riferimenti", re.compile(rf"\b(?P<t>{sigla})\.{indizio}", re.I),
                  lambda m, p=parola: _con_caso(m["t"], p)))

    # per esempio
    r.append(("esempio", re.compile(r"\b(?P<t>ad|per)\s+es\.", re.I), lambda m: f"{m['t']} {'esempio'}"))
    r.append(("esempio", re.compile(r"\bp\.\s*es\.", re.I), lambda m: _con_caso(m.group(), "per esempio")))
    r.append(("esempio", re.compile(r"\b(?P<t>es)\.(?=\s+(?-i:[a-zà-ú\d]))", re.I),
              lambda m: _con_caso(m["t"], "esempio")))

    r.append(("confronta", re.compile(r"\b(?P<t>cfr)\.", re.I), lambda m: _con_caso(m["t"], "confronta")))
    r.append(("circa", re.compile(r"\b(?P<t>ca)\.(?=\s*\d)", re.I), lambda m: _con_caso(m["t"], "circa")))

    # a.C. / d.C. (anche «a. C.»): sensibile alle maiuscole, così «A.C. Milan» e «D.C. Comics» non si toccano
    r.append(("era", re.compile(r"(?<![\w.])(?P<t>[ad])\.\s?C\."),
              lambda m: ("avanti Cristo" if m["t"] == "a" else "dopo Cristo") + _punto_se_chiude_la_frase(m)))
    return r


_REGOLE = _regole()


def espandi_abbreviazioni(paragrafi: list[str], rapporto: Rapporto, disattive: frozenset[str] = frozenset()) -> list[str]:
    """Restituisce i paragrafi con le abbreviazioni espanse. Conta ogni espansione e i caratteri cambiati."""
    def con_conto(gruppo: str, f: Callable[[re.Match], str]) -> Callable[[re.Match], str]:
        def g(m: re.Match) -> str:
            nuovo = f(m)
            if nuovo != m.group():
                rapporto.conta(f"abb_{gruppo}")
                rapporto.misura(m.group(), nuovo)
            return nuovo
        return g

    out = []
    for p in paragrafi:
        for gruppo, rx, f in _REGOLE:
            if gruppo not in disattive:
                p = rx.sub(con_conto(gruppo, f), p)
        out.append(p)
    return out
