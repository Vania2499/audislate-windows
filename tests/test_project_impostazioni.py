# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 7e-1: impostazioni dell'utente (file JSON, senza Qt)."""
import json

import pytest

from project.errori import ImpostazioneProgettoNonValida
from project.impostazioni import Impostazioni, cartella_impostazioni, leggi, percorso_impostazioni, salva


def test_senza_file_predefiniti_senza_avvisi(tmp_path):
    e = leggi(tmp_path / "x.json")
    assert e.impostazioni == Impostazioni() and e.avvisi == ()
    assert e.impostazioni.voce == "kokoro_if_sara" and e.impostazioni.formato == "m4a" and not e.impostazioni.normalizza


def test_salva_e_rileggi(tmp_path):
    f = tmp_path / "sotto" / "i.json"
    i = Impostazioni("piper_paola", "opus", True, str(tmp_path / "p"), str(tmp_path / "m"))
    salva(i, f)
    e = leggi(f)
    assert e.impostazioni == i and e.avvisi == ()
    assert not [p for p in f.parent.iterdir() if p.suffix == ".tmp"]


def test_file_rovinato_da_predefiniti_con_avviso(tmp_path):
    f = tmp_path / "i.json"
    f.write_text("{non json", encoding="utf-8")
    e = leggi(f)
    assert e.impostazioni == Impostazioni() and len(e.avvisi) == 1 and "non è leggibile" in e.avvisi[0]
    f.write_text("[1, 2]", encoding="utf-8")
    assert leggi(f).impostazioni == Impostazioni() and leggi(f).avvisi


def test_un_campo_non_valido_non_butta_gli_altri(tmp_path):
    f = tmp_path / "i.json"
    f.write_text(json.dumps({"voce": "voce_inventata", "formato": "opus", "normalizza": "si"}), encoding="utf-8")
    e = leggi(f)
    assert e.impostazioni.formato == "opus" and e.impostazioni.voce == "kokoro_if_sara" and not e.impostazioni.normalizza
    assert len(e.avvisi) == 2 and "voce" in e.avvisi[0] and "normalizza" in e.avvisi[1]
    assert "voce_inventata" not in " ".join(e.avvisi)


@pytest.mark.parametrize("campo,valore", [("voce", "boh"), ("formato", "mp3"), ("normalizza", 1),
                                           ("cartella_progetti", "relativa/qui"), ("cartella_modelli", 5),
                                           ("lingua", "xx"), ("lingua", 3)])
def test_valori_non_validi_alzano_errore_in_italiano(campo, valore):
    with pytest.raises(ImpostazioneProgettoNonValida):
        Impostazioni(**{campo: valore})


def test_configurazione_per_i_libri_nuovi():
    c = Impostazioni(voce="piper_paola").configurazione_nuovo_libro()
    assert (c.voce, c.thread, c.provider) == ("piper_paola", 4, "cpu")


def test_opzioni_di_compressione():
    o = Impostazioni(formato="opus", normalizza=True).opzioni_compressione()
    assert o.formato == "opus" and o.normalizza.obiettivo_lufs == -18.0
    assert Impostazioni().opzioni_compressione().normalizza is None


def test_percorso_sta_sotto_localappdata(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert cartella_impostazioni() == tmp_path / "Audislate"
    assert percorso_impostazioni() == tmp_path / "Audislate" / "impostazioni.json"


def test_salvataggio_fallito_da_errore_in_italiano(tmp_path):
    bloccato = tmp_path / "file"
    bloccato.write_text("x")
    with pytest.raises(ImpostazioneProgettoNonValida):
        salva(Impostazioni(), bloccato / "i.json")


def test_lingua_predefinita_segue_windows_e_si_salva(tmp_path):
    from ui.lingue import lingua_di_sistema, lingue_disponibili
    assert Impostazioni().lingua == "" and Impostazioni().lingua_effettiva() == lingua_di_sistema()
    f = tmp_path / "i.json"
    salva(Impostazioni(lingua="it"), f)
    assert leggi(f).impostazioni.lingua_effettiva() == "it"
    assert "it" in lingue_disponibili()


def test_lingua_non_valida_nel_file_torna_predefinita_con_avviso(tmp_path):
    f = tmp_path / "i.json"
    f.write_text(json.dumps({"lingua": "klingon", "formato": "opus"}), encoding="utf-8")
    e = leggi(f)
    assert e.impostazioni.lingua == "" and e.impostazioni.formato == "opus"
    assert len(e.avvisi) == 1 and "lingua" in e.avvisi[0] and "klingon" not in e.avvisi[0]
