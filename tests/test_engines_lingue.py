# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""L6b: voci di altre lingue nel catalogo (Kokoro en/fr/es, Piper tedesco). Le prove con i modelli veri si saltano se mancano.
Né Piper né Kokoro sono ripetibili: si controllano durata ed errori, mai l'uguaglianza dell'audio."""
import pytest

from engines import (CATALOGO, CATALOGO_ALTRE_LINGUE, KOKORO_MULTILINGUA, PIPER_THORSTEN, PiperEngine,
                     VOCI_KOKORO_ALTRE_LINGUE, ImpostazioneNonValida, lingua_della_voce, trova_modello, trova_voce)
from engines.modelli import VOCI_GOOGLE
from textprep.lingue import carica_incorporato


def _tutte():
    for m in (*CATALOGO, *CATALOGO_ALTRE_LINGUE):
        for v in m.voci:
            yield m, v
    for v in VOCI_KOKORO_ALTRE_LINGUE:
        yield KOKORO_MULTILINGUA, v


def test_ogni_voce_ha_lingua_e_id_unico():
    voci = [v for _, v in _tutte()]
    assert len({v.id for v in voci}) == len(voci)
    assert {v.id for v in voci}.isdisjoint({g.id for g in VOCI_GOOGLE})
    assert {v.lingua for v in voci} == {"it", "en", "fr", "es", "de"}


def test_le_lingue_delle_voci_hanno_un_pacchetto():
    for lingua in {v.lingua for _, v in _tutte() if v.lingua != "it"}:
        assert carica_incorporato(lingua).lingua == lingua


def test_lingua_della_voce_e_trova_voce():
    attese = {"kokoro_if_sara": "it", "kokoro_im_nicola": "it", "piper_paola": "it", "kokoro_af_heart": "en",
              "kokoro_ff_siwis": "fr", "kokoro_ef_dora": "es", "piper_thorsten": "de", "it-IT-Neural2-A": "it"}
    for voce, lingua in attese.items():
        assert lingua_della_voce(voce) == lingua
    assert trova_voce("kokoro_ef_dora")[0] is KOKORO_MULTILINGUA
    assert trova_voce("piper_thorsten")[0] is PIPER_THORSTEN
    with pytest.raises(ImpostazioneNonValida):
        lingua_della_voce("non_esiste")


def test_lang_espeak_delle_voci_kokoro():
    assert {v.id: v.lang_espeak for v in VOCI_KOKORO_ALTRE_LINGUE} == {
        "kokoro_af_heart": "en-us", "kokoro_ff_siwis": "fr", "kokoro_ef_dora": "es"}
    assert {v.id: (v.speaker_id, v.genere) for v in VOCI_KOKORO_ALTRE_LINGUE}["kokoro_ff_siwis"] == (30, "femminile")


def test_l_interfaccia_non_vede_ancora_le_altre_lingue():
    assert all(v.lingua == "it" for m in CATALOGO for v in m.voci)
    assert PIPER_THORSTEN not in CATALOGO and trova_modello("piper_thorsten_medium") is PIPER_THORSTEN


def test_modello_tedesco_dati_coerenti():
    m = PIPER_THORSTEN
    assert m.motore == "piper" and len(m.sha256_archivio) == 64 and m.sha256_archivio == m.sha256_archivio.lower()
    assert m.url.endswith("/vits-piper-de_DE-thorsten-medium-v2.tar.bz2") and m.file_modello in m.file_attesi
    assert m.byte_estratti > m.byte_archivio > 0


def test_piper_con_modello_tedesco_ha_le_sue_voci(tmp_path):
    e = PiperEngine(tmp_path, modello=PIPER_THORSTEN)
    assert [(v.id, v.lingua, v.modello_id) for v in e.voci()] == [("piper_thorsten", "de", "piper_thorsten_medium")]
    assert PiperEngine(tmp_path).MODELLO.id == "piper_paola_medium"  # senza modello, Paola come sempre


@pytest.mark.modelli
def test_thorsten_sintetizza_una_frase_tedesca(cartella_thorsten):
    frase = "Es war ein ruhiger Herbstabend, und die Stadt schlief schon, aber er konnte keinen Schlaf finden."
    with PiperEngine(cartella_thorsten, modello=PIPER_THORSTEN) as m:
        a = m.sintetizza(frase)
    assert 0.03 < a.durata / len(frase) < 0.09 and float(abs(a.campioni).max()) > 0.01
