# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Test del passo 3d: motore Kokoro (voci Sara e Nicola). Le prove con il modello vero si saltano se manca.

Kokoro non è ripetibile chiamata per chiamata (lo stato interno avanza): si controllano durata e assenza di errori, non
l'uguaglianza dell'audio."""
import os
import numpy as np
import pytest

from engines import (CaricamentoFallito, Impostazioni, ImpostazioneNonValida, KokoroEngine, KOKORO_MULTILINGUA,
                     ModelloMancante, ProviderNonDisponibile, SintesiFallita)
from engines.base import FRASE_ANTEPRIMA

FRASE = "Era una sera d'autunno e la città dormiva già, ma lui non riusciva a prendere sonno."
LUNGA = (FRASE + " Camminava lungo il fiume pensando a ciò che era accaduto più di vent'anni prima, e non trovava "
         "pace. Poi, quasi senza accorgersene, tornò a casa: la luce era ancora accesa in cucina. Sua madre lo "
         "aspettava seduta al tavolo, con le mani intrecciate e lo sguardo fisso sulla porta; non disse niente, "
         "e lui capì che quella notte nessuno dei due avrebbe dormito, né avrebbe voluto parlare di ciò che sapevano. "
         "Fuori, intanto, cominciava a piovere sui tetti della città vecchia, e nessuno usciva più per strada.")


# ---------- senza modello ----------

def test_parametri_e_voci():
    assert KokoroEngine.THREAD_PREDEFINITI == 4 and KokoroEngine.MODELLO is KOKORO_MULTILINGUA
    voci = KokoroEngine("x").voci()
    assert [(v.id, v.nome, v.speaker_id) for v in voci] == [
        ("kokoro_if_sara", "Sara", 35), ("kokoro_im_nicola", "Nicola", 36), ("kokoro_af_heart", "Heart", 3),
        ("kokoro_ff_siwis", "Siwis", 30), ("kokoro_ef_dora", "Dora", 28)]
    assert [KOKORO_MULTILINGUA.voci[0].id, KOKORO_MULTILINGUA.voci[1].id] == ["kokoro_if_sara", "kokoro_im_nicola"]
    assert len(KOKORO_MULTILINGUA.voci) == 2  # le voci di altre lingue non stanno nella lista che mostra l'interfaccia


def test_modello_mancante(tmp_path):
    with pytest.raises(ModelloMancante, match="Kokoro"):
        KokoroEngine(tmp_path / "non_esiste").carica()


# ---------- con il modello vero ----------

@pytest.mark.modelli
def test_carica_e_chiude(cartella_kokoro):
    m = KokoroEngine(cartella_kokoro)
    m.carica()
    assert m.caricato and m.thread == min(4, os.cpu_count())
    m.chiudi()
    assert not m.caricato
    with pytest.raises(Exception, match="non è caricato"):
        m.sintetizza(FRASE)


@pytest.mark.modelli
def test_frase_italiana_dura_quanto_serve_con_le_due_voci(cartella_kokoro):
    with KokoroEngine(cartella_kokoro) as m:
        sara = m.sintetizza(FRASE)
        nicola = m.sintetizza(FRASE, "kokoro_im_nicola")
    for a in (sara, nicola):
        assert a.frequenza == 24000 and 0.04 < a.durata / len(FRASE) < 0.08, f"{a.durata / len(FRASE):.3f} s/car"
        assert float(abs(a.campioni).max()) > 0.01  # non è silenzio
    assert len(sara.campioni) != len(nicola.campioni)  # voci diverse (misurato: 4,5 s contro 5,0 s)


@pytest.mark.modelli
def test_chiamate_ripetute_variano_poco(cartella_kokoro):
    with KokoroEngine(cartella_kokoro) as m:
        durate = [m.sintetizza(FRASE).durata for _ in range(2)]
    assert (max(durate) - min(durate)) / min(durate) < 0.02  # misurato: entro lo 0,3%


@pytest.mark.modelli
def test_testo_lungo_non_viene_troncato(cartella_kokoro):
    # oltre i circa 510 fonemi di Android: i secondi per carattere devono restare quelli di una frase breve
    with KokoroEngine(cartella_kokoro) as m:
        breve = m.sintetizza(FRASE)
        lunga = m.sintetizza(LUNGA)
    assert len(LUNGA) > 520  # oltre i circa 510 fonemi che Android indica per chiamata
    assert lunga.durata / len(LUNGA) > 0.85 * breve.durata / len(FRASE)


@pytest.mark.modelli
def test_anteprima_e_spezzoni_di_seguito(cartella_kokoro):
    with KokoroEngine(cartella_kokoro) as m:
        brevi = [m.sintetizza(t, indice=i, totale=2) for i, t in enumerate(
            ["Capitolo quattordicesimo.", "Disse piano: « Vedremo domani ». Nel millenovecentonovantotto."], 1)]
        anteprima = m.anteprima("kokoro_im_nicola")
    assert all(b.durata > 0.5 for b in brevi) and anteprima.durata > len(FRASE_ANTEPRIMA) * 0.03


@pytest.mark.modelli
def test_solo_punteggiatura_non_solleva(cartella_kokoro):
    with KokoroEngine(cartella_kokoro) as m:
        assert m.sintetizza("…").durata >= 0.0  # misurato: 0,3 s di silenzio


@pytest.mark.modelli
def test_caratteri_non_italiani_non_rompono_la_sintesi(cartella_kokoro):
    # esito dell'ascolto di Fase 2g: ü ö ë ç ß ó si leggono bene, nessuna riduzione alla lettera base
    with KokoroEngine(cartella_kokoro) as m:
        a = m.sintetizza("Il signor Müller incontrò Chloë a Zürich, in una façade di Hauptstraße.")
    assert a.durata > 2.0


@pytest.mark.modelli
def test_un_thread_funziona(cartella_kokoro):
    with KokoroEngine(cartella_kokoro, Impostazioni(thread=1)) as m:
        assert m.thread == 1 and m.sintetizza("Buongiorno a tutti.").durata > 0.5


@pytest.mark.modelli
def test_voce_di_piper_gpu_e_guasti(cartella_kokoro):
    with KokoroEngine(cartella_kokoro) as m:
        with pytest.raises(ImpostazioneNonValida, match="non appartiene"):
            m.sintetizza(FRASE, "piper_paola")

        class Guasto:
            sample_rate = 24000

            def generate(self, *a, **k):
                raise RuntimeError("guasto con testo riservato")
        m._tts = Guasto()
        with pytest.raises(SintesiFallita) as e:
            m.sintetizza(FRASE, indice=2, totale=9)
    assert "spezzone 2 di 9" in str(e.value) and "riservato" not in str(e.value)
    with pytest.raises(ProviderNonDisponibile, match="CPU"):
        KokoroEngine(cartella_kokoro, Impostazioni(provider="directml")).carica()


@pytest.mark.modelli
def test_modello_illeggibile_da_caricamento_fallito(cartella_kokoro, tmp_path):
    # una copia con voices.bin rovinato: il motore sottostante fallisce, l'errore è chiaro e non esce nulla di grezzo
    import shutil
    copia = tmp_path / cartella_kokoro.name
    copia.mkdir()
    for f in cartella_kokoro.iterdir():
        if f.name == "voices.bin":
            (copia / f.name).write_bytes(b"non sono voci")
        elif f.name == "model.onnx":
            (copia / f.name).write_bytes(b"non sono un modello")
        elif f.is_dir():
            (copia / f.name).mkdir()
        else:
            shutil.copy(f, copia / f.name)
    with pytest.raises((CaricamentoFallito,)) as e:
        KokoroEngine(copia).carica()
    assert "Kokoro" in str(e.value)


# ---------- altre lingue (L6b-2) ----------

FRASI = {
    "kokoro_af_heart": "It was a quiet evening in autumn, and the city had already fallen asleep, but he could not rest.",
    "kokoro_ff_siwis": "C'était un soir d'automne tranquille, et la ville dormait déjà, mais lui ne trouvait pas le sommeil.",
    "kokoro_ef_dora": "Era una tarde tranquila de otoño, y la ciudad ya dormía, pero él no conseguía conciliar el sueño.",
}


@pytest.mark.modelli
def test_voci_di_altre_lingue_e_ritorno_all_italiano(cartella_kokoro):
    with KokoroEngine(cartella_kokoro) as m:
        for voce, frase in FRASI.items():
            a = m.sintetizza(frase, voce)
            assert 0.03 < a.durata / len(frase) < 0.09, f"{voce}: {a.durata / len(frase):.3f} s/car"
            assert float(abs(a.campioni).max()) > 0.01
        assert m._lang == "es"
        it = m.sintetizza(FRASE)  # si torna all'italiano ricreando il modello con lang="it"
        assert m._lang == "it" and 0.04 < it.durata / len(FRASE) < 0.08
