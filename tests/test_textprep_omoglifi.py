# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Test della regola omoglifi (passo 2a): lettere cirilliche identiche alle latine dentro parole latine."""
from extractors.modelli import Chapter
from textprep import Opzioni, Rapporto, prepara_capitolo
from textprep.omoglifi import sostituisci_omoglifi

O = "о"  # о cirillica
S = "С"  # С cirillica maiuscola
ZH = "ж"  # ж cirillica, senza omoglifo latino


def omo(paragrafi, **kw):
    r = Rapporto()
    return sostituisci_omoglifi(paragrafi, r, **kw), r


def test_parola_mista_torna_latina():
    out, r = omo([f"Il vecchio sped{O} la {S}asa."])
    assert out == ["Il vecchio spedo la Casa."]
    assert r.contatori["omoglifi_sostituiti"] == 2 and not r.da_rivedere
    assert r.car_tolti == 0 and r.car_aggiunti == 0


def test_lettera_isolata_resta_con_nota():
    out, r = omo([f"Tu {O} lui, decidi."])
    assert out == [f"Tu {O} lui, decidi."]
    assert r.contatori["omoglifi_isolati_lasciati"] == 1 and "omoglifi_sostituiti" not in r.contatori
    assert [(n.regola, n.paragrafo) for n in r.da_rivedere] == [("omoglifi", 0)]


def test_parola_tutta_cirillica_non_si_tocca_e_non_fa_nota():
    testo = "Disse Москва piano."
    out, r = omo([testo])
    assert out == [testo] and not r.contatori and not r.da_rivedere


def test_parola_mista_con_lettera_senza_omoglifo_resta():
    testo = f"La parola ab{ZH}c{O} resta."
    out, r = omo([testo])
    assert out == [testo]
    assert r.contatori["omoglifi_miste_lasciate"] == 1 and len(r.da_rivedere) == 1


def test_indice_del_paragrafo_nella_nota():
    _, r = omo(["Niente.", f"Solo {O} qui."])
    assert r.da_rivedere[0].paragrafo == 1


def test_regola_disattivata():
    testo = f"Il vecchio sped{O} la lettera."
    out, r = omo([testo], disattive=frozenset({"omoglifi"}))
    assert out == [testo] and not r.contatori


def test_testo_senza_cirillico_invariato():
    testo = "Così è andata: città, perché, più."
    out, r = omo([testo])
    assert out == [testo] and not r.contatori


def test_nella_pipeline_e_nel_titolo():
    c = Chapter(titolo=f"{S}apitolo uno", testo=f"Il vecchio sped{O} la lettera.", ordine=1, origine="txt")
    p = prepara_capitolo(c)
    assert p.testo == "Il vecchio spedo la lettera."
    assert p.rapporto.contatori["omoglifi_sostituiti"] == 1
    assert p.titolo_parlato.startswith("Capitolo")
    assert prepara_capitolo(c, Opzioni(regole_disattive=frozenset({"omoglifi"}))).testo == f"Il vecchio sped{O} la lettera."
