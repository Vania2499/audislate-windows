# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
import unicodedata

import pytest

from extractors import txt
from extractors.modelli import ExtractionError

PARAGRAFO = (
    "Era una sera d'autunno e la città dormiva già, ma lui, perché non riusciva a prendere sonno, "
    "camminava lungo il fiume pensando a ciò che era accaduto più di vent'anni prima. "
)


def paragrafi(n, extra=""):
    return "\n\n".join(PARAGRAFO + extra for _ in range(n))


def scrivi(tmp_path, contenuto, nome="prova.txt", codifica="utf-8"):
    p = tmp_path / nome
    p.write_bytes(contenuto.encode(codifica) if isinstance(contenuto, str) else contenuto)
    return p


def senza_spazi(s):
    return "".join(s.split())


def ricomposto(book):
    parti = []
    for c in book.capitoli:
        titolo_vero = book.metodo_capitoli in ("titoli", "titoli_incerti") and c.titolo != "Testo iniziale"
        if titolo_vero:
            parti.append(c.titolo)
        parti.append(c.testo)
    return senza_spazi("".join(parti))


def controlla_nessuna_perdita(book, originale):
    assert ricomposto(book) == senza_spazi(originale)


# ---------- codifiche ----------

@pytest.mark.parametrize("codifica", ["utf-8", "utf-8-sig", "utf-16"])
def test_codifiche_unicode(tmp_path, codifica):
    testo = paragrafi(3)
    book = txt.extract(scrivi(tmp_path, testo, codifica=codifica))
    assert "città" in book.capitoli[0].testo and "più" in book.capitoli[0].testo
    assert not book.capitoli[0].testo.startswith("﻿")
    controlla_nessuna_perdita(book, testo)


def test_cp1252_con_accenti_e_avviso(tmp_path):
    testo = paragrafi(5)
    book = txt.extract(scrivi(tmp_path, testo, codifica="cp1252"))
    t = book.capitoli[0].testo
    assert "città" in t and "perché" in t and "più" in t and "�" not in t
    assert any("Codifica" in a for a in book.avvisi)


def test_cp1252_non_scambiata_per_cp1258(tmp_path):
    # charset_normalizer dà chaos 0 sia a cp1252 sia a cp1258 (vietnamita): quest'ultima rovina le vocali accentate
    # (segni combinanti staccati, lettere come ś ṛ ṭ). Si deve scegliere la codifica che dà testo italiano.
    testo = "Così è andata, perché lui è già più forte; però non può farlo. Ciò che è stato, è stato.\n\n" * 40
    book = txt.extract(scrivi(tmp_path, testo, codifica="cp1252"))
    t = book.capitoli[0].testo
    assert "Così è andata, perché" in t and "più forte; però non può" in t
    assert not any(unicodedata.category(c).startswith("M") for c in unicodedata.normalize("NFC", t))
    assert any("cp1252" in a for a in book.avvisi)


def test_cp1250_polacco_non_diventa_cp1252(tmp_path):
    testo = "Zażółć gęślą jaźń, a potem łódź płynęła ścieżką przez mgłę. Źródło było już głęboko.\n\n" * 40
    book = txt.extract(scrivi(tmp_path, testo, codifica="cp1250"))
    assert "Zażółć gęślą jaźń" in book.capitoli[0].testo


def test_utf16_senza_bom(tmp_path):
    testo = paragrafi(4)
    book = txt.extract(scrivi(tmp_path, testo, codifica="utf-16-le"))
    assert "città" in book.capitoli[0].testo


def test_utf8_nessun_avviso_codifica(tmp_path):
    assert txt.extract(scrivi(tmp_path, paragrafi(2))).avvisi == []


# ---------- errori ----------

def test_file_inesistente(tmp_path):
    with pytest.raises(ExtractionError, match="non trovato"):
        txt.extract(tmp_path / "manca.txt")


@pytest.mark.parametrize("contenuto", ["", "   \n\n \t\n"])
def test_file_vuoto(tmp_path, contenuto):
    with pytest.raises(ExtractionError, match="vuoto"):
        txt.extract(scrivi(tmp_path, contenuto))


def test_file_binario(tmp_path):
    dati = bytes(range(256)) * 20
    with pytest.raises(ExtractionError, match="non sembra un file di testo"):
        txt.extract(scrivi(tmp_path, dati))


# ---------- formato del testo ----------

def test_fine_riga_normalizzati_e_righe_vuote_conservate(tmp_path):
    book = txt.extract(scrivi(tmp_path, "Prima riga\r\n\r\n\r\nSeconda riga\rTerza"))
    assert book.capitoli[0].testo == "Prima riga\n\n\nSeconda riga\nTerza"


# ---------- capitoli: titoli sicuri ----------

def test_titoli_sicuri(tmp_path):
    src = f"Capitolo 1\n\n{paragrafi(2)}\n\nCapitolo II: Il ritorno\n\n{paragrafi(2)}\n\nCAPITOLO TERZO\n\n{paragrafi(1)}"
    book = txt.extract(scrivi(tmp_path, src))
    assert book.metodo_capitoli == "titoli"
    assert [c.titolo for c in book.capitoli] == ["Capitolo 1", "Capitolo II: Il ritorno", "CAPITOLO TERZO"]
    assert [c.ordine for c in book.capitoli] == [0, 1, 2]
    assert all(not c.incerto and c.tipo == "capitolo" for c in book.capitoli)
    assert book.capitoli[0].origine.startswith("txt:righe 1-")
    controlla_nessuna_perdita(book, src)


def test_prologo_ed_epilogo(tmp_path):
    src = f"Prologo\n\n{paragrafi(1)}\n\nCapitolo 1\n\n{paragrafi(1)}\n\nEpilogo\n\n{paragrafi(1)}"
    book = txt.extract(scrivi(tmp_path, src))
    assert [c.titolo for c in book.capitoli] == ["Prologo", "Capitolo 1", "Epilogo"]


def test_falsi_positivi(tmp_path):
    src = (
        "Capitolo di storia\n\n" + paragrafi(1) + "\nCapitolo 3 spiega molte cose in mezzo al paragrafo.\n"
        + "\nParte della colpa fu sua.\n"
    )
    book = txt.extract(scrivi(tmp_path, src))
    assert book.metodo_capitoli == "unico"
    assert len(book.capitoli) == 1


def test_testo_iniziale_breve_non_incerto(tmp_path):
    src = f"Il mio libro\ndi Mario Rossi\n\nCapitolo 1\n\n{paragrafi(1)}"
    book = txt.extract(scrivi(tmp_path, src))
    iniziale = book.capitoli[0]
    assert iniziale.titolo == "Testo iniziale" and iniziale.tipo == "altro" and not iniziale.incerto
    assert book.capitoli[1].ordine == 1
    controlla_nessuna_perdita(book, src)


def test_testo_iniziale_lungo_incerto(tmp_path):
    src = f"{paragrafi(4)}\n\nCapitolo 1\n\n{paragrafi(1)}"
    iniziale = txt.extract(scrivi(tmp_path, src)).capitoli[0]
    assert iniziale.incerto and "prima del primo titolo" in iniziale.motivo_incerto


def test_capitolo_senza_testo_segnalato(tmp_path):
    src = f"Parte I\n\nCapitolo 1\n\n{paragrafi(1)}"
    book = txt.extract(scrivi(tmp_path, src))
    assert [c.titolo for c in book.capitoli] == ["Parte I", "Capitolo 1"]
    assert book.capitoli[0].incerto and "senza testo" in book.capitoli[0].motivo_incerto
    assert not book.capitoli[1].incerto


# ---------- capitoli: titoli deboli ----------

def test_numeri_romani_incerti(tmp_path):
    src = "\n\n".join(f"{r}\n\n{paragrafi(3)}" for r in ["I", "II", "III"])
    book = txt.extract(scrivi(tmp_path, src))
    assert book.metodo_capitoli == "titoli_incerti"
    assert [c.titolo for c in book.capitoli] == ["I", "II", "III"]
    assert all(c.incerto and "romano" in c.motivo_incerto for c in book.capitoli)
    assert any("incerto" in a for a in book.avvisi)
    controlla_nessuna_perdita(book, src)


def test_righe_maiuscolo_incerte(tmp_path):
    src = "\n\n".join(f"{t}\n\n{paragrafi(3)}" for t in ["L'ARRIVO", "LA PARTENZA"])
    book = txt.extract(scrivi(tmp_path, src))
    assert book.metodo_capitoli == "titoli_incerti"
    assert all(c.incerto and "maiuscolo" in c.motivo_incerto for c in book.capitoli)


def test_titoli_sicuri_hanno_la_precedenza_sui_deboli(tmp_path):
    src = f"Capitolo 1\n\n{paragrafi(2)}\n\nIII\n\n{paragrafi(2)}\n\nCapitolo 2\n\n{paragrafi(2)}"
    book = txt.extract(scrivi(tmp_path, src))
    assert [c.titolo for c in book.capitoli] == ["Capitolo 1", "Capitolo 2"]
    assert "III" in book.capitoli[0].testo


def test_titoli_deboli_scartati_se_sezioni_troppo_corte(tmp_path):
    src = "\n\n".join(f"VERSO {i}\n\nbreve strofa numero {i}" for i in range(10))
    book = txt.extract(scrivi(tmp_path, src))
    assert book.metodo_capitoli == "unico"


# ---------- blocchi fissi ----------

def test_blocchi_fissi(tmp_path):
    src = paragrafi(30)
    book = txt.extract(scrivi(tmp_path, src), dimensione_blocco=1000)
    assert book.metodo_capitoli == "blocchi" and len(book.capitoli) > 3
    assert [c.titolo for c in book.capitoli][:2] == ["Blocco 1", "Blocco 2"]
    assert all(c.incerto for c in book.capitoli)
    assert all(len(c.testo) <= 1000 for c in book.capitoli)
    assert any("blocchi" in a for a in book.avvisi)
    controlla_nessuna_perdita(book, src)


def test_paragrafo_enorme_non_viene_tagliato(tmp_path):
    src = "a " * 3000 + "\n\nfine."
    book = txt.extract(scrivi(tmp_path, src), dimensione_blocco=500)
    controlla_nessuna_perdita(book, src)
    assert max(len(c.testo) for c in book.capitoli) >= 5999


def test_testo_breve_senza_titoli_e_un_capitolo_unico(tmp_path):
    src = paragrafi(2)
    book = txt.extract(scrivi(tmp_path, src))
    assert book.metodo_capitoli == "unico" and len(book.capitoli) == 1
    assert not book.capitoli[0].incerto
    assert book.titolo == "prova"
