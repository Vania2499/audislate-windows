# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase L1: validatore e caricatore dei pacchetti lingua."""
import copy
import json

import pytest

from textprep.lingue import PacchettoLinguaError, carica_incorporato, carica_pacchetto, valida_pacchetto

BASE = {
    "schema": 1, "lingua": "fr", "versione": "0.1.0", "stato": "sperimentale",
    "revisione": {"madrelingua": False, "ascolto": False},
    "motori": {"kokoro": {"lang": "fr"}, "piper": {"lang": "fr"}},
    "separatori": {"migliaia": [" "], "decimali": ","},
    "abbreviazioni": [
        {"sigla": "M", "tipo": "titolo", "davanti_nome": "monsieur", "sola": None},
        {"sigla": "Mme", "tipo": "fissa", "espansione": "madame"},
        {"sigla": "etc", "tipo": "chiude_frase", "espansione": "et cetera"},
        {"sigla": "p", "tipo": "riferimento", "indizio": "numero", "espansione": "page",
         "plurale": {"sigla": "pp", "espansione": "pages"}},
        {"sigla": "ex", "tipo": "solo_prima_di_minuscola_o_cifra", "espansione": "exemple", "maiuscole": True},
    ],
    "numeri": {}, "romani": {},
}


def variante(**cambi):
    d = copy.deepcopy(BASE)
    d.update(cambi)
    return d


def rifiutato(dati, campo):
    with pytest.raises(PacchettoLinguaError) as e:
        valida_pacchetto(dati)
    assert campo in str(e.value)
    return str(e.value)


def test_pacchetto_valido():
    p = valida_pacchetto(BASE)
    assert p.lingua == "fr" and len(p.abbreviazioni) == 5 and p.stato == "sperimentale"


def test_minimo_valido():
    p = valida_pacchetto({k: BASE[k] for k in ("schema", "lingua", "versione", "stato", "revisione")})
    assert p.abbreviazioni == () and p.motori == {}


def test_non_oggetto():
    rifiutato([], "radice")


def test_campo_obbligatorio_mancante():
    d = copy.deepcopy(BASE)
    del d["versione"]
    rifiutato(d, "versione")


def test_chiave_sconosciuta():
    rifiutato(variante(regex=".*"), "regex")


@pytest.mark.parametrize("schema", [2, 0, "1", True, 1.0])
def test_schema_non_supportato(schema):
    rifiutato(variante(schema=schema), "schema")


def test_lingua_non_ammessa():
    rifiutato(variante(lingua="it"), "lingua")


@pytest.mark.parametrize("v", ["1", "1.0", "1.0.0.0", "a.b.c", 1, ""])
def test_versione_non_valida(v):
    rifiutato(variante(versione=v), "versione")


def test_stato_sconosciuto():
    rifiutato(variante(stato="ottimo"), "stato")


def test_verificato_richiede_madrelingua():
    rifiutato(variante(stato="verificato"), "stato")
    ok = variante(stato="verificato", revisione={"madrelingua": True, "ascolto": True})
    assert valida_pacchetto(ok).stato == "verificato"


def test_revisione_non_booleana():
    rifiutato(variante(revisione={"madrelingua": "no", "ascolto": False}), "revisione.madrelingua")


def test_motore_sconosciuto():
    rifiutato(variante(motori={"google": {"lang": "fr"}}), "motori.google")


def test_motore_senza_lang():
    rifiutato(variante(motori={"piper": {}}), "motori.piper.lang")


def test_separatori_non_validi():
    rifiutato(variante(separatori={"migliaia": " "}), "separatori.migliaia")
    rifiutato(variante(separatori={"altro": 1}), "separatori.altro")


def _con_abbreviazione(ab):
    return variante(abbreviazioni=[ab])


def test_abbreviazione_tipo_sconosciuto():
    rifiutato(_con_abbreviazione({"sigla": "x", "tipo": "regex", "espansione": "y"}), "abbreviazioni[0].tipo")


def test_abbreviazione_senza_sigla():
    rifiutato(_con_abbreviazione({"tipo": "fissa", "espansione": "y"}), "abbreviazioni[0].sigla")


def test_abbreviazione_campo_mancante():
    rifiutato(_con_abbreviazione({"sigla": "x", "tipo": "fissa"}), "abbreviazioni[0].espansione")
    rifiutato(_con_abbreviazione({"sigla": "M", "tipo": "titolo", "davanti_nome": "m"}), "abbreviazioni[0].sola")


def test_abbreviazione_campo_estraneo():
    rifiutato(_con_abbreviazione({"sigla": "x", "tipo": "fissa", "espansione": "y", "indizio": "numero"}), "abbreviazioni[0].indizio")


def test_abbreviazione_indizio_non_ammesso():
    ab = {"sigla": "p", "tipo": "riferimento", "indizio": "sempre", "espansione": "page"}
    rifiutato(_con_abbreviazione(ab), "abbreviazioni[0].indizio")


def test_abbreviazione_plurale_incompleto():
    ab = {"sigla": "p", "tipo": "riferimento", "indizio": "numero", "espansione": "page", "plurale": {"sigla": "pp"}}
    rifiutato(_con_abbreviazione(ab), "abbreviazioni[0].plurale.espansione")


def test_maiuscole_non_booleano():
    rifiutato(_con_abbreviazione({"sigla": "x", "tipo": "fissa", "espansione": "y", "maiuscole": "si"}), "maiuscole")


def test_testo_troppo_lungo():
    rifiutato(_con_abbreviazione({"sigla": "x", "tipo": "fissa", "espansione": "a" * 201}), "abbreviazioni[0].espansione")


def test_il_messaggio_non_riporta_il_valore():
    segreto = "VALORE-SEGRETO-" + "a" * 200
    msg = rifiutato(_con_abbreviazione({"sigla": "x", "tipo": "fissa", "espansione": segreto}), "espansione")
    assert "VALORE-SEGRETO" not in msg
    msg = rifiutato(variante(stato="VALORE-SEGRETO"), "stato")
    assert "VALORE-SEGRETO" not in msg


def scrivi(cartella, nome, contenuto):
    p = cartella / nome
    p.write_bytes(contenuto if isinstance(contenuto, bytes) else json.dumps(contenuto).encode("utf-8"))
    return p


def test_carica_file_valido(tmp_path):
    assert carica_pacchetto(scrivi(tmp_path, "fr.json", BASE)).lingua == "fr"


def test_file_inesistente(tmp_path):
    with pytest.raises(PacchettoLinguaError):
        carica_pacchetto(tmp_path / "fr.json")


def test_file_troppo_grande(tmp_path):
    d = variante(abbreviazioni=[{"sigla": f"s{i}", "tipo": "fissa", "espansione": "x" * 150} for i in range(2000)])
    with pytest.raises(PacchettoLinguaError, match="troppo grande"):
        carica_pacchetto(scrivi(tmp_path, "fr.json", d))


def test_file_non_utf8(tmp_path):
    with pytest.raises(PacchettoLinguaError, match="UTF-8"):
        carica_pacchetto(scrivi(tmp_path, "fr.json", b"\xff\xfe{}"))


def test_file_non_json(tmp_path):
    with pytest.raises(PacchettoLinguaError, match="JSON"):
        carica_pacchetto(scrivi(tmp_path, "fr.json", b"{non json"))


def test_nome_file_diverso_dalla_lingua(tmp_path):
    with pytest.raises(PacchettoLinguaError, match="nome del file"):
        carica_pacchetto(scrivi(tmp_path, "es.json", BASE))


def test_incorporato_en():
    p = carica_incorporato("en")
    assert p.lingua == "en" and p.stato == "sperimentale"


def test_incorporato_mancante_niente_sostituzione():
    with pytest.raises(PacchettoLinguaError):
        carica_incorporato("xx")
    with pytest.raises(PacchettoLinguaError):
        carica_incorporato("it")


@pytest.mark.parametrize("cambio", [
    lambda v: v.update(finale_uno=[]),
    lambda v: v.update(finale_uno=[["uno"]]),
    lambda v: v.update(finale_uno="uno"),
    lambda v: v["simboli"]["€"].update(dopo_scala=""),
])
def test_valute_chiavi_nuove_rifiutate_se_sbagliate(cambio):
    import pathlib
    import textprep.lingue as _l
    dati = json.loads((pathlib.Path(_l.__file__).parent / "dati" / "es.json").read_text(encoding="utf-8"))
    cambio(dati["numeri"]["valute"])
    with pytest.raises(PacchettoLinguaError):
        valida_pacchetto(dati)


@pytest.mark.parametrize("cambio", [
    lambda o: o.update(ore_finale_uno=[]),
    lambda o: o.update(ore_finale_uno=[["a"]]),
    lambda o: o.update(ore_speciali={"24": {"in_punto": "x", "minuti_sotto_10": "{m}", "minuti": "{m}"}}),
    lambda o: o.update(ore_speciali={"1": {"in_punto": "x", "minuti": "{m}"}}),
    lambda o: o.update(ore_speciali={"1": {"in_punto": "x", "minuti_sotto_10": "senza", "minuti": "{m}"}}),
])
def test_orari_chiavi_nuove_rifiutate_se_sbagliate(cambio):
    import pathlib
    import textprep.lingue as _l
    dati = json.loads((pathlib.Path(_l.__file__).parent / "dati" / "es.json").read_text(encoding="utf-8"))
    cambio(dati["numeri"]["orari"])
    with pytest.raises(PacchettoLinguaError):
        valida_pacchetto(dati)
