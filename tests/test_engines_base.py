# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Test del passo 3a: errori, catalogo dei modelli e classe base dei motori (con il motore finto, senza modelli)."""
import numpy as np
import pytest

from engines import (Audio, CATALOGO, Impostazioni, ImpostazioneNonValida, KOKORO_MULTILINGUA, ModelloMancante,
                     PIPER_PAOLA, ProviderNonDisponibile, SintesiFallita, trova_modello, trova_voce)
from engines.base import FRASE_ANTEPRIMA, S_PER_CAR_MINIMO
from motore_finto import FREQUENZA, MotoreFinto, crea_cartella_modello

TESTO_LUNGO = "Era una sera d'autunno e la città dormiva già."  # più di 20 lettere


@pytest.fixture
def motore(tmp_path):
    with MotoreFinto(crea_cartella_modello(tmp_path)) as m:
        yield m


# ---------- catalogo ----------

def test_catalogo_ha_kokoro_e_piper_con_le_voci_di_android():
    voci = {v.id: (v.speaker_id, v.genere) for m in CATALOGO for v in m.voci}
    assert voci == {"kokoro_if_sara": (35, "femminile"), "kokoro_im_nicola": (36, "maschile"),
                    "piper_paola": (0, "femminile")}


def test_catalogo_dati_coerenti():
    assert len({m.id for m in CATALOGO}) == len(CATALOGO)
    for m in CATALOGO:
        assert len(m.sha256_archivio) == 64 and m.sha256_archivio == m.sha256_archivio.lower()
        int(m.sha256_archivio, 16)
        assert m.file_modello in m.file_attesi and m.byte_archivio > 0
        base = ("Vania2499/audislate-windows/releases/download/modelli-v1" if m is PIPER_PAOLA
                else "k2-fsa/sherpa-onnx/releases/download/tts-models")
        assert m.url == f"https://github.com/{base}/{m.cartella}.tar.bz2"


def test_catalogo_dimensione_kokoro_come_android_e_sha_di_fase0():
    assert KOKORO_MULTILINGUA.byte_archivio == 349_886_476
    assert KOKORO_MULTILINGUA.sha256_archivio.upper() == (
        "60703707BC05CCD48D60E1EB723F38B07D6E474795A0B6A588D7220400E0F7A4")
    assert PIPER_PAOLA.cartella == "vits-piper-it_IT-paola-medium-v2"  # float32, non l'int8 di Android


def test_trova_modello_e_voce():
    assert trova_modello("piper_paola_medium") is PIPER_PAOLA
    m, v = trova_voce("kokoro_im_nicola")
    assert m is KOKORO_MULTILINGUA and v.nome == "Nicola"
    with pytest.raises(ImpostazioneNonValida, match="sconosciut"):
        trova_modello("boh")
    with pytest.raises(ImpostazioneNonValida, match="sconosciut"):
        trova_voce("boh")


# ---------- impostazioni e audio ----------

def test_impostazioni_valide_e_non_valide():
    assert Impostazioni().provider == "cpu" and Impostazioni().thread is None
    assert Impostazioni(thread=4, provider="directml").thread == 4
    with pytest.raises(ImpostazioneNonValida, match="thread"):
        Impostazioni(thread=0)
    with pytest.raises(ImpostazioneNonValida, match="Provider"):
        Impostazioni(provider="cuda")


def test_audio_durata_e_forma():
    assert Audio(np.zeros(22050, dtype=np.float32), 22050).durata == 1.0
    assert Audio(np.zeros(4, dtype=np.float64), 8000).campioni.dtype == np.float32
    with pytest.raises(ValueError, match="mono"):
        Audio(np.zeros((2, 3), dtype=np.float32), 8000)


# ---------- caricamento ----------

def test_modello_mancante_cartella_assente(tmp_path):
    m = MotoreFinto(tmp_path / "non_esiste")
    with pytest.raises(ModelloMancante, match="non è scaricato"):
        m.carica()


def test_modello_mancante_file_assente(tmp_path):
    cartella = crea_cartella_modello(tmp_path)
    (cartella / "voices.bin").unlink()
    with pytest.raises(ModelloMancante):
        MotoreFinto(cartella).carica()


def test_carica_una_volta_sola_e_chiude(tmp_path):
    m = MotoreFinto(crea_cartella_modello(tmp_path))
    m.carica()
    m.carica()
    assert m.caricato and m.caricamenti == 1
    m.chiudi()
    m.chiudi()
    assert not m.caricato and m.chiusure == 1


def test_senza_caricare_non_si_sintetizza(tmp_path):
    with pytest.raises(Exception, match="non è caricato"):
        MotoreFinto(crea_cartella_modello(tmp_path)).sintetizza(TESTO_LUNGO)


def test_provider_non_cpu_non_disponibile_niente_ritorno_silenzioso(tmp_path):
    m = MotoreFinto(crea_cartella_modello(tmp_path), Impostazioni(provider="directml"))
    with pytest.raises(ProviderNonDisponibile, match="CPU"):
        m.carica()
    assert not m.caricato and m.caricamenti == 0


def test_thread_predefiniti_e_scelti(tmp_path):
    c = crea_cartella_modello(tmp_path)
    assert MotoreFinto(c).thread == 3
    assert MotoreFinto(c, Impostazioni(thread=1)).thread == 1


def test_thread_predefiniti_non_superano_le_cpu(tmp_path, monkeypatch):
    c = crea_cartella_modello(tmp_path)
    monkeypatch.setattr("engines.base.os.cpu_count", lambda: 2)
    assert MotoreFinto(c).thread == 2                                   # predefinito 3, ma la macchina ha 2 CPU
    assert MotoreFinto(c, Impostazioni(thread=6)).thread == 6           # scelta dell'utente: si rispetta
    monkeypatch.setattr("engines.base.os.cpu_count", lambda: None)      # numero ignoto
    assert MotoreFinto(c).thread == 1
    monkeypatch.setattr("engines.base.os.cpu_count", lambda: 16)
    assert MotoreFinto(c).thread == 3


# ---------- voci e sintesi ----------

def test_voci_del_modello(motore):
    assert [(v.id, v.nome, v.speaker_id, v.modello_id) for v in motore.voci()] == [
        ("kokoro_if_sara", "Sara", 35, "kokoro_multi_lang_v1_0"),
        ("kokoro_im_nicola", "Nicola", 36, "kokoro_multi_lang_v1_0")]


def test_voce_predefinita_e_scelta(motore):
    motore.sintetizza(TESTO_LUNGO)
    motore.sintetizza(TESTO_LUNGO, "kokoro_im_nicola")
    assert [v for _, v in motore.chiamate] == ["kokoro_if_sara", "kokoro_im_nicola"]


def test_voce_di_un_altro_modello_rifiutata(motore):
    with pytest.raises(ImpostazioneNonValida, match="non appartiene"):
        motore.sintetizza(TESTO_LUNGO, "piper_paola")
    assert motore.chiamate == []


def test_sintesi_normale(motore):
    a = motore.sintetizza(TESTO_LUNGO)
    assert a.frequenza == FREQUENZA and a.durata == pytest.approx(len(TESTO_LUNGO) * 0.05, abs=0.01)


def test_errore_del_motore_diventa_sintesi_fallita_senza_testo(tmp_path):
    with MotoreFinto(crea_cartella_modello(tmp_path), fallisci_su={TESTO_LUNGO}) as m:
        with pytest.raises(SintesiFallita) as e:
            m.sintetizza(TESTO_LUNGO, indice=3, totale=17)
    msg = str(e.value)
    assert "spezzone 3 di 17" in msg and f"{len(TESTO_LUNGO)} caratteri" in msg and "RuntimeError" in msg
    assert "senza cambiare voce" in msg
    assert "riservato" not in msg and "autunno" not in msg  # né il testo né l'eccezione originale


def test_audio_vuoto_con_lettere_solleva(tmp_path):
    with MotoreFinto(crea_cartella_modello(tmp_path), vuoto_su={"Ciao a tutti."}) as m:
        with pytest.raises(SintesiFallita, match="non ha prodotto audio"):
            m.sintetizza("Ciao a tutti.", indice=1, totale=1)


def test_audio_vuoto_senza_lettere_e_lecito(tmp_path):
    with MotoreFinto(crea_cartella_modello(tmp_path), vuoto_su={"…"}) as m:
        assert len(m.sintetizza("…").campioni) == 0


def test_audio_troppo_breve_per_il_testo_solleva(tmp_path):
    with MotoreFinto(crea_cartella_modello(tmp_path), s_per_car=S_PER_CAR_MINIMO / 2) as m:
        with pytest.raises(SintesiFallita, match="troppo breve"):
            m.sintetizza(TESTO_LUNGO)


def test_testo_breve_non_controllato_per_durata(tmp_path):
    with MotoreFinto(crea_cartella_modello(tmp_path), s_per_car=0.001) as m:
        assert m.sintetizza("Sì.").durata > 0  # sotto i 20 caratteri alfanumerici nessun controllo


def test_errori_di_motore_non_vengono_incartati(tmp_path):
    # un ErroreMotore sollevato dalla sottoclasse passa com'è, non diventa SintesiFallita
    class Strano(MotoreFinto):
        def _sintetizza(self, testo, voce):
            raise ImpostazioneNonValida("già chiaro")

    with Strano(crea_cartella_modello(tmp_path)) as m:
        with pytest.raises(ImpostazioneNonValida, match="già chiaro"):
            m.sintetizza(TESTO_LUNGO)


def test_anteprima_usa_la_frase_fissa(motore):
    motore.anteprima("kokoro_im_nicola")
    assert motore.chiamate == [(FRASE_ANTEPRIMA, "kokoro_im_nicola")]


def test_context_manager_chiude_anche_con_errore(tmp_path):
    m = MotoreFinto(crea_cartella_modello(tmp_path), fallisci_su={TESTO_LUNGO})
    with pytest.raises(SintesiFallita):
        with m:
            m.sintetizza(TESTO_LUNGO)
    assert not m.caricato and m.chiusure == 1


def test_trova_voce_conosce_anche_google_ma_non_il_catalogo():
    m, v = trova_voce("it-IT-Neural2-A")
    assert m.motore == "google" and v.nome == "Neural2 A"
    assert all(mm.motore != "google" for mm in CATALOGO)  # niente da scaricare
