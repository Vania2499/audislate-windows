# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
import pytest

from extractors import md
from extractors.modelli import ExtractionError

CORPO = "Questo è un paragrafo di prova, con *enfasi* e un [link](http://esempio.it)."


def scrivi(tmp_path, contenuto, nome="prova.md", codifica="utf-8"):
    p = tmp_path / nome
    p.write_bytes(contenuto.encode(codifica))
    return p


def senza_spazi(s):
    return "".join(s.split())


def test_titoli_di_livello_1(tmp_path):
    src = f"# Uno\n\n{CORPO}\n\n# Due\n\n{CORPO}\n\n## Sotto\n\n{CORPO}\n"
    book = md.extract(scrivi(tmp_path, src))
    assert book.metodo_capitoli == "titoli"
    assert [c.titolo for c in book.capitoli] == ["Uno", "Due"]
    assert "## Sotto" in book.capitoli[1].testo  # i titoli più bassi restano nel testo
    assert all(not c.incerto for c in book.capitoli)


def test_un_solo_h1_e_titolo_del_libro(tmp_path):
    src = f"# Il mio libro\n\n## Capitolo A\n\n{CORPO}\n\n## Capitolo B\n\n{CORPO}\n"
    book = md.extract(scrivi(tmp_path, src))
    assert book.titolo == "Il mio libro"
    assert [c.titolo for c in book.capitoli] == ["Capitolo A", "Capitolo B"]
    assert not any("Il mio libro" in c.testo for c in book.capitoli)


def test_solo_h2(tmp_path):
    src = f"## A\n\n{CORPO}\n\n## B\n\n{CORPO}\n"
    book = md.extract(scrivi(tmp_path, src))
    assert [c.titolo for c in book.capitoli] == ["A", "B"]


def test_titoli_setext(tmp_path):
    src = f"Primo\n=====\n\n{CORPO}\n\nSecondo\n=======\n\n{CORPO}\n"
    book = md.extract(scrivi(tmp_path, src))
    assert [c.titolo for c in book.capitoli] == ["Primo", "Secondo"]
    assert "====" not in book.capitoli[0].testo


def test_cancelletto_dentro_codice_ignorato(tmp_path):
    src = f"# Uno\n\n```\n# commento di codice\n```\n\n{CORPO}\n\n# Due\n\n{CORPO}\n"
    book = md.extract(scrivi(tmp_path, src))
    assert [c.titolo for c in book.capitoli] == ["Uno", "Due"]
    assert "# commento di codice" in book.capitoli[0].testo


def test_titolo_senza_marcatori(tmp_path):
    book = md.extract(scrivi(tmp_path, f"# **Grassetto** e `codice`\n\n{CORPO}\n"))
    assert book.capitoli[0].titolo == "Grassetto e codice"


def test_nessun_titolo(tmp_path):
    book = md.extract(scrivi(tmp_path, f"{CORPO}\n\n{CORPO}\n"))
    assert book.metodo_capitoli == "unico" and len(book.capitoli) == 1
    assert book.capitoli[0].incerto and "Nessun titolo" in book.capitoli[0].motivo_incerto
    assert book.avvisi


def test_testo_prima_del_primo_titolo(tmp_path):
    book = md.extract(scrivi(tmp_path, f"Introduzione breve.\n\n# Uno\n\n{CORPO}\n"))
    assert book.capitoli[0].titolo == "Testo iniziale" and book.capitoli[0].tipo == "altro"
    assert book.capitoli[1].titolo == "Uno"


def test_front_matter(tmp_path):
    src = f"---\ntitle: \"Il libro\"\nauthor: Maria Bianchi\nlang: it\n---\n\n# Uno\n\n{CORPO}\n\n# Due\n\n{CORPO}\n"
    book = md.extract(scrivi(tmp_path, src))
    assert (book.titolo, book.autore, book.lingua) == ("Il libro", "Maria Bianchi", "it")
    assert [c.titolo for c in book.capitoli] == ["Uno", "Due"]
    assert "title:" not in "".join(c.testo for c in book.capitoli)


def test_trattino_iniziale_non_e_front_matter(tmp_path):
    src = f"---\n\nUn paragrafo qualsiasi.\n\n---\n\n# Uno\n\n{CORPO}\n"
    book = md.extract(scrivi(tmp_path, src))
    assert "Un paragrafo qualsiasi." in "".join(c.testo for c in book.capitoli)


def test_utf8_con_bom(tmp_path):
    book = md.extract(scrivi(tmp_path, f"# Città\n\n{CORPO}\n", codifica="utf-8-sig"))
    assert book.capitoli[0].titolo == "Città"


def test_nessuna_perdita_di_testo(tmp_path):
    src = f"Premessa.\n\n# Uno\n\n{CORPO}\n\n## Sotto\n\nAltro testo.\n\n# Due\n\n{CORPO}\n"
    book = md.extract(scrivi(tmp_path, src))
    ricomposto = senza_spazi("".join(c.testo if c.titolo == "Testo iniziale" else f"# {c.titolo}" + c.testo
                                     for c in book.capitoli))
    assert ricomposto == senza_spazi(src)


def test_file_vuoto(tmp_path):
    with pytest.raises(ExtractionError, match="vuoto"):
        md.extract(scrivi(tmp_path, "\n\n"))
