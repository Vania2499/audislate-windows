# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Passo 2e, punteggiatura. Per ora la regola 1: virgolette e apostrofi.

Virgolette: tutte le forme (“ ” " ‘ ’ „ «) diventano « » al livello esterno e “ ” dentro un'altra citazione
(uso italiano). Si lavora paragrafo per paragrafo e si cambia solo la forma, mai il numero di caratteri.
- Il verso di “ ” « » è chiaro dal segno; per le " dritte e le ‘ ’ conta il contesto (apre dopo spazio, inizio o
  segno d'apertura e prima di un carattere non spazio; ‘ solo se più avanti c'è un ’ che non sia un apostrofo).
- Una citazione può continuare nel paragrafo dopo. Si guarda un solo paragrafo avanti: se il paragrafo dopo
  riprende con un'apertura («Prima parte, / «seconda parte»: uso italiano) o contiene la chiusura che manca
  (uso inglese) la citazione è a posto; altrimenti il paragrafo dove era rimasta aperta va in `da_rivedere`.
  Vanno in `da_rivedere` anche una chiusura senza apertura e le " dispari (che non si toccano).
Trattini (regola `trattini`): un - – — isolato, preceduto da uno spazio e seguito da uno spazio, da un segno
(, . ; : ! ? » )) o da « “, diventa «–» (incisi: «parola - parola» → «parola – parola»). Restano come sono: i
trattini tra lettere, «-parola» attaccato, il trattino a inizio paragrafo (dialogo o elenco), le sequenze di più
trattini. Si sostituisce un carattere con un altro: i conti dei caratteri non cambiano.
Puntini (regola `puntini`): «...» e «…» diventano «…» (un solo carattere: il punto di fine frase non si confonde
con i tre punti). Le omissioni tra parentesi, «(...)» e «[...]», diventano «…» senza le parentesi (restano una pausa).
«..», «....» e le serie più lunghe (residui di indici puntinati) non si toccano e vanno in `da_rivedere`. I caratteri
non spazio tolti sono registrati nel rapporto (`car_tolti`).
Parentesi (regola `parentesi`, opzione `parentesi_come`): «trattini» (predefinito, scelto all'ascolto) e «virgole»
trasformano le tonde brevi a metà frase in incisi («a (b) c» → «a – b – c» / «a, b, c»); «lascia» non cambia nulla. Si cambia solo se:
c'è una parola davanti e uno spazio, la chiusura è seguita da spazio o da . , ; : ! ?, il contenuto ha da 1 a 10
parole e nessun . ! ? ; : virgolette o parentesi, e la coppia non sta dentro un'altra parentesi. Se dopo la chiusura
c'è già un segno, la chiusura sparisce (un carattere in meno, in `car_tolti`). Il resto resta com'è (all'inizio o alla
fine del paragrafo, lungo, con frasi, annidato, quadre): solo un conteggio (`pun_parentesi_lasciate`), non una nota.
Spazi (regola `spazi`): si tolgono gli spazi di troppo attorno ai segni, mai lettere (i conti dei caratteri non cambiano).
Prima di , ; : ? ! se prima c'è una lettera o una cifra («perché ?» → «perché?»); prima del punto solo se prima c'è una
lettera o una cifra e dopo uno spazio o la fine («Fine . Poi» → «Fine. Poi»; «.odt» resta); dentro le virgolette
(«« Ciao »» → ««Ciao»», anche “ ”: nessuno spazio dopo l'apertura, se sta all'inizio, dopo spazio o dopo un segno
d'apertura, né prima della chiusura, se è seguita da spazio, segno o fine); dentro le tonde («( testo )» → «(testo)»).
Non si toccano: « …» (lo spazio davanti ai puntini delle omissioni è voluto), «, ,» e simili, il punto prima di lettere.
Punto mancante (regola `punto`): un paragrafo che finisce con una lettera o una cifra prende il punto se il paragrafo dopo
comincia con una maiuscola, una cifra o un segno (non con una minuscola, nemmeno dopo un'apertura o un trattino:
la frase continua) oppure è l'ultimo. Non si tocca ciò che finisce con : , ; ) » o una virgoletta aperta. Il punto
è un carattere in più (`car_aggiunti`); i casi lasciati perché la frase continua sono contati (`pun_punto_frase_continua`).
Chiamata con il solo titolo, la funzione gli dà il punto finale (titolo parlato).
Apostrofo seguito da caporale (regola `apostrofo_caporale`, scelta all'ascolto): «l'« egemonia »» → «l'egemonia» (con la
caporale la «l» è letta come lettera). Si tolgono apertura, chiusura abbinata e gli spazi dentro, solo se la coppia sta in
un paragrafo, ha del testo e non contiene altre virgolette; il resto è contato in `pun_apostrofo_caporale_lasciate`.
Apostrofi: ’ ʼ diventano ' sempre, ´ e ` solo tra due lettere. Il carattere ’ che chiude una ‘ non è un apostrofo.
Ogni regola è disattivabile (`Opzioni.regole_disattive`) e conta nel rapporto come `pun_<nome>`.
"""
from __future__ import annotations

import re

from .modelli import Nota, Rapporto

REGOLE = ("virgolette", "apostrofo_caporale", "apostrofi", "trattini", "puntini", "parentesi", "spazi", "punto")
PARENTESI_COME = ("lascia", "virgole", "trattini")

_APERTURE = frozenset("([{«“‘„—–-/")
_APOSTROFI = "’ʼ"  # sempre apostrofi, tranne l'’ che chiude una ‘
_TRA_LETTERE = "´`"


def _apre(s: str, i: int) -> bool:
    prima = s[i - 1] if i else ""
    dopo = s[i + 1] if i + 1 < len(s) else ""
    return (not prima or prima.isspace() or prima in _APERTURE) and bool(dopo) and not dopo.isspace()


def _chiusura_singola_dopo(s: str, i: int) -> bool:
    """C'è più avanti un ’ che non sia un apostrofo (tra due lettere)?"""
    for j in range(i + 1, len(s)):
        if s[j] == "’" and not (s[j - 1].isalpha() and j + 1 < len(s) and s[j + 1].isalpha()):
            return True
    return False


def _inizia_con_apertura(s: str) -> bool:
    return s[:1] in ("«", "“", "„", "‘") or (s[:1] == '"' and _apre(s, 0))


def _virgolette(s: str, pila: list, idx: int, togli_apostrofo: bool = False) -> tuple[str, int, str, int, int]:
    """`pila`: aperture rimaste aperte dal paragrafo prima (voci (segno originale, forma scritta, paragrafo,
    posizione)); si aggiorna sul posto. Restituisce (testo, caratteri cambiati, problema: '' o descrizione breve,
    coppie tolte per l'apostrofo seguito da caporale, coppie con apostrofo lasciate)."""
    dritte = s.count('"')
    out = list(s)
    cambiati = 0
    problema = ""
    coppie: list[tuple[int, int]] = []  # (apertura, chiusura) chiuse nello stesso paragrafo
    aperture: list[int] = []

    def apri(ch: str, forma: str, i: int) -> None:
        pila.append((ch, forma, idx, i))
        aperture.append(i)

    def chiudi(i: int) -> str:
        voce = pila.pop()
        if voce[2] == idx:
            coppie.append((voce[3], i))
        return voce[1]

    for i, ch in enumerate(s):
        nuova = None
        if ch == "«":
            apri(ch, "«", i)
        elif ch in "“„" and not (ch == "“" and pila and pila[-1][0] == "„"):
            nuova = "«" if not pila else "“"
            apri(ch, nuova, i)
        elif ch == '"' and dritte % 2 == 0:
            if _apre(s, i):
                nuova = "«" if not pila else "“"
                apri(ch, nuova, i)
            elif pila and pila[-1][0] == '"':
                nuova = "»" if chiudi(i) == "«" else "”"
            elif pila:
                nuova = "»" if chiudi(i) == "«" else "”"
                problema = "virgolette miste"
            else:
                problema = "virgolette chiusa senza apertura"
        elif ch == "‘" and _apre(s, i) and _chiusura_singola_dopo(s, i):
            nuova = "«" if not pila else "“"
            apri(ch, nuova, i)
        elif ch == "’" and pila and pila[-1][0] == "‘" and not (
                s[i - 1].isalpha() and i + 1 < len(s) and s[i + 1].isalpha()) and not (
                (i == 0 or s[i - 1].isspace()) and i + 1 < len(s) and s[i + 1].isalpha()):
            # un «’» dopo uno spazio e prima di una lettera («’em», «’twas») è un apostrofo, non una chiusura
            nuova = "»" if chiudi(i) == "«" else "”"
        elif ch in "”»" or (ch == "“" and pila and pila[-1][0] == "„"):
            if pila:
                nuova = "»" if chiudi(i) == "«" else "”"
            else:
                nuova = "»"
                problema = "chiusura senza apertura"
        if nuova and nuova != ch:
            out[i] = nuova
            cambiati += 1
    if dritte % 2:
        problema = "virgolette dritte dispari"

    # Apostrofo seguito da caporale («l'« egemonia »»): la «l» sarebbe letta come lettera. Si tolgono la coppia e gli
    # spazi dentro, solo se la coppia sta in un paragrafo, ha del testo e non contiene altre virgolette.
    tolte = lasciate = 0
    togli: set[int] = set()
    for a, b in (coppie if togli_apostrofo else ()):
        if not (a >= 2 and s[a] in "«“" and s[a - 1] in "'’ʼ" and s[a - 2].isalpha()):
            continue
        dentro = s[a + 1:b]
        if not dentro.strip() or any(a < k < b for k in aperture) or any(c in dentro for c in "”»"):
            lasciate += 1
            continue
        togli.update((a, b))
        k = a + 1
        while s[k].isspace():
            togli.add(k)
            k += 1
        k = b - 1
        while s[k].isspace():
            togli.add(k)
            k -= 1
        tolte += 1
    if togli:
        cambiati -= sum(1 for k in togli if out[k] != s[k])
        out = [c for k, c in enumerate(out) if k not in togli]
    return "".join(out), cambiati, problema, tolte, lasciate


def _apostrofi(s: str) -> tuple[str, int]:
    out = list(s)
    n = 0
    for i, ch in enumerate(s):
        if ch in _APOSTROFI or (ch in _TRA_LETTERE and 0 < i < len(s) - 1
                                and s[i - 1].isalpha() and s[i + 1].isalpha()):
            out[i] = "'"
            n += 1
    return "".join(out), n


_TRATTINO_INCISO = re.compile(r"(?<=\s)(?<![-–—])[-–—](?![-–—])(?=\s|[,.;:!?»)«“]|$)")


def _trattini(s: str) -> tuple[str, int]:
    """Restituisce (testo, trattini cambiati): quelli già «–» non contano."""
    cambiati = 0

    def sostituisci(m: re.Match) -> str:
        nonlocal cambiati
        cambiati += m.group() != "–"
        return "–"

    return _TRATTINO_INCISO.sub(sostituisci, s), cambiati


_OMISSIONE = re.compile(r"\(\s*(?:\.{3}|…)\s*\)|\[\s*(?:\.{3}|…)\s*\]")
_TRE_PUNTI = re.compile(r"(?<!\.)\.{3}(?!\.)")
_PUNTI_DUBBI = re.compile(r"(?<!\.)(?:\.{2}|\.{4,})(?!\.)")


def _puntini(s: str) -> tuple[str, int, int, bool]:
    """Restituisce (testo, omissioni, puntini cambiati, ci sono punti dubbi: «..», «....» o serie lunghe)."""
    s, omissioni = _OMISSIONE.subn("…", s)
    s, tre = _TRE_PUNTI.subn("…", s)
    return s, omissioni, tre, bool(_PUNTI_DUBBI.search(s))


_PARENTESI = re.compile(r"(?<=\w) \(([^()]*)\)(?=[ .,;:!?])")
_NON_AMMESSI_DENTRO = re.compile(r"[.!?;:«»“”\"…\[\]{}]")


def _parentesi(s: str, come: str, rapporto: Rapporto) -> str:
    def sostituisci(m: re.Match) -> str:
        if s.count("(", 0, m.start()) > s.count(")", 0, m.start()):  # dentro un'altra parentesi
            return m.group()
        contenuto = m.group(1).strip()
        if not 1 <= len(contenuto.split()) <= 10 or _NON_AMMESSI_DENTRO.search(contenuto):
            rapporto.conta("pun_parentesi_lasciate")
            return m.group()
        rapporto.conta("pun_parentesi")
        dopo_spazio = s[m.end()] == " "
        if not dopo_spazio:
            rapporto.conta("pun_parentesi_chiusura_tolta")
        if come == "virgole":
            return f", {contenuto}" + ("," if dopo_spazio else "")
        return f" – {contenuto}" + (" –" if dopo_spazio else "")

    return _PARENTESI.sub(sostituisci, s)


_ALNUM = r"[^\W_]"
_SPAZIO_PRIMA_DEL_SEGNO = re.compile(r"(?<=" + _ALNUM + r") +(?=[,;:?!])|(?<=" + _ALNUM + r") +(?=\.(?:\s|$))")
_SPAZIO_DOPO_APERTURA = re.compile(r"(?:^|(?<=[\s(\[–—«“-]))([«“]) +(?=\S)")
_SPAZIO_PRIMA_CHIUSURA = re.compile(r"(?<=\S) +([»”])(?=[\s.,;:!?)\]…»”]|$)")
_SPAZIO_NELLE_TONDE = re.compile(r"\( +(?=" + _ALNUM + r")|(?<=" + _ALNUM + r") +\)")


def _spazi(s: str, rapporto: Rapporto) -> str:
    s, n = _SPAZIO_PRIMA_DEL_SEGNO.subn("", s)
    rapporto.conta("pun_spazi_segni", n)
    s, n1 = _SPAZIO_DOPO_APERTURA.subn(lambda m: m.group(1), s)
    s, n2 = _SPAZIO_PRIMA_CHIUSURA.subn(lambda m: m.group(1), s)
    rapporto.conta("pun_spazi_virgolette", n1 + n2)
    s, n = _SPAZIO_NELLE_TONDE.subn(lambda m: "(" if m.group().startswith("(") else ")", s)
    rapporto.conta("pun_spazi_parentesi", n)
    return s


_APERTURE_INIZIO = "«“‘\"'([–—- "


def _punto_mancante(paragrafi: list[str], rapporto: Rapporto) -> list[str]:
    out = list(paragrafi)
    for i, p in enumerate(out):
        t = p.rstrip()
        if not t or not t[-1].isalnum():
            continue
        if i + 1 < len(out) and out[i + 1].lstrip(_APERTURE_INIZIO)[:1].islower():
            rapporto.conta("pun_punto_frase_continua")
            continue
        out[i] = t + "."
        rapporto.conta("pun_punto_aggiunto")
        rapporto.car_aggiunti += 1
    return out


def normalizza_punteggiatura(paragrafi: list[str], rapporto: Rapporto, disattive: frozenset[str] = frozenset(),
                             parentesi_come: str = "trattini") -> list[str]:
    if parentesi_come not in PARENTESI_COME:
        raise ValueError(f"parentesi_come deve essere uno tra {PARENTESI_COME}, non «{parentesi_come}»")
    out: list[str] = []
    segnalati: set[int] = set()
    riportata: list = []  # aperture rimaste aperte alla fine del paragrafo prima

    def segnala(idx: int) -> None:
        if idx not in segnalati:
            segnalati.add(idx)
            rapporto.conta("pun_virgolette_da_rivedere")
            rapporto.da_rivedere.append(Nota("pun_virgolette", idx, out[idx][:200]))

    for i, p in enumerate(paragrafi):
        problema = ""
        pila: list = []
        if "virgolette" not in disattive:
            # Apertura ripetuta all'inizio: la citazione prima continua qui (uso italiano), non si segnala.
            pila = [] if riportata and _inizia_con_apertura(p) else riportata
            prima = p
            p, n, problema, tolte, lasciate = _virgolette(p, pila, i, "apostrofo_caporale" not in disattive)
            rapporto.conta("pun_virgolette", n)
            rapporto.conta("pun_apostrofo_caporale", tolte)
            rapporto.conta("pun_apostrofo_caporale_lasciate", lasciate)
            if tolte:
                rapporto.misura(prima, p)
        if "apostrofi" not in disattive:
            p, n = _apostrofi(p)
            rapporto.conta("pun_apostrofi", n)
        if "trattini" not in disattive:
            p, n = _trattini(p)
            rapporto.conta("pun_trattini", n)
        dubbi = False
        if "puntini" not in disattive:
            prima = p
            p, omissioni, tre, dubbi = _puntini(p)
            rapporto.conta("pun_puntini_omissioni", omissioni)
            rapporto.conta("pun_puntini", tre)
            rapporto.misura(prima, p)
        if "parentesi" not in disattive and parentesi_come != "lascia":
            prima = p
            p = _parentesi(p, parentesi_come, rapporto)
            rapporto.misura(prima, p)
        if "spazi" not in disattive:
            p = _spazi(p, rapporto)
        out.append(p)
        if dubbi:
            rapporto.conta("pun_puntini_da_rivedere")
            rapporto.da_rivedere.append(Nota("pun_puntini", i, p[:200]))
        if problema:
            segnala(i)
        for voce in pila:  # aperture del paragrafo prima che nessuna chiusura ha chiuso
            if voce[2] < i:
                segnala(voce[2])
        riportata = [voce for voce in pila if voce[2] == i]
    for voce in riportata:  # aperte fino alla fine del testo
        segnala(voce[2])
    if "punto" not in disattive:
        out = _punto_mancante(out, rapporto)
    return out
