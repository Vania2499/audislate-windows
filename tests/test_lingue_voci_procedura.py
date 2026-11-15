# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""L6c: la lingua della voce arriva alla preparazione del testo; avvisi «sperimentale»; voci di altre lingue nella procedura."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

from engines.modelli import PIPER_THORSTEN, VOCI_ALTRE_LINGUE, trova_voce  # noqa: E402
from project import azioni  # noqa: E402
from project.azioni import crea_libri_da_testo  # noqa: E402
from project.db import Configurazione  # noqa: E402
from project.procedura import Procedura  # noqa: E402
from textprep.lingue.validazione import PacchettoLinguaError  # noqa: E402


def txt(tmp_path):
    p = tmp_path / "libro.txt"
    p.write_text("Libro\n\nChapter 1\n\nThe end of the day came. Then it was night.\n", encoding="utf-8")
    return p


@pytest.mark.parametrize("voce,lingua", [("piper_paola", "it"), ("kokoro_af_heart", "en"), ("kokoro_ff_siwis", "fr"),
                                         ("kokoro_ef_dora", "es"), ("piper_thorsten", "de")])
def test_la_lingua_della_voce_arriva_alla_pipeline(tmp_path, monkeypatch, voce, lingua):
    viste = []
    originale = azioni.prepara_libro

    def spia(libro, opzioni=None):
        viste.append(opzioni.lingua)
        return originale(libro, opzioni)

    monkeypatch.setattr(azioni, "prepara_libro", spia)
    esito = crea_libri_da_testo([txt(tmp_path)], radice=tmp_path / "lib", configurazione=Configurazione(voce))
    assert viste == [lingua]
    assert not esito.falliti and len(esito.importati) == 1


def test_lingua_senza_pacchetto_fallisce_in_italiano(tmp_path, monkeypatch):
    def rifiuta(libro, opzioni=None):
        raise PacchettoLinguaError("Manca il pacchetto della lingua.")

    monkeypatch.setattr(azioni, "prepara_libro", rifiuta)
    esito = crea_libri_da_testo([txt(tmp_path)], radice=tmp_path / "lib", configurazione=Configurazione("kokoro_af_heart"))
    assert not esito.importati and esito.falliti[0].messaggio == "Manca il pacchetto della lingua."
    assert not (tmp_path / "lib").exists() or not any((tmp_path / "lib").iterdir())


@pytest.mark.parametrize("voce,sperimentale", [("kokoro_if_sara", False), ("piper_paola", False), ("kokoro_af_heart", False),
                                               ("kokoro_ff_siwis", True), ("kokoro_ef_dora", True), ("piper_thorsten", True),
                                               ("it-IT-Neural2-A", False)])
def test_avviso_lingua(voce, sperimentale):
    avviso = Procedura.avviso_lingua(voce)
    assert (avviso is not None) == sperimentale
    if avviso:
        assert avviso.startswith("Lingua sperimentale")


def test_voci_altre_lingue_hanno_modello_e_lingua():
    assert {v.id for _, v in VOCI_ALTRE_LINGUE} == {"kokoro_af_heart", "kokoro_ff_siwis", "kokoro_ef_dora", "piper_thorsten"}
    for m, v in VOCI_ALTRE_LINGUE:
        assert trova_voce(v.id) == (m, v) and v.lingua != "it"
    assert any(m is PIPER_THORSTEN for m, _ in VOCI_ALTRE_LINGUE)


def test_scegli_voce_tedesca_senza_modello_non_passa_ad_altra_voce(tmp_path):
    from project.errori import ErroreProgetto
    p = Procedura(radice=tmp_path / "lib", modelli=tmp_path / "vuoto", ha_chiave=lambda: False)
    with pytest.raises(ErroreProgetto):
        p.scegli_voce("piper_thorsten")
    assert p.voce is None
