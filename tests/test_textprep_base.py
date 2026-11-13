# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Test della preparazione del testo, passo 2a: capitoli da leggere e pulizia di base."""
import pytest

from extractor import extract
from extractors.modelli import Book, Chapter
from textprep import Opzioni, prepara_capitolo, prepara_libro
from textprep.modelli import non_spazi


def cap(testo, tipo="capitolo", origine="txt:righe 1-9", ordine=0, titolo="Titolo"):
    return Chapter(titolo, testo, ordine, origine, tipo=tipo)


def paragrafi(testo, **kw):
    return prepara_capitolo(cap(testo, **kw)).paragrafi


# ---------- quali capitoli si leggono ----------

@pytest.mark.parametrize("tipo", ["indice", "copertina", "frontespizio", "note"])
def test_tipi_esclusi_non_si_leggono(tipo):
    p = prepara_capitolo(cap("Un testo qualsiasi.", tipo=tipo))
    assert not p.letto and p.paragrafi == [] and tipo in p.motivo_esclusione


@pytest.mark.parametrize("tipo", ["capitolo", "altro"])
def test_capitolo_e_altro_si_leggono(tipo):
    assert prepara_capitolo(cap("Un testo qualsiasi.", tipo=tipo)).letto


def test_capitolo_senza_testo_non_si_legge():
    p = prepara_capitolo(cap("  \n\n "))
    assert not p.letto and "senza testo" in p.motivo_esclusione


def test_scelta_capitolo_per_capitolo():
    o = Opzioni(sovrascrivi={0: True, 1: False})
    assert prepara_capitolo(cap("Indice.", tipo="indice", ordine=0), o).letto
    esc = prepara_capitolo(cap("Testo vero.", ordine=1), o)
    assert not esc.letto and "scelta" in esc.motivo_esclusione


def test_il_capitolo_originale_non_cambia():
    c = cap("Riga uno\nriga due con   spazi.")
    prima = c.testo
    prepara_capitolo(c)
    assert c.testo == prima


def test_libro_avvisa_dei_capitoli_non_letti():
    b = Book("T", capitoli=[cap("Uno.", ordine=0), cap("Voci.", tipo="indice", ordine=1), cap("Due.", ordine=2)],
             avvisi=["Un avviso dell'estrattore."])
    p = prepara_libro(b)
    assert [c.letto for c in p.capitoli] == [True, False, True]
    assert p.avvisi == ["Un avviso dell'estrattore.", "Capitoli che non si leggono: 1 su 3."]


# ---------- Unicode e spazi ----------

def test_spazi_esotici_invisibili_e_legature():
    p = prepara_capitolo(cap("Una parte e　ecc​o, pa­rola, ﬁne, ﬃ, \x07fine."))
    assert p.paragrafi == ["Una parte e ecco, parola, fine, ffi, fine."]
    assert p.rapporto.contatori["legature_sciolte"] == 2
    assert p.rapporto.contatori["caratteri_invisibili_tolti"] == 3  # larghezza zero, trattino morbido, controllo


def test_nfc_e_separatori_unicode_di_riga():
    p = prepara_capitolo(cap("café aperto chiuso fine."))
    assert p.paragrafi == ["café aperto chiuso fine."]  # « » e « » sono a capo di impaginazione


def test_spazi_multipli_e_tabulazioni():
    assert paragrafi("a   b\t c \n d") == ["a b c d."]


def test_conti_dei_caratteri_quadrano():
    testo = "Una parola pa­rola e ﬁne,\nuna paro-\nla spezzata café \x07."
    p = prepara_capitolo(cap(testo))
    r = p.rapporto
    assert non_spazi(testo) - r.car_tolti + r.car_aggiunti == non_spazi("".join(p.paragrafi))
    assert r.car_tolti >= 3 and r.car_aggiunti >= 1


# ---------- righe spezzate e paragrafi ----------

def test_righe_di_impaginazione_riunite_e_paragrafi_separati():
    testo = ("Questo è un paragrafo che va a capo ogni tanto come nei vecchi file di\n"
             "testo con righe regolari che finiscono prima o poi qui.\n\n\n"
             "Secondo paragrafo breve.")
    p = prepara_capitolo(cap(testo))
    assert p.paragrafi == [
        "Questo è un paragrafo che va a capo ogni tanto come nei vecchi file di testo con righe regolari che "
        "finiscono prima o poi qui.",
        "Secondo paragrafo breve."]
    assert p.rapporto.contatori["righe_riunite"] == 1


def test_trattino_a_fine_riga():
    assert paragrafi("una paro-\nla spezzata") == ["una parola spezzata."]
    assert paragrafi("tra Emilia-\nRomagna e Veneto") == ["tra Emilia-Romagna e Veneto."]
    assert paragrafi("ciao -\nanzi no") == ["ciao – anzi no."]  # un trattino staccato non è una spezzatura (2e lo porta a «–»)


def test_il_conteggio_dei_trattini():
    r = prepara_capitolo(cap("una paro-\nla e Emilia-\nRomagna")).rapporto.contatori
    assert r["trattini_a_capo_uniti"] == 1 and r["trattini_composti_mantenuti"] == 1


@pytest.mark.parametrize("dialogo", [
    "— Dove vai?\n— A casa, rispose.\n— Ah.",
    "– Dove vai?\n– A casa, rispose.\n– Ah.",
    "- Dove vai?\n- A casa, rispose.\n- Ah.",
])
def test_ogni_battuta_di_dialogo_e_un_paragrafo(dialogo):
    assert len(paragrafi(dialogo)) == 3


def test_righe_lunghe_sono_paragrafi_interi():
    a, b = "Prima frase lunga. " * 10, "Seconda frase lunga. " * 10
    assert paragrafi(f"{a.strip()}\n{b.strip()}") == [a.strip(), b.strip()]


def test_riga_corta_che_chiude_la_frase_chiude_il_paragrafo():
    testo = ("Una riga di impaginazione piuttosto lunga che arriva quasi fino al margine\n"
             "Fine del paragrafo.\n"
             "Nuovo paragrafo che comincia con la maiuscola e prosegue ancora un po' qui\n"
             "con la sua seconda riga.")
    assert len(paragrafi(testo)) == 2


def test_riga_lunga_che_chiude_una_frase_non_chiude_il_paragrafo():
    testo = ("Una riga di impaginazione piuttosto lunga che arriva quasi fino al margine.\n"
             "Il seguito della stessa frase continua qui con una riga quasi altrettanto lunga.")
    assert len(paragrafi(testo)) == 1


# ---------- Markdown ----------

MD = ("## Titolo\n\nUn **testo** con [un link](http://esempio.it) e `codice`, Tom &amp; Jerry.\n\n"
      "- voce uno\n- voce due\n\n---\n\n![figura](a.png)\n\nUltimo paragrafo.")


def test_markdown_diventa_testo():
    p = prepara_capitolo(cap(MD, origine="md:righe 1-12", titolo="Altro"))
    assert p.paragrafi == ["Titolo.", "Un testo con un link e codice, Tom & Jerry.", "voce uno", "voce due.",
                           "Ultimo paragrafo."]
    r = p.rapporto.contatori
    assert (r["md_titoli"], r["md_enfasi"], r["md_link"], r["md_elenchi"], r["md_separatori"], r["md_immagini"]) \
        == (1, 1, 1, 2, 1, 1)
    assert not any(s in p.testo for s in "#*[]`") and "http" not in p.testo


def test_asterischi_fuori_dal_markdown_restano():
    assert paragrafi("Un **testo** e [a] e #tag", origine="txt:righe 1-2") == ["Un **testo** e [a] e #tag."]


def test_markdown_i_conti_dei_caratteri_quadrano():
    p = prepara_capitolo(cap(MD, origine="md:righe 1-12"))
    r = p.rapporto
    assert non_spazi(MD) - r.car_tolti + r.car_aggiunti == non_spazi(p.testo)


def test_blocco_di_codice_resta_come_testo():
    p = prepara_capitolo(cap("Prima.\n\n```\nuna riga di codice\n```\n\nDopo.", origine="md:righe 1-5"))
    assert p.paragrafi == ["Prima.", "una riga di codice.", "Dopo."] and p.rapporto.contatori["md_codice"] == 1


# ---------- proprietà e integrazione ----------

@pytest.mark.parametrize("testo", [
    "Riga uno di un paragrafo che va a capo ogni\ntanto come nei file vecchi con\nrighe regolari qui.\n\nSecondo.",
    "— Dove vai?\n— A casa.\n\nUna paro-\nla spezzata e Emilia-\nRomagna.",
    "Una frase con ﬁne e   spazi​.",
])
def test_la_preparazione_e_idempotente(testo):
    una = prepara_capitolo(cap(testo))
    due = prepara_capitolo(cap(una.testo))
    assert due.paragrafi == una.paragrafi


def test_dal_file_markdown_con_l_estrattore(tmp_path):
    f = tmp_path / "libro.md"
    f.write_text("# Uno\n\n**Primo** testo\ncon due righe.\n\n# Due\n\nAltro *testo*.\n", encoding="utf-8")
    p = prepara_libro(extract(f))
    assert [c.titolo for c in p.capitoli] == ["Uno", "Due"]
    assert p.capitoli[0].paragrafi == ["Primo testo con due righe."]
    assert p.capitoli[1].paragrafi == ["Altro testo."]
    assert p.rapporto.contatori["md_enfasi"] == 2
