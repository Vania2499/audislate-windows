# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
import posixpath
import zipfile
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

from extractor import extract as estrai
from extractors import epub
from extractors.modelli import ExtractionError

CONTAINER = (
    '<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
    '<rootfiles><rootfile full-path="{opf}" media-type="application/oebps-package+xml"/></rootfiles></container>'
)
FRASE = "Testo del capitolo con accenti: è, à, perché, più. "


def par(n=3, extra=""):
    return "".join(f"<p>{FRASE}{extra} Paragrafo {i}.</p>" for i in range(n))


def xhtml(titolo, corpo, epub_type=None):
    attr = f' epub:type="{epub_type}"' if epub_type else ""
    return (
        '<?xml version="1.0" encoding="utf-8"?><html xmlns="http://www.w3.org/1999/xhtml" '
        'xmlns:epub="http://www.idpf.org/2007/ops"><head><title>%s</title></head><body%s>%s</body></html>'
        % (titolo, attr, corpo)
    )


def crea_epub(tmp_path, docs, toc=None, formato="nav", spine=None, guide="", cartella="", titolo="Il libro",
              lingua="it", extra_manifest="", extra_meta="", extra_file=None, nav_in_spine=False,
              nome="libro.epub"):
    """docs: lista di (nome_file, titolo, corpo, epub_type). toc: lista di (href, etichetta)."""
    opf_path = posixpath.join(cartella, "content.opf")
    manifest = [f'<item id="d{i}" href="{n}" media-type="application/xhtml+xml"/>'
                for i, (n, *_ ) in enumerate(docs)]
    ids = {n: f"d{i}" for i, (n, *_ ) in enumerate(docs)}
    file = {}
    for n, t, corpo, et in docs:
        file[posixpath.join(cartella, posixpath.normpath(n.replace("%20", " ")))] = xhtml(t, corpo, et)
    spine_ids = [ids[n] for n in (spine if spine is not None else [d[0] for d in docs])]
    versione = "3.0" if formato == "nav" else "2.0"
    spine_attr = ""
    if toc is not None and formato == "nav":
        nav = ('<?xml version="1.0"?><html xmlns="http://www.w3.org/1999/xhtml" '
               'xmlns:epub="http://www.idpf.org/2007/ops"><body><nav epub:type="toc"><ol>'
               + "".join(f'<li><a href="{h}">{l}</a></li>' for h, l in toc) + "</ol></nav></body></html>")
        file[posixpath.join(cartella, "nav.xhtml")] = nav
        manifest.append('<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>')
        if nav_in_spine:
            spine_ids.insert(0, "nav")
    elif toc is not None and formato == "ncx":
        ncx = ('<?xml version="1.0"?><ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1"><navMap>'
               + "".join(f'<navPoint id="n{i}" playOrder="{i}"><navLabel><text>{l}</text></navLabel>'
                         f'<content src="{h}"/></navPoint>' for i, (h, l) in enumerate(toc, 1))
               + "</navMap></ncx>")
        file[posixpath.join(cartella, "toc.ncx")] = ncx
        manifest.append('<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>')
        spine_attr = ' toc="ncx"'
    opf = (
        f'<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf" version="{versione}" '
        'unique-identifier="u"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
        f'<dc:title>{titolo}</dc:title><dc:creator>Maria Rossi</dc:creator><dc:language>{lingua}</dc:language>'
        f'{extra_meta}</metadata><manifest>{"".join(manifest)}{extra_manifest}</manifest>'
        f'<spine{spine_attr}>{"".join(f"<itemref idref=" + chr(34) + i + chr(34) + "/>" for i in spine_ids)}</spine>'
        f'{guide}</package>'
    )
    file[opf_path] = opf
    file["META-INF/container.xml"] = CONTAINER.format(opf=opf_path)
    if extra_file:
        file.update(extra_file)
    p = tmp_path / nome
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("mimetype", "application/epub+zip")
        for n, c in file.items():
            z.writestr(n, c)
    return p


def conta(s):
    return sum(1 for c in s if not c.isspace())


def tre_capitoli(tmp_path, **kw):
    docs = [("c1.xhtml", "Uno", "<h1>Uno</h1>" + par(), None),
            ("c2.xhtml", "Due", "<h1>Due</h1>" + par(), None),
            ("c3.xhtml", "Tre", "<h1>Tre</h1>" + par(), None)]
    toc = [("c1.xhtml", "Primo capitolo"), ("c2.xhtml", "Secondo capitolo"), ("c3.xhtml", "Terzo capitolo")]
    return crea_epub(tmp_path, docs, toc, **kw)


# ---------- indice ----------

@pytest.mark.parametrize("formato", ["nav", "ncx"])
def test_capitoli_da_indice(tmp_path, formato):
    book = epub.extract(tre_capitoli(tmp_path, formato=formato))
    assert book.metodo_capitoli == "indice"
    assert [c.titolo for c in book.capitoli] == ["Primo capitolo", "Secondo capitolo", "Terzo capitolo"]
    assert [c.ordine for c in book.capitoli] == [0, 1, 2]
    assert all(c.tipo == "capitolo" and not c.incerto for c in book.capitoli)
    assert book.capitoli[1].origine == "epub:c2.xhtml"
    assert book.titolo == "Il libro" and book.autore == "Maria Rossi" and book.lingua == "it"
    assert book.avvisi == []


def test_ordine_dello_spine_diverso_dai_nomi(tmp_path):
    docs = [("a.xhtml", "A", par(2, "AAA"), None), ("b.xhtml", "B", par(2, "BBB"), None),
            ("c.xhtml", "C", par(2, "CCC"), None)]
    toc = [("c.xhtml", "Cap C"), ("a.xhtml", "Cap A"), ("b.xhtml", "Cap B")]
    book = epub.extract(crea_epub(tmp_path, docs, toc, spine=["c.xhtml", "a.xhtml", "b.xhtml"]))
    assert [c.titolo for c in book.capitoli] == ["Cap C", "Cap A", "Cap B"]
    assert "CCC" in book.capitoli[0].testo and "AAA" in book.capitoli[1].testo
    assert not any(c.incerto for c in book.capitoli)


def test_indice_in_ordine_diverso_dallo_spine_e_incerto(tmp_path):
    docs = [("a.xhtml", "A", par(2), None), ("b.xhtml", "B", par(2), None), ("c.xhtml", "C", par(2), None)]
    toc = [("b.xhtml", "B"), ("a.xhtml", "A"), ("c.xhtml", "C")]
    book = epub.extract(crea_epub(tmp_path, docs, toc))
    assert [c.titolo for c in book.capitoli] == ["A", "B", "C"]  # ordine di lettura
    assert all(c.incerto and "Ordine dell'indice" in c.motivo_incerto for c in book.capitoli)
    assert any("ordine dell'indice" in a for a in book.avvisi)


def test_ancore_a_meta_file(tmp_path):
    corpo = ('<h2 id="s1">Uno</h2>' + par(2, "UNO") + '<h2 id="s2">Due</h2>' + par(2, "DUE")
             + '<div><a id="s3"/></div>' + par(1, "TRE"))
    docs = [("tutto.xhtml", "T", corpo, None), ("fine.xhtml", "F", par(2, "FINE"), None)]
    toc = [("tutto.xhtml#s1", "Uno"), ("tutto.xhtml#s2", "Due"), ("tutto.xhtml#s3", "Tre"),
           ("fine.xhtml", "Fine")]
    book = epub.extract(crea_epub(tmp_path, docs, toc))
    assert [c.titolo for c in book.capitoli] == ["Uno", "Due", "Tre", "Fine"]
    assert "UNO" in book.capitoli[0].testo and "DUE" not in book.capitoli[0].testo
    assert "DUE" in book.capitoli[1].testo and "TRE" in book.capitoli[2].testo
    assert book.capitoli[1].origine == "epub:tutto.xhtml#s2"
    assert book.avvisi == []


def test_ancora_inesistente_incerta(tmp_path):
    docs = [("a.xhtml", "A", par(2), None), ("b.xhtml", "B", par(2), None)]
    toc = [("a.xhtml", "A"), ("b.xhtml#manca", "B")]
    book = epub.extract(crea_epub(tmp_path, docs, toc))
    assert not book.capitoli[0].incerto
    assert book.capitoli[1].incerto and "non trovato" in book.capitoli[1].motivo_incerto


def test_file_fuori_dall_indice_unito_al_precedente(tmp_path):
    docs = [("c1.xhtml", "1", par(3, "UNO"), None), ("c1b.xhtml", "1b", par(2, "UNOB"), None),
            ("c2.xhtml", "2", par(3, "DUE"), None)]
    toc = [("c1.xhtml", "Uno"), ("c2.xhtml", "Due")]
    book = epub.extract(crea_epub(tmp_path, docs, toc))
    assert len(book.capitoli) == 2
    assert "UNOB" in book.capitoli[0].testo
    assert book.capitoli[0].origine == "epub:c1.xhtml+c1b.xhtml"


def test_file_prima_del_primo_titolo_ha_un_capitolo_proprio(tmp_path):
    docs = [("front.xhtml", "Prima", par(1, "FRONT"), None), ("c1.xhtml", "1", par(3), None),
            ("c2.xhtml", "2", par(3), None)]
    toc = [("c1.xhtml", "Uno"), ("c2.xhtml", "Due")]
    book = epub.extract(crea_epub(tmp_path, docs, toc))
    assert [c.titolo for c in book.capitoli] == ["Senza titolo", "Uno", "Due"]  # non dal tag <title>, «Prima»
    assert "FRONT" in book.capitoli[0].testo


def test_copertina_e_file_senza_voce_d_indice(tmp_path):
    docs = [
        ("cover.xhtml", "Cover", '<img src="c.jpg" alt="cop"/>', "cover"),   # copertina dichiarata
        ("copy.xhtml", "Crediti", par(1, "CRED"), None),                     # prima della prima voce
        ("c1.xhtml", "x", "<h1>Uno</h1>" + par(3, "UNO"), None),
        ("c1b.xhtml", "x", par(2, "UNOB"), None),                            # continuazione senza titolo
        ("c2.xhtml", "x", "<h1>Due</h1>" + par(3, "DUE"), None),
        ("pre.xhtml", "x", "<h1>Premessa</h1>" + par(2, "PREM"), None),      # ha un titolo, ma non è nell'indice
        ("c3.xhtml", "x", "<h1>Tre</h1>" + par(3, "TRE"), None),
    ]
    toc = [("c1.xhtml", "Uno"), ("c2.xhtml", "Due"), ("c3.xhtml", "Tre")]
    book = epub.extract(crea_epub(tmp_path, docs, toc))
    assert [c.titolo for c in book.capitoli] == ["Copertina", "Senza titolo", "Uno", "Due", "Tre"]
    cop, cred, uno, due, tre = book.capitoli
    assert cop.tipo == "copertina" and not cop.incerto and cop.testo == ""
    assert "CRED" in cred.testo and "CRED" not in cop.testo  # non unito alla copertina
    assert cred.incerto and "prima della prima voce" in cred.motivo_incerto
    assert "UNOB" in uno.testo and not uno.incerto  # file spezzato: nessun avviso
    assert "PREM" in due.testo and due.incerto
    assert "Premessa" in due.motivo_incerto and "pre.xhtml" in due.motivo_incerto
    assert not tre.incerto


# ---------- ripiego sull'ordine dei file ----------

def test_indice_con_una_voce_e_insufficiente(tmp_path):
    docs = [("a.xhtml", "A", "<h1>Alfa</h1>" + par(8, "ALFA"), None),
            ("b.xhtml", "B", "<h1>Beta</h1>" + par(8, "BETA"), None),
            ("b2.xhtml", "B2", "<p>Breve seguito.</p>", None),
            ("c.xhtml", "C", "<h1>Gamma</h1>" + par(8, "GAMMA"), None)]
    book = epub.extract(crea_epub(tmp_path, docs, [("a.xhtml", "Start")], formato="ncx"))
    assert book.metodo_capitoli == "file_interni"
    assert [c.titolo for c in book.capitoli] == ["Alfa", "Beta", "Gamma"]
    assert "Breve seguito" in book.capitoli[1].testo  # file corto senza titolo unito al precedente
    assert book.capitoli[1].origine == "epub:b.xhtml+b2.xhtml"
    assert all(c.incerto and "Indice assente" in c.motivo_incerto for c in book.capitoli)
    assert any("Indice del libro assente" in a for a in book.avvisi)


def test_nessun_indice(tmp_path):
    docs = [("a.xhtml", "Titolo A", par(12), None), ("b.xhtml", "Titolo B", par(12), None)]
    book = epub.extract(crea_epub(tmp_path, docs, None, formato="ncx"))
    assert book.metodo_capitoli == "file_interni"
    assert [c.titolo for c in book.capitoli] == ["Senza titolo", "Senza titolo"]  # il tag <title> non conta


def test_titolo_dal_primo_titolo_interno_mai_da_title_o_nome_file(tmp_path):
    # Tutti i file con lo stesso <title> «index» e nomi tecnici, come in certi EPUB convertiti.
    docs = [("index_split_000.xhtml", "index", "<h2>Primo titolo</h2><h1>Altro</h1>" + par(12), None),
            ("index_split_001.xhtml", "index", par(12), None),
            ("index_split_002.xhtml", "Table of contents", par(12), None)]
    book = epub.extract(crea_epub(tmp_path, docs, None, formato="ncx"))
    assert [c.titolo for c in book.capitoli] == ["Primo titolo", "Senza titolo", "Senza titolo"]
    assert "index" not in " ".join(c.titolo for c in book.capitoli)
    assert book.capitoli[2].tipo == "indice"  # il <title> serve ancora a riconoscere il tipo, non a intitolare


# ---------- tipi ----------

def test_tipi_dei_capitoli_non_eliminati(tmp_path):
    guide = '<guide><reference type="copyright-page" href="copy.xhtml"/></guide>'
    docs = [
        ("cover.xhtml", "x", '<img src="c.jpg" alt="cop"/>', "cover"),
        ("titolo.xhtml", "x", "<h1>Il libro</h1><p>di Maria Rossi</p>", "titlepage"),
        ("copy.xhtml", "x", "<p>Copyright 2020 Edizioni Prova.</p>", None),
        ("c1.xhtml", "x", par(3), None),
        ("noteeb.xhtml", "x", "<p>1. Prima nota.</p><p>2. Seconda nota.</p>", "endnotes"),
        ("n.xhtml", "x", "<p>Una nota.</p>", None),
    ]
    toc = [("cover.xhtml", "Copertina X"), ("titolo.xhtml", "Frontespizio X"), ("copy.xhtml", "Diritti"),
           ("c1.xhtml", "Capitolo uno"), ("noteeb.xhtml", "Apparato"), ("n.xhtml", "Note")]
    book = epub.extract(crea_epub(tmp_path, docs, toc, guide=guide, nav_in_spine=True))
    per_titolo = {c.titolo: c for c in book.capitoli}
    assert book.capitoli[0].tipo == "indice" and not book.capitoli[0].incerto  # nav.xhtml nello spine
    assert per_titolo["Copertina X"].tipo == "copertina" and per_titolo["Copertina X"].testo == ""
    assert not per_titolo["Copertina X"].incerto
    assert per_titolo["Frontespizio X"].tipo == "frontespizio" and not per_titolo["Frontespizio X"].incerto
    assert per_titolo["Diritti"].tipo == "altro" and not per_titolo["Diritti"].incerto  # da guide
    assert per_titolo["Capitolo uno"].tipo == "capitolo"
    assert per_titolo["Apparato"].tipo == "note" and not per_titolo["Apparato"].incerto
    assert per_titolo["Note"].tipo == "note" and per_titolo["Note"].incerto
    assert "dedotto dal titolo" in per_titolo["Note"].motivo_incerto
    assert "Prima nota" in per_titolo["Apparato"].testo  # nulla eliminato


def test_tipo_dal_titolo_con_punto_finale_e_maiuscolo(tmp_path):
    docs = [("a.xhtml", "x", "<h1>INDICE.</h1><p>Uno ... 1</p>", None), ("b.xhtml", "x", par(12), None),
            ("c.xhtml", "x", "<h1>NOTE.</h1><p>1. Una nota.</p>", None)]
    book = epub.extract(crea_epub(tmp_path, docs, None, formato="ncx"))
    assert [c.tipo for c in book.capitoli] == ["indice", "capitolo", "note"]
    assert book.capitoli[0].incerto and book.capitoli[2].incerto


def test_indici_di_fine_libro_riconosciuti_senza_cancellare_testo(tmp_path):
    etichette = ["Capitolo uno", "INDICE DEI NOMI", "Indice del volume.", "INDICI", "Indice delle cose perdute"]
    docs = [(f"f{i}.xhtml", "x", par(3, f"Doc{i}"), None) for i in range(len(etichette))]
    toc = [(d[0], e) for d, e in zip(docs, etichette)]
    book = epub.extract(crea_epub(tmp_path, docs, toc))
    assert [c.tipo for c in book.capitoli] == ["capitolo", "indice", "indice", "indice", "capitolo"]
    assert all("dedotto dal titolo" in c.motivo_incerto for c in book.capitoli[1:4])
    assert not book.capitoli[0].incerto and not book.capitoli[4].incerto  # «Indice delle cose perdute» è un titolo normale
    assert all("Paragrafo 2" in c.testo for c in book.capitoli)  # nulla eliminato


def test_titoli_di_parte_brevi_diventano_frontespizio(tmp_path):
    docs = [
        ("t0.xhtml", "x", "<h1>Libro primo</h1>", None),    # serie di due brevi...
        ("p1.xhtml", "x", "<h1>Parte I</h1>", None),
        ("c1.xhtml", "x", par(3, "Uno"), None),             # ...seguita da un capitolo vero
        ("c2.xhtml", "x", par(3, "Due"), None),
        ("p2.xhtml", "x", "<h1>Parte II</h1>", None),
        ("c3.xhtml", "x", par(3, "Tre"), None),
        ("breve.xhtml", "x", "<p>Nota breve.</p>", None),   # seguito da un indice: non è un titolo di parte
        ("ind.xhtml", "x", par(3, "Nomi"), None),
        ("fine.xhtml", "x", "<p>Fine.</p>", None),          # ultimo: nessun capitolo dopo, resta com'è
    ]
    etichette = ["Libro primo", "Parte I", "Uno", "Due", "Parte II", "Tre", "Breve", "Indice dei nomi", "Fine"]
    toc = [(d[0], e) for d, e in zip(docs, etichette)]
    book = epub.extract(crea_epub(tmp_path, docs, toc))
    assert [c.tipo for c in book.capitoli] == [
        "frontespizio", "frontespizio", "capitolo", "capitolo", "frontespizio", "capitolo",
        "capitolo", "indice", "capitolo"]
    for k in (0, 1, 4):
        assert book.capitoli[k].incerto and "titolo di parte" in book.capitoli[k].motivo_incerto
    assert book.capitoli[1].testo == "Parte I"  # il testo non viene eliminato
    assert not book.capitoli[6].incerto and not book.capitoli[8].incerto


def test_tipo_dal_nome_del_file_e_incerto(tmp_path):
    docs = [("cover.xhtml", "x", "<p>Pagina</p>", None), ("c1.xhtml", "x", par(3), None),
            ("c2.xhtml", "x", par(3), None)]
    toc = [("cover.xhtml", "Inizio"), ("c1.xhtml", "Uno"), ("c2.xhtml", "Due")]
    book = epub.extract(crea_epub(tmp_path, docs, toc))
    assert book.capitoli[0].tipo == "copertina" and book.capitoli[0].incerto
    assert "nome del file" in book.capitoli[0].motivo_incerto


# ---------- file molto lunghi (solo senza indice valido) ----------

def grande(n):
    """n paragrafi da circa 1.000 caratteri."""
    return "".join(f"<p>{(FRASE * 20)[:1000]} P{i}.</p>" for i in range(n))


def _lunghi_epub(tmp_path, **kw):
    docs = [
        ("a.xhtml", "x", "<h1>Alfa</h1>" + grande(30) + "<h2>Beta</h2>" + grande(30) + "<h2>Gamma</h2>" + grande(30), None),
        ("b.xhtml", "x", grande(90), None),                      # nessun titolo interno
        ("c.xhtml", "x", "<h1>Solo</h1>" + grande(90), None),    # un solo titolo
        ("d.xhtml", "x", "<h1>Normale</h1>" + grande(60), None),  # lungo ma sotto soglia
    ]
    return docs, crea_epub(tmp_path, docs, None, formato="ncx", **kw)


def test_file_molto_lunghi_divisi_senza_indice(tmp_path):
    docs, p = _lunghi_epub(tmp_path)
    book = epub.extract(p)
    assert book.metodo_capitoli == "file_interni"
    titoli = [c.titolo for c in book.capitoli]
    assert titoli == ["Alfa", "Beta", "Gamma",
                      "Senza titolo – Parte 1", "Senza titolo – Parte 2", "Senza titolo – Parte 3",
                      "Solo – Parte 1", "Solo – Parte 2", "Solo – Parte 3", "Normale"]
    alfa, beta, gamma, b1, b2, b3, s1, s2, s3, norm = book.capitoli
    assert "ai titoli interni" in alfa.motivo_incerto and "ai titoli interni" in gamma.motivo_incerto
    assert all("confini di paragrafo" in c.motivo_incerto for c in (b1, b2, b3, s1, s2, s3))
    assert "confini di paragrafo" not in norm.motivo_incerto  # sotto soglia: intero
    assert all(len(c.testo) <= 41_000 for c in (b1, b2, b3, s1, s2, s3))  # parti da circa 40.000
    assert all(c.incerto for c in book.capitoli)
    # nulla perso: la somma dei caratteri non-spazio coincide con i file
    assert not any("Controllo caratteri" in a for a in book.avvisi)
    assert sum(conta(c.testo) for c in book.capitoli) == sum(conta(BeautifulSoup(xhtml("x", d[2]), "lxml").body.get_text())
                                                             for d in docs)
    assert book.capitoli[3].origine.startswith("epub:b.xhtml[paragrafi 1-")


def test_con_indice_valido_i_capitoli_lunghi_non_si_dividono(tmp_path):
    docs = [("a.xhtml", "x", "<h1>Uno</h1>" + grande(90), None), ("b.xhtml", "x", "<h1>Due</h1>" + par(), None)]
    book = epub.extract(crea_epub(tmp_path, docs, [("a.xhtml", "Uno"), ("b.xhtml", "Due")]))
    assert book.metodo_capitoli == "indice"
    assert [c.titolo for c in book.capitoli] == ["Uno", "Due"]  # il capitolo da circa 90.000 resta intero


def test_capitolo_non_di_tipo_capitolo_non_si_divide(tmp_path):
    docs = [("a.xhtml", "x", "<h1>NOTE.</h1>" + grande(90), None), ("b.xhtml", "x", par(12), None)]
    book = epub.extract(crea_epub(tmp_path, docs, None, formato="ncx"))
    assert [c.titolo for c in book.capitoli] == ["NOTE.", "Senza titolo"]
    assert book.capitoli[0].tipo == "note"


# ---------- copertina e metadati ----------

def _png():
    return b"\x89PNG\r\n\x1a\nDATI"


def test_copertina_epub3(tmp_path):
    p = crea_epub(tmp_path, [("a.xhtml", "A", par(), None)], None, formato="ncx",
                  extra_manifest='<item id="img" href="img/c.png" media-type="image/png" properties="cover-image"/>',
                  extra_file={"img/c.png": _png()})
    assert epub.extract(p).copertina == _png()


def test_copertina_epub2_meta(tmp_path):
    p = crea_epub(tmp_path, [("a.xhtml", "A", par(), None)], None, formato="ncx",
                  extra_manifest='<item id="img" href="img/c.png" media-type="image/png"/>',
                  extra_meta='<meta name="cover" content="img"/>', extra_file={"img/c.png": _png()})
    assert epub.extract(p).copertina == _png()


def test_copertina_da_guide(tmp_path):
    p = crea_epub(tmp_path, [("a.xhtml", "A", par(), None)], None, formato="ncx",
                  extra_manifest='<item id="img" href="c.png" media-type="image/png"/>',
                  guide='<guide><reference type="cover" href="c.png"/></guide>', extra_file={"c.png": _png()})
    assert epub.extract(p).copertina == _png()


def test_copertina_non_dichiarata_e_assente(tmp_path):
    p = crea_epub(tmp_path, [("a.xhtml", "A", par(), None)], None, formato="ncx",
                  extra_manifest='<item id="img" href="c.png" media-type="image/png"/>',
                  extra_file={"c.png": _png()})
    assert epub.extract(p).copertina is None


@pytest.mark.parametrize("href", ["cover.png", "images/Cover-1.png", "copertina.png", "front_cover.png"])
def test_copertina_non_dichiarata_ma_con_nome_chiaro(tmp_path, href):
    p = crea_epub(tmp_path, [("a.xhtml", "A", par(), None)], None, formato="ncx",
                  extra_manifest=f'<item id="img" href="{href}" media-type="image/png"/>',
                  extra_file={href: _png()})
    assert epub.extract(p).copertina == _png()


@pytest.mark.parametrize("href", ["discover.png", "cover_art_finale.png", "uncovered.png", "pagina1.png"])
def test_immagine_con_nome_simile_non_e_una_copertina(tmp_path, href):
    p = crea_epub(tmp_path, [("a.xhtml", "A", par(), None)], None, formato="ncx",
                  extra_manifest=f'<item id="img" href="{href}" media-type="image/png"/>',
                  extra_file={href: _png()})
    assert epub.extract(p).copertina is None


def test_copertina_dichiarata_ha_la_precedenza_sul_nome(tmp_path):
    altra = b"\x89PNG\r\n\x1a\nALTRA"
    p = crea_epub(tmp_path, [("a.xhtml", "A", par(), None)], None, formato="ncx",
                  extra_manifest='<item id="img" href="vera.png" media-type="image/png" properties="cover-image"/>'
                                 '<item id="x" href="cover.png" media-type="image/png"/>',
                  extra_file={"vera.png": _png(), "cover.png": altra})
    assert epub.extract(p).copertina == _png()


def test_titolo_spazzatura_e_lingua_non_italiana(tmp_path):
    book = epub.extract(tre_capitoli(tmp_path, titolo="i d6f8d0d47daf4f3d", lingua="en-GB"))
    assert book.titolo == "libro"
    assert any("non valido" in a for a in book.avvisi)
    assert any("Lingua dichiarata nel file: en-GB" in a for a in book.avvisi)


# ---------- percorsi, testo e nessuna perdita ----------

def test_percorsi_con_spazi_e_cartella(tmp_path):
    docs = [("cap%201.xhtml", "A", par(2, "UNO"), None), ("cap%202.xhtml", "B", par(2, "DUE"), None)]
    toc = [("cap%201.xhtml", "Uno"), ("cap%202.xhtml", "Due")]
    book = epub.extract(crea_epub(tmp_path, docs, toc, cartella="OEBPS"))
    assert [c.titolo for c in book.capitoli] == ["Uno", "Due"]
    assert "UNO" in book.capitoli[0].testo
    assert book.capitoli[0].origine == "epub:OEBPS/cap 1.xhtml"


def test_entita_br_script_e_nessuna_perdita(tmp_path):
    corpo = ("<h1>Titolo</h1><p>Perch&eacute; no?&nbsp;S&igrave;.<br/>Seconda riga.</p>"
             "<script>var x = 'NON QUESTO';</script><style>p{color:red}</style>"
             "<ul><li>uno</li><li>due</li></ul><table><tr><td>cella A</td><td>cella B</td></tr></table>"
             "<p>Testo <b>con</b> <i>enfasi</i>, <sup>1</sup>fine.</p><!-- commento -->")
    docs = [("a.xhtml", "A", corpo, None), ("b.xhtml", "B", par(2), None)]
    book = epub.extract(crea_epub(tmp_path, docs, [("a.xhtml", "A"), ("b.xhtml", "B")]))
    t = book.capitoli[0].testo
    assert "Perché no? Sì.\nSeconda riga." in t
    assert "NON QUESTO" not in t and "color:red" not in t and "commento" not in t
    assert "uno\n\ndue" in t and "cella A\n\ncella B" in t
    assert "Testo con enfasi, 1fine." in t
    assert book.avvisi == []  # il controllo dei caratteri non ha trovato differenze
    atteso = conta("TitoloPerché no? Sì.Seconda riga.unoduecella Acella BTesto con enfasi, 1fine.")
    assert conta(t) == atteso


def test_somma_caratteri_uguale_ai_file_interni(tmp_path):
    p = tre_capitoli(tmp_path)
    book = epub.extract(p)
    with zipfile.ZipFile(p) as z:
        tot = sum(conta(BeautifulSoup(z.read(n), "lxml").body.get_text())
                  for n in ("c1.xhtml", "c2.xhtml", "c3.xhtml"))
    assert sum(conta(c.testo) for c in book.capitoli) == tot


def test_file_dello_spine_mancante_e_avviso(tmp_path):
    docs = [("a.xhtml", "A", par(2), None), ("b.xhtml", "B", par(2), None), ("c.xhtml", "C", par(2), None)]
    p = crea_epub(tmp_path, docs, [("a.xhtml", "A"), ("b.xhtml", "B"), ("c.xhtml", "C")])
    senza = tmp_path / "senza.epub"
    with zipfile.ZipFile(p) as zin, zipfile.ZipFile(senza, "w") as zout:
        for i in zin.infolist():
            if i.filename != "b.xhtml":
                zout.writestr(i, zin.read(i.filename))
    book = epub.extract(senza)
    assert [c.titolo for c in book.capitoli] == ["A", "C"]
    assert any("b.xhtml" in a for a in book.avvisi)


def test_file_di_contenuto_fuori_dallo_spine_segnalato(tmp_path):
    docs = [("a.xhtml", "A", par(2), None), ("b.xhtml", "B", par(2), None)]
    p = crea_epub(tmp_path, docs, [("a.xhtml", "A"), ("b.xhtml", "B")], spine=["a.xhtml", "b.xhtml"],
                  extra_manifest='<item id="x" href="extra.xhtml" media-type="application/xhtml+xml"/>',
                  extra_file={"extra.xhtml": xhtml("x", "<p>fuori</p>")})
    assert any("extra.xhtml" in a for a in epub.extract(p).avvisi)


# ---------- errori ----------

def test_non_e_uno_zip(tmp_path):
    p = tmp_path / "falso.epub"
    p.write_bytes(b"questo non e uno zip")
    with pytest.raises(ExtractionError, match="non è un EPUB valido"):
        epub.extract(p)


def test_manca_container(tmp_path):
    p = tmp_path / "x.epub"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("mimetype", "application/epub+zip")
    with pytest.raises(ExtractionError, match="container.xml"):
        epub.extract(p)


def test_manca_opf(tmp_path):
    p = tmp_path / "x.epub"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("META-INF/container.xml", CONTAINER.format(opf="content.opf"))
    with pytest.raises(ExtractionError, match="OPF"):
        epub.extract(p)


def test_spine_vuoto(tmp_path):
    p = crea_epub(tmp_path, [("a.xhtml", "A", par(), None)], None, formato="ncx", spine=[])
    with pytest.raises(ExtractionError, match="spine vuoto"):
        epub.extract(p)


def test_drm(tmp_path):
    enc = ('<encryption xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><EncryptedData>'
           '<EncryptionMethod Algorithm="http://www.w3.org/2001/04/xmlenc#aes128-cbc"/></EncryptedData></encryption>')
    p = crea_epub(tmp_path, [("a.xhtml", "A", par(), None)], None, formato="ncx",
                  extra_file={"META-INF/encryption.xml": enc})
    with pytest.raises(ExtractionError, match="DRM"):
        epub.extract(p)


def test_offuscamento_dei_font_non_e_drm(tmp_path):
    enc = ('<encryption xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><EncryptedData>'
           '<EncryptionMethod Algorithm="http://www.idpf.org/2008/embedding"/></EncryptedData></encryption>')
    p = crea_epub(tmp_path, [("a.xhtml", "A", par(), None)], None, formato="ncx",
                  extra_file={"META-INF/encryption.xml": enc})
    assert epub.extract(p).capitoli


def test_solo_immagini(tmp_path):
    p = crea_epub(tmp_path, [("a.xhtml", "A", '<img src="x.jpg"/>', None)], None, formato="ncx")
    with pytest.raises(ExtractionError, match="non contiene testo"):
        epub.extract(p)


def test_dispatch_da_extractor(tmp_path):
    book = estrai(tre_capitoli(tmp_path))
    assert len(book.capitoli) == 3


# ---------- file reale (saltato se assente) ----------

REALI = sorted(Path(__file__).parent.glob("dati_privati/**/*.epub"))


@pytest.mark.skipif(not REALI, reason="nessun EPUB in tests/dati_privati")
@pytest.mark.parametrize("percorso", REALI, ids=lambda p: p.stem)
def test_epub_reale(percorso):
    book = epub.extract(percorso)
    assert book.capitoli
    assert [c.ordine for c in book.capitoli] == list(range(len(book.capitoli)))
    assert not any(a.startswith("Controllo caratteri") for a in book.avvisi)
    with zipfile.ZipFile(percorso) as z:
        nomi = [n for n in z.namelist() if n.lower().endswith((".html", ".xhtml"))]
        interni = sum(conta(BeautifulSoup(z.read(n), "lxml").get_text()) for n in nomi)
    estratti = sum(conta(c.testo) for c in book.capitoli)
    print(f"\n{percorso.name}: {estratti} caratteri estratti, {interni} nei file interni, "
          f"{len(book.capitoli)} capitoli, metodo={book.metodo_capitoli}")
    assert estratti <= interni
