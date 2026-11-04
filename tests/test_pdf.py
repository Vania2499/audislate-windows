"""Test dell'estrattore PDF. I PDF sono generati qui (font standard Helvetica, codifica WinAnsi)."""
import io

import pytest
from pypdf import PdfReader, PdfWriter

from extractor import FORMATI, extract as estrai
from extractors import pdf as estrattore
from extractors.modelli import ExtractionError

FRASE = "Testo con accenti: è, à, perché, più."
ALTEZZA = 842


def _esc(s: str) -> bytes:
    b = s.encode("cp1252")
    return b.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")


def _stringa_info(s: str) -> bytes:
    return b"<FEFF" + s.encode("utf-16-be").hex().upper().encode() + b">"


def _contenuto(righe) -> bytes:
    out = b""
    for x, y, corpo, testo in righe:
        out += b"BT /F1 %g Tf %g %g Td (" % (corpo, x, y) + _esc(testo) + b") Tj ET\n"
    return out


def crea_pdf_bytes(pagine, titolo=None, autore=None, lingua=None, figura=None, disegno=False) -> bytes:
    """pagine: lista di liste di (x, y, corpo, testo). figura: testo da mettere in una figura (Form XObject)
    sulla prima pagina. disegno: aggiunge un rettangolo pieno a ogni pagina (pagine "solo immagine")."""
    oggetti: list[bytes] = []

    def nuovo(b: bytes) -> int:
        oggetti.append(b)
        return len(oggetti)

    nuovo(b"")  # 1 catalogo, riempito alla fine
    nuovo(b"")  # 2 pagine
    font = nuovo(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    info = b"<< "
    if titolo is not None:
        info += b"/Title " + _stringa_info(titolo) + b" "
    if autore is not None:
        info += b"/Author " + _stringa_info(autore) + b" "
    id_info = nuovo(info + b">>")
    id_fig = None
    if figura:
        s = _contenuto([(10, 10, 9, figura)])
        id_fig = nuovo(b"<< /Type /XObject /Subtype /Form /BBox [0 0 595 842] /Resources << /Font << /F1 %d 0 R >> >> "
                       b"/Length %d >>\nstream\n" % (font, len(s)) + s + b"\nendstream")
    figli = []
    for k, righe in enumerate(pagine):
        s = _contenuto(righe)
        if disegno:
            s += b"0.5 g 50 50 200 200 re f\n"
        if id_fig and k == 0:
            s += b"q /Fx0 Do Q\n"
        id_s = nuovo(b"<< /Length %d >>\nstream\n" % len(s) + s + b"\nendstream")
        xobj = b" /XObject << /Fx0 %d 0 R >>" % id_fig if (id_fig and k == 0) else b""
        figli.append(nuovo(b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 %d] /Resources << /Font << /F1 %d 0 R >>%s >> "
                           b"/Contents %d 0 R >>" % (ALTEZZA, font, xobj, id_s)))
    lang = b" /Lang (" + lingua.encode() + b")" if lingua else b""
    oggetti[0] = b"<< /Type /Catalog /Pages 2 0 R" + lang + b" >>"
    oggetti[1] = b"<< /Type /Pages /Kids [" + b" ".join(b"%d 0 R" % f for f in figli) + b"] /Count %d >>" % len(figli)

    out = io.BytesIO()
    out.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    pos = []
    for i, o in enumerate(oggetti, 1):
        pos.append(out.tell())
        out.write(b"%d 0 obj\n" % i + o + b"\nendobj\n")
    xref = out.tell()
    out.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(oggetti) + 1))
    for p in pos:
        out.write(b"%010d 00000 n \n" % p)
    out.write(b"trailer\n<< /Size %d /Root 1 0 R /Info %d 0 R >>\nstartxref\n%d\n%%%%EOF\n"
              % (len(oggetti) + 1, id_info, xref))
    return out.getvalue()


def crea_pdf(tmp_path, pagine, nome="doc.pdf", **kw):
    p = tmp_path / nome
    p.write_bytes(crea_pdf_bytes(pagine, **kw))
    return p


def paragrafo(y, testi, x=72, rientro=18, corpo=11, interlinea=14):
    """Righe di un paragrafo dall'alto verso il basso; la prima rientrata di `rientro` punti."""
    return [(x + (rientro if i == 0 else 0), y - i * interlinea, corpo, t) for i, t in enumerate(testi)]


RIGA = "Una riga piena di testo che arriva quasi fino al margine destro della pagina qui"


def pagina_due_paragrafi(y=780, sigla=""):
    return (paragrafo(y, [f"{FRASE} Primo{sigla}", RIGA, "fine del primo."])
            + paragrafo(y - 42, [f"Secondo{sigla} paragrafo inizia qui", RIGA, "fine del secondo."]))


def conta(s):
    return sum(1 for c in s if not c.isspace())


# ---------- paragrafi ----------

def test_paragrafi_dal_rientro_e_righe_con_a_capo(tmp_path):
    book = estrattore.extract(crea_pdf(tmp_path, [pagina_due_paragrafi()]))
    assert len(book.capitoli) == 1 and book.metodo_capitoli == "unico"
    paragrafi = book.capitoli[0].testo.split("\n\n")
    assert len(paragrafi) == 2
    assert paragrafi[0].split("\n") == [f"{FRASE} Primo", RIGA, "fine del primo."]  # a capo conservati
    assert paragrafi[1].startswith("Secondo paragrafo")


def test_paragrafi_dallo_spazio_verticale_senza_rientro(tmp_path):
    righe = paragrafo(780, ["Primo blocco", RIGA, "ancora testo"], rientro=0)
    righe += paragrafo(700, ["Secondo blocco", RIGA, "ancora testo"], rientro=0)  # spazio grande
    book = estrattore.extract(crea_pdf(tmp_path, [righe]))
    assert [p.split("\n")[0] for p in book.capitoli[0].testo.split("\n\n")] == ["Primo blocco", "Secondo blocco"]


def test_riga_corta_che_chiude_una_frase_chiude_il_paragrafo(tmp_path):
    righe = [(72, 780, 11, RIGA), (72, 766, 11, "Breve."), (72, 752, 11, RIGA), (72, 738, 11, "altro")]
    book = estrattore.extract(crea_pdf(tmp_path, [righe]))
    paragrafi = book.capitoli[0].testo.split("\n\n")
    assert paragrafi == [f"{RIGA}\nBreve.", f"{RIGA}\naltro"]


def test_due_colonne_un_paragrafo_per_colonna(tmp_path):
    corta = "Riga di colonna abbastanza lunga qui"
    righe = paragrafo(780, ["Sinistra inizio", corta, corta, "fine sinistra."], x=50)
    righe += paragrafo(780, ["Destra inizio", corta, corta, "fine destra."], x=320)
    paragrafi = estrattore.extract(crea_pdf(tmp_path, [righe])).capitoli[0].testo.split("\n\n")
    assert [p.split("\n")[0] for p in paragrafi] == ["Sinistra inizio", "Destra inizio"]
    assert all(len(p.split("\n")) == 4 for p in paragrafi)  # le righe non si spezzano in paragrafi


def test_elenco_puntato_con_rientro_appeso(tmp_path):
    # «•» a x=72, testo della voce a x=84 (come «• » in Helvetica 11), righe seguenti allineate al testo
    righe = [(72, 780, 11, "Testo prima dell'elenco che occupa una riga intera fino"), (72, 766, 11, "al margine:"),
             (72, 752, 11, "• Prima voce che va a capo perché è lunga"), (84.2, 738, 11, "e continua qui"),
             (84.2, 724, 11, "e ancora qui"),
             (72, 710, 11, "• Seconda voce"),
             (72, 696, 11, "1) Voce numerata lunga che va a capo"), (85, 682, 11, "e continua")]
    paragrafi = estrattore.extract(crea_pdf(tmp_path, [righe])).capitoli[0].testo.split("\n\n")
    assert [p.split("\n")[0][:14] for p in paragrafi] == [
        "Testo prima de", "• Prima voce c", "• Seconda voce", "1) Voce numera"]
    assert paragrafi[1].split("\n") == ["• Prima voce che va a capo perché è lunga", "e continua qui", "e ancora qui"]
    assert paragrafi[3].endswith("\ne continua")


def test_rientro_normale_dopo_righe_rientrate_non_spezza(tmp_path):
    # citazione rientrata: tutte le righe a x=110, nessuna è "più a destra" della precedente
    righe = [(110, 780, 11, "Citazione rientrata su più righe che"), (110, 766, 11, "continua qui e"),
             (110, 752, 11, "finisce qui senza punto")]
    paragrafi = estrattore.extract(crea_pdf(tmp_path, [righe + paragrafo(700, [RIGA, "fine."])])).capitoli[0].testo
    assert paragrafi.split("\n\n")[0].count("\n") == 2


def test_pezzi_consecutivi_sulla_stessa_linea_uniti_con_uno_spazio():
    # Regola provata sulla funzione: l'ordine in cui pdfminer restituisce i pezzi non dipende da noi.
    R = estrattore._Riga
    pag = estrattore._Pagina(1, [[R("Inizio della riga", 72, 160, 790, 779, 11, 72),
                                  R("fine lontana", 400, 460, 790, 779, 11, 400),
                                  R("riga seguente", 72, 140, 776, 765, 11, 72)]])
    paragrafi = estrattore._paragrafi_pagina(pag)
    assert [p.testo for p in paragrafi] == ["Inizio della riga fine lontana\nriga seguente"]


def test_accenti_e_trattino_a_fine_riga_conservati(tmp_path):
    righe = paragrafo(780, [f"{FRASE} Una paro-", "la spezzata e perché è così."])
    testo = estrattore.extract(crea_pdf(tmp_path, [righe])).capitoli[0].testo
    assert "è, à, perché, più" in testo
    assert "paro-\nla" in testo  # nessuna unione: è pulizia del testo (Fase 2)


# ---------- intestazioni, piè di pagina, numeri di pagina (passo 4b) ----------

def _pagine_numerate(n, scarto=0, alto=None, basso_extra=None, corpo_pagina=None):
    """n pagine con due paragrafi; in basso il numero di pagina (k + scarto)."""
    pagine = []
    for k in range(1, n + 1):
        righe = list(corpo_pagina(k) if corpo_pagina else pagina_due_paragrafi(sigla=f" P{k}"))
        righe.append((290, 40, 10, str(k + scarto)))
        if alto:
            righe.append((72, 810, 9, alto(k)))
        if basso_extra:
            righe.append((72, 25, 9, basso_extra(k)))
        pagine.append(righe)
    return pagine


def test_numeri_di_pagina_tolti(tmp_path):
    book = estrattore.extract(crea_pdf(tmp_path, _pagine_numerate(6)))
    testo = book.capitoli[0].testo
    assert not any(p.strip().isdigit() for p in testo.split("\n\n"))
    assert any("6 numeri di pagina" in a for a in book.avvisi)
    assert not any("Controllo caratteri" in a for a in book.avvisi)


def test_numeri_di_pagina_con_scarto_costante(tmp_path):
    book = estrattore.extract(crea_pdf(tmp_path, _pagine_numerate(6, scarto=14)))  # pagina 1 = «15»
    assert any("6 numeri di pagina" in a for a in book.avvisi)


def test_numeri_di_pagina_con_scarto_che_cambia(tmp_path):
    # come in certi manuali: pagine inserite, lo scarto passa da 0 a 3 a metà libro
    pagine = []
    for k in range(1, 11):
        stampato = k if k <= 5 else k + 3
        pagine.append(pagina_due_paragrafi(sigla=f" P{k}") + [(290, 40, 10, str(stampato))])
    book = estrattore.extract(crea_pdf(tmp_path, pagine))
    assert any("10 numeri di pagina" in a for a in book.avvisi)


def test_numero_fisso_ripetuto_non_e_un_numero_di_pagina(tmp_path):
    pagine = [pagina_due_paragrafi(sigla=f" P{k}") + [(72, 40, 9, "Volume 3")] for k in range(1, 7)]
    book = estrattore.extract(crea_pdf(tmp_path, pagine))
    assert book.capitoli[0].testo.count("Volume 3") == 6
    assert not any("Tolti dal testo" in a for a in book.avvisi)


def test_piede_di_pagina_con_numero_e_titolo(tmp_path):
    def piede(k):
        return f"{k} | Il mio libro" if k % 2 == 0 else f"Capitolo 1 Introduzione | {k}"
    pagine = []
    for k in range(1, 7):
        pagine.append(pagina_due_paragrafi(sigla=f" P{k}") + [(72, 40, 9, piede(k))])
    book = estrattore.extract(crea_pdf(tmp_path, pagine))
    testo = book.capitoli[0].testo
    assert "Il mio libro" not in testo and "Introduzione |" not in testo
    assert any("6 righe di intestazione" in a for a in book.avvisi)


def test_numero_in_cima_che_non_e_il_numero_di_pagina_resta(tmp_path):
    # «7» in cima alla pagina 2 è il numero di un capitolo: non segue lo scarto dei numeri di pagina
    def corpo(k):
        righe = pagina_due_paragrafi(sigla=f" P{k}")
        return ([(290, 805, 20, "7")] + righe) if k == 2 else righe
    book = estrattore.extract(crea_pdf(tmp_path, _pagine_numerate(6, corpo_pagina=corpo)))
    assert "7" in book.capitoli[0].testo.split("\n\n")
    assert any("6 numeri di pagina" in a for a in book.avvisi)


def test_intestazione_ripetuta_senza_numero_tolta_titolo_raro_resta(tmp_path):
    def alto(k):
        return "Introduzione" if k in (3, 7) else "Il mio libro"  # titolo del libro su 8 pagine su 10
    book = estrattore.extract(crea_pdf(tmp_path, _pagine_numerate(10, alto=alto)))
    paragrafi = book.capitoli[0].testo.split("\n\n")
    assert "Il mio libro" not in paragrafi
    assert paragrafi.count("Introduzione") == 2  # su 2 pagine su 10: sotto il 25%, resta
    assert any("10 numeri di pagina e 8 righe" in a for a in book.avvisi)


def test_riga_di_testo_in_basso_con_un_anno_resta(tmp_path):
    def corpo(k):
        return pagina_due_paragrafi(sigla=f" P{k}") + [(72, 60, 11, "e tutto questo accadde nel 1998")]
    book = estrattore.extract(crea_pdf(tmp_path, _pagine_numerate(6, corpo_pagina=corpo)))
    assert book.capitoli[0].testo.count("accadde nel 1998") == 6


def test_senza_numeri_di_pagina_niente_tolto(tmp_path):
    book = estrattore.extract(crea_pdf(tmp_path, [pagina_due_paragrafi(sigla=f" P{k}") for k in range(5)]))
    assert not any("Tolti dal testo" in a for a in book.avvisi)


# ---------- paragrafi su due pagine ----------

def test_paragrafo_che_continua_nella_pagina_dopo(tmp_path):
    p1 = paragrafo(780, ["Inizio del primo paragrafo", RIGA]) + paragrafo(100, ["Paragrafo spezzato che", RIGA, "continua senza punto"])
    p2 = paragrafo(780, ["nella pagina dopo e finisce qui.", RIGA, "fine."], rientro=0) + paragrafo(700, ["Nuovo paragrafo rientrato", RIGA, "fine."])
    pagine = [p1 + [(290, 40, 10, "1")], p2 + [(290, 40, 10, "2")], pagina_due_paragrafi() + [(290, 40, 10, "3")]]
    book = estrattore.extract(crea_pdf(tmp_path, pagine))
    paragrafi = book.capitoli[0].testo.split("\n\n")
    assert "continua senza punto\nnella pagina dopo e finisce qui." in book.capitoli[0].testo
    assert any(p.startswith("Nuovo paragrafo rientrato") for p in paragrafi)  # non unito
    assert not any(p.strip().isdigit() for p in paragrafi)
    assert not any("Controllo caratteri" in a for a in book.avvisi)


def test_paragrafo_che_chiude_la_frase_non_si_unisce(tmp_path):
    p1 = paragrafo(780, ["Primo paragrafo", RIGA, "che chiude la frase."])
    p2 = paragrafo(780, ["Secondo senza rientro", RIGA, "fine."], rientro=0)
    paragrafi = estrattore.extract(crea_pdf(tmp_path, [p1, p2])).capitoli[0].testo.split("\n\n")
    assert len(paragrafi) == 2


def test_voce_di_elenco_in_cima_alla_pagina_non_si_unisce(tmp_path):
    p1 = paragrafo(780, ["Elenco che inizia", RIGA, "con i due punti"])
    p2 = [(72, 780, 11, "• prima voce dell'elenco")]
    paragrafi = estrattore.extract(crea_pdf(tmp_path, [p1, p2])).capitoli[0].testo.split("\n\n")
    assert paragrafi[-1] == "• prima voce dell'elenco"


# ---------- capitoli (passo 4a: unico o blocchi) ----------

def test_documento_lungo_diviso_in_blocchi(tmp_path):
    pagine = [pagina_due_paragrafi(sigla=f" P{k}") * 1 for k in range(120)]
    book = estrattore.extract(crea_pdf(tmp_path, pagine))
    assert book.metodo_capitoli == "blocchi" and len(book.capitoli) >= 2
    assert [c.titolo for c in book.capitoli] == [f"Blocco {k}" for k in range(1, len(book.capitoli) + 1)]
    assert all(c.incerto and "blocchi" in c.motivo_incerto for c in book.capitoli)
    assert book.capitoli[0].origine.startswith("pdf:pp.1-")
    assert book.capitoli[-1].origine.endswith("-120")
    assert not any("Controllo caratteri" in a for a in book.avvisi)
    assert sum(c.testo.count("Primo P") for c in book.capitoli) == 120  # nessun paragrafo perso


def test_capitolo_unico_su_una_pagina(tmp_path):
    book = estrattore.extract(crea_pdf(tmp_path, [pagina_due_paragrafi()]))
    c = book.capitoli[0]
    assert c.titolo == "Testo" and c.incerto and c.origine == "pdf:p.1"
    assert any("Nessun capitolo" in a for a in book.avvisi)


# ---------- metadati ----------

def test_metadati(tmp_path):
    p = crea_pdf(tmp_path, [pagina_due_paragrafi()], titolo="Il libro è qui", autore="Maria Rossi", lingua="it-IT")
    book = estrattore.extract(p)
    assert book.titolo == "Il libro è qui" and book.autore == "Maria Rossi" and book.lingua == "it-IT"
    assert not any("Lingua" in a or "Titolo" in a for a in book.avvisi)


@pytest.mark.parametrize("titolo", ["Microsoft Word - prova.docx", "relazione.pdf", "i d6f8d0d47daf4f3d", "Untitled"])
def test_titolo_spazzatura_usa_il_nome_del_file(tmp_path, titolo):
    book = estrattore.extract(crea_pdf(tmp_path, [pagina_due_paragrafi()], titolo=titolo, nome="mio_libro.pdf"))
    assert book.titolo == "mio_libro" and any("non valido" in a for a in book.avvisi)


def test_senza_metadati(tmp_path):
    book = estrattore.extract(crea_pdf(tmp_path, [pagina_due_paragrafi()], nome="senza.pdf"))
    assert book.titolo == "senza" and book.autore == "" and book.lingua == ""


def test_lingua_non_italiana_e_solo_un_avviso(tmp_path):
    book = estrattore.extract(crea_pdf(tmp_path, [pagina_due_paragrafi()], lingua="en-US"))
    assert book.lingua == "en-US" and any("en-US" in a for a in book.avvisi)


# ---------- avvisi ----------

def test_pagina_vuota_segnalata(tmp_path):
    book = estrattore.extract(crea_pdf(tmp_path, [pagina_due_paragrafi(), [], pagina_due_paragrafi()]))
    assert any("Pagine senza testo" in a and ": 2." in a for a in book.avvisi)


def test_testo_dentro_una_figura_segnalato(tmp_path):
    book = estrattore.extract(crea_pdf(tmp_path, [pagina_due_paragrafi()], figura="Etichetta del disegno"))
    assert any("figure" in a for a in book.avvisi)
    assert "Etichetta" not in book.capitoli[0].testo


# ---------- errori ----------

def test_solo_immagini_errore_ocr(tmp_path):
    with pytest.raises(ExtractionError, match="OCR"):
        estrattore.extract(crea_pdf(tmp_path, [[], []], disegno=True))


def test_non_e_un_pdf(tmp_path):
    (tmp_path / "a.pdf").write_text("solo testo", encoding="utf-8")
    with pytest.raises(ExtractionError, match="non è un PDF valido"):
        estrattore.extract(tmp_path / "a.pdf")


def test_pdf_danneggiato(tmp_path):
    (tmp_path / "a.pdf").write_bytes(b"%PDF-1.4\n" + b"\x00garbage\x00" * 50)
    with pytest.raises(ExtractionError, match="danneggiato"):
        estrattore.extract(tmp_path / "a.pdf")


def _cifra(tmp_path, user, owner="proprietario"):
    w = PdfWriter(clone_from=PdfReader(io.BytesIO(crea_pdf_bytes([pagina_due_paragrafi()]))))
    w.encrypt(user_password=user, owner_password=owner)
    p = tmp_path / "cifrato.pdf"
    with p.open("wb") as f:
        w.write(f)
    return p


def test_protetto_da_password(tmp_path):
    with pytest.raises(ExtractionError, match="password"):
        estrattore.extract(_cifra(tmp_path, "segreta"))


def test_cifrato_senza_password_di_apertura_si_legge(tmp_path):
    book = estrattore.extract(_cifra(tmp_path, ""))
    assert "Secondo paragrafo" in book.capitoli[0].testo


def test_file_inesistente(tmp_path):
    with pytest.raises(ExtractionError, match="non trovato"):
        estrattore.extract(tmp_path / "manca.pdf")


# ---------- dispatch ----------

def test_dispatch_da_extractor(tmp_path):
    book = estrai(crea_pdf(tmp_path, [pagina_due_paragrafi()], nome="libro.PDF"))
    assert book.capitoli[0].origine.startswith("pdf:") and ".pdf" in FORMATI
