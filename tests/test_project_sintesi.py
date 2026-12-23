# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Test del passo 4b: capitolo sintetizzato spezzone per spezzone, con gli spezzoni salvati su disco e riusati."""
import hashlib
import wave
import zlib

import numpy as np
import pytest

from engines import (ErroreMotore, Impostazioni, KOKORO_MULTILINGUA, PIPER_PAOLA, PiperEngine, KokoroEngine,
                     SintesiAnnullata, SintesiFallita)
from engines.adattamento import adatta_testo
from engines.capitolo import sintetizza_capitolo_in_wav
from extractors.modelli import Book, Chapter
from motore_finto import FREQUENZA, MotoreFinto, crea_cartella_modello
from project import (Configurazione, ImpostazioneProgettoNonValida, Progetto, StatoNonValido, percorso_capitolo,
                     percorso_spezzone)
from project.sintesi import SUFFISSO_TEMPORANEO, impronta, pulisci_temporanei, sintetizza_capitolo_su_disco
from textprep import prepara_libro

SEGRETO = "FRASE-RISERVATA-DEL-LIBRO"
VOCE = "kokoro_if_sara"


def paragrafo(n):
    return (f"Questo è il paragrafo numero {n}, e racconta una sera d'autunno in cui la città dormiva già. "
            f"Lui camminava lungo il fiume pensando a ciò che era accaduto molti anni prima.")


def libro_preparato(n_paragrafi=5):
    testo = "\n\n".join(paragrafo(i) for i in range(n_paragrafi))
    capitoli = [Chapter("Il vecchio", f"Il vecchio\n\n{testo}", 1, "epub:a.xhtml"),
                Chapter("Il fiume", f"{paragrafo(9)}\n\n{paragrafo(10)}", 2, "epub:b.xhtml"),
                Chapter("Copertina", "Immagine", 3, "epub:c.xhtml", tipo="copertina")]
    return prepara_libro(Book("Libro di prova", "Autrice", "it", capitoli=capitoli))


class MotoreSuono(MotoreFinto):
    """Come il motore finto, ma ogni testo ha il suo suono: così il confronto vale anche per l'ordine."""

    def _sintetizza(self, testo, voce):
        audio = super()._sintetizza(testo, voce)
        if len(audio.campioni) == 0:
            return audio
        f = 150 + zlib.crc32(testo.encode()) % 400
        t = np.arange(len(audio.campioni)) / FREQUENZA
        return type(audio)((0.3 * np.sin(2 * np.pi * f * t)).astype(np.float32), FREQUENZA)


@pytest.fixture
def cartella_motore(tmp_path):
    return crea_cartella_modello(tmp_path / "modello")


@pytest.fixture
def motore(cartella_motore):
    m = MotoreSuono(cartella_motore)
    m.carica()
    yield m
    m.chiudi()


@pytest.fixture
def progetto(tmp_path):
    p = Progetto.crea(tmp_path / "p", libro_preparato(), Configurazione(VOCE))
    yield p
    p.chiudi()


def nuovo_motore(cartella_motore, **kw):
    m = MotoreSuono(cartella_motore, **kw)
    m.carica()
    return m


def annulla_dopo(k):
    """Funzione `annulla` che dice sì quando sta per cominciare lo spezzone numero k (0-based)."""
    stato = {"n": 0}

    def annulla():
        stato["n"] += 1
        return stato["n"] > k
    return annulla


def dati_wav(percorso):
    with wave.open(str(percorso), "rb") as w:
        return w.getframerate(), w.readframes(w.getnframes())


def temporanei(progetto):
    return [p for p in progetto.cartella.rglob("*" + SUFFISSO_TEMPORANEO)]


def file_spezzoni(progetto):
    return sorted((progetto.cartella / "spezzoni").rglob("*.wav"))


# ---------- un capitolo in un colpo solo ----------

def test_stesso_wav_di_sintetizza_capitolo_in_wav(tmp_path, progetto, motore):
    r = sintetizza_capitolo_su_disco(progetto, motore, 1)
    riferimento = tmp_path / "rif.wav"
    capitolo = libro_preparato().capitoli[0]
    sintetizza_capitolo_in_wav(nuovo_motore(motore.cartella_modello), capitolo, riferimento, VOCE)
    assert dati_wav(r.percorso) == dati_wav(riferimento)         # due strade, stesso audio, campione per campione
    assert r.sintetizzati == r.spezzoni and r.riusati == 0 and not r.saltato


def test_capitolo_completato_e_spezzoni_liberati(progetto, motore):
    r = sintetizza_capitolo_su_disco(progetto, motore, 1)
    c = progetto.capitolo(1)
    assert c.stato == "completato" and c.file == percorso_capitolo(1) and c.durata_s == pytest.approx(r.durata_s)
    assert r.percorso == progetto.percorso(percorso_capitolo(1)) and r.percorso.is_file()
    assert file_spezzoni(progetto) == [] and not (progetto.cartella / "spezzoni" / "cap_0001").exists()
    s = progetto.spezzoni(1)
    assert all(x.file is None and x.impronta and x.durata_s is not None and x.lavoro_s is not None for x in s)
    assert progetto.verifica_coerenza() == []                    # liberare non è «file sparito»
    assert temporanei(progetto) == []


def test_durata_del_capitolo_e_somma_di_spezzoni_e_pause(progetto, motore):
    r = sintetizza_capitolo_su_disco(progetto, motore, 1)
    s = progetto.spezzoni(1)
    atteso = sum(x.durata_s for x in s) + sum(x.pausa_dopo_s for x in s)
    assert r.durata_s == pytest.approx(atteso, abs=len(s) / FREQUENZA)
    frequenza, dati = dati_wav(r.percorso)
    assert frequenza == FREQUENZA and len(dati) // 2 / frequenza == pytest.approx(r.durata_s, abs=1e-6)


def test_capitolo_gia_completato_si_salta(progetto, motore, cartella_motore):
    sintetizza_capitolo_su_disco(progetto, motore, 1)
    secondo = nuovo_motore(cartella_motore)
    r = sintetizza_capitolo_su_disco(progetto, secondo, 1)
    assert r.saltato and r.sintetizzati == 0 and secondo.chiamate == []


def test_capitolo_completato_con_file_sparito_si_rifa(progetto, motore, cartella_motore):
    sintetizza_capitolo_su_disco(progetto, motore, 1)
    progetto.percorso(percorso_capitolo(1)).unlink()
    secondo = nuovo_motore(cartella_motore)
    r = sintetizza_capitolo_su_disco(progetto, secondo, 1)
    assert not r.saltato and r.sintetizzati == r.spezzoni and r.percorso.is_file()  # gli spezzoni erano stati liberati


def test_avanzamento(progetto, motore):
    visti = []
    sintetizza_capitolo_su_disco(progetto, motore, 1, avanzamento=visti.append)
    n = progetto.capitolo(1).spezzoni_totali
    assert [a.fatti for a in visti] == list(range(1, n + 1)) and all(a.totale == n for a in visti)
    assert all(b.secondi_audio >= a.secondi_audio for a, b in zip(visti, visti[1:])) and visti[-1].secondi_audio > 0


# ---------- annullamento e ripresa a metà capitolo ----------

def test_annullo_a_meta_e_riprendo_senza_rifare(tmp_path, progetto, cartella_motore):
    primo = nuovo_motore(cartella_motore)
    with pytest.raises(SintesiAnnullata):
        sintetizza_capitolo_su_disco(progetto, primo, 1, annulla=annulla_dopo(3))
    assert len(primo.chiamate) == 3 and progetto.capitolo(1).stato == "in_corso"
    assert len(file_spezzoni(progetto)) == 3 and temporanei(progetto) == []     # il fatto resta, niente a metà
    prima = [progetto.spezzoni(1)[i].durata_s for i in range(3)]

    secondo = nuovo_motore(cartella_motore)                                      # «riapro l'app»: motore nuovo
    r = sintetizza_capitolo_su_disco(progetto, secondo, 1)
    n = progetto.capitolo(1).spezzoni_totali
    assert r.riusati == 3 and r.sintetizzati == n - 3 and len(secondo.chiamate) == n - 3
    assert [progetto.spezzoni(1)[i].durata_s for i in range(3)] == prima

    intero = Progetto.crea(tmp_path / "intero", libro_preparato(), Configurazione(VOCE))
    try:
        ref = sintetizza_capitolo_su_disco(intero, nuovo_motore(cartella_motore), 1)
    finally:
        intero.chiudi()
    assert dati_wav(r.percorso) == dati_wav(ref.percorso)                        # col motore finto, identico a un colpo solo


def test_ripresa_riparte_dal_punto_giusto_anche_con_riuso_nell_avanzamento(progetto, cartella_motore):
    with pytest.raises(SintesiAnnullata):
        sintetizza_capitolo_su_disco(progetto, nuovo_motore(cartella_motore), 1, annulla=annulla_dopo(2))
    visti = []
    sintetizza_capitolo_su_disco(progetto, nuovo_motore(cartella_motore), 1, avanzamento=visti.append)
    assert visti[0].fatti == 1 and visti[1].fatti == 2 and visti[-1].fatti == visti[-1].totale
    assert visti[0].secondi_audio > 0                                           # gli spezzoni riusati contano


def test_annullo_prima_di_cominciare(progetto, motore):
    with pytest.raises(SintesiAnnullata):
        sintetizza_capitolo_su_disco(progetto, motore, 1, annulla=lambda: True)
    assert motore.chiamate == [] and progetto.capitolo(1).stato == "da_fare" and temporanei(progetto) == []


def test_annullo_e_azzero_non_lascia_niente(progetto, motore):
    with pytest.raises(SintesiAnnullata):
        sintetizza_capitolo_su_disco(progetto, motore, 1, annulla=annulla_dopo(2))
    progetto.azzera_capitolo(1)
    assert file_spezzoni(progetto) == [] and temporanei(progetto) == [] and progetto.capitolo(1).stato == "da_fare"


# ---------- quando l'audio salvato non vale più ----------

def test_parametri_diversi_rifanno_tutto(progetto, cartella_motore, monkeypatch):
    with pytest.raises(SintesiAnnullata):
        sintetizza_capitolo_su_disco(progetto, nuovo_motore(cartella_motore), 1, annulla=annulla_dopo(3))
    monkeypatch.setattr(MotoreSuono, "PARAMETRI_AUDIO", {"noise_scale": 0.9})
    m = nuovo_motore(cartella_motore)
    r = sintetizza_capitolo_su_disco(progetto, m, 1)
    assert r.riusati == 0 and r.sintetizzati == r.spezzoni                       # mai audio fatto con altri parametri


def test_testo_cambiato_rifa_solo_quello(progetto, cartella_motore):
    with pytest.raises(SintesiAnnullata):
        sintetizza_capitolo_su_disco(progetto, nuovo_motore(cartella_motore), 1, annulla=annulla_dopo(4))
    progetto._con.execute("UPDATE spezzone SET testo = 'Un altro testo del tutto diverso.' WHERE capitolo = 1 AND indice = 2")
    m = nuovo_motore(cartella_motore)
    r = sintetizza_capitolo_su_disco(progetto, m, 1)
    assert r.riusati == 3 and r.sintetizzati == r.spezzoni - 3
    assert any("Un altro testo" in t for t, _ in m.chiamate)


def test_se_la_risintesi_fallisce_non_resta_audio_vecchio_registrato(progetto, cartella_motore):
    with pytest.raises(SintesiAnnullata):
        sintetizza_capitolo_su_disco(progetto, nuovo_motore(cartella_motore), 1, annulla=annulla_dopo(3))
    progetto._con.execute("UPDATE spezzone SET testo = 'Testo nuovo che il motore non riesce a dire.' WHERE capitolo = 1 AND indice = 1")
    rotto = nuovo_motore(cartella_motore, fallisci_su={adatta_testo("Testo nuovo che il motore non riesce a dire.", "kokoro")})
    with pytest.raises(SintesiFallita):
        sintetizza_capitolo_su_disco(progetto, rotto, 1)
    s = progetto.spezzoni(1)
    assert s[0].file and s[1].file is None and s[1].impronta is None      # l'audio del vecchio testo non resta registrato
    assert not progetto.percorso(percorso_spezzone(1, 1)).exists()


def test_file_sparito_o_troncato_si_rifa(progetto, cartella_motore):
    with pytest.raises(SintesiAnnullata):
        sintetizza_capitolo_su_disco(progetto, nuovo_motore(cartella_motore), 1, annulla=annulla_dopo(4))
    progetto.percorso(percorso_spezzone(1, 0)).unlink()                         # sparito
    progetto.percorso(percorso_spezzone(1, 1)).write_bytes(b"RIFF non e un wav")  # illeggibile
    f = progetto.percorso(percorso_spezzone(1, 2))
    f.write_bytes(f.read_bytes()[:-400])                                          # troncato: durata diversa dal database
    m = nuovo_motore(cartella_motore)
    r = sintetizza_capitolo_su_disco(progetto, m, 1)
    assert r.riusati == 1 and r.sintetizzati == r.spezzoni - 1 and r.percorso.is_file()


def test_file_non_registrato_dopo_un_crash_viene_sostituito(tmp_path, progetto, motore, cartella_motore):
    f = progetto.percorso(percorso_spezzone(1, 0))                                # rinominato ma mai registrato
    f.parent.mkdir(parents=True)
    f.write_bytes(b"avanzo di un crash")
    r = sintetizza_capitolo_su_disco(progetto, motore, 1)
    intero = Progetto.crea(tmp_path / "intero", libro_preparato(), Configurazione(VOCE))
    try:
        ref = sintetizza_capitolo_su_disco(intero, nuovo_motore(cartella_motore), 1)
    finally:
        intero.chiudi()
    assert dati_wav(r.percorso) == dati_wav(ref.percorso)


def test_temporanei_di_un_crash_si_cancellano(progetto, motore):
    cartella = progetto.percorso("spezzoni/cap_0001")
    cartella.mkdir(parents=True)
    (cartella / ("000003.wav" + SUFFISSO_TEMPORANEO)).write_bytes(b"mezzo file")
    progetto.percorso("capitoli").mkdir(exist_ok=True)
    progetto.percorso(percorso_capitolo(1) + SUFFISSO_TEMPORANEO).write_bytes(b"mezzo file")
    (cartella.parent / "cap_0002").mkdir(exist_ok=True)
    (cartella.parent / "cap_0002" / ("000001.wav" + SUFFISSO_TEMPORANEO)).write_bytes(b"di un altro capitolo")
    assert pulisci_temporanei(progetto, 1) == 2
    assert len(temporanei(progetto)) == 1                                        # quello dell'altro capitolo non si tocca
    sintetizza_capitolo_su_disco(progetto, motore, 1)
    assert len(temporanei(progetto)) == 1


# ---------- errori ----------

def test_spezzone_che_fallisce_ferma_tutto_senza_testo_e_si_ritenta(progetto, cartella_motore):
    testi = [s.testo for s in progetto.spezzoni(1)]
    cattivo = adatta_testo(testi[3], "kokoro")
    rotto = nuovo_motore(cartella_motore, fallisci_su={cattivo})
    with pytest.raises(SintesiFallita) as e:
        sintetizza_capitolo_su_disco(progetto, rotto, 1)
    c = progetto.capitolo(1)
    assert c.stato == "errore" and "spezzone 4" in c.errore and testi[3][:30] not in c.errore + str(e.value)
    assert len(rotto.chiamate) == 4 and len(file_spezzoni(progetto)) == 3 and temporanei(progetto) == []
    assert c.file is None and not progetto.percorso(percorso_capitolo(1)).exists()   # nessun capitolo a metà
    sano = nuovo_motore(cartella_motore)
    r = sintetizza_capitolo_su_disco(progetto, sano, 1)
    assert r.riusati == 3 and progetto.capitolo(1).stato == "completato" and progetto.capitolo(1).errore == ""


def test_errore_imprevisto_si_registra_con_il_tipo(progetto, motore, monkeypatch):
    def rotto(*a, **k):
        raise PermissionError(f"non posso scrivere {SEGRETO}")
    monkeypatch.setattr("project.sintesi._scrivi_wav", rotto)
    with pytest.raises(PermissionError):
        sintetizza_capitolo_su_disco(progetto, motore, 1)
    c = progetto.capitolo(1)
    assert c.stato == "errore" and "PermissionError" in c.errore and SEGRETO not in c.errore


def test_audio_vuoto_per_sola_punteggiatura_e_lecito(progetto, cartella_motore):
    progetto._con.execute("UPDATE spezzone SET testo = '…' WHERE capitolo = 2 AND indice = 1")
    m = nuovo_motore(cartella_motore, vuoto_su={"…"})
    r = sintetizza_capitolo_su_disco(progetto, m, 2)
    assert progetto.capitolo(2).stato == "completato" and r.percorso.is_file()
    assert next(s for s in progetto.spezzoni(2) if s.indice == 1).durata_s == 0.0


def test_motore_sbagliato_o_non_caricato(progetto, tmp_path, cartella_motore):
    class Piper(MotoreSuono):
        MODELLO = PIPER_PAOLA
    piper = Piper(crea_cartella_modello(tmp_path / "pp", PIPER_PAOLA))
    piper.carica()
    with pytest.raises(ImpostazioneProgettoNonValida, match="motore"):
        sintetizza_capitolo_su_disco(progetto, piper, 1)
    spento = MotoreSuono(cartella_motore)
    with pytest.raises(ErroreMotore, match="non è caricato"):
        sintetizza_capitolo_su_disco(progetto, spento, 1)
    assert progetto.capitolo(1).stato == "da_fare" and temporanei(progetto) == []


def test_capitolo_escluso_e_sconosciuto(progetto, motore):
    with pytest.raises(StatoNonValido, match="escluso"):
        sintetizza_capitolo_su_disco(progetto, motore, 3)
    with pytest.raises(Exception, match="non esiste"):
        sintetizza_capitolo_su_disco(progetto, motore, 99)


# ---------- impronta ----------

def test_impronta_dipende_da_tutto_cio_che_cambia_l_audio(motore, tmp_path, monkeypatch):
    base = impronta(motore, VOCE, "Ciao a tutti.")
    assert base == impronta(motore, VOCE, "Ciao a tutti.") and len(base) == 64
    assert base != impronta(motore, VOCE, "Ciao a tutti!")
    assert base != impronta(motore, "kokoro_im_nicola", "Ciao a tutti.")
    monkeypatch.setattr(MotoreSuono, "PARAMETRI_AUDIO", {"x": 1})
    assert base != impronta(motore, VOCE, "Ciao a tutti.")
    monkeypatch.undo()

    class Altro(MotoreSuono):
        MODELLO = PIPER_PAOLA
    assert base != impronta(Altro(crea_cartella_modello(tmp_path / "x", PIPER_PAOLA)), VOCE, "Ciao a tutti.")
    # i thread non cambiano l'audio: non entrano nell'impronta
    assert base == impronta(MotoreSuono(motore.cartella_modello, Impostazioni(thread=1)), VOCE, "Ciao a tutti.")


def test_i_motori_veri_dichiarano_i_parametri_dell_audio():
    from engines import PIPER_THORSTEN
    assert PiperEngine.PARAMETRI_AUDIO == {"noise_scale": 0.2, "noise_scale_w": 0.2, "length_scale": 1.08, "speed": 1.0}
    assert PiperEngine(".", modello=PIPER_THORSTEN).PARAMETRI_AUDIO["noise_scale_w"] == 0.333
    assert KokoroEngine.PARAMETRI_AUDIO == {"lang": "it", "speed": 1.0}


# ---------- con il modello vero ----------

@pytest.mark.modelli
def test_ripresa_con_piper_vero(tmp_path, cartella_piper):
    libro = libro_preparato(4)
    with Progetto.crea(tmp_path / "p", libro, Configurazione("piper_paola")) as p:
        with PiperEngine(cartella_piper) as primo:
            with pytest.raises(SintesiAnnullata):
                sintetizza_capitolo_su_disco(p, primo, 2, annulla=annulla_dopo(2))
        fatti = [s.durata_s for s in p.spezzoni(2)[:2]]
        assert all(d and d > 0 for d in fatti) and len(file_spezzoni(p)) == 2
        with PiperEngine(cartella_piper) as secondo:
            r = sintetizza_capitolo_su_disco(p, secondo, 2)
        assert r.riusati == 2 and r.sintetizzati == p.capitolo(2).spezzoni_totali - 2
        assert [s.durata_s for s in p.spezzoni(2)[:2]] == fatti
        s = p.spezzoni(2)
        assert r.durata_s == pytest.approx(sum(x.durata_s for x in s) + sum(x.pausa_dopo_s for x in s), abs=0.01)
        assert p.capitolo(2).stato == "completato" and file_spezzoni(p) == [] and temporanei(p) == []
