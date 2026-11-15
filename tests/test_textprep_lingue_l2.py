# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase L2: cosa fanno i passi italiani di punteggiatura e rimozione su testo inglese (pubblico dominio e frasi di prova).

I casi `xfail` sono difetti noti, documentati in docs/storico/lingue-L2.md: se uno comincia a passare, pytest lo segnala
(strict) e va tolto il marcatore."""
import pytest

from textprep.modelli import Rapporto
from textprep.punteggiatura import normalizza_punteggiatura
from textprep.rimozioni import rimuovi_prudente


def punteggiatura(*paragrafi: str) -> list[str]:
    return normalizza_punteggiatura(list(paragrafi), Rapporto())


def rimozioni(*paragrafi: str, titolo: str = "") -> list[str]:
    return rimuovi_prudente(list(paragrafi), Rapporto(), titolo=titolo)


# --- punteggiatura: neutra ---------------------------------------------------------------------------------------------

@pytest.mark.parametrize("testo", [
    "The boys' toys were left on the Joneses' lawn.",
    "He came—finally—home.",  # trattino lungo senza spazi: resta
])
def test_punteggiatura_non_tocca(testo):
    assert punteggiatura(testo) == [testo]


def test_apostrofi_curvi_diventano_dritti():
    assert punteggiatura("It’s the o’clock news, and I can’t go.") == ["It's the o'clock news, and I can't go."]


def test_virgolette_dritte_usa():
    assert punteggiatura('"Don\'t go," he said.') == ["«Don't go,» he said."]


def test_virgolette_singole_uk():
    assert punteggiatura("‘Where are you going?’ asked Tom. ‘To the shop,’ said Ann.") == [
        "«Where are you going?» asked Tom. «To the shop,» said Ann."]


def test_virgolette_annidate_uk():
    assert punteggiatura("‘She said, “Go home,” and left,’ he told me.") == [
        "«She said, “Go home,” and left,» he told me."]


def test_citazione_usa_che_continua_non_perde_testo():
    # Uso inglese: la citazione resta aperta a fine paragrafo. Il testo non cambia; si segnala solo da rivedere.
    r = Rapporto()
    out = normalizza_punteggiatura(['"First part of a long speech', '"and the second," she said.', "He nodded."], r)
    assert out[0] == '"First part of a long speech'
    assert r.contatori["pun_virgolette_da_rivedere"] == 1


def test_puntini_parentesi_e_spazi():
    out = punteggiatura("He waited... then (to his surprise) the door opened , and she came in")
    assert out == ["He waited… then – to his surprise – the door opened, and she came in."]


def test_puntini_con_punto_vanno_da_rivedere_senza_cambiare():
    r = Rapporto()
    out = normalizza_punteggiatura(["He waited.... Then he left."], r)
    assert out == ["He waited.... Then he left."]
    assert r.contatori["pun_puntini_da_rivedere"] == 1


def test_apostrofo_iniziale_fuori_da_citazione():
    assert punteggiatura("’Twas the night, and ’em all slept.") == ["'Twas the night, and 'em all slept."]


def test_apostrofo_iniziale_dentro_citazione_singola():
    out = punteggiatura("‘I can’t say I know ’em well,’ said she.")
    assert out == ["«I can't say I know 'em well,» said she."]


def test_citazione_singola_italiana_non_cambia():
    assert punteggiatura("Disse ‘vieni qui’ e uscì.") == ["Disse «vieni qui» e uscì."]


# --- rimozioni: neutre -------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("testo", [
    "Copyright © 1813 by Jane Austen. All rights reserved.",
    "Published by Penguin Books, London",
    "Printed in Great Britain",
    "ISBN 978-0-14-143951-8",
    "Page 12",
])
def test_colophon_inglese_si_toglie(testo):
    assert rimozioni(testo, "Text that stays in the chapter.") == ["Text that stays in the chapter."]


def test_titolo_ripetuto_e_richiamo_di_nota():
    out = rimozioni("CHAPTER I", "She read the notes[12] and went on.", titolo="Chapter I")
    assert out == ["She read the notes and went on."]


def test_bibliografia_di_tre_voci_con_anno():
    voci = ["Austen, Jane (1813), Pride and Prejudice, Penguin Books.",
            "Smith, John (1999), A History of Novels, Oxford University Press.",
            "Brown, Mary (2001), Letters, Cambridge University Press."]
    assert rimozioni("Real text here.", *voci) == ["Real text here."]


def test_published_by_dentro_una_frase_resta():
    t = "The book was published by Penguin in 1813 and sold well in London, where Mr. Darcy lived."
    assert rimozioni(t, "More text.") == [t, "More text."]


def test_anno_in_un_paragrafo_narrativo_resta():
    t = "London, Victoria Street, 1861 was the year when the house was built, and everyone remembered it well."
    assert rimozioni(t, "More text.") == [t, "More text."]


# --- rimozioni: difetti noti -------------------------------------------------------------------------------------------

@pytest.mark.parametrize("testo", [
    "Published by royal decree, the law came into force that spring.",
    "Printed in haste, the leaflets were full of errors and nobody cared.",
    "Copyright, said the lawyer, was a modern invention.",
])
def test_frase_narrativa_che_inizia_come_un_colophon(testo):
    assert rimozioni(testo, "More text.") == [testo, "More text."]


@pytest.mark.parametrize("testo", [
    "Published by Penguin Books, London",
    "Printed in Great Britain, 1998",
    "Copyright, Jane Austen Estate",
    "Pubblicato da Einaudi, Torino",
])
def test_colophon_vero_con_virgola_si_toglie_ancora(testo):
    assert rimozioni(testo, "More text.") == ["More text."]


def test_pubblicato_da_dentro_la_frase_resta():
    t = "Il libro fu pubblicato da Einaudi, poi ristampato più volte, e tutti lo lessero."
    assert rimozioni(t, "Altro.") == [t, "Altro."]


@pytest.mark.parametrize("intestazione", ["Bibliography", "References", "Works Cited", "Further reading",
                                          "Index of names"])
def test_intestazione_inglese_della_bibliografia(intestazione):
    out = rimozioni("Real text here.", intestazione, "Austen, Jane (1813), Pride and Prejudice, Penguin Books.")
    assert out == ["Real text here."]


def test_references_come_titolo_di_capitolo_seguito_da_prosa_resta():
    par = ["References", "She had read the letter twice before she understood what it meant for them all."]
    assert rimozioni(*par) == par
