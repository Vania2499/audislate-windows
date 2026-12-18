# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Test del passo 6b: esportazione in zip, cartella e M4B nel formato dell'app Android (senza FFmpeg: i file compressi sono finti)."""
import glob
import json
import re
import shutil
import struct
import zipfile
from pathlib import Path

import pytest

from messaggi import t

import project.condivisione as modulo
from android_importer import importa_come_android
from extractors.modelli import Book, Chapter
from audio.copertina import valida_copertina
from project import (CompressioneObsoleta, Configurazione, EsportazioneAnnullata, EsportazioneIncompleta, EsportazioneNonValida,
                     ImpostazioneProgettoNonValida, Progetto, esporta_cartella, esporta_m4b, esporta_zip, nome_zip,
                     percorso_capitolo, percorso_spezzone, leggi_testo_capitolo)
from project.compressione import FILE_COPERTINA_RIDOTTA, nome_file_capitolo
from project.condivisione import _unita_utf16
from textprep import prepara_libro
from textprep.modelli import Opzioni

SEGRETO = "FRASE-RISERVATA-DEL-LIBRO"
PAR1 = "Era una sera d'autunno e la città dormiva già. Lui camminava lungo il fiume."
PAR2 = "Pensava a ciò che era accaduto molti anni prima, e non riusciva a prendere sonno."
LUNGO = " ".join(f"Questa è la frase numero {i}, abbastanza lunga da dover essere spezzata dal limite." for i in range(1, 6))
DURATE_S = {1: 125.4, 2: 61.0, 4: 3725.0}  # il capitolo 4 supera l'ora: prova «1h 2m»
ZIP_ANDROID = glob.glob(str(Path(__file__).parent / "dati_privati" / "DOC-*.zip"))


def libro(titolo=f"Libro {SEGRETO}", autore="Autrice"):
    capitoli = [
        Chapter("Copertina", "Immagine", 0, "epub:c.xhtml", tipo="copertina"),
        Chapter("Il vecchio", f"Il vecchio\n\n{PAR1}\n\n{PAR2}", 1, "epub:a.xhtml"),
        Chapter("Perché è così", f"{LUNGO}\n\n{PAR1}", 2, "epub:b.xhtml"),
        Chapter("Vuoto", "", 3, "epub:v.xhtml"),
        Chapter("La fine", PAR1, 4, "epub:f.xhtml"),
    ]
    return prepara_libro(Book(titolo, autore, "it", capitoli=capitoli), Opzioni(limite_spezzone=60))


def jpeg_finto(larghezza=387, altezza=599):
    """Un JPEG che supera i controlli senza decodifica (intestazione con dimensioni e marcatore di fine)."""
    sof = b"\xff\xc0" + struct.pack(">HBHHB", 11, 8, altezza, larghezza, 1) + b"\x01\x11\x00"
    return b"\xff\xd8\xff\xe0\x00\x04ab" + sof + b"\xff\xda\x00\x02" + b"\x00" * 10 + b"\xff\xd9"


def png_finto(larghezza=553, altezza=872):
    return (b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">II", larghezza, altezza) + b"\x08\x06\x00\x00\x00"
            + b"\x00" * 4 + bytes.fromhex("0000000049454e44ae426082"))


def completa(p, ordine):
    for s in p.spezzoni(ordine):
        rel = percorso_spezzone(ordine, s.indice)
        f = p.percorso(rel)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b"RIFF")
        p.segna_spezzone(ordine, s.indice, rel, 0.5, "aa", 0.1)
    wav = p.percorso(percorso_capitolo(ordine))
    wav.parent.mkdir(parents=True, exist_ok=True)
    wav.write_bytes(b"RIFF")
    p.completa_capitolo(ordine, percorso_capitolo(ordine), DURATE_S[ordine])


def comprimi(p, ordine, formato="m4a"):
    """Registra un file compresso finto (il contenuto riconoscibile serve a vedere che arrivi dove deve)."""
    rel = f"audio/{nome_file_capitolo(ordine, p.capitolo(ordine).titolo, '.' + formato)}"
    f = p.percorso(rel)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(f"AUDIO-{formato}-{ordine}".encode() * 100)
    p.segna_compresso(ordine, formato, rel, bitrate_kbps=64, byte=f.stat().st_size, durata_s=DURATE_S[ordine], impronta=f"i{ordine}")
    return rel


def costruisci(tmp_path, nome="p", copertina=None, formati=("m4a",), ordini=(1, 2, 4), **kw):
    p = Progetto.crea(tmp_path / nome, libro(**kw), Configurazione("kokoro_if_sara"), copertina=copertina)
    for o in ordini:
        completa(p, o)
        for f in formati:
            comprimi(p, o, f)
    return p


@pytest.fixture
def progetto(tmp_path):
    p = costruisci(tmp_path)
    yield p
    p.chiudi()


def leggi_zip(percorso):
    z = zipfile.ZipFile(percorso)
    return {v.filename: z.read(v) for v in z.infolist()}


def metadata(percorso):
    return json.loads(leggi_zip(percorso)["metadata.json"].decode("utf-8"))


# ---------- lo zip ----------

def test_zip_ha_tutte_le_voci_alla_radice_con_i_nomi_di_android(progetto, tmp_path):
    e = esporta_zip(progetto, tmp_path / "out.zip")
    z = zipfile.ZipFile(e.percorso)
    nomi = [v.filename for v in z.infolist()]
    assert nomi[:2] == ["info.txt", "metadata.json"]  # come l'Android: prima info e metadata
    assert sorted(nomi[2:]) == ["01_Il_vecchio.m4a", "01_Il_vecchio.txt", "02_Perch____cos_.m4a", "02_Perch____cos_.txt",
                                "03_La_fine.m4a", "03_La_fine.txt", "cover.jpg"]  # senza copertina: la predefinita
    assert all("/" not in n and "\\" not in n and n.isascii() for n in nomi) and not any(v.is_dir() for v in z.infolist())
    assert {v.compress_type for v in z.infolist()} == {zipfile.ZIP_DEFLATED} and z.testzip() is None
    assert e.capitoli == 3 and e.saltati == [] and e.avvisi == [] and e.byte == e.percorso.stat().st_size
    assert abs(e.durata_s - sum(DURATE_S.values())) < 0.01


def test_audio_dello_zip_e_quello_registrato_nel_progetto(progetto, tmp_path):
    contenuto = leggi_zip(esporta_zip(progetto, tmp_path / "out.zip").percorso)
    for ordine, nome in ((1, "01_Il_vecchio.m4a"), (2, "02_Perch____cos_.m4a"), (4, "03_La_fine.m4a")):
        assert contenuto[nome] == progetto.percorso(progetto.compresso(ordine, "m4a").file).read_bytes()


def test_metadata_json_campi_e_coerenza(progetto, tmp_path):
    zip_ = esporta_zip(progetto, tmp_path / "out.zip").percorso
    contenuto = leggi_zip(zip_)
    grezzo = contenuto["metadata.json"]
    m = json.loads(grezzo.decode("utf-8"))
    assert list(m) == ["version", "id", "title", "author", "language", "totalDurationMs", "chapters"]
    assert m["version"] == 1 and m["id"] == progetto.libro().id_condivisione and m["title"] == f"Libro {SEGRETO}"
    assert (m["author"], m["language"]) == ("Autrice", "it")
    assert grezzo.startswith(b'{\n  "version": 1') and grezzo[:3] != b"\xef\xbb\xbf"  # rientro 2, UTF-8 senza BOM
    assert [c["chapterIndex"] for c in m["chapters"]] == [0, 1, 2]
    assert [c["title"] for c in m["chapters"]] == ["Il vecchio", "Perché è così", "La fine"]
    for c in m["chapters"]:
        assert list(c) == ["chapterIndex", "title", "audioFile", "textFile", "durationMs", "characterCount"]
        assert c["audioFile"] in contenuto and c["textFile"] in contenuto
        assert isinstance(c["durationMs"], int) and isinstance(c["characterCount"], int)
        assert c["characterCount"] == _unita_utf16(contenuto[c["textFile"]].decode("utf-8"))
    assert [c["durationMs"] for c in m["chapters"]] == [125400, 61000, 3725000]
    assert m["totalDurationMs"] == sum(c["durationMs"] for c in m["chapters"])


def test_numerazione_per_posizione_anche_con_capitoli_esclusi(progetto, tmp_path):
    # nel progetto i file sono 02_, 03_ e 05_ (ordine + 1); nello zip 01_, 02_, 03_ (posizione tra i capitoli esportati)
    assert sorted(Path(progetto.compresso(o, "m4a").file).name[:2] for o in (1, 2, 4)) == ["02", "03", "05"]
    m = metadata(esporta_zip(progetto, tmp_path / "out.zip").percorso)
    assert [c["audioFile"][:2] for c in m["chapters"]] == ["01", "02", "03"]


def test_testo_ricostruito_dagli_spezzoni_senza_il_titolo(progetto, tmp_path):
    pb = libro()
    attesi = {c.ordine: "\n\n".join(c.paragrafi) for c in pb.capitoli if c.letto and c.spezzoni}
    assert len([s for s in progetto.spezzoni(2) if s.ruolo == "testo"]) > 2  # il paragrafo lungo è davvero spezzato
    for ordine in (1, 2, 4):
        assert leggi_testo_capitolo(progetto, ordine) == attesi[ordine]
    contenuto = leggi_zip(esporta_zip(progetto, tmp_path / "out.zip").percorso)
    assert contenuto["02_Perch____cos_.txt"].decode("utf-8") == attesi[2] and "\r" not in attesi[2]
    assert contenuto["01_Il_vecchio.txt"][:3] != b"\xef\xbb\xbf"


def test_caratteri_contati_in_unita_utf16_come_kotlin():
    assert _unita_utf16("abc") == 3 and _unita_utf16("à") == 1 and _unita_utf16("a😀") == 3 and _unita_utf16("") == 0


def test_info_txt_come_quello_di_android(progetto, tmp_path):
    righe = leggi_zip(esporta_zip(progetto, tmp_path / "out.zip", ora=lambda: 1_700_000_000).percorso)["info.txt"].decode("utf-8").splitlines()
    assert righe[0] == f"Titolo: Libro {SEGRETO}" and righe[1] == "Autore: Autrice" and righe[2] == "Lingua: it"
    assert righe[3] == "Capitoli: 3" and righe[4] == "Durata totale: 1h 5m"  # 3911,4 s
    assert righe[5].startswith("Generato con: ") and re.fullmatch(r"Data esportazione: \d{4}-\d\d-\d\d \d\d:\d\d", righe[6])
    assert righe[7] == "" and righe[8] == "Elenco capitoli:"
    assert righe[9:] == ["1. Il vecchio (2m 5s)", "2. Perché è così (1m 1s)", "3. La fine (62m 5s)"]


def test_titolo_con_a_capo_non_rompe_info_txt(tmp_path):
    p = costruisci(tmp_path, titolo="Primo\nSecondo\tTerzo", autore="Un\nautore")
    z = esporta_zip(p, tmp_path / "out.zip").percorso
    libro_android = importa_come_android(z)
    assert libro_android.titolo == "Primo Secondo Terzo" and libro_android.autore == "Un autore"
    assert metadata(z)["title"] == "Primo Secondo Terzo"
    p.chiudi()


# ---------- l'importatore di Android (copia delle regole lette nel codice) ----------

def test_la_copia_dell_importatore_android_legge_lo_zip_del_pc(progetto, tmp_path):
    m = importa_come_android(esporta_zip(progetto, tmp_path / "out.zip").percorso)
    assert (m.titolo, m.autore, m.lingua, m.id) == (f"Libro {SEGRETO}", "Autrice", "it", progetto.libro().id_condivisione)
    assert [c.titolo for c in m.capitoli] == ["Il vecchio", "Perché è così", "La fine"]
    assert [c.durata_ms for c in m.capitoli] == [125400, 61000, 3725000]  # dichiarate: l'Android non deve leggerle dal file
    assert all(c.testo and c.caratteri > 0 for c in m.capitoli) and m.copertina == "cover.jpg"  # la predefinita


def test_senza_metadata_json_l_importatore_android_ripiega_sui_nomi_dei_file(progetto, tmp_path):
    z = esporta_zip(progetto, tmp_path / "out.zip").percorso
    senza = tmp_path / "senza.zip"
    with zipfile.ZipFile(z) as src, zipfile.ZipFile(senza, "w") as dst:
        for v in src.infolist():
            if v.filename != "metadata.json":
                dst.writestr(v.filename, src.read(v))
    m = importa_come_android(senza)
    assert m.titolo == f"Libro {SEGRETO}" and m.autore == "Autrice"  # da info.txt
    assert [c.titolo for c in m.capitoli] == ["Il vecchio", "Perch    cos", "La fine"]  # dal nome del file, come fa l'Android
    assert len(m.capitoli) == 3 and [c.audio[:2] for c in m.capitoli] == ["01", "02", "03"]
    assert all(c.testo for c in m.capitoli)  # il testo si ritrova dal nome


@pytest.mark.skipif(not ZIP_ANDROID, reason="manca lo zip esportato dall'app Android in tests/dati_privati")
def test_stessa_struttura_dello_zip_vero_esportato_da_android(progetto, tmp_path):
    vero, nostro = ZIP_ANDROID[0], esporta_zip(progetto, tmp_path / "out.zip").percorso
    zv, zn = zipfile.ZipFile(vero), zipfile.ZipFile(nostro)
    mv, mn = metadata(vero), metadata(nostro)
    assert list(mv) == list(mn)  # stesse chiavi, stesso ordine
    assert list(mv["chapters"][0]) == list(mn["chapters"][0]) and mv["version"] == mn["version"] == 1
    assert {type(mv[k]) for k in ("id", "totalDurationMs")} == {type(mn[k]) for k in ("id", "totalDurationMs")}
    assert {type(v) for c in mv["chapters"] for v in c.values()} == {type(v) for c in mn["chapters"] for v in c.values()}
    modello = re.compile(r"^\d{2,}_[A-Za-z0-9_-]{1,35}\.(m4a|txt)$")
    fissi = {"info.txt", "metadata.json", "cover.jpg", "cover.png"}
    for z in (zv, zn):
        assert not any(v.is_dir() or "/" in v.filename for v in z.infolist())
        assert all(modello.match(v.filename) for v in z.infolist() if v.filename not in fissi)
        assert {v.compress_type for v in z.infolist()} == {zipfile.ZIP_DEFLATED}
    etichette = lambda z: [r.split(":")[0] for r in z.read("info.txt").decode("utf-8").splitlines()[:7]]
    assert etichette(zv)[:5] == etichette(zn)[:5] and etichette(zv)[5] == etichette(zn)[5]  # Titolo..Generato con
    assert zv.read("info.txt").decode("utf-8").splitlines()[8] == zn.read("info.txt").decode("utf-8").splitlines()[8]  # «Elenco capitoli:»
    assert importa_come_android(vero).capitoli and importa_come_android(nostro).capitoli  # la copia regge anche lo zip vero
    assert re.fullmatch(r"[0-9a-f-]{36}", mv["id"]) and re.fullmatch(r"[0-9a-f-]{36}", mn["id"])


# ---------- capitoli mancanti, file spariti, opzioni ----------

def test_capitolo_non_pronto_ferma_tutto_senza_scrivere_niente(tmp_path):
    p = costruisci(tmp_path, ordini=(1, 4))  # il 2 non è nemmeno completato
    with pytest.raises(EsportazioneIncompleta) as e:
        esporta_zip(p, tmp_path / "out.zip")
    assert e.value.mancanti == [2] and e.value.totale == 3 and "1 capitoli su 3" in str(e.value)
    assert not (tmp_path / "out.zip").exists() and not list(tmp_path.glob("*.parziale"))
    p.chiudi()


def test_capitolo_completato_ma_non_compresso_e_mancante(tmp_path):
    p = costruisci(tmp_path, ordini=(1, 2, 4))
    p.elimina_compresso(2, "m4a")
    with pytest.raises(EsportazioneIncompleta) as e:
        esporta_zip(p, tmp_path / "out.zip")
    assert e.value.mancanti == [2]
    p.chiudi()


def test_solo_pronti_esporta_quelli_disponibili_e_dice_i_saltati(tmp_path):
    p = costruisci(tmp_path, ordini=(1, 4))
    e = esporta_zip(p, tmp_path / "out.zip", solo_pronti=True)
    assert e.capitoli == 2 and e.saltati == [2] and any("1 capitoli non sono pronti" in a for a in e.avvisi)
    m = metadata(e.percorso)
    assert [c["title"] for c in m["chapters"]] == ["Il vecchio", "La fine"] and [c["chapterIndex"] for c in m["chapters"]] == [0, 1]
    p.chiudi()


def test_solo_pronti_ma_nessuno_pronto_e_comunque_un_errore(tmp_path):
    p = costruisci(tmp_path, ordini=())
    with pytest.raises(EsportazioneIncompleta):
        esporta_zip(p, tmp_path / "out.zip", solo_pronti=True)
    p.chiudi()


def test_file_compresso_sparito_e_obsoleto_anche_con_solo_pronti(progetto, tmp_path):
    progetto.percorso(progetto.compresso(2, "m4a").file).unlink()
    for solo in (False, True):
        with pytest.raises(CompressioneObsoleta) as e:
            esporta_zip(progetto, tmp_path / "out.zip", solo_pronti=solo)
        assert [(o.capitolo, o.formato) for o in e.value.obsoleti] == [(2, "m4a")]
    assert not (tmp_path / "out.zip").exists()


def test_nessun_capitolo_letto(tmp_path):
    pb = prepara_libro(Book("Vuoto", "A", "it", capitoli=[Chapter("Copertina", "x", 0, "o", tipo="copertina")]))
    p = Progetto.crea(tmp_path / "v", pb, Configurazione("kokoro_if_sara"))
    with pytest.raises(EsportazioneNonValida, match="Non ci sono capitoli letti"):
        esporta_zip(p, tmp_path / "out.zip")
    p.chiudi()


def test_opus_ha_estensione_giusta_e_avviso(tmp_path):
    p = costruisci(tmp_path, formati=("opus",))
    e = esporta_zip(p, tmp_path / "out.zip", formato="opus")
    assert t("exp_avviso_opus") in e.avvisi
    m = metadata(e.percorso)
    assert [c["audioFile"] for c in m["chapters"]] == ["01_Il_vecchio.opus", "02_Perch____cos_.opus", "03_La_fine.opus"]
    p.chiudi()


def test_esporta_il_formato_scelto_non_l_altro(tmp_path):
    p = costruisci(tmp_path, formati=("m4a", "opus"))
    assert all(c["audioFile"].endswith(".m4a") for c in metadata(esporta_zip(p, tmp_path / "a.zip").percorso)["chapters"])
    assert all(c["audioFile"].endswith(".opus") for c in metadata(esporta_zip(p, tmp_path / "b.zip", formato="opus").percorso)["chapters"])
    p.chiudi()


def test_formato_non_valido(progetto, tmp_path):
    with pytest.raises(ImpostazioneProgettoNonValida):
        esporta_zip(progetto, tmp_path / "out.zip", formato="mp3")
    assert not (tmp_path / "out.zip").exists()


def test_libro_importato_senza_capitoli_audio_non_si_esporta(progetto, tmp_path):
    # i test del giro completo importa -> riesporta stanno in test_project_riesportazione.py
    progetto._con.execute("UPDATE libro SET origine = 'importato'")
    with pytest.raises(EsportazioneNonValida, match="niente da esportare"):
        esporta_zip(progetto, tmp_path / "out.zip")
    assert not (tmp_path / "out.zip").exists()


# ---------- scrittura sicura ----------

def test_un_errore_a_meta_non_tocca_il_file_esistente_e_non_lascia_avanzi(progetto, tmp_path):
    destinazione = tmp_path / "out.zip"
    destinazione.write_bytes(b"VECCHIO")

    def guasto(fatti, totale):
        if fatti == 2:
            raise RuntimeError("guasto di prova")

    with pytest.raises(RuntimeError):
        esporta_zip(progetto, destinazione, avanzamento=guasto)
    assert destinazione.read_bytes() == b"VECCHIO" and not list(tmp_path.glob("*.parziale"))


def test_un_file_esistente_si_sostituisce_solo_a_cose_fatte(progetto, tmp_path):
    destinazione = tmp_path / "out.zip"
    destinazione.write_bytes(b"VECCHIO")
    esporta_zip(progetto, destinazione)
    assert zipfile.is_zipfile(destinazione) and not list(tmp_path.glob("*.parziale"))


def test_annullamento_non_crea_niente(progetto, tmp_path):
    destinazione = tmp_path / "out.zip"
    with pytest.raises(EsportazioneAnnullata):
        esporta_zip(progetto, destinazione, annulla=lambda: True)
    assert not destinazione.exists() and not list(tmp_path.glob("*.parziale"))
    with pytest.raises(EsportazioneAnnullata):
        esporta_cartella(progetto, tmp_path / "cartella", annulla=lambda: True)
    assert not (tmp_path / "cartella").exists() and not list(tmp_path.glob("*.parziale"))


def test_avanzamento_dopo_ogni_capitolo(progetto, tmp_path):
    visti = []
    esporta_zip(progetto, tmp_path / "out.zip", avanzamento=lambda f, t: visti.append((f, t)))
    assert visti == [(1, 3), (2, 3), (3, 3)]


def test_spazio_insufficiente_errore_chiaro_prima_di_scrivere(progetto, tmp_path, monkeypatch):
    monkeypatch.setattr(modulo.shutil, "disk_usage", lambda p: shutil._ntuple_diskusage(100, 99, 1))
    with pytest.raises(EsportazioneNonValida, match="Spazio insufficiente"):
        esporta_zip(progetto, tmp_path / "out.zip")
    assert not (tmp_path / "out.zip").exists() and not list(tmp_path.glob("*.parziale"))


def test_destinazione_non_scrivibile_errore_chiaro_senza_percorsi(progetto, tmp_path):
    destinazione = tmp_path / "out.zip"
    destinazione.mkdir()  # al posto del file c'è una cartella: la rinomina non può riuscire
    with pytest.raises(EsportazioneNonValida) as e:
        esporta_zip(progetto, destinazione)
    assert str(tmp_path) not in str(e.value) and "out.zip" not in str(e.value)
    assert not list(tmp_path.glob("*.parziale"))


def test_i_messaggi_non_hanno_testo_del_libro_ne_percorsi(tmp_path):
    p = costruisci(tmp_path, ordini=(1, 4))
    errori = []
    for chiamata in (lambda: esporta_zip(p, tmp_path / "a.zip"), lambda: esporta_zip(p, tmp_path / "a.zip", annulla=lambda: True, solo_pronti=True),
                     lambda: esporta_zip(p, tmp_path / "a.zip", formato="mp3"), lambda: esporta_m4b(p, tmp_path / "a.m4b")):
        with pytest.raises(Exception) as e:
            chiamata()
        errori.append(str(e.value))
    p.percorso(p.compresso(1, "m4a").file).unlink()
    with pytest.raises(CompressioneObsoleta) as e:
        esporta_zip(p, tmp_path / "a.zip", solo_pronti=True)
    errori += [str(e.value)] + [o.motivo for o in e.value.obsoleti]
    assert all(SEGRETO not in m and str(tmp_path) not in m and "Il vecchio" not in m for m in errori), errori
    p.chiudi()


def test_nome_zip_come_android():
    assert nome_zip("I promessi sposi") == "I_promessi_sposi_audiolibro.zip"
    assert nome_zip("") == "audiolibro_audiolibro.zip"
    assert nome_zip("x" * 80) == "x" * 35 + "_audiolibro.zip"
    assert nome_zip("Perché è così?") == "Perch____cos___audiolibro.zip"


# ---------- copertina ----------

def test_copertina_ridotta_jpeg_ha_la_precedenza(tmp_path):
    p = costruisci(tmp_path, copertina=png_finto())
    ridotta = jpeg_finto()
    (p.cartella / FILE_COPERTINA_RIDOTTA).write_bytes(ridotta)
    z = esporta_zip(p, tmp_path / "out.zip").percorso
    assert leggi_zip(z)["cover.jpg"] == ridotta and "cover.png" not in leggi_zip(z)
    assert importa_come_android(z).copertina == "cover.jpg"
    p.chiudi()


def test_senza_ridotta_si_usa_l_originale_con_il_nome_del_suo_tipo(tmp_path):
    p = costruisci(tmp_path, copertina=png_finto(), nome="a")
    z = leggi_zip(esporta_zip(p, tmp_path / "a.zip").percorso)
    assert z["cover.png"] == png_finto() and "cover.jpg" not in z  # un PNG non si spaccia per JPEG
    q = costruisci(tmp_path, copertina=jpeg_finto(), nome="b")
    assert leggi_zip(esporta_zip(q, tmp_path / "b.zip").percorso)["cover.jpg"] == jpeg_finto()
    assert importa_come_android(tmp_path / "a.zip").copertina == "cover.png"  # l'Android cerca anche cover.png
    p.chiudi(); q.chiudi()


def test_senza_copertina_lo_zip_ha_la_predefinita_quadrata(progetto, tmp_path):
    z = leggi_zip(esporta_zip(progetto, tmp_path / "out.zip").percorso)
    assert [n for n in z if n.startswith("cover")] == ["cover.jpg"]
    info = valida_copertina(z["cover.jpg"])
    assert info.tipo == "jpeg" and info.larghezza == info.altezza == 800
    assert importa_come_android(tmp_path / "out.zip").copertina == "cover.jpg"
    assert progetto.copertina() is None  # non diventa la copertina «scelta» del libro


def test_copertina_illeggibile_si_dice_e_l_esportazione_va_avanti(tmp_path):
    p = costruisci(tmp_path, copertina=png_finto())
    p.copertina().write_bytes(b"non e un'immagine")
    e = esporta_zip(p, tmp_path / "out.zip")
    assert any("copertina" in a for a in e.avvisi) and not [n for n in leggi_zip(e.percorso) if n.startswith("cover")]
    p.chiudi()


# ---------- cartella ----------

def test_cartella_ha_gli_stessi_file_dello_zip(progetto, tmp_path):
    z = leggi_zip(esporta_zip(progetto, tmp_path / "out.zip", ora=lambda: 1_700_000_000).percorso)
    e = esporta_cartella(progetto, tmp_path / "libro", ora=lambda: 1_700_000_000)
    assert e.percorso == tmp_path / "libro" and e.capitoli == 3
    assert sorted(f.name for f in e.percorso.iterdir()) == sorted(z)
    for nome, dati in z.items():
        assert (e.percorso / nome).read_bytes() == dati
    assert not list(tmp_path.glob("*.parziale")) and e.byte == sum(len(d) for d in z.values())


def test_cartella_esistente_non_si_tocca(progetto, tmp_path):
    (tmp_path / "libro").mkdir()
    (tmp_path / "libro" / "mio.txt").write_text("importante")
    with pytest.raises(EsportazioneNonValida, match="esiste già"):
        esporta_cartella(progetto, tmp_path / "libro")
    assert [f.name for f in (tmp_path / "libro").iterdir()] == ["mio.txt"]


def test_cartella_con_capitolo_mancante_ferma_tutto(tmp_path):
    p = costruisci(tmp_path, ordini=(1, 4))
    with pytest.raises(EsportazioneIncompleta):
        esporta_cartella(p, tmp_path / "libro")
    assert not (tmp_path / "libro").exists() and not list(tmp_path.glob("*.parziale"))
    p.chiudi()


# ---------- M4B ----------

def crea_m4b_finto(p, dati=b"M4B" * 1000):
    rel = "audio/Libro.m4b"
    f = p.percorso(rel)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(dati)
    p.segna_m4b(rel, bitrate_kbps=64, byte=len(dati), durata_s=3911.4, capitoli=3, impronta="m1")
    return f


def test_m4b_si_copia_uguale_con_il_nome_scelto(progetto, tmp_path):
    sorgente = crea_m4b_finto(progetto)
    for nome in ("libro.m4b", "libro.m4a"):  # il nome è libero: .m4a si apre nel lettore di Windows
        e = esporta_m4b(progetto, tmp_path / "fuori" / nome)
        assert e.percorso.read_bytes() == sorgente.read_bytes() and e.capitoli == 3 and e.durata_s == 3911.4
    assert not list((tmp_path / "fuori").glob("*.parziale"))


def test_m4b_non_creato(progetto, tmp_path):
    with pytest.raises(EsportazioneNonValida, match="non è stato ancora creato"):
        esporta_m4b(progetto, tmp_path / "libro.m4b")


def test_m4b_obsoleto_se_il_file_e_sparito_o_un_capitolo_va_rifatto(progetto, tmp_path):
    sorgente = crea_m4b_finto(progetto)
    progetto.azzera_capitolo(2)  # il libro non è più completo
    with pytest.raises(CompressioneObsoleta) as e:
        esporta_m4b(progetto, tmp_path / "libro.m4b")
    assert [(o.capitolo, o.formato) for o in e.value.obsoleti] == [(None, "m4b")]
    completa(progetto, 2)
    comprimi(progetto, 2)
    sorgente.unlink()
    with pytest.raises(CompressioneObsoleta):
        esporta_m4b(progetto, tmp_path / "libro.m4b")
    assert not (tmp_path / "libro.m4b").exists()


def test_m4b_annullato_non_lascia_niente_e_non_tocca_l_esistente(progetto, tmp_path):
    crea_m4b_finto(progetto, b"X" * (3 * 1024 * 1024))
    destinazione = tmp_path / "libro.m4b"
    destinazione.write_bytes(b"VECCHIO")
    with pytest.raises(EsportazioneAnnullata):
        esporta_m4b(progetto, destinazione, annulla=lambda: True)
    assert destinazione.read_bytes() == b"VECCHIO" and not list(tmp_path.glob("*.parziale"))
