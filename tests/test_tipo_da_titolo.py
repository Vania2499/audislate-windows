# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Il tipo del capitolo dedotto dal titolo («Indice dei Capitoli», «Note»...) per MD, TXT e DOCX, come per EPUB e PDF."""
import pytest
from docx import Document

from extractor import extract
from extractors.comuni import TitoloRilevato, motivo_tipo_da_titolo, costruisci_capitoli
from textprep import prepara_libro

FRASE = "Era una sera d'autunno e la città dormiva già, ma lui camminava lungo il fiume."


def test_costruisci_capitoli_deduce_il_tipo():
    righe = ["Indice dei Capitoli", "uno", "Note.", "una nota", "Capitolo 1", "testo"]
    titoli = [TitoloRilevato(0, 1, "Indice dei Capitoli"), TitoloRilevato(2, 3, "Note."),
              TitoloRilevato(4, 5, "Capitolo 1")]
    c = costruisci_capitoli(righe, titoli, "x")
    assert [x.tipo for x in c] == ["indice", "note", "capitolo"]
    assert c[0].incerto and c[0].motivo_incerto == motivo_tipo_da_titolo()
    assert c[1].incerto and not c[2].incerto


def test_il_motivo_si_aggiunge_a_quello_esistente():
    righe = ["INDICE", "uno"]
    c = costruisci_capitoli(righe, [TitoloRilevato(0, 1, "INDICE", True, "Titolo debole")], "x")
    assert c[0].tipo == "indice" and c[0].motivo_incerto == f"Titolo debole; {motivo_tipo_da_titolo()}"


def test_md_indice_riconosciuto_e_non_letto(tmp_path):
    f = tmp_path / "libro.md"
    f.write_text(f"# Il libro\n\n## Indice dei Capitoli\n\n- [Uno](#uno)\n- [Due](#due)\n\n## Uno\n\n{FRASE}\n\n"
                 f"## Due\n\n{FRASE}\n", encoding="utf-8")
    book = extract(f)
    assert [(c.titolo, c.tipo) for c in book.capitoli] == [
        ("Indice dei Capitoli", "indice"), ("Uno", "capitolo"), ("Due", "capitolo")]
    assert book.capitoli[0].incerto and motivo_tipo_da_titolo() in book.capitoli[0].motivo_incerto
    p = prepara_libro(book)
    assert [c.letto for c in p.capitoli] == [False, True, True]  # l'elenco non si legge
    assert "indice" in p.capitoli[0].motivo_esclusione


def test_txt_titoli_che_indicano_un_tipo(tmp_path):
    f = tmp_path / "libro.txt"
    testo = "\n\n".join([f"Capitolo 1\n\n{FRASE * 5}", f"Capitolo 2\n\n{FRASE * 5}", f"Capitolo 3\n\n{FRASE * 5}"])
    f.write_text(testo + "\n\nNote\n\n1. Una nota.\n", encoding="utf-8")
    book = extract(f)
    assert [c.tipo for c in book.capitoli][:3] == ["capitolo"] * 3  # nessun falso positivo sui titoli normali


def test_docx_titolo_che_indica_un_tipo(tmp_path):
    d = Document()
    for titolo in ("Uno", "Note", "Indice dei nomi"):
        d.add_heading(titolo, level=1)
        d.add_paragraph(FRASE)
    d.save(tmp_path / "libro.docx")
    book = extract(tmp_path / "libro.docx")
    assert [c.tipo for c in book.capitoli] == ["capitolo", "note", "indice"]
    assert [c.incerto for c in book.capitoli] == [False, True, True]
    assert all(motivo_tipo_da_titolo() in c.motivo_incerto for c in book.capitoli[1:])


def test_docx_indice_da_stile_resta_certo_non_dedotto(tmp_path):
    d = Document()
    d.styles.add_style("toc 1", 1)
    d.add_paragraph("Uno ... 1", style="toc 1")
    d.add_heading("Uno", level=1)
    d.add_paragraph(FRASE)
    d.add_heading("Due", level=1)
    d.add_paragraph(FRASE)
    d.save(tmp_path / "libro.docx")
    c = extract(tmp_path / "libro.docx").capitoli[0]
    assert (c.titolo, c.tipo, c.incerto, c.motivo_incerto) == ("Indice", "indice", False, "")


def test_docx_indice_da_stile_sotto_un_titolo_indice_resta_certo(tmp_path):
    d = Document()
    d.styles.add_style("toc 1", 1)
    d.add_heading("Sommario", level=1)  # il titolo indica «indice» E le voci hanno lo stile toc: certo
    d.add_paragraph("Uno ... 1", style="toc 1")
    d.add_heading("Uno", level=1)
    d.add_paragraph(FRASE)
    d.save(tmp_path / "libro.docx")
    c = extract(tmp_path / "libro.docx").capitoli[0]
    assert (c.titolo, c.tipo, c.incerto) == ("Sommario", "indice", False)
