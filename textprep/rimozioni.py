# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Passo 2b: rimozioni prudenti. Si toglie solo ciò che è chiaramente estraneo al racconto (colophon, indici
puntinati, separatori, bibliografie), e solo con indizi forti: blocchi brevi, parole inequivocabili, liste di più voci.
Ogni rimozione è registrata con il testo tolto (`Rapporto.rimossi`). Un paragrafo lungo non si cancella mai per
un solo indizio.
"""
from __future__ import annotations

import re
import unicodedata

from .modelli import Rapporto, Rimozione

REGOLE = ("separatori", "pagina", "indice_puntinato", "isbn", "legale", "bibliografia", "richiami_nota",
          "titolo_ripetuto")
# Ogni regola può essere disattivata (Opzioni.regole_disattive). Registro dei falsi positivi trovati sui libri reali:
# «©» e «[1]» dentro frasi di un manuale (corretti sopra).

MAX_BLOCCO = 200  # caratteri: oltre, un paragrafo non è un colophon
MAX_INIZIO = 120  # caratteri: i segni di colophon «a inizio paragrafo» valgono solo per paragrafi molto brevi
MAX_VOCE = 250  # caratteri: oltre, un paragrafo non è una voce di bibliografia o di indice
MIN_SERIE = 3  # voci consecutive per riconoscere una bibliografia o un indice senza intestazione

_SEPARATORE = re.compile(r"[\s*\-_~•=—–]{3,}")  # «* * *», «---», «•••»; non i puntini «...»
_PAGINA = re.compile(r"(?:(?:pagina|pag\.?|page|p\.)\s*\d{1,4}|[-–—]\s*\d{1,4}\s*[-–—])", re.I)
_PUNTINI = r"(?:\.{5,}|…{2,}|(?:\.\s){5,})"
_FINE_TOC = re.compile(_PUNTINI + r"\s*\d{1,4}\s*$")
_VOCE_TOC = re.compile(r"\S[^\n]{0,100}?" + _PUNTINI + r"\s*\d{1,4}(?=\s|$)")
_ISBN = re.compile(r"\bISBN(?:-1[03])?:?\s*[\dXx][\d\- Xx]{8,16}", re.I)
# Colophon: segni inequivocabili ovunque nel blocco breve...
# Un «©» isolato dentro una frase non basta (un manuale lo descrive come simbolo): serve a inizio paragrafo o con un anno.
_LEGALE_OVUNQUE = re.compile(
    r"^\s*©|©\s*\d{4}|\d{4}\s*©|\(c\)\s*\d{4}|\bcopyright\b\s*(?:©|\(c\)|\d{4}|by\b)|\ball rights reserved\b|"
    r"\btutti i diritti(?: sono)? riservati\b|\bdiritti riservati\b|\briproduzione vietata\b|"
    r"\bvietata (?:la|ogni) riproduzione\b", re.I)
# ...segni ambigui solo se il paragrafo comincia così («Pubblicato da Einaudi, Torino»): dentro una frase non contano.
_LEGALE_INIZIO = re.compile(
    r"(?:copyright\b|prima edizione\b|titolo originale\s*:|finito di stampare|stampato in\b|printed in\b|"
    r"published by\b|pubblicato da\b)", re.I)
# Gli inizi che sono anche parole di una frase narrativa («Published by royal decree, the law…», «Copyright, said the
# lawyer, …»): se subito dopo una virgola c'è una minuscola è una frase, non un colophon («Published by Penguin
# Books, London» ha la maiuscola).
_INIZIO_AMBIGUO = re.compile(r"(?:copyright|printed in|published by|pubblicato da|stampato in)\b", re.I)
_VIRGOLA_MINUSCOLA = re.compile(r",\s+[a-zà-ÿ]")
# Richiamo di nota: «[12]» attaccato alla parola o alla punteggiatura che lo precede («nota[12].»); «[nota 3]»
# ovunque. Un «[1]» staccato («per esempio [1], [2]») è testo, non un richiamo.
_RICHIAMO = re.compile(r"(?<=\S)\[\d{1,3}\]|[ \t]*\[(?:nota|n\.)\s*\d{1,3}\]", re.I)
_SOLO_RICHIAMO = re.compile(r"\[(?:(?:nota|n\.)\s*)?\d{1,3}\]", re.I)  # un paragrafo fatto solo di un richiamo

_NOME = r"[A-ZÀ-Ý][\w'’\-\.]*"
_AUTORE = re.compile(rf"^(?:\[\d+\]\s*)?{_NOME}(?:\s+{_NOME})*,\s*{_NOME}")
_ANNO = re.compile(r"\b(?:1[4-9]\d{2}|20\d{2})\b")
_ANNO_TRA_PARENTESI = re.compile(r"\(\s*(?:1[4-9]\d{2}|20\d{2})[a-z]?\s*\)")
_SEGNO_EDITORIALE = re.compile(
    r"\b(?:eds?|pp|vol|trad|cit)\.|\ba cura di\b|\bpress\b|\buniversity\b|\b(?:einaudi|mondadori|feltrinelli|laterza|"
    r"bompiani|garzanti|adelphi|rizzoli|il mulino|zanichelli|utet|sellerio|carocci)\b", re.I)
_PAG = r"(?:(?:pp?|pagg?)\.\s*)?\d{1,4}(?:\s*[-–]\s*\d{1,4})?"
_INDICE_NOMI = re.compile(rf"^{_NOME}[^\d]{{0,60}}?,\s*{_PAG}(?:\s*[,;]\s*{_PAG})+\.?$")
_INTESTAZIONE_ELENCO = re.compile(
    r"(?:bibliografia(?: essenziale| ragionata| generale| citata)?|riferimenti bibliografici|note bibliografiche|"
    r"sitografia|opere citate|letture consigliate|bibliography|select bibliography|references|works cited|"
    r"further reading|suggested reading|index of (?:names|places|subjects|names and places)|"
    r"indice (?:dei nomi|dei luoghi|analitico|dei nomi e dei luoghi|"
    r"dei nomi e delle cose notevoli))", re.I)


def _intestazione(p: str) -> bool:
    return len(p) < 60 and bool(_INTESTAZIONE_ELENCO.fullmatch(p.strip().strip(".:;").strip()))


def _voce_bibliografica(p: str) -> bool:
    """«Eco, Umberto (1980), Il nome della rosa, Bompiani»: breve, comincia con «Cognome, Nome», ha un anno tra
    parentesi, oppure un anno qualunque insieme a un segno editoriale. Un anno nudo da solo («Torino, Vittorio
    Emanuele... 1861») non basta."""
    if len(p) > MAX_VOCE or not _AUTORE.match(p):
        return False
    if _ANNO_TRA_PARENTESI.search(p):
        return True
    return bool(_ANNO.search(p) and _SEGNO_EDITORIALE.search(p))


def _voce_indice_nomi(p: str) -> bool:
    """«Dante Alighieri, 12, 45, 78-82»: nome seguito da almeno due riferimenti di pagina."""
    return len(p) <= MAX_VOCE and bool(_INDICE_NOMI.match(p))


def _voce_dopo_intestazione(p: str) -> bool:
    """Dopo «Bibliografia» basta meno: breve e con un anno."""
    return _voce_bibliografica(p) or _voce_indice_nomi(p) or (len(p) <= MAX_VOCE and bool(_ANNO.search(p)))


def _elenchi_di_voci(par: list[str], attiva: bool) -> dict[int, str]:
    """Indici dei paragrafi da togliere per bibliografie e indici dei nomi."""
    da_togliere: dict[int, str] = {}
    if not attiva:
        return da_togliere
    n = len(par)
    voce = [_voce_bibliografica(p) or _voce_indice_nomi(p) for p in par]
    # serie di almeno MIN_SERIE voci consecutive
    i = 0
    while i < n:
        if not voce[i]:
            i += 1
            continue
        j = i
        while j < n and voce[j]:
            j += 1
        if j - i >= MIN_SERIE:
            for k in range(i, j):
                da_togliere[k] = "bibliografia"
        i = j
    # voci subito dopo un'intestazione («Bibliografia», «Indice dei nomi»), anche una sola; l'intestazione si
    # toglie solo se segue almeno una voce
    for h, p in enumerate(par):
        if h in da_togliere or not _intestazione(p):
            continue
        j = h + 1
        while j < n and (j in da_togliere or _voce_dopo_intestazione(par[j])):
            j += 1
        if j > h + 1:
            for k in range(h, j):
                da_togliere[k] = "bibliografia"
    return da_togliere


def _regola_per_paragrafo(p: str) -> str:
    """Nome della regola che toglie il paragrafo intero, o stringa vuota."""
    s = p.strip()
    if _SEPARATORE.fullmatch(s) and len(re.sub(r"\s", "", s)) >= 3 and len(set(re.sub(r"\s", "", s))) <= 2:
        return "separatori"
    if _PAGINA.fullmatch(s):
        return "pagina"
    if _SOLO_RICHIAMO.fullmatch(s):
        return "richiami_nota"
    if len(s) <= MAX_BLOCCO and _FINE_TOC.search(s):
        return "indice_puntinato"
    voci = list(_VOCE_TOC.finditer(s))
    if len(voci) >= 3 and sum(len(m.group()) for m in voci) >= 0.8 * len(s):
        return "indice_puntinato"  # più voci di un indice incollate in un solo paragrafo
    if len(s) <= MAX_BLOCCO and _ISBN.search(s):
        return "isbn"
    if len(s) <= MAX_BLOCCO and _LEGALE_OVUNQUE.search(s):
        return "legale"
    if len(s) <= MAX_INIZIO and _LEGALE_INIZIO.match(s):
        if _INIZIO_AMBIGUO.match(s) and _VIRGOLA_MINUSCOLA.search(s):
            return ""
        return "legale"
    return ""


def _chiave(s: str) -> str:
    """Solo lettere e cifre, minuscole: maiuscole, punteggiatura e spazi non contano."""
    return "".join(ch for ch in unicodedata.normalize("NFC", s).casefold() if ch.isalnum())


def _titolo_ripetuto(paragrafi: list[str], titolo: str) -> bool:
    """Il primo paragrafo è il titolo del capitolo (l'estrattore lo lascia nel testo e il titolo parlato si legge a
    parte). Solo se restano altri paragrafi: un capitolo fatto del solo titolo si tiene."""
    chiave = _chiave(titolo)
    return bool(chiave) and len(paragrafi) > 1 and _chiave(paragrafi[0]) == chiave


def rimuovi_prudente(paragrafi: list[str], rapporto: Rapporto, disattive: frozenset[str] = frozenset(),
                     titolo: str = "") -> list[str]:
    """Restituisce i paragrafi senza il materiale estraneo; ciò che si toglie va in `rapporto.rimossi`."""
    prima = "".join(paragrafi)
    togli = _elenchi_di_voci(paragrafi, "bibliografia" not in disattive)
    if "titolo_ripetuto" not in disattive and _titolo_ripetuto(paragrafi, titolo):
        togli[0] = "titolo_ripetuto"
    for i, p in enumerate(paragrafi):
        if i not in togli:
            regola = _regola_per_paragrafo(p)
            if regola and regola not in disattive:
                togli[i] = regola

    out: list[str] = []
    for i, p in enumerate(paragrafi):
        if i in togli:
            rapporto.rimossi.append(Rimozione(togli[i], i, p))
            rapporto.conta(f"rim_{togli[i]}")
            continue
        if "richiami_nota" not in disattive:
            for m in _RICHIAMO.finditer(p):
                rapporto.rimossi.append(Rimozione("richiami_nota", i, m.group().strip()))
                rapporto.conta("rim_richiami_nota")
            p = _RICHIAMO.sub("", p).strip()
            if not p:  # il paragrafo era solo un richiamo
                continue
        out.append(p)
    rapporto.misura(prima, "".join(out))
    return out
