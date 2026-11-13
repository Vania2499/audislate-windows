# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
import base64
import io
import zipfile

import pytest
from docx import Document
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls
from docx.shared import Pt

from extractor import FORMATI, extract as estrai
from extractors import docx as estrattore
from extractors.modelli import ExtractionError

FRASE = "Testo del paragrafo con accenti: è, à, perché, più."
PNG = base64.b64decode(  # PNG 1x1
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")


def crea_docx(tmp_path, elementi, titolo="", autore="", lingua="", nome="doc.docx"):
    """elementi: lista di (tipo, testo): 'p' paragrafo, 'h1'..'h3' titolo, 'stile:<nome>' paragrafo con stile."""
    d = Document()
    d.core_properties.title, d.core_properties.author, d.core_properties.language = titolo, autore, lingua
    for tipo, testo in elementi:
        if tipo == "p":
            d.add_paragraph(testo)
        elif tipo.startswith("h"):
            d.add_heading(testo, level=int(tipo[1:]))
        elif tipo.startswith("stile:"):
            d.add_paragraph(testo, style=tipo[6:])
    p = tmp_path / nome
    d.save(p)
    return p, d


def salva(tmp_path, d, nome="doc.docx"):
    p = tmp_path / nome
    d.save(p)
    return p


def tre_capitoli(tmp_path, **kw):
    return crea_docx(tmp_path, [
        ("h1", "Uno"), ("p", FRASE + " UNO"), ("p", "Seconda riga uno."),
        ("h1", "Due"), ("p", FRASE + " DUE"),
        ("h1", "Tre"), ("p", FRASE + " TRE"),
    ], **kw)[0]


# ---------- capitoli e metadati ----------

def test_capitoli_dai_titoli(tmp_path):
    book = estrattore.extract(tre_capitoli(tmp_path, titolo="Il libro", autore="Maria Rossi", lingua="it-IT"))
    assert book.metodo_capitoli == "titoli"
    assert [c.titolo for c in book.capitoli] == ["Uno", "Due", "Tre"]
    assert [c.ordine for c in book.capitoli] == [0, 1, 2]
    assert "UNO" in book.capitoli[0].testo and "Seconda riga uno." in book.capitoli[0].testo
    assert "DUE" not in book.capitoli[0].testo
    assert all(c.tipo == "capitolo" and not c.incerto for c in book.capitoli)
    assert book.titolo == "Il libro" and book.autore == "Maria Rossi" and book.lingua == "it-IT"
    assert book.avvisi == []
    assert book.copertina is None


def test_origine_in_paragrafi(tmp_path):
    book = estrattore.extract(tre_capitoli(tmp_path))
    # blocchi: Uno(1) p(2) p(3) | Due(4) p(5) | Tre(6) p(7)
    assert [c.origine for c in book.capitoli] == ["docx:paragrafi 1-3", "docx:paragrafi 4-5", "docx:paragrafi 6-7"]


def test_un_solo_titolo_di_livello_massimo_e_il_titolo_del_documento(tmp_path):
    p, _ = crea_docx(tmp_path, [
        ("h1", "Il mio libro"), ("h2", "Primo"), ("p", FRASE + " A"), ("h2", "Secondo"), ("p", FRASE + " B"),
    ])
    book = estrattore.extract(p)
    assert book.titolo == "Il mio libro"  # i metadati non hanno un titolo
    assert [c.titolo for c in book.capitoli] == ["Primo", "Secondo"]


def test_titolo_dei_metadati_vince_sul_titolo_del_documento(tmp_path):
    p, _ = crea_docx(tmp_path, [("h1", "Il mio libro"), ("h2", "Primo"), ("p", FRASE), ("h2", "Secondo"), ("p", FRASE)],
                     titolo="Titolo dai metadati")
    assert estrattore.extract(p).titolo == "Titolo dai metadati"


def test_testo_prima_del_primo_titolo(tmp_path):
    p, _ = crea_docx(tmp_path, [("p", "Dedica breve."), ("h1", "Uno"), ("p", FRASE), ("h1", "Due"), ("p", FRASE)])
    book = estrattore.extract(p)
    assert [c.titolo for c in book.capitoli] == ["Testo iniziale", "Uno", "Due"]
    assert book.capitoli[0].tipo == "altro" and not book.capitoli[0].incerto


def test_stili_italiani_titolo_n(tmp_path):
    d = Document()
    d.styles.add_style("Titolo 1", 1)  # stile personalizzato con nome italiano
    d.add_paragraph("Primo", style="Titolo 1")
    d.add_paragraph(FRASE)
    d.add_paragraph("Secondo", style="Titolo 1")
    d.add_paragraph(FRASE)
    book = estrattore.extract(salva(tmp_path, d))
    assert [c.titolo for c in book.capitoli] == ["Primo", "Secondo"]


def test_capitolo_senza_testo_e_incerto(tmp_path):
    p, _ = crea_docx(tmp_path, [("h1", "Vuoto"), ("h1", "Pieno"), ("p", FRASE)])
    book = estrattore.extract(p)
    assert book.capitoli[0].incerto and "senza testo" in book.capitoli[0].motivo_incerto
    assert not book.capitoli[1].incerto


def test_senza_titoli_un_capitolo_unico_incerto(tmp_path):
    p, _ = crea_docx(tmp_path, [("p", FRASE), ("p", FRASE + " due")])
    book = estrattore.extract(p)
    assert book.metodo_capitoli == "unico" and len(book.capitoli) == 1
    assert book.capitoli[0].incerto and "Nessun titolo" in book.capitoli[0].motivo_incerto
    assert any("Nessun titolo" in a for a in book.avvisi)


def test_senza_titoli_e_lungo_blocchi_incerti(tmp_path):
    p, _ = crea_docx(tmp_path, [("p", (FRASE + " ") * 20 + f"N{i}") for i in range(50)])
    book = estrattore.extract(p)
    assert book.metodo_capitoli == "blocchi" and len(book.capitoli) >= 2
    assert all(c.incerto and "blocchi" in c.motivo_incerto for c in book.capitoli)
    assert all("Paragrafo" not in c.testo for c in book.capitoli)
    # nessun paragrafo perso né tagliato a metà
    assert sum(c.testo.count(" N") for c in book.capitoli) == 50


def test_titolo_dei_metadati_spazzatura_usa_il_nome_del_file(tmp_path):
    book = estrattore.extract(tre_capitoli(tmp_path, titolo="i d6f8d0d47daf4f3d", nome="mio_libro.docx"))
    assert book.titolo == "mio_libro"
    assert any("non valido" in a for a in book.avvisi)


def test_lingua_non_italiana_e_solo_un_avviso(tmp_path):
    book = estrattore.extract(tre_capitoli(tmp_path, lingua="en-GB"))
    assert book.lingua == "en-GB" and any("en-GB" in a for a in book.avvisi)


# ---------- indice scritto nel documento ----------

def _doc_con_stile_indice():
    d = Document()
    d.styles.add_style("toc 1", 1)
    d.styles.add_style("toc 2", 1)
    return d


def test_indice_scritto_nel_documento_diventa_un_capitolo_indice(tmp_path):
    d = _doc_con_stile_indice()
    d.add_paragraph("Nome dell'autore")
    d.add_paragraph("Capitolo primo ... 3", style="toc 1")
    d.add_paragraph("Capitolo secondo ... 9", style="toc 1")
    d.add_paragraph("Sezione ... 10", style="toc 2")
    d.add_heading("Uno", level=1)
    d.add_paragraph(FRASE + " UNO")
    d.add_heading("Due", level=1)
    d.add_paragraph(FRASE + " DUE")
    book = estrattore.extract(salva(tmp_path, d))
    assert [(c.titolo, c.tipo) for c in book.capitoli] == [
        ("Testo iniziale", "altro"), ("Indice", "indice"), ("Uno", "capitolo"), ("Due", "capitolo")]
    iniziale, indice = book.capitoli[:2]
    assert iniziale.testo == "Nome dell'autore" and not iniziale.incerto
    assert not indice.incerto
    assert all(v in indice.testo for v in ("Capitolo primo ... 3", "Capitolo secondo ... 9", "Sezione ... 10"))
    assert "INDICE" not in book.capitoli[2].testo and "UNO" in book.capitoli[2].testo


def test_indice_subito_dopo_un_titolo_rende_indice_quel_capitolo(tmp_path):
    d = _doc_con_stile_indice()
    d.add_heading("Sommario", level=1)
    d.add_paragraph("Uno ... 1", style="toc 1")
    d.add_paragraph("Due ... 5", style="toc 1")
    d.add_heading("Uno", level=1)
    d.add_paragraph(FRASE)
    d.add_heading("Due", level=1)
    d.add_paragraph(FRASE)
    book = estrattore.extract(salva(tmp_path, d))
    assert [(c.titolo, c.tipo) for c in book.capitoli] == [
        ("Sommario", "indice"), ("Uno", "capitolo"), ("Due", "capitolo")]
    assert "Due ... 5" in book.capitoli[0].testo


def test_indice_senza_titoli_nel_documento_resta_testo(tmp_path):
    d = _doc_con_stile_indice()
    d.add_paragraph("Uno ... 1", style="toc 1")
    d.add_paragraph(FRASE)
    book = estrattore.extract(salva(tmp_path, d))
    assert book.metodo_capitoli == "unico" and "Uno ... 1" in book.capitoli[0].testo


# ---------- capitoli molto lunghi ----------

def test_capitolo_molto_lungo_diviso_a_confini_di_paragrafo(tmp_path):
    righe = [("h1", "Uno")] + [("p", (FRASE + " ") * 20 + f"N{i}") for i in range(120)]
    righe += [("h1", "Due"), ("p", FRASE + " DUE")]
    p, _ = crea_docx(tmp_path, righe)
    book = estrattore.extract(p)
    parti = [c for c in book.capitoli if c.titolo.startswith("Uno – Parte")]
    assert len(parti) >= 3 and [c.titolo for c in parti] == [f"Uno – Parte {n}" for n in range(1, len(parti) + 1)]
    assert all(c.incerto and "confini di paragrafo" in c.motivo_incerto for c in parti)
    assert all(len(c.testo) <= 50_000 for c in parti)  # parti da circa 40.000
    assert sum(c.testo.count(" N") for c in parti) == 120  # nessun paragrafo perso né tagliato
    assert parti[0].origine.endswith(f"[parte 1/{len(parti)}]")
    due = book.capitoli[-1]
    assert due.titolo == "Due" and not due.incerto  # sotto soglia: intero
    assert [c.ordine for c in book.capitoli] == list(range(len(book.capitoli)))


def test_un_paragrafo_enorme_non_si_taglia(tmp_path):
    p, _ = crea_docx(tmp_path, [("h1", "Uno"), ("p", "parola " * 15_000), ("h1", "Due"), ("p", FRASE)])
    book = estrattore.extract(p)  # un solo paragrafo da circa 105.000 caratteri
    assert [c.titolo for c in book.capitoli] == ["Uno", "Due"]
    assert len(book.capitoli[0].testo) > 100_000


def test_capitolo_lungo_ma_non_di_tipo_capitolo_non_si_divide(tmp_path):
    d = _doc_con_stile_indice()
    d.add_heading("Sommario", level=1)
    for i in range(120):
        d.add_paragraph((FRASE + " ") * 20 + f"N{i}", style="toc 1")
    d.add_heading("Uno", level=1)
    d.add_paragraph(FRASE)
    book = estrattore.extract(salva(tmp_path, d))
    assert [(c.titolo, c.tipo) for c in book.capitoli] == [("Sommario", "indice"), ("Uno", "capitolo")]


# ---------- tabelle, contenuto non letto ----------

def test_tabelle_lette_e_celle_unite_una_volta(tmp_path):
    d = Document()
    d.add_heading("Uno", level=1)
    d.add_paragraph("Prima della tabella.")
    t = d.add_table(rows=2, cols=2)
    t.cell(0, 0).text, t.cell(0, 1).text = "A1", "B1"
    t.cell(1, 0).text = "A2"
    t.cell(1, 0).merge(t.cell(1, 1))  # cella unita: il testo non va ripetuto
    d.add_paragraph("Dopo la tabella.")
    testo = estrattore.extract(salva(tmp_path, d)).capitoli[0].testo
    assert testo.count("A1") == 1 and testo.count("B1") == 1 and testo.count("A2") == 1
    assert testo.index("Prima") < testo.index("A1") < testo.index("A2") < testo.index("Dopo")


def test_un_titolo_dentro_una_tabella_non_divide_i_capitoli(tmp_path):
    d = Document()
    d.add_heading("Uno", level=1)
    t = d.add_table(rows=1, cols=1)
    t.cell(0, 0).paragraphs[0].text = "Titolo finto"
    t.cell(0, 0).paragraphs[0].style = d.styles["Heading 1"]
    d.add_paragraph(FRASE)
    book = estrattore.extract(salva(tmp_path, d))
    assert [c.titolo for c in book.capitoli] == ["Uno"]
    assert "Titolo finto" in book.capitoli[0].testo  # il testo resta


def test_avviso_immagini(tmp_path):
    d = Document()
    d.add_heading("Uno", level=1)
    d.add_paragraph(FRASE)
    d.add_picture(io.BytesIO(PNG), width=Pt(10))
    book = estrattore.extract(salva(tmp_path, d))
    assert any("Immagini ignorate: 1" in a for a in book.avvisi)


def test_avviso_intestazioni(tmp_path):
    d = Document()
    d.add_heading("Uno", level=1)
    d.add_paragraph(FRASE)
    d.sections[0].header.paragraphs[0].text = "Intestazione di pagina"
    book = estrattore.extract(salva(tmp_path, d))
    assert any("Intestazioni" in a for a in book.avvisi)
    assert "Intestazione di pagina" not in book.capitoli[0].testo


def test_avviso_modifiche_non_accettate(tmp_path):
    d = Document()
    d.add_heading("Uno", level=1)
    par = d.add_paragraph(FRASE)
    par._p.append(parse_xml(
        f'<w:ins {nsdecls("w")} w:id="1" w:author="x" w:date="2020-01-01T00:00:00Z">'
        '<w:r><w:t>testo inserito</w:t></w:r></w:ins>'))
    book = estrattore.extract(salva(tmp_path, d))
    assert any("modifiche non accettate" in a for a in book.avvisi)


def test_avviso_controlli_di_contenuto(tmp_path):
    d = Document()
    d.add_heading("Uno", level=1)
    d.add_paragraph(FRASE)
    d.element.body.insert(0, parse_xml(
        f'<w:sdt {nsdecls("w")}><w:sdtContent><w:p><w:r><w:t>Indice automatico</w:t></w:r></w:p></w:sdtContent></w:sdt>'))
    book = estrattore.extract(salva(tmp_path, d))
    assert any("controlli di contenuto" in a for a in book.avvisi)


def test_avviso_note_a_pie_di_pagina(tmp_path):
    p, _ = crea_docx(tmp_path, [("h1", "Uno"), ("p", FRASE)])
    note = ('<?xml version="1.0" encoding="UTF-8"?><w:footnotes xmlns:w="http://schemas.openxmlformats.org/'
            'wordprocessingml/2006/main"><w:footnote w:type="separator" w:id="-1"/>'
            '<w:footnote w:id="1"><w:p><w:r><w:t>Una nota.</w:t></w:r></w:p></w:footnote></w:footnotes>')
    with zipfile.ZipFile(p, "a") as z:
        z.writestr("word/footnotes.xml", note)
    book = estrattore.extract(p)
    assert any("note a piè di pagina (1)" in a for a in book.avvisi)  # il separatore non conta


# ---------- errori ----------

def test_non_e_uno_zip(tmp_path):
    (tmp_path / "a.docx").write_text("testo semplice", encoding="utf-8")
    with pytest.raises(ExtractionError, match="non è un DOCX valido"):
        estrattore.extract(tmp_path / "a.docx")


def test_zip_che_non_e_un_docx(tmp_path):
    with zipfile.ZipFile(tmp_path / "a.docx", "w") as z:
        z.writestr("ciao.txt", "x")
    with pytest.raises(ExtractionError, match="non è un DOCX valido"):
        estrattore.extract(tmp_path / "a.docx")


def test_docx_troncato(tmp_path):
    p = tre_capitoli(tmp_path)
    p.write_bytes(p.read_bytes()[:200])
    with pytest.raises(ExtractionError, match="non è un DOCX valido"):
        estrattore.extract(p)


def test_vecchio_doc_o_protetto_da_password(tmp_path):
    (tmp_path / "a.docx").write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 100)
    with pytest.raises(ExtractionError, match="password"):
        estrattore.extract(tmp_path / "a.docx")


def test_documento_vuoto(tmp_path):
    p, _ = crea_docx(tmp_path, [("p", "   "), ("p", "")])
    with pytest.raises(ExtractionError, match="non contiene testo"):
        estrattore.extract(p)


# ---------- dispatch da extractor.py ----------

def test_dispatch_docx(tmp_path):
    book = estrai(tre_capitoli(tmp_path, nome="libro.DOCX"))
    assert book.capitoli[0].origine.startswith("docx:")
    assert ".docx" in FORMATI


def test_file_doc_rifiutato_con_messaggio(tmp_path):
    (tmp_path / "vecchio.doc").write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 100)
    with pytest.raises(ExtractionError, match=r"\.doc.*non sono supportati.*\.docx"):
        estrai(tmp_path / "vecchio.doc")


def test_doc_non_tra_i_formati_accettati(tmp_path):
    (tmp_path / "a.xyz").write_text("x", encoding="utf-8")
    with pytest.raises(ExtractionError, match="non supportato") as e:
        estrai(tmp_path / "a.xyz")
    assert ".docx" in str(e.value) and ".doc," not in str(e.value) and not str(e.value).rstrip(".").endswith(".doc")
