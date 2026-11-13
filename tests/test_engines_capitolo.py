# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Test del passo 3f: dal capitolo preparato all'audio (motore finto per la logica, modelli veri per il criterio)."""
import wave

import numpy as np
import pytest

from engines import (CapitoloNonLetto, KokoroEngine, PiperEngine, SintesiAnnullata, SintesiFallita)
from engines.capitolo import (PAUSA_PARAGRAFO_S, PAUSA_SPEZZONE_S, PAUSA_TITOLO_S, AvanzamentoSintesi,
                              sintetizza_capitolo, sintetizza_capitolo_in_wav)
from extractors.modelli import Chapter
from motore_finto import FREQUENZA, MotoreFinto, crea_cartella_modello
from textprep import prepara_capitolo
from textprep.modelli import Spezzone

TESTO = ("«Dove vai?» chiese la donna con voce bassa. Lui non rispose subito, poi disse piano che tornava a casa."
         "\n\nIl giorno dopo piovve ancora, e nessuno uscì dalla locanda fino a sera inoltrata.\n\n"
         "Fine del racconto: tutto si sistemò, come sempre accade nelle storie.")


@pytest.fixture
def capitolo():
    return prepara_capitolo(Chapter(titolo="Capitolo 14", testo=TESTO, ordine=1, origine="txt"))


@pytest.fixture
def motore(tmp_path):
    with MotoreFinto(crea_cartella_modello(tmp_path)) as m:
        yield m


def durata_attesa(capitolo, s_per_car=0.05, titolo=True):
    """Parlato (0,05 s per carattere del testo ADATTATO) più le pause, calcolata a mano."""
    from engines.adattamento import adatta_testo
    elementi = ([(capitolo.titolo_parlato, PAUSA_TITOLO_S)] if titolo else []) + [
        (s.testo, PAUSA_PARAGRAFO_S if s.fine_paragrafo else PAUSA_SPEZZONE_S) for s in capitolo.spezzoni]
    tot = 0.0
    for i, (t, pausa) in enumerate(elementi):
        tot += len(adatta_testo(t, "kokoro")) * s_per_car + (pausa if i < len(elementi) - 1 else 0.0)
    return tot


# ---------- logica con il motore finto ----------

def test_capitolo_ha_piu_spezzoni_e_paragrafi(capitolo):
    assert len(capitolo.spezzoni) >= 3 and {s.paragrafo for s in capitolo.spezzoni} == {0, 1, 2}


def test_durata_parlato_piu_pause(motore, capitolo):
    a = sintetizza_capitolo(motore, capitolo)
    assert a.frequenza == FREQUENZA
    assert a.durata == pytest.approx(durata_attesa(capitolo), abs=0.02)


def test_il_titolo_si_legge_per_primo_e_si_puo_disattivare(motore, capitolo):
    sintetizza_capitolo(motore, capitolo)
    assert motore.chiamate[0][0] == capitolo.titolo_parlato and capitolo.titolo_parlato.startswith("Capitolo")
    motore.chiamate.clear()
    a = sintetizza_capitolo(motore, capitolo, leggi_titolo=False)
    assert motore.chiamate[0][0] != capitolo.titolo_parlato
    assert a.durata == pytest.approx(durata_attesa(capitolo, titolo=False), abs=0.02)


def test_spezzoni_adattati_al_motore_e_voce_scelta(motore, capitolo):
    sintetizza_capitolo(motore, capitolo, "kokoro_im_nicola")
    testi = [t for t, _ in motore.chiamate]
    assert any("« Dove vai? »" in t for t in testi)  # il motore finto è un Kokoro: spazi dentro le caporali
    assert {v for _, v in motore.chiamate} == {"kokoro_im_nicola"}
    assert len(testi) == len(capitolo.spezzoni) + 1


def test_adattamento_disattivabile(motore, capitolo):
    sintetizza_capitolo(motore, capitolo, disattive_adattamento=frozenset({"spazi_virgolette"}))
    assert any("«Dove vai?»" in t for t, _ in motore.chiamate)


def test_nessuna_pausa_dopo_l_ultimo_spezzone(motore):
    c = prepara_capitolo(Chapter(titolo="Uno", testo="Una frase sola, abbastanza lunga da essere plausibile.",
                                 ordine=1, origine="txt"))
    a = sintetizza_capitolo(motore, c, leggi_titolo=False)
    assert a.durata == pytest.approx(len(c.spezzoni[0].testo) * 0.05, abs=0.01)


def test_avanzamento(motore, capitolo):
    eventi = []
    sintetizza_capitolo(motore, capitolo, avanzamento=eventi.append)
    totale = len(capitolo.spezzoni) + 1
    assert [e.fatti for e in eventi] == list(range(1, totale + 1)) and all(e.totale == totale for e in eventi)
    assert all(isinstance(e, AvanzamentoSintesi) for e in eventi)
    assert eventi[-1].secondi_audio > eventi[0].secondi_audio > 0


def test_annullamento_senza_audio_parziale(motore, capitolo):
    fatti = []
    with pytest.raises(SintesiAnnullata, match="annullata"):
        sintetizza_capitolo(motore, capitolo, avanzamento=fatti.append, annulla=lambda: len(fatti) >= 2)
    assert len(motore.chiamate) == 2  # si ferma prima dello spezzone successivo


def test_spezzone_che_fallisce_ferma_tutto_con_indice(tmp_path, capitolo):
    secondo = capitolo.spezzoni[1].testo
    from engines.adattamento import adatta_testo
    with MotoreFinto(crea_cartella_modello(tmp_path), fallisci_su={adatta_testo(secondo, "kokoro")}) as m:
        with pytest.raises(SintesiFallita) as e:
            sintetizza_capitolo(m, capitolo)
    totale = len(capitolo.spezzoni) + 1
    assert f"spezzone 3 di {totale}" in str(e.value)  # titolo = 1, secondo spezzone del capitolo = 3
    assert len(m.chiamate) == 3  # non prosegue con gli altri, non cambia voce
    assert {v for _, v in m.chiamate} == {"kokoro_if_sara"}


def test_capitolo_non_letto_errore_chiaro(motore):
    c = prepara_capitolo(Chapter(titolo="Indice", testo="Uno\nDue", ordine=1, origine="txt", tipo="indice"))
    assert not c.letto
    with pytest.raises(CapitoloNonLetto, match="tipo «indice»"):
        sintetizza_capitolo(motore, c)
    assert motore.chiamate == []


def test_capitolo_senza_spezzoni(motore, capitolo):
    capitolo.spezzoni = []
    with pytest.raises(CapitoloNonLetto, match="senza testo"):
        sintetizza_capitolo(motore, capitolo)


# ---------- file WAV ----------

def test_wav_valido_e_durata(motore, capitolo, tmp_path):
    r = sintetizza_capitolo_in_wav(motore, capitolo, tmp_path / "cartella nuova" / "c1.wav")
    assert r.percorso.exists() and r.spezzoni == len(capitolo.spezzoni) + 1
    with wave.open(str(r.percorso), "rb") as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (1, 2, FREQUENZA)
        assert w.getnframes() / FREQUENZA == pytest.approx(r.durata_s, abs=0.001)
    assert r.durata_s == pytest.approx(durata_attesa(capitolo), abs=0.02) and r.secondi_sintesi >= 0
    assert not r.percorso.with_name("c1.wav.parziale").exists()


def test_wav_annullato_non_lascia_file(motore, capitolo, tmp_path):
    p = tmp_path / "c1.wav"
    n = []
    with pytest.raises(SintesiAnnullata):
        sintetizza_capitolo_in_wav(motore, capitolo, p, avanzamento=n.append, annulla=lambda: len(n) >= 2)
    assert [x.name for x in tmp_path.iterdir() if x.name.startswith("c1.wav")] == []  # né file né temporaneo


def test_wav_con_errore_non_tocca_un_file_esistente(tmp_path, capitolo):
    p = tmp_path / "c1.wav"
    p.write_bytes(b"vecchio audio buono")
    from engines.adattamento import adatta_testo
    with MotoreFinto(crea_cartella_modello(tmp_path / "m"),
                     fallisci_su={adatta_testo(capitolo.spezzoni[0].testo, "kokoro")}) as m:
        with pytest.raises(SintesiFallita):
            sintetizza_capitolo_in_wav(m, capitolo, p)
    assert p.read_bytes() == b"vecchio audio buono" and sorted(x.name for x in tmp_path.iterdir()) == ["c1.wav", "m"]


def test_wav_errore_al_primo_spezzone_non_viene_mascherato(tmp_path, capitolo):
    # senza frequenza impostata la chiusura del WAV solleverebbe wave.Error al posto dell'errore vero
    with MotoreFinto(crea_cartella_modello(tmp_path / "m"), fallisci_su={capitolo.titolo_parlato}) as m:
        with pytest.raises(SintesiFallita):
            sintetizza_capitolo_in_wav(m, capitolo, tmp_path / "c1.wav")


def test_wav_campioni_convertiti_a_16_bit(tmp_path, capitolo):
    from engines import Audio

    class Forte(MotoreFinto):
        def _sintetizza(self, testo, voce):
            return Audio(np.array([0.0, 0.5, -0.5, 2.0, -3.0] * 30000, dtype=np.float32), FREQUENZA)  # abbastanza lungo per il testo

    with Forte(crea_cartella_modello(tmp_path / "m")) as m:
        r = sintetizza_capitolo_in_wav(m, capitolo, tmp_path / "f.wav", leggi_titolo=False)
    with wave.open(str(r.percorso), "rb") as w:
        dati = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2")
    assert dati.max() == 32767 and dati.min() == -32767  # oltre ±1 si taglia, non si avvolge


# ---------- criterio: audio italiano da un capitolo, con i modelli veri ----------

def _controlla_wav(r, capitolo, frequenza):
    with wave.open(str(r.percorso), "rb") as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (1, 2, frequenza)
        dati = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2")
    assert r.durata_s > 8 and len(dati) / frequenza == pytest.approx(r.durata_s, abs=0.001)
    assert int(abs(dati).max()) > 300  # non è silenzio
    parlato = sum(len(s.testo) for s in capitolo.spezzoni)
    assert 0.03 < r.durata_s / parlato < 0.12  # secondi per carattere, pause comprese


@pytest.mark.modelli
def test_piper_capitolo_in_wav(cartella_piper, capitolo, tmp_path):
    with PiperEngine(cartella_piper) as m:
        r = sintetizza_capitolo_in_wav(m, capitolo, tmp_path / "piper.wav")
    _controlla_wav(r, capitolo, 22050)


@pytest.mark.modelli
def test_kokoro_capitolo_in_wav_con_le_due_voci(cartella_kokoro, capitolo, tmp_path):
    with KokoroEngine(cartella_kokoro) as m:
        sara = sintetizza_capitolo_in_wav(m, capitolo, tmp_path / "sara.wav", "kokoro_if_sara")
        nicola = sintetizza_capitolo_in_wav(m, capitolo, tmp_path / "nicola.wav", "kokoro_im_nicola")
    _controlla_wav(sara, capitolo, 24000)
    _controlla_wav(nicola, capitolo, 24000)
    assert abs(sara.durata_s - nicola.durata_s) > 0.1  # voci diverse
