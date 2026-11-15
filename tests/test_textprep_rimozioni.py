# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Test del passo 2b: rimozioni prudenti. Si toglie solo ciò che è chiaramente estraneo, e si registra."""
import pytest

from extractors.modelli import Chapter
from textprep import Opzioni, Rapporto, prepara_capitolo
from textprep.modelli import non_spazi
from textprep.rimozioni import REGOLE, rimuovi_prudente

NARRATIVA = ("Era una sera d'autunno e la città dormiva già, ma lui, perché non riusciva a prendere sonno, "
             "camminava lungo il fiume pensando a ciò che era accaduto più di vent'anni prima.")


def pulisci(*paragrafi, disattive=frozenset()):
    r = Rapporto()
    return rimuovi_prudente(list(paragrafi), r, disattive), r


def tolti(*paragrafi):
    return [x.testo for x in pulisci(*paragrafi)[1].rimossi]


# ---------- casi di riferimento di CLAUDE.md ----------

def test_torino_vittorio_emanuele_con_anno_1861_non_sparisce():
    p = ("Torino, Vittorio Emanuele II, re di Sardegna, fu proclamato re d'Italia dal primo parlamento "
         "nazionale il 17 marzo 1861.")
    assert pulisci(NARRATIVA, p, NARRATIVA)[0] == [NARRATIVA, p, NARRATIVA]
    assert pulisci(p, p, p)[0] == [p, p, p]  # nemmeno in serie di tre: un anno nudo non basta


def test_pubblicato_da_einaudi_dentro_una_frase_narrativa_non_si_cancella():
    p = "Il romanzo fu pubblicato da Einaudi nel 1950 e tradotto subito in molte lingue."
    assert pulisci(p)[0] == [p]
    assert pulisci("Pubblicato da Einaudi, Torino.")[0] == []  # a inizio paragrafo, breve: colophon


# ---------- colophon, ISBN ----------

@pytest.mark.parametrize("colophon", [
    "ISBN 978-88-06-12345-6",
    "ISBN-13: 978-88-06-12345-6",
    "© 2020 Mondadori. Tutti i diritti riservati.",
    "Copyright 2019 Mario Rossi",
    "Copyright © 2019 Mario Rossi",
    "Prima edizione: marzo 1950",
    "Stampato in Italia",
    "Printed in Italy",
    "Titolo originale: The Old Man",
    "Tutti i diritti riservati. Vietata la riproduzione anche parziale.",
])
def test_colophon_breve_si_toglie(colophon):
    assert pulisci(NARRATIVA, colophon, NARRATIVA)[0] == [NARRATIVA, NARRATIVA]


@pytest.mark.parametrize("frase", [
    "Il copyright della canzone era di suo padre.",       # la parola in una frase
    "La prima edizione andò a ruba in una settimana.",   # «prima edizione» non a inizio paragrafo
    "Lesse l'ISBN sul retro e sorrise.",                 # senza il numero non è un ISBN
])
def test_frasi_che_nominano_colophon_restano(frase):
    assert pulisci(frase)[0] == [frase]


@pytest.mark.parametrize("colophon", ["© Mario Rossi", "Mario Rossi © 2020", "Libro, 2020 © Mondadori", "© 2020"])
def test_simbolo_di_copyright_a_inizio_o_con_anno_e_un_colophon(colophon):
    assert pulisci(NARRATIVA, colophon)[0] == [NARRATIVA]


@pytest.mark.parametrize("frase", [
    "Il simbolo © si inserisce dal menu Inserisci, Carattere speciale.",
    "Tra i simboli disponibili ci sono ©, ® e ™, utili nei documenti commerciali.",
])
def test_simbolo_di_copyright_dentro_una_frase_resta(frase):
    # falso positivo trovato nel manuale di LibreOffice: il simbolo descritto come funzione del programma
    assert pulisci(frase)[0] == [frase]


def test_stampato_in_fretta_a_inizio_paragrafo_e_una_frase_e_resta():
    # Corretto in L2L3: «Stampato in…» con una virgola seguita da minuscola è una frase narrativa (prima era tolto).
    frase = "Stampato in fretta, il manifesto copriva il muro."
    assert pulisci(frase)[0] == [frase]


def test_colophon_breve_a_inizio_paragrafo_si_toglie_ancora():
    out, r = pulisci("Stampato in Italia, Milano")
    assert out == [] and r.rimossi[0].regola == "legale"


def test_paragrafo_lungo_non_si_tocca_mai_per_un_solo_indizio():
    lungo = NARRATIVA + " Tutti i diritti riservati. " + NARRATIVA
    assert len(lungo) > 200 and pulisci(lungo)[0] == [lungo]
    isbn = NARRATIVA + " ISBN 978-88-06-12345-6 " + NARRATIVA
    assert pulisci(isbn)[0] == [isbn]


# ---------- separatori, numeri di pagina ----------

@pytest.mark.parametrize("sep", ["* * *", "***", "---", "- - -", "~~~", "• • •", "===", "— — —", "___"])
def test_separatori_decorativi_si_tolgono(sep):
    assert pulisci("Prima.", sep, "Dopo.")[0] == ["Prima.", "Dopo."]


@pytest.mark.parametrize("resta", ["...", "…", "—", "--", "a * b * c", "- - -a"])
def test_pause_e_trattini_restano(resta):
    assert pulisci("Prima.", resta, "Dopo.")[0] == ["Prima.", resta, "Dopo."]


@pytest.mark.parametrize("pagina", ["Pagina 12", "pag. 7", "Page 3", "p. 45", "- 12 -", "– 45 –"])
def test_numero_di_pagina_esplicito_si_toglie(pagina):
    assert pulisci("Prima.", pagina, "Dopo.")[0] == ["Prima.", "Dopo."]


@pytest.mark.parametrize("resta", ["12", "1984", "Pagina 12 del diario era strappata.", "Il 1998 fu un anno", "XIV"])
def test_numeri_isolati_e_frasi_restano(resta):
    assert pulisci("Prima.", resta, "Dopo.")[0] == ["Prima.", resta, "Dopo."]


# ---------- indici puntinati ----------

@pytest.mark.parametrize("voce", ["Capitolo 1 ........ 12", "Capitolo 2 . . . . . . . 20", "Prefazione ……… 3"])
def test_voce_di_indice_puntinata_si_toglie(voce):
    assert pulisci("Prima.", voce, "Dopo.")[0] == ["Prima.", "Dopo."]


def test_voci_di_indice_incollate_in_un_paragrafo():
    blocco = ("Capitolo 1 Il re dei relitti .......... 12 Capitolo 2 Il segreto della mappa strappata ........... 20 "
              "Capitolo 3 L'orizzonte in fiamme ............. 31 Capitolo 4 Il silenzio degli abissi .......... 45 "
              "Capitolo 5 L'isola dei mille denti ............ 58 Capitolo 6 Il ritorno a casa ........... 70")
    assert len(blocco) > 200 and pulisci("Prima.", blocco, "Dopo.")[0] == ["Prima.", "Dopo."]


@pytest.mark.parametrize("frase", ["Aspettò... 12 minuti e poi se ne andò.", "Non so... 3", "Disse: «Aspetta...» 4 volte."])
def test_puntini_di_sospensione_nella_narrazione_restano(frase):
    assert pulisci(frase)[0] == [frase]


# ---------- richiami di nota ----------

def test_richiami_di_nota_si_tolgono_e_si_registrano():
    out, r = pulisci("Una frase con una nota[12], e un'altra [nota 3].", "[7]", "Resta (1) e [a] e [...] qui.")
    assert out == ["Una frase con una nota, e un'altra.", "Resta (1) e [a] e [...] qui."]
    assert r.contatori["rim_richiami_nota"] == 3
    assert [x.testo for x in r.rimossi] == ["[12]", "[nota 3]", "[7]"]  # in ordine di apparizione
    assert [x.paragrafo for x in r.rimossi] == [0, 0, 1]


def test_richiamo_attaccato_dopo_la_punteggiatura():
    assert pulisci("Fine della frase.[3] Un'altra frase,[4] qui.")[0] == ["Fine della frase. Un'altra frase, qui."]


@pytest.mark.parametrize("testo", [
    "Una frase [1] con un numero tra parentesi quadre staccato.",
    "Si numerano le voci (per esempio [1], [2], ...) di un elenco.",
    "[1] Un paragrafo che comincia con un numero tra quadre.",
])
def test_numero_tra_quadre_staccato_non_e_un_richiamo(testo):
    assert pulisci(testo)[0] == [testo]


# ---------- bibliografie e indici dei nomi ----------

VOCI = ["Eco, Umberto (1980), Il nome della rosa, Bompiani, Milano.",
        "Calvino, Italo (1972), Le città invisibili, Einaudi, Torino.",
        "Levi, Primo (1947), Se questo è un uomo, De Silva, Torino."]


def test_bibliografia_con_intestazione_si_toglie_il_resto_resta():
    out, r = pulisci(NARRATIVA, "Bibliografia", *VOCI, NARRATIVA)
    assert out == [NARRATIVA, NARRATIVA]
    assert r.contatori["rim_bibliografia"] == 4


def test_dopo_l_intestazione_bastano_voci_meno_regolari():
    out, _ = pulisci("Bibliografia", "Rossi M. (2004) Titolo del libro, Milano.", "Bianchi G., La storia, Roma 1999.",
                     NARRATIVA)
    assert out == [NARRATIVA]


def test_intestazione_senza_voci_resta():
    assert pulisci("Bibliografia", NARRATIVA)[0] == ["Bibliografia", NARRATIVA]


def test_serie_di_voci_senza_intestazione_solo_se_almeno_tre():
    assert pulisci(NARRATIVA, *VOCI, NARRATIVA)[0] == [NARRATIVA, NARRATIVA]
    assert pulisci(NARRATIVA, *VOCI[:2], NARRATIVA)[0] == [NARRATIVA, *VOCI[:2], NARRATIVA]  # due non bastano


def test_voci_numerate():
    voci = ["[1] Rossi, Mario, 2004. Il libro, Einaudi.", "[2] Bianchi, Anna, 1999. Un altro, Laterza, ed. 2.",
            "[3] Verdi, Luca, 2010. Terzo, Mulino, pp. 1-20."]
    assert pulisci(NARRATIVA, *voci, NARRATIVA)[0] == [NARRATIVA, NARRATIVA]


def test_indice_dei_nomi():
    nomi = ["Dante Alighieri, 12, 45, 78-82", "Manzoni, Alessandro, pp. 10, 15; 33", "Verga, Giovanni, 101, 140-142"]
    assert pulisci(NARRATIVA, *nomi, NARRATIVA)[0] == [NARRATIVA, NARRATIVA]
    assert pulisci("Indice dei nomi", "Dante Alighieri, 12, 45")[0] == []  # dopo l'intestazione basta una voce
    assert pulisci("Roma, 45 anni fa.")[0] == ["Roma, 45 anni fa."]


def test_voce_di_bibliografia_lunga_non_si_toglie():
    lunga = ("Eco, Umberto (1980), " + "Il nome della rosa e molto altro ancora. " * 8).strip()
    assert len(lunga) > 250 and pulisci(lunga, lunga, lunga)[0] == [lunga, lunga, lunga]


# ---------- registro, conti, opzioni, pipeline ----------

def test_ogni_rimozione_e_registrata_con_regola_indice_e_testo():
    _, r = pulisci(NARRATIVA, "* * *", "Pagina 3", "ISBN 978-88-06-12345-6")
    assert [(x.regola, x.paragrafo, x.testo) for x in r.rimossi] == [
        ("separatori", 1, "* * *"), ("pagina", 2, "Pagina 3"), ("isbn", 3, "ISBN 978-88-06-12345-6")]
    assert r.contatori["rim_separatori"] == r.contatori["rim_pagina"] == r.contatori["rim_isbn"] == 1


def test_i_conti_dei_caratteri_quadrano():
    par = [NARRATIVA, "* * *", "Bibliografia", *VOCI, "Una frase [4] qui.", "© 2020 Mondadori"]
    r = Rapporto()
    out = rimuovi_prudente(par, r)
    assert non_spazi("".join(par)) - r.car_tolti + r.car_aggiunti == non_spazi("".join(out))
    assert r.car_tolti == sum(non_spazi(x.testo) for x in r.rimossi)


@pytest.mark.parametrize("regola, testo", [
    ("separatori", "* * *"), ("pagina", "Pagina 3"), ("indice_puntinato", "Cap. 1 ......... 3"),
    ("isbn", "ISBN 978-88-06-12345-6"), ("legale", "© 2020 Mondadori"),
])
def test_si_puo_disattivare_una_regola(regola, testo):
    assert regola in REGOLE
    assert pulisci("Prima.", testo, "Dopo.", disattive=frozenset({regola}))[0] == ["Prima.", testo, "Dopo."]


def test_disattivare_bibliografia_e_richiami():
    assert pulisci("Bibliografia", *VOCI, disattive=frozenset({"bibliografia"}))[0] == ["Bibliografia", *VOCI]
    assert pulisci("Frase [1].", disattive=frozenset({"richiami_nota"}))[0] == ["Frase [1]."]


def test_idempotente():
    par = [NARRATIVA, "* * *", "Bibliografia", *VOCI, "Una frase [4] qui.", "© 2020 Mondadori", "Pagina 4"]
    una = rimuovi_prudente(par, Rapporto())
    assert rimuovi_prudente(una, Rapporto()) == una


def test_nella_pipeline_capitolo_di_solo_colophon_non_si_legge():
    c = Chapter("Colophon", "© 2020 Mondadori\n\nISBN 978-88-06-12345-6\n\nStampato in Italia", 0, "txt:x", tipo="altro")
    p = prepara_capitolo(c)
    assert not p.letto and "rimozioni" in p.motivo_esclusione and p.paragrafi == []
    assert p.rapporto.contatori["rim_legale"] == 2 and p.rapporto.contatori["rim_isbn"] == 1


def test_nella_pipeline_capitolo_normale_con_un_colophon_in_testa():
    c = Chapter("Copyright", f"© 2020 Mondadori. Tutti i diritti riservati.\n\n{NARRATIVA}", 0, "txt:x", tipo="altro")
    p = prepara_capitolo(c)
    assert p.letto and p.paragrafi == [NARRATIVA]


def test_nella_pipeline_le_regole_disattivate_non_agiscono():
    c = Chapter("Capitolo", f"Frase [1].\n\n* * *\n\n{NARRATIVA}", 0, "txt:x")
    p = prepara_capitolo(c, Opzioni(regole_disattive=frozenset({"separatori", "richiami_nota", "cardinali", "residui"})))
    assert p.paragrafi == ["Frase [1].", "* * *", NARRATIVA]


# ---------- titolo ripetuto come primo paragrafo ----------

def _con_titolo(titolo, *paragrafi, disattive=frozenset()):
    r = Rapporto()
    return rimuovi_prudente(list(paragrafi), r, disattive, titolo), r


@pytest.mark.parametrize("titolo, primo", [
    ("Capitolo 1", "Capitolo 1"), ("Capitolo 1", "CAPITOLO 1."), ("Il vecchio", "  Il  vecchio "),
    ("L'arrivo", "L’arrivo!"),
])
def test_titolo_ripetuto_come_primo_paragrafo_si_toglie(titolo, primo):
    out, r = _con_titolo(titolo, primo, NARRATIVA)
    assert out == [NARRATIVA]
    assert [(x.regola, x.testo) for x in r.rimossi] == [("titolo_ripetuto", primo)]
    assert r.contatori["rim_titolo_ripetuto"] == 1


def test_titolo_ripetuto_non_tocca_i_casi_dubbi():
    assert _con_titolo("Capitolo 1", "Capitolo 1")[0] == ["Capitolo 1"]  # resta solo il titolo: si tiene
    assert _con_titolo("L'arrivo", "Capitolo 1 – L'arrivo", NARRATIVA)[0] == ["Capitolo 1 – L'arrivo", NARRATIVA]
    assert _con_titolo("Capitolo 1", NARRATIVA, "Capitolo 1")[0] == [NARRATIVA, "Capitolo 1"]  # non è il primo
    frase = "Capitolo 1 si apre con una lunga descrizione."
    assert _con_titolo("Capitolo 1", frase, NARRATIVA)[0] == [frase, NARRATIVA]
    assert _con_titolo("", "Capitolo 1", NARRATIVA)[0] == ["Capitolo 1", NARRATIVA]
    assert _con_titolo("...", "...", NARRATIVA)[0] == ["...", NARRATIVA]  # titolo senza lettere né cifre


def test_titolo_ripetuto_si_disattiva():
    p = ["Il vecchio", NARRATIVA]
    assert "titolo_ripetuto" in REGOLE
    assert _con_titolo("Il vecchio", *p, disattive=frozenset({"titolo_ripetuto"}))[0] == p


def test_titolo_ripetuto_nel_capitolo_preparato():
    c = Chapter(titolo="Il vecchio", testo=f"Il vecchio\n\n{NARRATIVA}", ordine=1, origine="epub:a.xhtml")
    p = prepara_capitolo(c)
    assert len(p.paragrafi) == 1 and not p.paragrafi[0].startswith("Il vecchio")
    assert p.titolo_parlato.startswith("Il vecchio")
    assert p.rapporto.contatori["rim_titolo_ripetuto"] == 1
    assert prepara_capitolo(c, Opzioni(regole_disattive=frozenset({"titolo_ripetuto"}))).paragrafi[0] == "Il vecchio."
    sotto = Chapter(titolo="Il vecchio", testo=f"Capitolo 1\n\n{NARRATIVA}", ordine=1, origine="txt:1")
    assert prepara_capitolo(sotto).paragrafi[0] == "Capitolo uno."  # il titolo vero sta sotto «Capitolo N»: non si tocca
