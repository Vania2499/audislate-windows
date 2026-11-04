"""Estrattore DOCX (python-docx, licenza MIT). Solo estrazione: nessuna pulizia del testo (Fase 2).

I capitoli seguono gli stili «Titolo N» / «Heading N». Ciò che non viene letto (note, intestazioni,
immagini, modifiche non accettate, controlli di contenuto) è segnalato in `avvisi`, mai perso in silenzio.
"""
from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path

from docx import Document
from docx.opc.exceptions import PackageNotFoundError
from docx.table import Table
from docx.text.paragraph import Paragraph
from lxml import etree

from .comuni import (
    DIM_BLOCCO, SOGLIA_LUNGO, TitoloRilevato, capitoli_a_blocchi, costruisci_capitoli, leggi_byte,
    parti_per_paragrafi,
)
from .modelli import Book, Chapter, ExtractionError

MAX_DECOMPRESSO = 500 * 1024 * 1024  # protezione dagli archivi "bomba"
_OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"  # DOC vecchio, oppure DOCX protetto da password
_STILE_TITOLO = re.compile(r"(heading|titolo)\s*([1-9])", re.I)
_STILE_INDICE = re.compile(r"(toc|sommario)\s*[1-9]", re.I)  # voci di un indice scritto nel documento
_INDICE = -1  # "livello" dei paragrafi in stile indice
_ESADECIMALE = re.compile(r"(?=[0-9a-f]*\d)[0-9a-f]{12,}", re.I)


def _livello(p: Paragraph) -> int:
    """Livello del titolo (1-9) dallo stile del paragrafo; _INDICE per le voci di un indice; 0 per il testo."""
    try:
        nome = (p.style.name if p.style is not None else "") or ""
    except Exception:  # stile mancante o danneggiato: si tratta come testo normale
        return 0
    nome = nome.strip()
    if _STILE_INDICE.fullmatch(nome):
        return _INDICE
    m = _STILE_TITOLO.fullmatch(nome)
    return int(m.group(2)) if m else 0


def _blocchi(contenitore, visti: set, in_tabella: bool = False) -> list[tuple[str, int]]:
    """Paragrafi non vuoti in ordine di documento come (testo, livello). Le celle unite si leggono una volta."""
    out: list[tuple[str, int]] = []
    for b in contenitore.iter_inner_content():
        if isinstance(b, Paragraph):
            testo = b.text.strip()
            if testo:
                out.append((testo, 0 if in_tabella else _livello(b)))
        elif isinstance(b, Table):
            for riga in b.rows:
                for cella in riga.cells:
                    if cella._tc in visti:
                        continue
                    visti.add(cella._tc)
                    out.extend(_blocchi(cella, visti, in_tabella=True))
    return out


def _origine(origine: str) -> str:
    """Da «docx:righe a-b» (righe del testo di lavoro, un paragrafo ogni due righe) a «docx:paragrafi p-q»."""
    m = re.fullmatch(r"docx:righe (\d+)-(\d+)", origine)
    if not m:
        return origine
    a, b = int(m.group(1)), int(m.group(2))
    return f"docx:paragrafi {(a - 1) // 2 + 1}-{max((b - 1) // 2 + 1, (a - 1) // 2 + 1)}"


def _dividi_lunghi(capitoli: list[Chapter]) -> list[Chapter]:
    """Divide i capitoli di tipo "capitolo" oltre SOGLIA_LUNGO a confini di paragrafo, in parti da circa
    DIM_PARTE caratteri («<titolo> – Parte N»). Le parti sono incerte; il testo non cambia, solo si taglia."""
    out: list[Chapter] = []
    for c in capitoli:
        paras = c.testo.split("\n\n")
        parti = parti_per_paragrafi(paras) if c.tipo == "capitolo" and len(c.testo) > SOGLIA_LUNGO else []
        if len(parti) < 2:
            out.append(c)
            continue
        motivo = "Capitolo molto lungo diviso a confini di paragrafo (circa 40.000 caratteri)"
        for n, (a, b) in enumerate(parti, 1):
            out.append(Chapter(
                f"{c.titolo} – Parte {n}", "\n\n".join(paras[a:b]).strip(), 0,
                f"{c.origine}[parte {n}/{len(parti)}]", c.tipo, True,
                f"{c.motivo_incerto}; {motivo}" if c.motivo_incerto else motivo))
    for k, c in enumerate(out):
        c.ordine = k
    return out


def _avvisi_contenuto_non_letto(doc, zf: zipfile.ZipFile) -> list[str]:
    avvisi: list[str] = []
    corpo = doc.element.body
    if corpo.xpath(".//w:ins | .//w:moveTo"):
        avvisi.append("Il documento ha modifiche non accettate: il testo inserito potrebbe mancare. "
                      "Accettale in Word e riprova.")
    if corpo.xpath("./w:sdt"):
        avvisi.append("Il documento ha controlli di contenuto (per esempio un indice automatico): "
                      "il loro testo non è stato letto.")
    for nome, etichetta in (("word/footnotes.xml", "note a piè di pagina"), ("word/endnotes.xml", "note di chiusura")):
        if nome in zf.namelist():
            dati = zf.read(nome)
            veri = [t for t in re.findall(rb"<w:(?:foot|end)note\b[^>]*>", dati) if b"w:type=" not in t]
            if veri:
                avvisi.append(f"Il documento ha {etichetta} ({len(veri)}): non sono incluse nel testo.")
    try:
        con_testo = any(
            p.text.strip()
            for s in doc.sections
            for parte in (s.header, s.footer, s.first_page_header, s.first_page_footer)
            for p in parte.paragraphs
        )
    except Exception:
        con_testo = False
    if con_testo:
        avvisi.append("Intestazioni e piè di pagina non incluse nel testo.")
    n_img = len(doc.inline_shapes)
    if n_img:
        avvisi.append(f"Immagini ignorate: {n_img} (nessun OCR).")
    return avvisi


def extract(percorso: str | Path) -> Book:
    percorso = Path(percorso)
    dati = leggi_byte(percorso)
    if dati.startswith(_OLE):
        raise ExtractionError(
            f"Il file «{percorso.name}» è protetto da password oppure è un vecchio file .doc rinominato. "
            "Toglila o salvalo come .docx da Word e riprova.")
    try:
        zf = zipfile.ZipFile(io.BytesIO(dati))
    except zipfile.BadZipFile:
        raise ExtractionError(f"Il file «{percorso.name}» non è un DOCX valido o è danneggiato.") from None
    with zf:
        if sum(i.file_size for i in zf.infolist()) > MAX_DECOMPRESSO:
            raise ExtractionError("Il documento è troppo grande una volta decompresso (oltre 500 MB).")
        try:
            doc = Document(io.BytesIO(dati))
        except (PackageNotFoundError, KeyError, etree.XMLSyntaxError, ValueError):
            raise ExtractionError(f"Il file «{percorso.name}» non è un DOCX valido o è danneggiato.") from None
        avvisi = _avvisi_contenuto_non_letto(doc, zf)
        blocchi = _blocchi(doc, set())
        props = doc.core_properties

    if not blocchi:
        raise ExtractionError(f"Il documento «{percorso.name}» non contiene testo.")

    # Testo di lavoro: un paragrafo ogni due righe (riga vuota in mezzo), come negli altri estrattori.
    righe: list[str] = []
    titoli: list[TitoloRilevato] = []
    livelli: list[int] = []
    voci_indice: list[int] = []  # riga di ogni paragrafo in stile indice
    for testo, livello in blocchi:
        if livello == _INDICE:
            voci_indice.append(len(righe))
        elif livello:
            titoli.append(TitoloRilevato(len(righe), len(righe) + 1, testo))
            livelli.append(livello)
        righe += [testo, ""]

    titolo_meta = (props.title or "").strip()
    if not titolo_meta or _ESADECIMALE.search(titolo_meta):
        if titolo_meta:
            avvisi.append(f"Titolo nei metadati non valido («{titolo_meta}»): uso il nome del file.")
        titolo_meta = ""
    lingua = (props.language or "").strip()
    if lingua and lingua.lower().split("-")[0] != "it":
        avvisi.append(f"Lingua dichiarata nel file: {lingua}.")
    book = Book(
        titolo=titolo_meta or percorso.stem, autore=(props.author or "").strip(), lingua=lingua, avvisi=avvisi,
    )

    if not titoli:
        book.capitoli = capitoli_a_blocchi(righe, "docx", DIM_BLOCCO)
        if len(book.capitoli) == 1:
            c = book.capitoli[0]
            c.incerto, c.motivo_incerto = True, "Nessun titolo trovato nel file"
            book.metodo_capitoli = "unico"
            book.avvisi.append("Nessun titolo (stile «Titolo 1» o simili) trovato: il file è un unico capitolo.")
        else:
            book.metodo_capitoli = "blocchi"
            book.avvisi.append("Nessun titolo (stile «Titolo 1» o simili) trovato: "
                               "testo diviso in blocchi di dimensione fissa.")
    else:
        livello = min(livelli)
        if livelli.count(livello) == 1 and len(set(livelli)) > 1:
            # Un solo titolo di livello massimo: è il titolo del documento, si divide al livello dopo.
            k = livelli.index(livello)
            if not titolo_meta:
                book.titolo = titoli[k].titolo
            righe[titoli[k].inizio] = ""
            livello = min(l for l in livelli if l > livello)
        titoli = [t for t, l in zip(titoli, livelli) if l == livello]

        # Indice scritto nel documento (stili «toc N» / «Sommario N»): ogni gruppo di voci diventa un capitolo
        # di tipo "indice" (o rende tale il capitolo il cui titolo lo precede subito). Il testo resta.
        inizi_indice: set[int] = set()  # riga (da 1) di inizio dei capitoli di tipo indice
        titoli_inizio = {t.inizio for t in titoli}
        righe_indice = set(voci_indice)
        for r in voci_indice:
            if r - 2 in righe_indice:
                continue  # non è la prima voce del gruppo
            if r - 2 in titoli_inizio:
                inizi_indice.add(r - 2 + 1)
            else:
                titoli.append(TitoloRilevato(r, r, "Indice"))
                inizi_indice.add(r + 1)
        titoli.sort(key=lambda t: t.inizio)
        book.capitoli = costruisci_capitoli(righe, titoli, "docx")
        for c in book.capitoli:
            m = re.match(r"docx:righe (\d+)-", c.origine)
            if m and int(m.group(1)) in inizi_indice:
                c.tipo = "indice"
        book.metodo_capitoli = "titoli"

    for c in book.capitoli:
        c.origine = _origine(c.origine)
    book.capitoli = _dividi_lunghi(book.capitoli)
    return book
