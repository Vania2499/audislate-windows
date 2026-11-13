# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Estrattore PDF: pdfminer.six (MIT) per il testo con la sua posizione, pypdf (BSD-3) per metadati e cifratura.

Solo estrazione: nessuna pulizia del testo (Fase 2). Dentro un paragrafo gli a capo restano «\\n» e il
trattino a fine riga resta com'è; i paragrafi sono separati da una riga vuota.

Capitoli: dai segnalibri del PDF; senza segnalibri, dai titoli in carattere grande; altrimenti unico o blocchi.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from pdfminer.high_level import extract_pages
from pdfminer.layout import LAParams, LTChar, LTFigure, LTTextBox, LTTextLine
from pdfminer.pdfdocument import PDFEncryptionError, PDFPasswordIncorrect
from pdfminer.pdfparser import PDFSyntaxError
from pdfminer.psparser import PSException
from pypdf import PdfReader
from pypdf.errors import PyPdfError

from .comuni import (
    DIM_BLOCCO, SOGLIA_LUNGO, SOGLIA_TESTO_INIZIALE, dividi_capitoli_lunghi, marca_titoli_brevi, parti_per_paragrafi,
    tipo_da_titolo,
)
from .modelli import Book, Chapter, ExtractionError

_FINE_FRASE = tuple(".!?…:;»\"”)")
_ESADECIMALE = re.compile(r"(?=[0-9a-f]*\d)[0-9a-f]{12,}", re.I)
_TITOLO_SPAZZATURA = re.compile(
    r"(microsoft (word|powerpoint|excel) - .*|.*\.(docx?|odt|rtf|txt|pdf|indd)|untitled|senza titolo|documento\d*)",
    re.I)
SOGLIA_SPAZIO = 0.5  # spazio verticale tra due righe, in multipli del corpo: oltre, nuovo paragrafo
SOGLIA_RIENTRO = 0.8  # rientro della prima riga, in multipli del corpo: oltre, nuovo paragrafo
SOGLIA_RIGA_CORTA = 3.0  # riga che finisce prima del margine destro di tanti corpi (e chiude una frase)
SOGLIA_APPESO = 0.6  # tolleranza, in corpi, per allineare una riga al testo dopo il segno di elenco
SOGLIA_CORPO_TITOLO = 1.15  # un titolo per aspetto ha il carattere almeno così più grande del testo
MAX_TITOLO = 200  # caratteri: un paragrafo più lungo non è un titolo
TOLLERANZA_CORPO = 1.0  # punti: corpi così vicini sono lo stesso livello di titolo
TOLLERANZA_DOPPIA = 1.5  # punti: stessa riga stampata due volte (finto grassetto) se il testo è uguale e la
                         # posizione differisce al massimo di tanto
ZONA_MARGINE = 0.15  # fascia alta e bassa della pagina (frazione dell'altezza) dove cercare intestazioni e numeri
QUOTA_RIPETUTA = 0.25  # quota minima di pagine con la stessa intestazione (senza numero), alla stessa altezza
MAX_INTESTAZIONE = 120  # caratteri: una linea più lunga non è un'intestazione
_NUMERO_SOLO = re.compile(r"[-–—(\[]?\s*(?:pag(?:ina|\.)?\s*)?(\d{1,4})(?:\s*(?:/|di|of)\s*\d{1,4})?\s*[-–—)\]]?", re.I)
_INTERO = re.compile(r"\d{1,4}")
# Segno di elenco a inizio riga: puntini e trattini, «1.», «12)», «(3)», «a)».
_ELENCO = re.compile(r"([•·▪◦‣○●■□–—*-]|\(?\d{1,3}[.)]|\(?[a-z]\))\s")


@dataclass
class _Riga:
    testo: str
    x0: float
    x1: float
    alto: float  # y del bordo superiore (in PDF la y cresce verso l'alto)
    basso: float
    corpo: float  # dimensione media dei caratteri, in punti
    x_testo: float = 0.0  # dove comincia il testo dopo un segno di elenco («• testo»); altrimenti x0


@dataclass
class _Pagina:
    numero: int  # da 1
    box: list[list[_Riga]]
    car_figure: int = 0  # caratteri dentro figure (non letti)
    doppie: int = 0  # righe stampate due volte nello stesso punto (contate una volta)
    y0: float = 0.0  # bordo inferiore della pagina
    altezza: float = 0.0


@dataclass
class _Paragrafo:
    righe: list[str]
    pagina: int
    pagina_fine: int
    rientro: bool  # la prima riga è rientrata
    corpo: float

    @property
    def testo(self) -> str:
        return "\n".join(self.righe)


def _conta(s: str) -> int:
    return sum(1 for c in s if not c.isspace())


def _x_testo(riga: LTTextLine, testo: str) -> float:
    """x del primo carattere dopo il segno di elenco iniziale; x0 della riga se non c'è un segno di elenco."""
    if not _ELENCO.match(testo):
        return riga.x0
    visto, spazio = False, False
    for c in riga:
        t = c.get_text()
        if t.isspace():
            spazio = spazio or visto
        elif isinstance(c, LTChar):
            if spazio:
                return c.x0
            visto = True
    return riga.x0


def _car_in_figura(el) -> int:
    n = 0
    for f in el:
        if isinstance(f, LTChar):
            n += _conta(f.get_text())
        elif isinstance(f, LTFigure):
            n += _car_in_figura(f)
    return n


# ---------- apertura e lettura ----------

def _controlla_intestazione(percorso: Path) -> None:
    try:
        with percorso.open("rb") as f:
            inizio = f.read(1024)
    except FileNotFoundError:
        raise ExtractionError(f"File non trovato: {percorso.name}") from None
    except OSError as e:
        raise ExtractionError(f"Impossibile leggere il file «{percorso.name}»: {e.strerror or e}") from None
    if b"%PDF-" not in inizio:
        raise ExtractionError(f"Il file «{percorso.name}» non è un PDF valido.")


def _apri(percorso: Path) -> PdfReader:
    try:
        r = PdfReader(str(percorso))
        if r.is_encrypted and not r.decrypt(""):
            raise ExtractionError(f"Il PDF «{percorso.name}» è protetto da password e non può essere letto.")
        len(r.pages)  # forza la lettura dell'elenco delle pagine
        return r
    except ExtractionError:
        raise
    except (PyPdfError, ValueError, KeyError, OSError, NotImplementedError):
        raise ExtractionError(f"Il PDF «{percorso.name}» è danneggiato o non leggibile.") from None


def _togli_doppie(pag: _Pagina) -> None:
    """Una riga con lo stesso testo e la stessa posizione di un'altra della pagina è la stessa scritta
    stampata due volte (finto grassetto, ombra): si conta una volta sola."""
    viste: list[_Riga] = []
    nuovi: list[list[_Riga]] = []
    for box in pag.box:
        tenute = []
        for r in box:
            if any(r.testo == s.testo and abs(r.x0 - s.x0) <= TOLLERANZA_DOPPIA
                   and abs(r.alto - s.alto) <= TOLLERANZA_DOPPIA for s in viste):
                pag.doppie += 1
                continue
            viste.append(r)
            tenute.append(r)
        if tenute:
            nuovi.append(tenute)
    pag.box = nuovi


def _leggi_pagine(percorso: Path) -> list[_Pagina]:
    pagine: list[_Pagina] = []
    try:
        for k, layout in enumerate(extract_pages(str(percorso), laparams=LAParams()), 1):
            pag = _Pagina(k, [], y0=layout.y0, altezza=layout.height)
            for el in layout:
                if isinstance(el, LTTextBox):
                    righe = []
                    for r in el:
                        if not isinstance(r, LTTextLine):
                            continue
                        t = r.get_text().strip()
                        if not t:
                            continue
                        corpi = [c.size for c in r if isinstance(c, LTChar)]
                        righe.append(_Riga(t, r.x0, r.x1, r.y1, r.y0,
                                           round(sum(corpi) / len(corpi), 1) if corpi else 0.0,
                                           _x_testo(r, t)))
                    if righe:
                        pag.box.append(righe)
                elif isinstance(el, LTFigure):
                    pag.car_figure += _car_in_figura(el)
            _togli_doppie(pag)
            pagine.append(pag)
    except (PDFPasswordIncorrect, PDFEncryptionError):
        raise ExtractionError(f"Il PDF «{percorso.name}» è protetto da password e non può essere letto.") from None
    except (PDFSyntaxError, PSException, ValueError, KeyError, TypeError, EOFError):
        raise ExtractionError(f"Il PDF «{percorso.name}» è danneggiato o non leggibile.") from None
    return pagine


# ---------- intestazioni, piè di pagina, numeri di pagina ----------

def _linee_visive(pag: _Pagina) -> list[list[_Riga]]:
    """Righe della pagina raggruppate per linea visiva (pezzi alla stessa altezza), dall'alto in basso."""
    righe = sorted((r for box in pag.box for r in box), key=lambda r: -r.alto)
    out: list[list[_Riga]] = []
    for r in righe:
        if out:
            alto = max(s.alto for s in out[-1])
            basso = min(s.basso for s in out[-1])
            if min(alto, r.alto) - max(basso, r.basso) > 0.5 * min(alto - basso, r.alto - r.basso):
                out[-1].append(r)
                continue
        out.append([r])
    for v in out:
        v.sort(key=lambda r: r.x0)
    return out


def _testo_linea(v: list[_Riga]) -> str:
    return " ".join(r.testo for r in v)


def _in_fascia(v: list[_Riga], pag: _Pagina, lato: str) -> bool:
    if pag.altezza <= 0:
        return False
    if lato == "alto":
        return (pag.y0 + pag.altezza - max(r.alto for r in v)) / pag.altezza <= ZONA_MARGINE
    return (min(r.basso for r in v) - pag.y0) / pag.altezza <= ZONA_MARGINE


def _numeri_ai_bordi(testo: str) -> list[int]:
    """Numeri interi all'inizio o alla fine della linea, dove stanno i numeri di pagina."""
    parole = testo.replace("|", " ").split()
    out = []
    for p in {parole[0], parole[-1]} if parole else set():
        p = p.strip("-–—()[].,")
        if _INTERO.fullmatch(p):
            out.append(int(p))
    return out


def _estremi(vis: list[list[_Riga]], pag: _Pagina) -> list[list[_Riga]]:
    """Prima e ultima linea visiva della pagina, se stanno nelle fasce di margine."""
    out = []
    if vis and _in_fascia(vis[0], pag, "alto"):
        out.append(vis[0])
    if len(vis) > 1 and _in_fascia(vis[-1], pag, "basso"):
        out.append(vis[-1])
    return out


def _togli_margini(pagine: list[_Pagina]) -> tuple[int, int, int]:
    """Toglie numeri di pagina, piè di pagina e intestazioni. Segnale principale: il numero di pagina vero,
    riconosciuto perché cresce di pagina in pagina: n sulla pagina k è un numero di pagina se una pagina vicina
    ha il numero corrispondente (n-1 su k-1, n+1 su k+1; si tollera una pagina senza numero, ±2). «Capitolo 5»
    o «Figura 4.1» non crescono così. Lo scarto tra numero stampato e pagina può cambiare nel libro (pagine
    inserite): conta solo la coerenza con le pagine vicine. Intestazioni senza numero: solo se identiche,
    alla stessa altezza, su molte pagine. Restituisce (numeri tolti, intestazioni/piè di pagina tolti, caratteri)."""
    con_testo = [p for p in pagine if any(p.box)]
    if not con_testo:
        return 0, 0, 0
    visive = {p.numero: _linee_visive(p) for p in con_testo}

    numeri: dict[int, set[int]] = {}  # pagina -> numeri ai bordi delle sue linee estreme
    ripetute: Counter = Counter()
    for p in con_testo:
        estremi = _estremi(visive[p.numero], p)
        numeri[p.numero] = {n for v in estremi for n in _numeri_ai_bordi(_testo_linea(v))}
        ripetute.update({(_testo_linea(v), round(min(r.basso for r in v))) for v in estremi
                         if not any(c.isdigit() for c in _testo_linea(v))})
    soglia_rip = max(3, QUOTA_RIPETUTA * len(con_testo))

    def numero_di_pagina(n: int, k: int) -> bool:
        return any(n + d in numeri.get(k + d, ()) for d in (-1, 1, -2, 2))

    n_num = n_int = car = 0
    for p in con_testo:
        vis = visive[p.numero]
        da_togliere: list[list[_Riga]] = []
        for lato in ("alto", "basso"):
            for tentativo in range(2):  # al massimo due linee per lato
                if not vis:
                    break
                v = vis[0] if lato == "alto" else vis[-1]
                if not _in_fascia(v, p, lato):
                    break
                t = _testo_linea(v)
                m = _NUMERO_SOLO.fullmatch(t)
                numero = bool(m) and numero_di_pagina(int(m.group(1)), p.numero)
                con_numero = (tentativo == 0 and len(t) <= MAX_INTESTAZIONE and not numero
                              and any(numero_di_pagina(n, p.numero) for n in _numeri_ai_bordi(t)))
                ripetuta = ((t, round(min(r.basso for r in v))) in ripetute
                            and ripetute[(t, round(min(r.basso for r in v)))] >= soglia_rip
                            and len(t) <= MAX_INTESTAZIONE)
                if not (numero or con_numero or ripetuta):
                    break
                n_num += numero
                n_int += not numero
                car += _conta(t)
                da_togliere.append(v)
                vis.remove(v)
        if da_togliere:
            via = {id(r) for v in da_togliere for r in v}
            p.box = [b for b in ([r for r in box if id(r) not in via] for box in p.box) if b]
    return n_num, n_int, car


# ---------- paragrafi ----------

def _unisci_tra_pagine(per_pagina: list[list[_Paragrafo]], vietate: set[int] = frozenset()) -> list[_Paragrafo]:
    """Un paragrafo che non chiude la frase a fine pagina continua nel primo della pagina dopo, se questo
    non è rientrato, non è una voce di elenco e ha lo stesso corpo. Mai verso le pagine `vietate`
    (dove comincia un capitolo), e mai per un titolo (carattere grande): un titolo non continua nella pagina dopo."""
    soglia_titolo = _corpo_del_testo([p for pars in per_pagina for p in pars]) * SOGLIA_CORPO_TITOLO
    out: list[_Paragrafo] = []
    for pars in per_pagina:
        if out and pars:
            prec, primo = out[-1], pars[0]
            if (primo.pagina == prec.pagina_fine + 1 and primo.pagina not in vietate
                    and not (soglia_titolo and prec.corpo >= soglia_titolo)
                    and not prec.testo.endswith(_FINE_FRASE)
                    and not primo.rientro and not _ELENCO.match(primo.righe[0])
                    and abs(prec.corpo - primo.corpo) <= 1.0):
                prec.righe += primo.righe
                prec.pagina_fine = primo.pagina_fine
                pars = pars[1:]
        out += pars
    return out


def _paragrafi_pagina(pag: _Pagina) -> list[_Paragrafo]:
    """Le righe della pagina in ordine di lettura (pdfminer). I box non sono paragrafi: pdfminer mette in un
    box a parte anche una prima riga rientrata.
    - Due pezzi sulla stessa linea visiva si uniscono con uno spazio.
    - Una riga che comincia con un segno di elenco inizia sempre un paragrafo; le righe allineate al testo
      dopo il segno (rientro «appeso») lo continuano.
    - Altrimenti nuovo paragrafo quando: la riga è rientrata (rispetto al margine della sua colonna e alla
      riga precedente), lo spazio verticale è grande, cambia il corpo del carattere, oppure la riga precedente
      è corta e chiude una frase. Se il testo risale (altra colonna), si va a capo solo con rientro o fine frase."""
    righe = [r for box in pag.box for r in box]
    if not righe:
        return []
    margini, destre = [], []
    for r in righe:
        colonna = [s for s in righe if s.x0 < r.x1 and s.x1 > r.x0]  # righe che si sovrappongono in orizzontale
        margini.append(Counter(round(s.x0) for s in colonna).most_common(1)[0][0])
        destre.append(max(s.x1 for s in colonna))

    out: list[_Paragrafo] = []
    cur: _Paragrafo | None = None
    x_elenco: float | None = None  # dove comincia il testo della voce di elenco in corso
    for i, r in enumerate(righe):
        corpo = r.corpo or 10.0
        rientro_margine = r.x0 - margini[i] > SOGLIA_RIENTRO * corpo
        if cur is None:
            nuovo, rientro = True, rientro_margine
        else:
            prec = righe[i - 1]
            sovrapposte = min(prec.alto, r.alto) - max(prec.basso, r.basso)
            if sovrapposte > 0.5 * min(prec.alto - prec.basso, r.alto - r.basso):
                cur.righe[-1] += " " + r.testo  # stessa linea visiva, spezzata da pdfminer
                continue
            spazio = prec.basso - r.alto
            fine_frase = prec.testo.endswith(_FINE_FRASE)
            appeso = x_elenco is not None and abs(r.x0 - x_elenco) < SOGLIA_APPESO * corpo
            rientro = rientro_margine and r.x0 - prec.x0 > SOGLIA_RIENTRO * corpo and not appeso
            if _ELENCO.match(r.testo):
                nuovo = True
            elif spazio < -corpo:  # risale: altra colonna o ordine diverso
                nuovo = rientro or fine_frase
            else:
                corta = destre[i - 1] - prec.x1 > SOGLIA_RIGA_CORTA * corpo and fine_frase
                cambia_corpo = abs(r.corpo - prec.corpo) > 1.0
                nuovo = spazio > SOGLIA_SPAZIO * corpo or rientro or corta or cambia_corpo
        if nuovo:
            cur = _Paragrafo([r.testo], pag.numero, pag.numero, rientro, r.corpo)
            out.append(cur)
            x_elenco = r.x_testo if _ELENCO.match(r.testo) else None
        else:
            cur.righe.append(r.testo)
    return out


# ---------- capitoli dai segnalibri ----------

def _segnalibri(reader: PdfReader) -> tuple[list[tuple[int, str, int]], int]:
    """Segnalibri come (livello, titolo, pagina da 1), in ordine di indice; più il numero di voci scartate
    perché la destinazione non è valida."""
    voci: list[tuple[int, str, int]] = []
    errati = 0

    def visita(lista, livello: int) -> None:
        nonlocal errati
        for x in lista:
            if isinstance(x, list):
                visita(x, livello + 1)
                continue
            try:
                pagina = reader.get_destination_page_number(x)
                titolo = " ".join(str(x.title or "").split())
            except (PyPdfError, KeyError, ValueError, TypeError, AttributeError, IndexError):
                errati += 1
                continue
            if pagina is None or pagina < 0:
                errati += 1
                continue
            voci.append((livello, titolo, pagina + 1))

    try:
        visita(reader.outline, 0)
    except (PyPdfError, KeyError, ValueError, TypeError, AttributeError, RecursionError):
        return [], errati + 1
    return voci, errati


def _scegli_livello(voci: list[tuple[int, str, int]]) -> tuple[list[tuple[str, int]], str, bool]:
    """Livello dei capitoli, come per l'MD: il più alto; se ha una sola voce e ce ne sono di più profonde, quella
    è il titolo del libro e si scende di un livello. Restituisce (voci (titolo, pagina) in ordine di pagina,
    titolo del libro dai segnalibri o "", True se l'ordine dei segnalibri non era quello delle pagine)."""
    if not voci:
        return [], "", False
    livelli = [l for l, _, _ in voci]
    livello = min(livelli)
    titolo_libro = ""
    if livelli.count(livello) == 1 and len(set(livelli)) > 1:
        titolo_libro = next(t for l, t, _ in voci if l == livello)
        livello = min(l for l in livelli if l > livello)
    scelte = [(t, p) for l, t, p in voci if l == livello]
    pagine = [p for _, p in scelte]
    ordine_diverso = pagine != sorted(pagine)
    return sorted(scelte, key=lambda v: v[1]), titolo_libro, ordine_diverso


def _norma(s: str) -> str:
    return " ".join(re.sub(r"[^\w]+", " ", s.lower()).split())


def _capitoli_da_segnalibri(paragrafi: list[_Paragrafo], scelte: list[tuple[str, int]],
                            ordine_diverso: bool) -> list[Chapter]:
    """Ogni segnalibro comincia un capitolo nella sua pagina: dal paragrafo che contiene il titolo (anche
    spezzato su più paragrafi, «Capitolo 1» + «Introduzione»), altrimenti da inizio pagina (incerto). Il testo
    prima del primo segnalibro è un capitolo «Testo iniziale». Il titolo resta anche nel testo: nulla si toglie."""
    inizi: list[tuple[int, str, int, str]] = []  # (paragrafo di inizio, titolo, pagina, motivo incerto)
    prec = 0
    for titolo, pagina in scelte:
        nt = _norma(titolo)
        idx = None
        for i in range(prec, len(paragrafi)):
            if paragrafi[i].pagina > pagina:
                break
            if paragrafi[i].pagina < pagina:
                continue
            np_ = _norma(paragrafi[i].testo)
            if nt and np_ and (np_ == nt or np_.startswith(nt + " ") or nt.startswith(np_ + " ")):
                idx = i
                break
        motivo = ""
        if idx is None:
            idx = next((i for i in range(prec, len(paragrafi)) if paragrafi[i].pagina >= pagina), len(paragrafi))
            motivo = "Titolo del segnalibro non trovato nella pagina: capitolo iniziato a inizio pagina"
        inizi.append((idx, titolo, pagina, motivo))
        prec = idx

    capitoli: list[Chapter] = []
    if inizi and inizi[0][0] > 0:
        pars = paragrafi[:inizi[0][0]]
        testo = "\n\n".join(p.testo for p in pars)
        lungo = len(testo) > SOGLIA_TESTO_INIZIALE
        capitoli.append(Chapter("Testo iniziale", testo, 0, _origine(pars), "altro", lungo,
                                "Testo lungo prima del primo segnalibro" if lungo else ""))
    for k, (idx, titolo, pagina, motivo) in enumerate(inizi):
        fine = inizi[k + 1][0] if k + 1 < len(inizi) else len(paragrafi)
        pars = paragrafi[idx:fine]
        tipo = tipo_da_titolo(titolo) or "capitolo"
        motivi = [m for m in (motivo, "Tipo dedotto dal titolo" if tipo != "capitolo" else "",
                              "Ordine dei segnalibri diverso da quello delle pagine" if ordine_diverso else "") if m]
        testo = "\n\n".join(p.testo for p in pars)
        if not testo:
            motivi.append("Capitolo senza testo")
        capitoli.append(Chapter(titolo or "Senza titolo", testo, len(capitoli),
                                _origine(pars) if pars else f"pdf:p.{pagina}", tipo, bool(motivi), "; ".join(motivi)))
    return capitoli


# ---------- capitoli dai titoli per aspetto (senza segnalibri) ----------

def _corpo_del_testo(paragrafi: list[_Paragrafo]) -> float:
    peso: Counter = Counter()
    for p in paragrafi:
        peso[p.corpo] += len(p.testo)
    return peso.most_common(1)[0][0] if peso else 0.0


def _capitoli_da_aspetto(paragrafi: list[_Paragrafo]) -> list[Chapter] | None:
    """Titoli riconosciuti dall'aspetto: paragrafi brevi in carattere più grande del testo. Livello dei capitoli:
    il gruppo di corpi (vicini entro TOLLERANZA_CORPO) più grande che compare almeno 2 volte (il titolo in
    copertina, unico, resta fuori); se i capitoli risultano in media più lunghi di SOGLIA_LUNGO si aggiunge il
    gruppo seguente. Titoli consecutivi nella stessa pagina formano un solo titolo. Tutti incerti.
    None se non si trovano almeno 2 capitoli."""
    corpo_testo = _corpo_del_testo(paragrafi)
    if corpo_testo <= 0:
        return None
    cand = [i for i, p in enumerate(paragrafi)
            if p.corpo >= corpo_testo * SOGLIA_CORPO_TITOLO and len(p.testo) <= MAX_TITOLO
            and p.testo.count("\n") <= 3 and not _ELENCO.match(p.righe[0])]
    if not cand:
        return None

    # sequenze di titoli consecutivi nella stessa pagina
    sequenze: list[list[int]] = []
    for i in cand:
        if sequenze and sequenze[-1][-1] == i - 1 and paragrafi[i - 1].pagina_fine == paragrafi[i].pagina:
            sequenze[-1].append(i)
        else:
            sequenze.append([i])

    corpi = sorted({paragrafi[i].corpo for i in cand}, reverse=True)
    gruppi: list[list[float]] = []
    for c in corpi:
        if gruppi and gruppi[-1][0] - c <= TOLLERANZA_CORPO:
            gruppi[-1].append(c)
        else:
            gruppi.append([c])

    totale = sum(len(p.testo) for p in paragrafi)
    scelti: set[float] = set()
    inizi: list[list[int]] = []
    for g in gruppi:
        if sum(1 for i in cand if paragrafi[i].corpo in g) < 2:
            continue  # compare una volta sola (es. titolo in copertina)
        scelti |= set(g)
        inizi = [s for s in sequenze if any(paragrafi[i].corpo in scelti for i in s)]
        if totale / (len(inizi) + 1) <= SOGLIA_LUNGO:
            break
    if len(inizi) < 2:
        return None

    motivo = "Titolo dedotto dall'aspetto del testo (carattere più grande)"
    capitoli: list[Chapter] = []
    if inizi[0][0] > 0:
        pars = paragrafi[:inizi[0][0]]
        testo = "\n\n".join(p.testo for p in pars)
        lungo = len(testo) > SOGLIA_TESTO_INIZIALE
        capitoli.append(Chapter("Testo iniziale", testo, 0, _origine(pars), "altro", lungo,
                                "Testo lungo prima del primo titolo" if lungo else ""))
    for k, s in enumerate(inizi):
        fine = inizi[k + 1][0] if k + 1 < len(inizi) else len(paragrafi)
        pars = paragrafi[s[0]:fine]
        titolo = " ".join(" ".join(paragrafi[i].righe) for i in s)
        tipo = tipo_da_titolo(titolo) or "capitolo"
        capitoli.append(Chapter(titolo, "\n\n".join(p.testo for p in pars), len(capitoli), _origine(pars), tipo,
                                True, motivo + ("; tipo dedotto dal titolo" if tipo != "capitolo" else "")))
    return capitoli


def _origine(paragrafi: list[_Paragrafo]) -> str:
    a, b = paragrafi[0].pagina, paragrafi[-1].pagina_fine
    return f"pdf:p.{a}" if a == b else f"pdf:pp.{a}-{b}"


def _elenco_pagine(numeri: list[int], max_n: int = 20) -> str:
    testo = ", ".join(str(n) for n in numeri[:max_n])
    return testo + (f" e altre {len(numeri) - max_n}" if len(numeri) > max_n else "")


# ---------- punto d'ingresso ----------

def extract(percorso: str | Path) -> Book:
    percorso = Path(percorso)
    _controlla_intestazione(percorso)
    reader = _apri(percorso)
    pagine = _leggi_pagine(percorso)

    car_pagine = [sum(_conta(r.testo) for box in p.box for r in box) for p in pagine]
    if not pagine or sum(car_pagine) == 0:
        raise ExtractionError(
            f"Il PDF «{percorso.name}» non contiene testo: probabilmente è fatto di immagini (una scansione). "
            "Serve l'OCR, che non è supportato.")

    avvisi: list[str] = []
    vuote = [p.numero for p, n in zip(pagine, car_pagine) if n == 0]
    if vuote:
        avvisi.append(f"Pagine senza testo (vuote, solo immagini o scansioni): {_elenco_pagine(vuote)}.")
    cid = [p.numero for p in pagine if any("(cid:" in r.testo for box in p.box for r in box)]
    if cid:
        avvisi.append("Caratteri illeggibili «(cid:…)» (font senza tabella dei caratteri) nelle pagine: "
                      f"{_elenco_pagine(cid)}.")
    doppie = sum(p.doppie for p in pagine)
    if doppie:
        avvisi.append(f"Testo stampato due volte nello stesso punto (finto grassetto), contato una volta: "
                      f"{doppie} righe.")
    car_figure = sum(p.car_figure for p in pagine)
    if car_figure:
        avvisi.append(f"Testo dentro figure o disegni non letto: {car_figure} caratteri.")

    n_num, n_int, car_tolti = _togli_margini(pagine)
    if n_num or n_int:
        avvisi.append(f"Tolti dal testo: {n_num} numeri di pagina e {n_int} righe di intestazione o piè di pagina "
                      f"({car_tolti} caratteri).")
    voci, n_errati = _segnalibri(reader)
    if n_errati:
        avvisi.append(f"Segnalibri non utilizzabili (destinazione non valida): {n_errati}.")
    scelte, titolo_da_segnalibro, ordine_diverso = _scegli_livello(voci)
    # un capitolo non comincia a metà di un paragrafo: nessuna unione verso le pagine dei segnalibri
    paragrafi = _unisci_tra_pagine([_paragrafi_pagina(p) for p in pagine], {p for _, p in scelte})

    # metadati
    meta = reader.metadata or {}
    titolo = " ".join(str(meta.get("/Title") or "").split())
    if not titolo or _ESADECIMALE.search(titolo) or _TITOLO_SPAZZATURA.fullmatch(titolo):
        if titolo:
            avvisi.append(f"Titolo nei metadati non valido («{titolo}»): uso il nome del file.")
        titolo = titolo_da_segnalibro or percorso.stem
    autore = " ".join(str(meta.get("/Author") or "").split())
    try:
        lingua = str(reader.trailer["/Root"].get("/Lang") or "").strip()
    except (PyPdfError, KeyError, TypeError, ValueError):
        lingua = ""
    if lingua and lingua.lower().split("-")[0] != "it":
        avvisi.append(f"Lingua dichiarata nel file: {lingua}.")

    da_aspetto = None if len(scelte) >= 2 else _capitoli_da_aspetto(paragrafi)
    if len(scelte) >= 2:
        capitoli = _capitoli_da_segnalibri(paragrafi, scelte, ordine_diverso)
        marca_titoli_brevi(capitoli)
        capitoli = dividi_capitoli_lunghi(capitoli)
        metodo = "segnalibri"
        if ordine_diverso:
            avvisi.append("L'ordine dei segnalibri non coincide con quello delle pagine: capitoli in ordine di pagina.")
    elif da_aspetto:
        marca_titoli_brevi(da_aspetto)
        capitoli = dividi_capitoli_lunghi(da_aspetto)
        metodo = "titoli_aspetto"
        avvisi.append("Segnalibri assenti o insufficienti: capitoli ricavati dai titoli in carattere grande. "
                      "Controllali prima di convertire.")
    else:
        # nessun segnalibro utilizzabile: un capitolo unico o blocchi di circa DIM_BLOCCO caratteri
        blocchi = parti_per_paragrafi([p.testo for p in paragrafi], DIM_BLOCCO)
        unico = len(blocchi) == 1
        capitoli = [
            Chapter(
                "Testo" if unico else f"Blocco {k}",
                "\n\n".join(p.testo for p in paragrafi[a:b]), k - 1, _origine(paragrafi[a:b]),
                incerto=True,
                motivo_incerto="Nessun capitolo trovato nel file" if unico
                else "Capitoli non trovati: testo diviso in blocchi di dimensione fissa",
            )
            for k, (a, b) in enumerate(blocchi, 1)
        ]
        metodo = "unico" if unico else "blocchi"
        avvisi.append("Segnalibri assenti o insufficienti: il file è un unico capitolo." if unico
                      else "Segnalibri assenti o insufficienti: testo diviso in blocchi di dimensione fissa.")

    if sum(_conta(c.testo) for c in capitoli) + car_tolti != sum(car_pagine):
        avvisi.append("Controllo caratteri: la somma dei capitoli non coincide con il testo delle pagine.")

    return Book(
        titolo=titolo, autore=autore, lingua=lingua, capitoli=capitoli, avvisi=avvisi, metodo_capitoli=metodo,
    )
