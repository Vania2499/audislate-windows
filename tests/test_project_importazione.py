# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Test del passo 6c-1: lettura e validazione della sorgente da importare (zip, cartella, file sciolti). Niente scritture nei progetti."""
import glob
import json
import struct
import zipfile
import zlib
from pathlib import Path

import pytest

from android_importer import ImportazioneAndroidFallita, importa_come_android
from project.errori import ImportazioneNonValida
from project.importazione import leggi_sorgente
import project.importazione as modulo

SEGRETO = "FRASE-RISERVATA-DEL-LIBRO"
ZIP_ANDROID = glob.glob(str(Path(__file__).parent / "dati_privati" / "DOC-*.zip"))


def png(larghezza=4, altezza=3):
    def blocco(tipo, dati):
        return struct.pack(">I", len(dati)) + tipo + dati + struct.pack(">I", zlib.crc32(tipo + dati))
    righe = b"".join(b"\x00" + bytes([200, 30, 30]) * larghezza for _ in range(altezza))
    return (b"\x89PNG\r\n\x1a\n" + blocco(b"IHDR", struct.pack(">IIBBBBB", larghezza, altezza, 8, 2, 0, 0, 0))
            + blocco(b"IDAT", zlib.compress(righe)) + blocco(b"IEND", b""))


def jpeg(larghezza=4, altezza=3):
    sof = b"\xff\xc0" + struct.pack(">HBHHB", 11, 8, altezza, larghezza, 1) + b"\x01\x11\x00"
    return b"\xff\xd8" + sof + b"\xff\xd9"


def zip_di(percorso, voci: dict):
    with zipfile.ZipFile(percorso, "w", zipfile.ZIP_DEFLATED) as z:
        for n, d in voci.items():
            z.writestr(n, d)
    return percorso


def meta(capitoli, **altro):
    return json.dumps({"version": 1, "title": "Il libro", "author": "Chi", "language": "it", "id": "abc-123", "chapters": capitoli, **altro})


def cap(i, audio=None, testo="", durata=1000, caratteri=0, titolo=None):
    return {"chapterIndex": i, "title": titolo or f"Cap {i}", "audioFile": audio or f"{i:02d}_cap.m4a", "textFile": testo,
            "durationMs": durata, "characterCount": caratteri}


@pytest.fixture
def z(tmp_path):
    def fai(voci, nome="libro.zip"):
        return zip_di(tmp_path / nome, voci)
    return fai


def leggi(p):
    libro = leggi_sorgente(p)
    libro.chiudi()
    return libro


# ---------- con metadata.json ----------

def test_metadata_valido(z):
    p = z({"metadata.json": meta([cap(1, testo="01_cap.txt", durata=5000), cap(2, durata=0)]), "01_cap.m4a": b"a" * 10,
           "02_cap.m4a": b"b" * 20, "01_cap.txt": "Ciao à".encode(), "cover.jpg": png()})
    libro = leggi(p)
    assert (libro.titolo, libro.autore, libro.lingua, libro.id_condivisione) == ("Il libro", "Chi", "it", "abc-123")
    assert [(c.titolo, c.file_audio, c.byte, c.durata_ms, c.estensione) for c in libro.capitoli] == [
        ("Cap 1", "01_cap.m4a", 10, 5000, ".m4a"), ("Cap 2", "02_cap.m4a", 20, None, ".m4a")]
    assert libro.capitoli[0].testo == "Ciao à" and libro.capitoli[0].caratteri == 6 and libro.capitoli[1].testo is None
    assert libro.tipo_copertina == "png" and libro.copertina == png() and libro.avvisi == []


def test_ordine_dell_array_non_dei_nomi(z):
    p = z({"metadata.json": meta([cap(1, "b.m4a"), cap(2, "a.m4a")]), "a.m4a": b"x", "b.m4a": b"x"})
    assert [c.file_audio for c in leggi(p).capitoli] == ["b.m4a", "a.m4a"]


def test_file_audio_mancante_e_errore_e_niente_si_importa(z):
    p = z({"metadata.json": meta([cap(1), cap(2), cap(3)]), "01_cap.m4a": b"x", "03_cap.m4a": b"x"})
    with pytest.raises(ImportazioneNonValida, match=r"Mancano 1 file audio.*\(2\)"):
        leggi_sorgente(p)
    # l'Android invece salta il capitolo in silenzio: la differenza è voluta
    assert len(importa_come_android(p).capitoli) == 2


def test_audio_mancante_con_audioFile_vuoto(z):
    p = z({"metadata.json": meta([{"title": "x"}]), "a.m4a": b"x"})
    with pytest.raises(ImportazioneNonValida, match="Mancano 1 file audio"):
        leggi_sorgente(p)


def test_testo_mancante_si_importa_con_avviso(z):
    p = z({"metadata.json": meta([cap(1, testo="non_c_e.txt", caratteri=77)]), "01_cap.m4a": b"x"})
    libro = leggi(p)
    assert libro.capitoli[0].testo is None and libro.capitoli[0].caratteri == 77
    assert libro.avvisi == ["1 capitoli hanno il testo indicato ma mancante: si importano senza testo."]


def test_caratteri_in_unita_utf16(z):
    p = z({"metadata.json": meta([cap(1, testo="t.txt", caratteri=1)]), "01_cap.m4a": b"x", "t.txt": "a😀".encode()})
    assert leggi(p).capitoli[0].caratteri == 3
    assert importa_come_android(p).capitoli[0].caratteri == 3


def test_due_capitoli_stesso_file(z):
    p = z({"metadata.json": meta([cap(1, "a.m4a"), cap(2, "a.m4a")]), "a.m4a": b"x"})
    with pytest.raises(ImportazioneNonValida, match="stesso file audio"):
        leggi_sorgente(p)


@pytest.mark.parametrize("ext,parola", [(".opus", ".opus"), (".m4b", ".m4b"), (".flac", "non supportato")])
def test_formato_non_ammesso_in_metadata(z, ext, parola):
    p = z({"metadata.json": meta([cap(1, f"a{ext}")]), f"a{ext}": b"x"})
    with pytest.raises(ImportazioneNonValida, match=parola):
        leggi_sorgente(p)


@pytest.mark.parametrize("estensione", [".mp3", ".wav", ".m4a", ".aac", ".ogg", ".M4A"])
def test_formati_android_ammessi(z, estensione):
    p = z({"metadata.json": meta([cap(1, f"a{estensione}")]), f"a{estensione}": b"x"})
    assert leggi(p).capitoli[0].estensione == estensione.lower()


@pytest.mark.parametrize("contenuto", ["non è json", "[]", "{}", json.dumps({"chapters": []}), json.dumps({"chapters": [1]}),
                                       json.dumps({"chapters": [{"durationMs": "x"}]}), json.dumps({"title": 5, "chapters": [{}]})])
def test_metadata_illeggibile_si_ripiega_sui_nomi_con_avviso(z, contenuto):
    p = z({"metadata.json": contenuto, "02_due.mp3": b"x", "01_uno.mp3": b"x"})
    libro = leggi(p)
    assert [c.titolo for c in libro.capitoli] == ["uno", "due"]
    assert libro.avvisi == ["Il file metadata.json non è leggibile o non ha capitoli: uso i nomi dei file."]


def test_campi_mancanti_usano_i_predefiniti(z):
    p = z({"metadata.json": json.dumps({"chapters": [{"audioFile": "a.mp3"}]}), "a.mp3": b"x"}, nome="mio_libro.zip")
    libro = leggi(p)
    assert (libro.titolo, libro.autore, libro.lingua, libro.id_condivisione) == ("mio_libro", "Autore sconosciuto", "it", None)
    assert libro.capitoli[0].titolo == "Capitolo 1"


def test_titolo_troncato_e_senza_controlli(z):
    p = z({"metadata.json": meta([cap(1)], title="  T\x00i\x07" + "x" * 900), "01_cap.m4a": b"x"})
    t = leggi(p).titolo
    assert t.startswith("Ti") and len(t) == 500


# ---------- senza metadata.json (nomi dei file) ----------

def test_ordine_per_cifre_poi_nome_e_titoli(z):
    p = z({"info.txt": "Titolo: Mio\nAutore: Lei\nLingua: en\n", "10_dieci.mp3": b"x", "2_due_e_mezzo.mp3": b"x", "zeta.mp3": b"x",
           "alfa.ogg": b"x", "3.wav": b"x", "note.pdf": b"x", "2_due_e_mezzo.txt": "ciao".encode()})
    libro = leggi(p)
    assert [c.file_audio for c in libro.capitoli] == ["2_due_e_mezzo.mp3", "3.wav", "10_dieci.mp3", "alfa.ogg", "zeta.mp3"]
    assert [c.titolo for c in libro.capitoli] == ["due e mezzo", "Capitolo 2", "dieci", "alfa", "zeta"]
    assert (libro.titolo, libro.autore, libro.lingua) == ("Mio", "Lei", "en")
    assert libro.capitoli[0].testo == "ciao" and libro.id_condivisione is None


def test_testo_chapter_n(z):
    p = z({"a.mp3": b"x", "chapter_1.txt": b"uno"})
    assert leggi(p).capitoli[0].testo == "uno"


def test_info_txt_in_inglese_e_maiuscole(z):
    p = z({"info.txt": "TITLE: T\nauthor: A\nLanguage: fr\nTitolo:\n", "a.mp3": b"x"})
    libro = leggi(p)
    assert (libro.titolo, libro.autore, libro.lingua) == ("T", "A", "fr")


def test_opus_nella_ricerca_per_nome_non_si_ignora(z):
    p = z({"a.mp3": b"x", "b.opus": b"x"})
    with pytest.raises(ImportazioneNonValida, match=r"\.opus"):
        leggi_sorgente(p)


def test_nessun_capitolo(z):
    with pytest.raises(ImportazioneNonValida, match="né capitoli né file audio"):
        leggi_sorgente(z({"info.txt": "Titolo: x", "cover.jpg": png()}))


def test_confronto_con_la_copia_dell_importatore_android(z):
    """Sugli zip regolari (tutti i file presenti) il risultato coincide con le regole dell'Android."""
    casi = [
        {"metadata.json": meta([cap(1, testo="01_cap.txt"), cap(2)]), "01_cap.m4a": b"x", "02_cap.m4a": b"y", "01_cap.txt": b"abc"},
        {"info.txt": "Titolo: X", "03_c.mp3": b"x", "01_a.mp3": b"x", "01_a.txt": b"ciao"},
        {"a.mp3": b"x", "chapter_1.txt": b"t"},
    ]
    for i, voci in enumerate(casi):
        p = z(voci, nome=f"c{i}.zip")
        mio, loro = leggi(p), importa_come_android(p)
        assert [(c.titolo, c.file_audio, c.testo is not None, c.caratteri) for c in mio.capitoli] == [
            (c.titolo, c.audio, c.testo is not None, c.caratteri) for c in loro.capitoli]
        assert mio.id_condivisione == loro.id
        if "metadata.json" in voci or "info.txt" in voci:
            assert (mio.titolo, mio.autore, mio.lingua) == (loro.titolo, loro.autore, loro.lingua)


# ---------- copertina ----------

def test_copertina_cover_jpg_che_e_un_png(z):
    p = z({"a.mp3": b"x", "cover.jpg": png()})
    assert leggi(p).tipo_copertina == "png"


def test_copertina_preferenza_dei_nomi(z):
    p = z({"a.mp3": b"x", "cover.png": png(), "cover.jpeg": jpeg()})
    assert leggi(p).tipo_copertina == "png"
    p = z({"a.mp3": b"x", "cover.jpeg": jpeg()}, nome="due.zip")
    assert leggi(p).tipo_copertina == "jpeg"


def test_copertina_non_valida_non_blocca(z):
    p = z({"a.mp3": b"x", "cover.jpg": b"non e' un'immagine"})
    libro = leggi(p)
    assert libro.copertina is None and len(libro.avvisi) == 1 and "senza copertina" in libro.avvisi[0]


def test_copertina_troppo_grande_non_blocca(z, monkeypatch):
    monkeypatch.setattr(modulo, "MAX_BYTE_COPERTINA", 10)
    libro = leggi(z({"a.mp3": b"x", "cover.jpg": png()}))
    assert libro.copertina is None and "più grande" in libro.avvisi[0]


# ---------- sicurezza ----------

@pytest.mark.parametrize("nome", ["../fuori.mp3", "a/../../b.mp3", "/assoluto.mp3", "C:/x.mp3", "a\x01b.mp3"])
def test_percorsi_pericolosi(z, nome):
    p = z({"a.mp3": b"x", nome: b"x"})
    with pytest.raises(ImportazioneNonValida, match="percorso non valido"):
        leggi_sorgente(p)


def test_nome_con_backslash_non_e_valido():
    # zipfile su Windows trasforma «\» in «/» già alla scrittura: qui si prova la regola direttamente
    assert not modulo._nome_valido("a\b.mp3") and modulo._nome_valido("a/b.mp3")


def test_nomi_uguali_a_meno_delle_maiuscole(z):
    with pytest.raises(ImportazioneNonValida, match="stesso nome"):
        leggi_sorgente(z({"A.mp3": b"x", "a.MP3": b"x"}))


def test_troppe_voci(z, monkeypatch):
    monkeypatch.setattr(modulo, "MAX_VOCI", 3)
    with pytest.raises(ImportazioneNonValida, match="troppi file"):
        leggi_sorgente(z({f"{i}.mp3": b"x" for i in range(4)}))


def test_dimensione_oltre_il_tetto(z, monkeypatch):
    monkeypatch.setattr(modulo, "MAX_BYTE_TOTALI", 100)
    with pytest.raises(ImportazioneNonValida, match="troppo grande"):
        leggi_sorgente(z({"a.mp3": b"x" * 101}))


def test_testo_oltre_il_limite_anche_se_la_dimensione_dichiarata_mente(z, monkeypatch):
    monkeypatch.setattr(modulo, "MAX_BYTE_TESTO", 10)
    p = z({"metadata.json": meta([cap(1, testo="t.txt")]), "01_cap.m4a": b"x", "t.txt": b"x" * 11})
    with pytest.raises(ImportazioneNonValida, match="più grande"):
        leggi_sorgente(p)


def test_testo_non_utf8(z):
    p = z({"metadata.json": meta([cap(1, testo="t.txt")]), "01_cap.m4a": b"x", "t.txt": b"\xff\xfe\xfa"})
    with pytest.raises(ImportazioneNonValida, match="UTF-8"):
        leggi_sorgente(p)


def test_zip_non_valido(tmp_path):
    (tmp_path / "x.zip").write_bytes(b"non e' uno zip")
    with pytest.raises(ImportazioneNonValida, match="zip non è leggibile"):
        leggi_sorgente(tmp_path / "x.zip")


def test_zip_cifrato(tmp_path, z):
    p = z({"a.mp3": b"x"})
    dati = bytearray(p.read_bytes())
    for firma in (b"PK\x03\x04", b"PK\x01\x02"):  # imposta il bit «cifrato» nelle intestazioni
        i = 0
        while (i := dati.find(firma, i)) != -1:
            off = i + (6 if firma == b"PK\x03\x04" else 8)
            dati[off] |= 1
            i += 4
    p.write_bytes(bytes(dati))
    with pytest.raises(ImportazioneNonValida, match="password"):
        leggi_sorgente(p)


def test_compressione_insolita(tmp_path):
    p = tmp_path / "b.zip"
    with zipfile.ZipFile(p, "w", zipfile.ZIP_BZIP2) as zz:
        zz.writestr("a.mp3", b"x")
    with pytest.raises(ImportazioneNonValida, match="compressione"):
        leggi_sorgente(p)


def test_i_messaggi_non_contengono_testo_ne_percorsi(z, tmp_path):
    p = z({"metadata.json": meta([cap(1, testo="t.txt", titolo=SEGRETO)]), "01_cap.m4a": b"x", "t.txt": b"\xff" + SEGRETO.encode()})
    with pytest.raises(ImportazioneNonValida) as e:
        leggi_sorgente(p)
    assert SEGRETO not in str(e.value) and str(tmp_path) not in str(e.value)


# ---------- cartella e file sciolti ----------

def test_cartella_con_metadata_e_sottocartelle(tmp_path):
    c = tmp_path / "Mio Libro"
    (c / "sub").mkdir(parents=True)
    (c / "metadata.json").write_text(meta([cap(1, "sub/a.mp3")]), encoding="utf-8")
    (c / "sub" / "a.mp3").write_bytes(b"xyz")
    libro = leggi_sorgente(c)
    try:
        assert [(x.file_audio, x.byte) for x in libro.capitoli] == [("sub/a.mp3", 3)]
        assert libro.sorgente.apri("sub/a.mp3").read() == b"xyz"
    finally:
        libro.chiudi()


def test_cartella_senza_metadata_usa_il_nome_come_titolo(tmp_path):
    c = tmp_path / "Titolo Da Cartella"
    c.mkdir()
    (c / "02.mp3").write_bytes(b"x")
    (c / "01.mp3").write_bytes(b"x")
    libro = leggi(c)
    assert libro.titolo == "Titolo Da Cartella" and [x.file_audio for x in libro.capitoli] == ["01.mp3", "02.mp3"]


def test_cartella_vuota(tmp_path):
    with pytest.raises(ImportazioneNonValida, match="né capitoli né file audio"):
        leggi_sorgente(tmp_path)


def test_cartella_i_link_simbolici_si_ignorano(tmp_path):
    fuori = tmp_path / "fuori.mp3"
    fuori.write_bytes(b"x")
    c = tmp_path / "c"
    c.mkdir()
    (c / "a.mp3").write_bytes(b"x")
    try:
        (c / "link.mp3").symlink_to(fuori)
    except OSError:
        pytest.skip("link simbolici non permessi")
    assert [x.file_audio for x in leggi(c).capitoli] == ["a.mp3"]


def test_file_sciolti_ordine_e_titolo_dalla_cartella_madre(tmp_path):
    c = tmp_path / "Madre"
    c.mkdir()
    for n in ("10_b.mp3", "2_a.m4a", "z.ogg"):
        (c / n).write_bytes(b"x")
    (c / "2_a.txt").write_text("testo", encoding="utf-8")
    libro = leggi([c / "z.ogg", c / "10_b.mp3", c / "2_a.m4a"])
    assert [x.file_audio for x in libro.capitoli] == ["2_a.m4a", "10_b.mp3", "z.ogg"]
    assert libro.titolo == "Madre" and libro.capitoli[0].testo is None  # il testo accanto non si cerca: non è nell'elenco


def test_file_singolo(tmp_path):
    (tmp_path / "x.mp3").write_bytes(b"x")
    assert [c.titolo for c in leggi(tmp_path / "x.mp3").capitoli] == ["x"]


def test_file_sciolti_da_cartelle_diverse_titolo_predefinito(tmp_path):
    for d in ("a", "b"):
        (tmp_path / d).mkdir()
        (tmp_path / d / f"{d}.mp3").write_bytes(b"x")
    assert leggi([tmp_path / "a" / "a.mp3", tmp_path / "b" / "b.mp3"]).titolo == "Audiolibro importato"


@pytest.mark.parametrize("nome,parola", [("x.opus", ".opus"), ("x.m4b", ".m4b"), ("x.txt", r"\.txt non è supportato")])
def test_file_sciolti_formato_non_ammesso(tmp_path, nome, parola):
    (tmp_path / nome).write_bytes(b"x")
    with pytest.raises(ImportazioneNonValida, match=parola):
        leggi_sorgente([tmp_path / nome])


def test_file_sciolti_stesso_nome_e_inesistente_ed_elenco_vuoto(tmp_path):
    for d in ("a", "b"):
        (tmp_path / d).mkdir()
        (tmp_path / d / "x.mp3").write_bytes(b"x")
    with pytest.raises(ImportazioneNonValida, match="stesso nome"):
        leggi_sorgente([tmp_path / "a" / "x.mp3", tmp_path / "b" / "x.mp3"])
    with pytest.raises(ImportazioneNonValida, match="non esiste"):
        leggi_sorgente(tmp_path / "manca.zip")
    with pytest.raises(ImportazioneNonValida, match="Uno dei file non esiste"):
        leggi_sorgente([tmp_path / "manca.mp3"])
    with pytest.raises(ImportazioneNonValida, match="niente da importare"):
        leggi_sorgente([])


def test_la_sorgente_si_chiude_se_la_lettura_fallisce(z, monkeypatch):
    chiusure = []
    originale = zipfile.ZipFile.close
    monkeypatch.setattr(zipfile.ZipFile, "close", lambda self: (chiusure.append(1), originale(self))[1])
    with pytest.raises(ImportazioneNonValida):
        leggi_sorgente(z({"info.txt": "Titolo: x"}))
    assert chiusure


# ---------- zip vero dell'Android (solo se presente: dati privati, si stampano solo forme) ----------

@pytest.mark.skipif(not ZIP_ANDROID, reason="zip dell'Android non presente")
def test_zip_vero_dell_android():
    libro = leggi_sorgente(ZIP_ANDROID[0])
    try:
        loro = importa_come_android(ZIP_ANDROID[0])
        assert len(libro.capitoli) == len(loro.capitoli) == 7
        assert libro.tipo_copertina == "png" and libro.avvisi == []
        assert all(c.testo is not None and c.durata_ms for c in libro.capitoli)
        assert [c.caratteri for c in libro.capitoli] == [c.caratteri for c in loro.capitoli]
    finally:
        libro.chiudi()


# ---------- rinforzi dopo la prova di mutazione ----------

def test_tetto_sul_totale_anche_con_file_non_usati(z, monkeypatch):
    monkeypatch.setattr(modulo, "MAX_BYTE_TOTALI", 100)
    with pytest.raises(ImportazioneNonValida, match="troppo grande"):
        leggi_sorgente(z({"a.mp3": b"x", "extra.bin": b"y" * 200}))


def test_link_simbolici_ignorati_anche_con_link_finti(tmp_path, monkeypatch):
    c = tmp_path / "c"
    (c / "dirlink").mkdir(parents=True)
    (c / "dirlink" / "d.mp3").write_bytes(b"x")
    (c / "a.mp3").write_bytes(b"x")
    (c / "link.mp3").write_bytes(b"x")
    originale = Path.is_symlink
    monkeypatch.setattr(Path, "is_symlink", lambda self: self.name in ("link.mp3", "dirlink") or originale(self))
    assert [x.file_audio for x in leggi(c).capitoli] == ["a.mp3"]


def test_la_sorgente_si_chiude_se_la_lettura_fallisce_davvero(z, monkeypatch):
    aperte = []
    originale = modulo.Sorgente.__init__
    monkeypatch.setattr(modulo.Sorgente, "__init__", lambda self, *a, **k: (originale(self, *a, **k), aperte.append(self))[0])
    with pytest.raises(ImportazioneNonValida):
        leggi_sorgente(z({"info.txt": "Titolo: x"}))
    assert aperte and aperte[0]._chiudere is None  # chiusa


def test_chiudi_chiude_lo_zip(z):
    libro = leggi_sorgente(z({"a.mp3": b"x"}))
    libro.chiudi()
    with pytest.raises(ImportazioneNonValida, match="Non riesco a leggere"):
        libro.sorgente.leggi("a.mp3", 10)
    libro.chiudi()  # due volte: nessun errore
