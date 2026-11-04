"""Estrattore EPUB (solo zipfile + lxml + beautifulsoup4, niente ebooklib: è AGPL).

Solo estrazione: nessuna pulizia del testo (Fase 2). Nulla viene eliminato: copertine, indici
e note restano nel libro, distinti dal campo `tipo` del capitolo.
"""
from __future__ import annotations

import posixpath
import re
import zipfile
import warnings
import zlib
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import unquote, urldefrag

from bs4 import BeautifulSoup, NavigableString, Tag, XMLParsedAsHTMLWarning
from lxml import etree

from .modelli import Book, Chapter, ExtractionError

MAX_DECOMPRESSO = 500 * 1024 * 1024  # protezione dagli archivi "bomba"
SOGLIA_FILE_CORTO = 500  # caratteri: file senza titolo più corto di così si unisce al precedente
COPERTURA_MIN = 0.5  # quota minima di testo coperta dall'indice, altrimenti indice insufficiente
SOGLIA_LUNGO = 80_000  # caratteri: un capitolo "capitolo" più lungo si divide (solo senza indice valido)
DIM_PARTE = 40_000  # caratteri circa per parte quando mancano i titoli interni
TITOLO_MANCANTE = "Senza titolo"
SOGLIA_TITOLO_BREVE = 100  # caratteri: sotto, un capitolo seguito da un capitolo vero è un probabile titolo di parte

_DC = "{http://purl.org/dc/elements/1.1/}"
_XHTML = {"application/xhtml+xml", "text/html"}
_OFFUSCAMENTO_FONT = ("http://www.idpf.org/2008/embedding", "http://ns.adobe.com/pdf/enc#RC")
_SALTA = {"script", "style", "head", "template"}
_BLOCCO = {
    "p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "li", "ul", "ol", "dl", "dt", "dd", "blockquote",
    "section", "article", "aside", "header", "footer", "nav", "figure", "figcaption", "table", "thead",
    "tbody", "tr", "td", "th", "caption", "pre", "hr", "address", "main", "body",
}
_BR = "\x00"

_TIPO_EPUB = {
    "cover": "copertina", "titlepage": "frontespizio", "halftitlepage": "frontespizio", "toc": "indice",
    "footnotes": "note", "endnotes": "note", "rearnotes": "note", "notes": "note", "footnote": "note",
    "colophon": "altro", "copyright-page": "altro", "dedication": "altro",
    "acknowledgments": "altro", "bibliography": "altro",
}
_TIPO_GUIDE = {
    "cover": "copertina", "title-page": "frontespizio", "toc": "indice", "notes": "note",
    "copyright-page": "altro", "colophon": "altro", "dedication": "altro",
    "acknowledgements": "altro", "acknowledgments": "altro", "bibliography": "altro",
}
_TIPO_TITOLO = [
    # «indice», «indici», «sommario» e gli indici di fine libro (nomi, luoghi, volume...). Non il solo «index».
    (re.compile(
        r"(indic[ei]|sommario|table of contents|contents|"
        r"indice (dei contenuti|dei capitoli|generale|analitico|del volume|del libro|dell['’]opera|"
        r"dei nomi|dei luoghi|dei nomi e dei luoghi|dei nomi e delle cose notevoli|"
        r"delle illustrazioni|delle tavole|degli autori))", re.I), "indice"),
    (re.compile(r"(copertina|cover)", re.I), "copertina"),
    (re.compile(r"(frontespizio|title ?page)", re.I), "frontespizio"),
    (re.compile(r"(note|note al testo|note dell'autore|notes|endnotes|footnotes)", re.I), "note"),
    (re.compile(r"(colophon|copyright|ringraziamenti|dedica|acknowledg\w+)", re.I), "altro"),
]
_TIPO_FILE = [
    (re.compile(r"(toc|nav)[-_\d]*", re.I), "indice"),
    (re.compile(r"(cover|copertina)[-_\d]*", re.I), "copertina"),
    (re.compile(r"(titlepage|title[-_]page|frontespizio)[-_\d]*", re.I), "frontespizio"),
    (re.compile(r"(notes?|endnotes?|footnotes?)[-_\d]*", re.I), "note"),
    (re.compile(r"(colophon|copyright)[-_\d]*", re.I), "altro"),
]
_NOME_COPERTINA = re.compile(r"(front[-_ ]?)?(cover|copertina)([-_ ]?\d+)?", re.I)  # nome intero, senza estensione
_ESADECIMALE =re.compile(r"(?=[0-9a-f]*\d)[0-9a-f]{12,}", re.I)


@dataclass
class _Doc:
    path: str
    paras: list[str]
    ancore: dict[str, int]
    heading: str
    title_tag: str
    epub_types: list[str]
    is_nav: bool
    ref: int  # caratteri non-spazio secondo un conteggio indipendente (get_text)
    titoli: list[tuple[int, str]] = field(default_factory=list)  # h1-h3: (indice del paragrafo, testo)

    @property
    def n(self) -> int:
        return sum(_conta(p) for p in self.paras)


@dataclass
class _Cap:
    titolo: str
    paras: list[str]
    origini: list[str]
    doc: _Doc
    tipo: str
    motivi: list[str] = field(default_factory=list)


def _conta(s: str) -> int:
    return sum(1 for c in s if not c.isspace())


def _parser() -> etree.XMLParser:
    return etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False)


def _soup(dati: bytes) -> BeautifulSoup:
    # Parser HTML di proposito: tollera gli XHTML malformati. L'avviso di bs4 non serve.
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", XMLParsedAsHTMLWarning)
        return BeautifulSoup(dati, "lxml")


def _collassa(s: str) -> str:
    return " ".join(s.split())


# ---------- zip ----------

class _Zip:
    def __init__(self, z: zipfile.ZipFile):
        self.z = z
        self._nomi = {n.lower(): n for n in z.namelist()}

    def leggi(self, nome: str) -> bytes | None:
        reale = nome if nome in self.z.namelist() else self._nomi.get(nome.lower())
        if reale is None:
            return None
        try:
            return self.z.read(reale)
        except (KeyError, zipfile.BadZipFile, RuntimeError, zlib.error, EOFError, NotImplementedError):
            return None


def _risolvi(base: str, href: str) -> tuple[str, str]:
    percorso, frag = urldefrag(href.strip())
    percorso = unquote(percorso)
    if not percorso:
        return base, unquote(frag)
    return posixpath.normpath(posixpath.join(posixpath.dirname(base), percorso)), unquote(frag)


# ---------- pacchetto OPF ----------

def _xml(dati: bytes, cosa: str):
    try:
        return etree.fromstring(dati, _parser())
    except etree.XMLSyntaxError:
        raise ExtractionError(f"EPUB non valido: {cosa} è danneggiato.") from None


def _controlla_drm(zz: _Zip) -> None:
    dati = zz.leggi("META-INF/encryption.xml")
    if dati is None:
        return
    algoritmi = re.findall(rb'Algorithm="([^"]+)"', dati)
    if any(a.decode("utf-8", "replace") not in _OFFUSCAMENTO_FONT for a in algoritmi):
        raise ExtractionError("Il file è protetto da DRM e non può essere letto.")


def _leggi_opf(zz: _Zip):
    cont = zz.leggi("META-INF/container.xml")
    if cont is None:
        raise ExtractionError("EPUB non valido: manca META-INF/container.xml.")
    rf = _xml(cont, "container.xml").find(".//{*}rootfile")
    percorso_opf = rf.get("full-path") if rf is not None else None
    if not percorso_opf:
        raise ExtractionError("EPUB non valido: container.xml non indica il file del pacchetto.")
    percorso_opf = unquote(percorso_opf)
    dati = zz.leggi(percorso_opf)
    if dati is None:
        raise ExtractionError("EPUB non valido: manca il file del pacchetto (OPF).")
    return percorso_opf, _xml(dati, "il file del pacchetto (OPF)")


def _manifest(opf, percorso_opf: str) -> dict[str, dict]:
    out = {}
    for it in opf.iterfind(".//{*}manifest/{*}item"):
        if it.get("id") and it.get("href"):
            out[it.get("id")] = {
                "path": _risolvi(percorso_opf, it.get("href"))[0],
                "media": (it.get("media-type") or "").lower(),
                "props": (it.get("properties") or "").split(),
            }
    return out


def _copertina(opf, percorso_opf: str, manifest: dict, zz: _Zip) -> bytes | None:
    candidati = [m["path"] for m in manifest.values() if "cover-image" in m["props"]]
    for meta in opf.iterfind(".//{*}metadata/{*}meta"):
        if meta.get("name") == "cover" and meta.get("content") in manifest:
            candidati.append(manifest[meta.get("content")]["path"])
    for ref in opf.iterfind(".//{*}guide/{*}reference"):
        if (ref.get("type") or "").lower() == "cover" and ref.get("href"):
            candidati.append(_risolvi(percorso_opf, ref.get("href"))[0])
    img = {m["path"] for m in manifest.values() if m["media"].startswith("image/")}
    for c in candidati:
        if c in img:
            dati = zz.leggi(c)
            if dati:
                return dati
    # Ripiego: copertina non dichiarata ma con un nome chiaro (cover.jpg, copertina.png, front_cover-1.jpeg...).
    for m in manifest.values():
        if m["media"].startswith("image/") and _NOME_COPERTINA.fullmatch(
                posixpath.splitext(posixpath.basename(m["path"]))[0]):
            dati = zz.leggi(m["path"])
            if dati:
                return dati
    return None


# ---------- indice ----------

def _indice_nav(zz: _Zip, manifest: dict) -> list[tuple[str, str, str]]:
    for m in manifest.values():
        if "nav" in m["props"]:
            dati = zz.leggi(m["path"])
            if dati is None:
                continue
            soup = _soup(dati)
            navs = soup.find_all("nav")
            nav = next((n for n in navs if "toc" in (n.get("epub:type") or "").split()), None) or (
                navs[0] if navs else None)
            if nav is None:
                continue
            voci = []
            for a in nav.find_all("a", href=True):
                p, f = _risolvi(m["path"], a["href"])
                voci.append((p, f, _collassa(a.get_text())))
            if voci:
                return voci
    return []


def _indice_ncx(opf, zz: _Zip, manifest: dict) -> list[tuple[str, str, str]]:
    ncx = None
    spine = opf.find(".//{*}spine")
    if spine is not None and spine.get("toc") in manifest:
        ncx = manifest[spine.get("toc")]
    if ncx is None:
        ncx = next((m for m in manifest.values() if m["media"] == "application/x-dtbncx+xml"), None)
    dati = zz.leggi(ncx["path"]) if ncx else None
    if dati is None:
        return []
    try:
        radice = etree.fromstring(dati, _parser())
    except etree.XMLSyntaxError:
        return []
    voci = []
    for np_ in radice.iter("{*}navPoint"):
        c = np_.find("{*}content")
        if c is None or not c.get("src"):
            continue
        t = np_.find("{*}navLabel/{*}text")
        p, f = _risolvi(ncx["path"], c.get("src"))
        voci.append((p, f, _collassa(t.text or "") if t is not None else ""))
    return voci


# ---------- testo dei documenti ----------

def _estrai_testo(corpo: Tag, ancore_cercate: set[str]) -> tuple[list[str], dict[str, int], list[tuple[int, str]]]:
    """Restituisce (paragrafi, posizione delle ancore, titoli h1-h3 come (indice del paragrafo, testo))."""
    paras: list[str] = []
    pos: dict[str, int] = {}
    titoli: list[tuple[int, str]] = []
    buf: list[str] = []

    def flush():
        if not buf:
            return
        testo = "".join(buf)
        buf.clear()
        righe = [r for r in (_collassa(r) for r in testo.split(_BR)) if r]
        if righe:
            paras.append("\n".join(righe))

    def visita(nodo: Tag):
        for f in nodo.children:
            if isinstance(f, Tag):
                if f.name in _SALTA:
                    continue
                if f.name == "br":
                    buf.append(_BR)
                    continue
                trovate = [v for v in (f.get("id"), f.get("name")) if v and v in ancore_cercate]
                blocco = f.name in _BLOCCO
                if blocco or trovate:
                    flush()
                for v in trovate:
                    pos.setdefault(v, len(paras))
                if f.name in ("h1", "h2", "h3"):
                    t = _collassa(f.get_text())
                    if t:
                        titoli.append((len(paras), t))  # il titolo sarà il prossimo paragrafo
                visita(f)
                if blocco:
                    flush()
            elif type(f) is NavigableString:
                buf.append(str(f))

    visita(corpo)
    flush()
    return paras, pos, titoli


def _tipi_epub(corpo: Tag) -> list[str]:
    toks: list[str] = []

    def agg(t: Tag):
        toks.extend((t.get("epub:type") or "").split())

    agg(corpo)
    figli = [c for c in corpo.children if isinstance(c, Tag)]
    if len(figli) == 1:
        agg(figli[0])
    for n in corpo.find_all("nav"):
        agg(n)
    return toks


def _leggi_doc(dati: bytes, path: str, ancore_cercate: set[str], is_nav: bool) -> _Doc:
    soup = _soup(dati)
    corpo = soup.body or soup
    paras, pos, titoli = _estrai_testo(corpo, ancore_cercate)
    h = corpo.find(re.compile(r"^h[1-6]$"))
    t = soup.find("title")
    return _Doc(
        path, paras, pos,
        _collassa(h.get_text()) if h else "",
        _collassa(t.get_text()) if t else "",
        _tipi_epub(corpo), is_nav, _conta(corpo.get_text()), titoli,
    )


# ---------- tipo del capitolo ----------

def _tipo(doc: _Doc, titolo: str, guide: dict[str, str]) -> tuple[str, str]:
    if doc.is_nav:
        return "indice", ""
    for tok in doc.epub_types:
        if tok in _TIPO_EPUB:
            return _TIPO_EPUB[tok], ""
    if doc.path in guide and guide[doc.path] in _TIPO_GUIDE:
        return _TIPO_GUIDE[guide[doc.path]], ""
    for rx, tipo in _TIPO_TITOLO:
        # Il tag <title> serve solo a riconoscere il tipo, non diventa mai il titolo del capitolo.
        if any(rx.fullmatch(t.strip().rstrip(".:;").strip()) for t in (titolo, doc.title_tag)):
            return tipo, "Tipo dedotto dal titolo"
    stem = posixpath.splitext(posixpath.basename(doc.path))[0]
    for rx, tipo in _TIPO_FILE:
        if rx.fullmatch(stem):
            return tipo, "Tipo dedotto dal nome del file"
    return "capitolo", ""


def _titolo_doc(d: _Doc) -> str:
    """Primo titolo interno del file; in mancanza, «Senza titolo». Né il tag <title> né il nome del file:
    spesso sono identici per tutti i file («index») o tecnici («content0001»)."""
    return d.heading or TITOLO_MANCANTE


def _nuovo(titolo: str, paras: list[str], origine: str, doc: _Doc, guide: dict[str, str], motivi=(),
           senza_voce: bool = False) -> _Cap:
    """senza_voce=True: il titolo non viene dall'indice, ma dal file. Una copertina si chiama «Copertina»."""
    tipo, tm = _tipo(doc, titolo, guide)
    if senza_voce and tipo == "copertina":
        titolo = "Copertina"
    return _Cap(titolo, list(paras), [origine], doc, tipo, list(motivi) + ([tm] if tm else []))


def _prima_della_voce(d: _Doc, paras: list[str], guide, motivo: str) -> _Cap:
    """Capitolo a sé per un file prima della prima voce d'indice. È incerto, tranne se il tipo è già certo
    (nav, epub:type, guide): una copertina dichiarata resta una copertina sicura."""
    c = _nuovo(_titolo_doc(d), paras, d.path, d, guide, senza_voce=True)
    if c.tipo == "capitolo" or c.motivi:
        c.motivi.insert(0, motivo)
    return c


# ---------- divisione in capitoli ----------

def _capitoli_da_indice(docs: list[_Doc], voci: list[tuple[str, str, str]], guide) -> tuple[list[_Cap], bool]:
    per_doc: dict[str, list[tuple[str, str]]] = {}
    for p, f, label in voci:
        per_doc.setdefault(p, []).append((f, label))

    indici = {d.path: i for i, d in enumerate(docs)}
    seq = [indici[p] for p, _, _ in voci]
    ordine_ok = seq == sorted(seq)

    caps: list[_Cap] = []
    prima_voce = "File prima della prima voce dell'indice"
    in_indice = False  # diventa True al primo file che ha una voce d'indice
    for d in docs:
        starts: list[tuple[int, str, str]] = []
        for frag, label in per_doc.get(d.path, []):
            if frag and frag in d.ancore:
                starts.append((d.ancore[frag], label, ""))
            elif frag:
                starts.append((0, label, "Punto di inizio non trovato nel file"))
            else:
                starts.append((0, label, ""))
        starts.sort(key=lambda s: s[0])
        visti, unici = set(), []
        for s in starts:
            if s[0] not in visti:
                visti.add(s[0])
                unici.append(s)
        starts = unici

        if not starts:
            if in_indice:
                # Di norma è la continuazione del capitolo (file spezzato): si unisce. Se però ha un titolo
                # suo e non è nell'indice, potrebbe essere un capitolo mancante: si segnala.
                caps[-1].paras += d.paras
                caps[-1].origini.append(d.path)
                if d.heading:
                    caps[-1].motivi.append(
                        f"File con titolo ma senza voce d'indice, unito a questo capitolo: "
                        f"{posixpath.basename(d.path)} («{d.heading[:40]}»)")
            else:
                # Prima della prima voce: un capitolo a sé per file, incerto (non si unisce alla copertina).
                caps.append(_prima_della_voce(d, d.paras, guide, prima_voce))
            continue
        in_indice = True
        primo = starts[0][0]
        if primo > 0:
            if caps:
                caps[-1].paras += d.paras[:primo]
                caps[-1].origini.append(d.path)
            else:
                caps.append(_prima_della_voce(d, d.paras[:primo], guide, prima_voce))
        for k, (idx, label, mot) in enumerate(starts):
            fine = starts[k + 1][0] if k + 1 < len(starts) else len(d.paras)
            frag = next((f for f, l in per_doc[d.path] if l == label and f), "")
            origine = d.path + (f"#{frag}" if frag and not mot else "")
            caps.append(_nuovo(label or _titolo_doc(d), d.paras[idx:fine], origine, d, guide,
                               [mot] if mot else []))
    return caps, ordine_ok


def _capitoli_da_file(docs: list[_Doc], guide) -> list[_Cap]:
    caps: list[_Cap] = []
    for d in docs:
        c = _nuovo(_titolo_doc(d), d.paras, d.path, d, guide,
                   ["Indice assente o insufficiente: capitoli ricavati dai file interni"], senza_voce=True)
        certo = c.tipo != "capitolo" and len(c.motivi) == 1
        if caps and not d.heading and not certo and d.n < SOGLIA_FILE_CORTO and caps[-1].tipo == "capitolo":
            caps[-1].paras += d.paras
            caps[-1].origini.append(d.path)
        else:
            caps.append(c)
    return caps


def _lung(paras: list[str]) -> int:
    return sum(len(p) for p in paras) + 2 * max(len(paras) - 1, 0)


def _parti_per_paragrafi(paras: list[str]) -> list[tuple[int, int]]:
    """Intervalli di paragrafi [a, b) di circa DIM_PARTE caratteri. Un paragrafo più lungo resta intero;
    una coda troppo piccola si unisce alla parte precedente."""
    parti: list[list[int]] = []
    inizio, dim = 0, 0
    for i, p in enumerate(paras):
        if dim > 0 and dim + len(p) + 2 > DIM_PARTE:
            parti.append([inizio, i])
            inizio, dim = i, 0
        dim += len(p) + 2
    parti.append([inizio, len(paras)])
    if len(parti) > 1 and _lung(paras[parti[-1][0]:]) < DIM_PARTE // 4:
        coda = parti.pop()
        parti[-1][1] = coda[1]
    return [(a, b) for a, b in parti]


def _dividi_lunghi(caps: list[_Cap]) -> list[_Cap]:
    """Divide i capitoli "capitolo" oltre SOGLIA_LUNGO: ai titoli interni (h1-h3, se ce ne sono almeno 2);
    i pezzi ancora troppo lunghi, o i capitoli senza titoli, a confini di paragrafo («<titolo> – Parte N»).
    Tutte le parti sono incerte. Il testo non viene alterato: solo tagliato tra paragrafi."""
    out: list[_Cap] = []
    for c in caps:
        if c.tipo != "capitolo" or _lung(c.paras) <= SOGLIA_LUNGO:
            out.append(c)
            continue
        titoli = {i: t for i, t in c.doc.titoli if i < len(c.paras)}
        tagli = sorted(i for i in titoli if i > 0)
        if len(c.doc.titoli) >= 2 and tagli:
            bordi = [0] + tagli + [len(c.paras)]
            pezzi = [(a, b, titoli.get(a, c.titolo), "Capitolo molto lungo diviso ai titoli interni")
                     for a, b in zip(bordi, bordi[1:])]
        else:
            pezzi = [(0, len(c.paras), c.titolo, "")]
        for a, b, titolo, motivo in pezzi:
            sotto = c.paras[a:b]
            if _lung(sotto) > SOGLIA_LUNGO or not motivo:
                parti = _parti_per_paragrafi(sotto)
                for n, (x, y) in enumerate(parti, 1):
                    out.append(_Cap(
                        f"{titolo} – Parte {n}" if len(parti) > 1 else titolo, sotto[x:y],
                        [f"{c.origini[0]}[paragrafi {a + x + 1}-{a + y}]"], c.doc, c.tipo,
                        c.motivi + [("Capitolo molto lungo senza titoli interni: diviso a confini di paragrafo"
                                     " (circa 40.000 caratteri)") if len(parti) > 1 else ""]))
            else:
                out.append(_Cap(titolo, sotto, [f"{c.origini[0]}[paragrafi {a + 1}-{b}]"], c.doc, c.tipo,
                                c.motivi + [motivo]))
    for c in out:
        c.motivi = [m for m in c.motivi if m]
    return out


def _marca_titoli_brevi(caps: list[_Cap]) -> None:
    """Capitoli di tipo "capitolo" sotto SOGLIA_TITOLO_BREVE caratteri, in serie e seguiti da un capitolo
    normale (es. pagine con il titolo di una parte): diventano "frontespizio", incerti. Il testo resta."""
    lung = [len("\n\n".join(c.paras).strip()) for c in caps]
    i = 0
    while i < len(caps):
        if caps[i].tipo != "capitolo" or lung[i] >= SOGLIA_TITOLO_BREVE:
            i += 1
            continue
        j = i
        while j < len(caps) and caps[j].tipo == "capitolo" and lung[j] < SOGLIA_TITOLO_BREVE:
            j += 1
        if j < len(caps) and caps[j].tipo == "capitolo":  # la serie finisce su un capitolo normale
            for c in caps[i:j]:
                c.tipo = "frontespizio"
                c.motivi.append("Capitolo molto breve prima di un capitolo vero: probabile titolo di parte")
        i = j


# ---------- punto d'ingresso ----------

def extract(percorso: str | Path) -> Book:
    percorso = Path(percorso)
    try:
        z = zipfile.ZipFile(percorso)
    except FileNotFoundError:
        raise ExtractionError(f"File non trovato: {percorso.name}") from None
    except (zipfile.BadZipFile, OSError):
        raise ExtractionError(f"Il file «{percorso.name}» non è un EPUB valido o è danneggiato.") from None
    with z:
        if sum(i.file_size for i in z.infolist()) > MAX_DECOMPRESSO:
            raise ExtractionError("L'EPUB è troppo grande una volta decompresso (oltre 500 MB).")
        return _estrai(_Zip(z), percorso)


def _estrai(zz: _Zip, percorso: Path) -> Book:
    _controlla_drm(zz)
    percorso_opf, opf = _leggi_opf(zz)
    manifest = _manifest(opf, percorso_opf)
    avvisi: list[str] = []

    spine_ids = [r.get("idref") for r in opf.iterfind(".//{*}spine/{*}itemref")]
    spine = [manifest[i] for i in spine_ids if i in manifest and manifest[i]["media"] in _XHTML]
    if not spine:
        raise ExtractionError("EPUB non valido: non contiene file di testo da leggere (spine vuoto).")

    guide = {}
    for ref in opf.iterfind(".//{*}guide/{*}reference"):
        if ref.get("href") and ref.get("type"):
            guide[_risolvi(percorso_opf, ref.get("href"))[0]] = ref.get("type").lower()

    voci = _indice_nav(zz, manifest) or _indice_ncx(opf, zz, manifest)
    ancore: dict[str, set[str]] = {}
    for p, f, _ in voci:
        if f:
            ancore.setdefault(p, set()).add(f)

    docs: list[_Doc] = []
    mancanti = []
    for m in spine:
        dati = zz.leggi(m["path"])
        if dati is None:
            mancanti.append(m["path"])
            continue
        docs.append(_leggi_doc(dati, m["path"], ancore.get(m["path"], set()), "nav" in m["props"]))
    if mancanti:
        avvisi.append("File non leggibili o mancanti nell'EPUB, saltati: " + ", ".join(mancanti))
    if not docs or sum(d.n for d in docs) == 0:
        raise ExtractionError("Questo EPUB non contiene testo (forse è fatto solo di immagini).")

    nello_spine = {s["path"] for s in spine}
    fuori = sorted({m["path"] for m in manifest.values()
                    if m["media"] in _XHTML and "nav" not in m["props"] and m["path"] not in nello_spine})
    if fuori:
        avvisi.append("File di contenuto fuori dall'ordine di lettura, ignorati: " + ", ".join(fuori))

    # indice utilizzabile?
    presenti = {d.path for d in docs}
    voci = [v for v in voci if v[0] in presenti]
    totale = sum(d.n for d in docs)
    coperto = sum(d.n for d in docs if d.path in {v[0] for v in voci})
    usa_indice = len(voci) >= 2 and coperto / totale >= COPERTURA_MIN

    if usa_indice:
        caps, ordine_ok = _capitoli_da_indice(docs, voci, guide)
        metodo = "indice"
        if not ordine_ok:
            for c in caps:
                c.motivi.append("Ordine dell'indice diverso da quello dei file")
            avvisi.append("L'ordine dell'indice non coincide con quello dei file: capitoli in ordine di lettura.")
    else:
        caps = _dividi_lunghi(_capitoli_da_file(docs, guide))
        metodo = "file_interni"
        avvisi.append("Indice del libro assente o insufficiente: capitoli ricavati dai file interni. "
                      "Controllali prima di convertire.")

    _marca_titoli_brevi(caps)
    capitoli = []
    for c in caps:
        testo = "\n\n".join(c.paras).strip()
        motivi = list(c.motivi)
        if not testo and c.tipo != "copertina":
            motivi.append("Capitolo senza testo")
        capitoli.append(Chapter(
            c.titolo, testo, len(capitoli), "epub:" + "+".join(c.origini), tipo=c.tipo,
            incerto=bool(motivi), motivo_incerto="; ".join(motivi),
        ))

    # controllo: nessun carattere perso
    for d in docs:
        if _conta("".join(d.paras)) != d.ref:
            avvisi.append(f"Controllo caratteri: il testo estratto da {d.path} non coincide con il file originale.")
    if sum(_conta(c.testo) for c in capitoli) != totale:
        avvisi.append("Controllo caratteri: la somma dei capitoli non coincide con quella dei file.")

    # metadati
    titolo_el = opf.find(f".//{_DC}title")
    titolo = _collassa(titolo_el.text or "") if titolo_el is not None else ""
    if not titolo or _ESADECIMALE.search(titolo):
        if titolo:
            avvisi.append(f"Titolo nei metadati non valido («{titolo}»): uso il nome del file.")
        titolo = percorso.stem
    autori = [_collassa(a.text or "") for a in opf.iterfind(f".//{_DC}creator") if (a.text or "").strip()]
    lingua_el = opf.find(f".//{_DC}language")
    lingua = _collassa(lingua_el.text or "") if lingua_el is not None else ""
    if lingua and lingua.lower().split("-")[0] != "it":
        avvisi.append(f"Lingua dichiarata nel file: {lingua}.")

    return Book(
        titolo=titolo, autore=", ".join(autori), lingua=lingua,
        copertina=_copertina(opf, percorso_opf, manifest, zz),
        capitoli=capitoli, avvisi=avvisi, metodo_capitoli=metodo,
    )
