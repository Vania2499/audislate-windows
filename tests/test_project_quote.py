# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 9a: contatore mensile dei caratteri Google per famiglia (file JSON, senza Qt, senza rete)."""
import json
from datetime import date

import pytest

from project import quote
from project.quote import (CHIRP, FAMIGLIE, LIMITI_GRATUITI, NEURAL, STANDARD, STUDIO, ErroreQuota, aggiungi_caratteri,
                           famiglia_da_voce, leggi_uso, mese_corrente, percorso_quote)


@pytest.mark.parametrize("voce, atteso", [
    ("it-IT-Chirp3-HD-Aoede", CHIRP),
    ("it-IT-Neural2-A", NEURAL),
    ("it-IT-Wavenet-C", NEURAL),
    ("en-US-Journey-F", NEURAL),
    ("en-US-Polyglot-1", NEURAL),
    ("it-IT-Standard-A", STANDARD),
    ("en-US-Studio-O", STUDIO),
    ("IT-IT-NEURAL2-A", NEURAL),
])
def test_famiglia_da_voce(voce, atteso):
    assert famiglia_da_voce(voce) == atteso


@pytest.mark.parametrize("voce", ["it-IT-Boh-A", "", "   ", None, 5])
def test_voce_sconosciuta_alza_errore(voce):
    with pytest.raises(ErroreQuota):
        famiglia_da_voce(voce)


def test_limiti_per_tutte_le_famiglie():
    assert set(LIMITI_GRATUITI) == set(FAMIGLIE)


def test_mese_corrente_formato():
    assert mese_corrente(date(2026, 11, 9)) == "2026-11"
    assert len(mese_corrente()) == 7


def test_senza_file_uso_a_zero(tmp_path):
    u = leggi_uso("2026-11", tmp_path / "q.json")
    assert u.totale == 0 and all(u.usati_famiglia(f) == 0 for f in FAMIGLIE)
    assert u.residuo(STANDARD) == 4_000_000 and u.frazione_usata(STANDARD) == 0
    assert not (tmp_path / "q.json").exists()  # leggere non crea il file


def test_somma_salva_e_rileggi(tmp_path):
    f = tmp_path / "sotto" / "q.json"
    aggiungi_caratteri(NEURAL, 1000, "2026-11", f)
    u = aggiungi_caratteri(NEURAL, 500, "2026-11", f)
    aggiungi_caratteri(CHIRP, 7, "2026-11", f)
    assert u.usati_famiglia(NEURAL) == 1500
    r = leggi_uso("2026-11", f)
    assert r.usati_famiglia(NEURAL) == 1500 and r.usati_famiglia(CHIRP) == 7 and r.totale == 1507
    assert r.usati_famiglia(STUDIO) == 0
    assert not [p for p in f.parent.iterdir() if p.suffix == ".tmp"]


def test_cambio_mese_riparte_da_zero_senza_perdere_il_precedente(tmp_path):
    f = tmp_path / "q.json"
    aggiungi_caratteri(STANDARD, 100, "2026-10", f)
    aggiungi_caratteri(STANDARD, 5, "2026-11", f)
    assert leggi_uso("2026-11", f).usati_famiglia(STANDARD) == 5
    assert leggi_uso("2026-10", f).usati_famiglia(STANDARD) == 100
    assert leggi_uso("2026-12", f).totale == 0


def test_residuo_non_scende_sotto_zero_e_frazione_resta_a_uno(tmp_path):
    f = tmp_path / "q.json"
    u = aggiungi_caratteri(STUDIO, 150_000, "2026-11", f)  # oltre i 100.000
    assert u.residuo(STUDIO) == 0 and u.frazione_usata(STUDIO) == 1.0
    u = aggiungi_caratteri(CHIRP, 250_000, "2026-11", f)
    assert u.residuo(CHIRP) == 750_000 and u.frazione_usata(CHIRP) == pytest.approx(0.25)


@pytest.mark.parametrize("n", [-1, 1.5, "10", None, True])
def test_caratteri_non_validi(tmp_path, n):
    with pytest.raises(ErroreQuota):
        aggiungi_caratteri(NEURAL, n, "2026-11", tmp_path / "q.json")
    assert not (tmp_path / "q.json").exists()


def test_famiglia_non_valida(tmp_path):
    with pytest.raises(ErroreQuota):
        aggiungi_caratteri("lusso", 1, "2026-11", tmp_path / "q.json")
    with pytest.raises(ErroreQuota):
        leggi_uso("2026-11", tmp_path / "q.json").usati_famiglia("lusso")


@pytest.mark.parametrize("contenuto", [
    "{non json",
    "[1, 2]",
    "{}",
    '{"mesi": []}',
    '{"mesi": {"2026-11": []}}',
    '{"mesi": {"2026-11": {"lusso": 1}}}',
    '{"mesi": {"2026-11": {"neural": -5}}}',
    '{"mesi": {"2026-11": {"neural": "tanti"}}}',
    '{"mesi": {"2026-11": {"neural": true}}}',
])
def test_file_rovinato_alza_errore_e_non_viene_toccato(tmp_path, contenuto):
    f = tmp_path / "q.json"
    f.write_text(contenuto, encoding="utf-8")
    with pytest.raises(ErroreQuota, match="non è leggibile"):
        leggi_uso("2026-11", f)
    with pytest.raises(ErroreQuota):
        aggiungi_caratteri(NEURAL, 10, "2026-11", f)
    assert f.read_text(encoding="utf-8") == contenuto  # mai azzerato in silenzio


def test_percorso_nella_radice_dati(tmp_path, monkeypatch):
    monkeypatch.setattr(quote, "radice_dati", lambda: tmp_path)
    assert percorso_quote() == tmp_path / "quote_google.json"
    aggiungi_caratteri(NEURAL, 3)
    assert json.loads((tmp_path / "quote_google.json").read_text(encoding="utf-8"))["mesi"][mese_corrente()]["neural"] == 3
