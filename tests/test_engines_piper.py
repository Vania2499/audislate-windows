# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Test del passo 3c: motore Piper (voce Paola float32). Le prove con il modello vero si saltano se manca.

Piper non è ripetibile (audio diverso a ogni sintesi): qui si controllano durata e assenza di errori, mai l'audio."""
import os
import pytest

from engines import (CaricamentoFallito, Impostazioni, ImpostazioneNonValida, ModelloMancante, PIPER_PAOLA, PiperEngine,
                     ProviderNonDisponibile, SintesiFallita)
from engines.base import FRASE_ANTEPRIMA
from engines.piper import PARAMETRI_ALTRI, PARAMETRI_PAOLA

FRASE = "Era una sera d'autunno e la città dormiva già, ma lui non riusciva a prendere sonno."


# ---------- senza modello ----------

def test_parametri_di_fase_0():
    assert (PARAMETRI_PAOLA["noise_scale"], PARAMETRI_PAOLA["noise_scale_w"], PARAMETRI_PAOLA["length_scale"]) == (0.2, 0.2, 1.08)
    assert (PARAMETRI_ALTRI["noise_scale"], PARAMETRI_ALTRI["noise_scale_w"], PARAMETRI_ALTRI["length_scale"]) == (0.5, 0.333, 1.0)
    assert PiperEngine.THREAD_PREDEFINITI == 4 and PiperEngine.MODELLO is PIPER_PAOLA
    assert "int8" not in PIPER_PAOLA.cartella


def test_voci_di_piper(tmp_path):
    voci = PiperEngine(tmp_path).voci()
    assert [(v.id, v.nome, v.speaker_id) for v in voci] == [("piper_paola", "Paola", 0)]


def test_modello_mancante(tmp_path):
    with pytest.raises(ModelloMancante, match="Piper"):
        PiperEngine(tmp_path / "non_esiste").carica()


def test_caricamento_fallito_diventa_errore_chiaro(tmp_path):
    from motore_finto import MotoreFinto, crea_cartella_modello

    class Rotto(MotoreFinto):
        def _carica(self):
            raise MemoryError("memoria finita con dettagli interni")

    with pytest.raises(CaricamentoFallito) as e:
        Rotto(crea_cartella_modello(tmp_path)).carica()
    assert "MemoryError" in str(e.value) and "dettagli interni" not in str(e.value)


# ---------- con il modello vero ----------

@pytest.mark.modelli
def test_carica_e_chiude(cartella_piper):
    m = PiperEngine(cartella_piper)
    m.carica()
    assert m.caricato and m.thread == min(4, os.cpu_count())
    m.chiudi()
    assert not m.caricato
    with pytest.raises(Exception, match="non è caricato"):
        m.sintetizza(FRASE)


@pytest.mark.modelli
def test_frase_italiana_dura_quanto_serve(cartella_piper):
    with PiperEngine(cartella_piper) as m:
        a = m.sintetizza(FRASE)
    s_per_car = a.durata / len(FRASE)
    assert a.frequenza == 22050 and 0.03 < s_per_car < 0.12, f"{s_per_car:.3f} s/car"
    assert float(abs(a.campioni).max()) > 0.01  # non è silenzio


@pytest.mark.modelli
def test_piu_spezzoni_nella_stessa_istanza_e_anteprima(cartella_piper):
    with PiperEngine(cartella_piper) as m:
        brevi = [m.sintetizza(t, indice=i, totale=3) for i, t in enumerate(
            ["Capitolo quattordicesimo.", "Disse piano: «Vedremo domani».", "Nel millenovecentonovantotto."], 1)]
        anteprima = m.anteprima()
    assert all(b.durata > 0.5 for b in brevi)
    assert anteprima.durata > len(FRASE_ANTEPRIMA) * 0.03


@pytest.mark.modelli
def test_solo_punteggiatura_non_solleva(cartella_piper):
    with PiperEngine(cartella_piper) as m:
        assert m.sintetizza("…").durata >= 0.0


@pytest.mark.modelli
def test_caratteri_non_italiani_non_rompono_la_sintesi(cartella_piper):
    # esito dell'ascolto di Fase 2g: ü ö ë ç ß ó si leggono bene, nessuna riduzione alla lettera base
    with PiperEngine(cartella_piper) as m:
        a = m.sintetizza("Il signor Müller incontrò Chloë a Zürich, in una façade di Hauptstraße.")
    assert a.durata > 2.0


@pytest.mark.modelli
def test_un_thread_funziona(cartella_piper):
    with PiperEngine(cartella_piper, Impostazioni(thread=1)) as m:
        assert m.thread == 1 and m.sintetizza(FRASE).durata > 2.0


@pytest.mark.modelli
def test_voce_sconosciuta_e_gpu_non_disponibile(cartella_piper):
    with PiperEngine(cartella_piper) as m:
        with pytest.raises(ImpostazioneNonValida, match="non appartiene"):
            m.sintetizza(FRASE, "kokoro_if_sara")
    with pytest.raises(ProviderNonDisponibile, match="CPU"):
        PiperEngine(cartella_piper, Impostazioni(provider="directml")).carica()


@pytest.mark.modelli
def test_sintesi_fallita_non_passa_a_un_altra_voce(cartella_piper):
    # lo spezzone vuoto di lettere è lecito; uno spezzone che il motore non sa leggere deve dare errore, non silenzio.
    # Qui si forza il guasto sostituendo il motore sottostante.
    with PiperEngine(cartella_piper) as m:
        class Guasto:
            sample_rate = 22050

            def generate(self, *a, **k):
                raise RuntimeError("guasto con testo riservato")
        m._tts = Guasto()
        with pytest.raises(SintesiFallita) as e:
            m.sintetizza(FRASE, indice=2, totale=9)
    assert "spezzone 2 di 9" in str(e.value) and "riservato" not in str(e.value)
