# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Test del passo 2c: abbreviazioni espanse nel parlato."""
import pytest

from extractors.modelli import Chapter
from textprep import Opzioni, Rapporto, prepara_capitolo
from textprep.abbreviazioni import GRUPPI, espandi_abbreviazioni
from textprep.modelli import non_spazi


def esp(testo, **kw):
    return espandi_abbreviazioni([testo], Rapporto(), **kw)[0]


# ---------- caso di riferimento di CLAUDE.md ----------

def test_ecc_poi_non_fonde_le_due_frasi():
    assert esp("Comprò mele, pere, ecc. Poi tornò a casa.") == "Comprò mele, pere, eccetera. Poi tornò a casa."


# ---------- eccetera ----------

@pytest.mark.parametrize("prima, dopo", [
    ("mele ecc. e pere", "mele eccetera e pere"),                 # il punto non chiude la frase
    ("mele ecc., pere", "mele eccetera, pere"),
    ("(mele, pere ecc.) e altro", "(mele, pere eccetera) e altro"),
    ("e così via, ecc.", "e così via, eccetera."),                # fine paragrafo: il punto resta
    ("mele, etc. Poi", "mele, eccetera. Poi"),
    ("mele ecc. «Poi» disse", "mele eccetera. «Poi» disse"),      # davanti a un'apertura il punto resta
    ("mele ecc. 5 volte", "mele eccetera 5 volte"),
    ("Ecc. Poi", "Eccetera. Poi"),                                # maiuscola conservata
])
def test_eccetera(prima, dopo):
    assert esp(prima) == dopo


@pytest.mark.parametrize("testo", ["Il becc. di Rossi", "Vide l'ecco. Poi", "pecc. 4", "ecc senza punto"])
def test_eccetera_non_dentro_altre_parole(testo):
    assert esp(testo) == testo


# ---------- titoli ----------

@pytest.mark.parametrize("prima, dopo", [
    ("Il Dott. Rossi e la dott.ssa Bianchi", "Il Dottor Rossi e la dottoressa Bianchi"),
    ("Il prof. Verdi e la prof.ssa Neri", "Il professor Verdi e la professoressa Neri"),
    ("Sig. Rossi, sig.ra Bianchi, sig.na Verdi", "Signor Rossi, signora Bianchi, signorina Verdi"),
    ("Sigg. Rossi e Bianchi", "Signori Rossi e Bianchi"),
    ("L'Avv. Conti e l'ing. Neri", "L'Avvocato Conti e l'ingegner Neri"),
    ("l'arch. Rossi, il geom. Bianchi, il rag. Neri, mons. Verdi",
     "l'architetto Rossi, il geometra Bianchi, il ragionier Neri, monsignor Verdi"),
])
def test_titoli_davanti_a_un_nome(prima, dopo):
    assert esp(prima) == dopo


@pytest.mark.parametrize("prima, dopo", [
    ("il dott. è uscito", "il dottore è uscito"),
    ("chiamò il dott.", "chiamò il dottore."),                    # fine paragrafo: il punto resta
    ("il prof., stanco, uscì", "il professore, stanco, uscì"),
    ("l'ing. e il capo", "l'ingegnere e il capo"),
])
def test_titoli_senza_un_nome(prima, dopo):
    assert esp(prima) == dopo


@pytest.mark.parametrize("testo", ["l'arch. di una volta", "il geom. e il rag.", "Il suo mons. veniva"])
def test_titoli_incerti_senza_un_nome_non_si_toccano(testo):
    assert esp(testo) == testo


# ---------- riferimenti ----------

@pytest.mark.parametrize("prima, dopo", [
    ("cap. 3", "capitolo 3"), ("Cap. IV", "Capitolo IV"), ("capp. 3-5", "capitoli 3-5"),
    ("pag. 12", "pagina 12"), ("pagg. 12-14", "pagine 12-14"), ("pp. 12-14", "pagine 12-14"), ("p. 12", "pagina 12"),
    ("vol. 2", "volume 2"), ("voll. 2-3", "volumi 2-3"), ("vol. III", "volume III"),
    ("art. 5", "articolo 5"), ("artt. 5-7", "articoli 5-7"), ("sez. 2", "sezione 2"), ("sez. II", "sezione II"),
    ("par. 3", "paragrafo 3"), ("fig. 4", "figura 4"), ("figg. 4-5", "figure 4-5"), ("tab. 2", "tabella 2"),
    ("tav. 1", "tavola 1"), ("n. 7", "numero 7"), ("nn. 7-9", "numeri 7-9"),
    ("nel sec. XIX", "nel secolo XIX"), ("nei secc. XV-XVI", "nei secoli XV-XVI"),
    ("Fig. 3 e Tab. 2", "Figura 3 e Tabella 2"),
])
def test_riferimenti_con_il_numero(prima, dopo):
    assert esp(prima) == dopo


@pytest.mark.parametrize("testo", [
    "il cap. della squadra",       # nessun numero: è un'altra parola
    "il cap. di squadra",          # «di» non è un numero romano
    "premi il tasto Tab. Maiusc+Tab",   # nel manuale: «Tab» è un tasto
    "la tab. è piena",
    "Mario S.p.A. 12",
    "K. aprì la porta. K. tacque.",     # l'iniziale del protagonista
    "S. Francesco d'Assisi",
    "Era il n. d'ordine",
])
def test_riferimenti_senza_indizio_non_si_toccano(testo):
    assert esp(testo) == testo


# ---------- per esempio, confronta, circa, era ----------

@pytest.mark.parametrize("prima, dopo", [
    ("ad es. un cane", "ad esempio un cane"),
    ("per es., il cane", "per esempio, il cane"),
    ("p. es. il cane", "per esempio il cane"),
    ("es. 5", "esempio 5"),
    ("Es. di frase", "Esempio di frase"),
    ("cfr. Rossi", "confronta Rossi"),
    ("Cfr. pag. 3", "Confronta pagina 3"),
    ("ca. 50 anni", "circa 50 anni"),
])
def test_esempio_confronta_circa(prima, dopo):
    assert esp(prima) == dopo


@pytest.mark.parametrize("testo", ["es. Rossi", "il ca. di squadra", "Una frase con ca. senza numero"])
def test_esempio_e_circa_senza_indizio(testo):
    assert esp(testo) == testo


@pytest.mark.parametrize("prima, dopo", [
    ("nel 44 a.C. Poi", "nel 44 avanti Cristo. Poi"),
    ("nel 44 a. C. Poi", "nel 44 avanti Cristo. Poi"),         # come nel saggio reale
    ("nel 79 d.C.", "nel 79 dopo Cristo."),
    ("nel 79 d. C., e poi", "nel 79 dopo Cristo, e poi"),
    ("tra il 500 a.C. e il 100 d.C. circa", "tra il 500 avanti Cristo e il 100 dopo Cristo circa"),
])
def test_era(prima, dopo):
    assert esp(prima) == dopo


@pytest.mark.parametrize("testo", ["Il tifoso dell'A.C. Milan", "i fumetti D.C. Comics", "a.c. minuscola", "Nel 1990 a Roma c. 5"])
def test_era_non_si_confonde_con_altre_sigle(testo):
    assert esp(testo) == testo


# ---------- rapporto, opzioni, pipeline ----------

def test_rapporto_conta_per_gruppo():
    r = Rapporto()
    out = espandi_abbreviazioni(["Il Dott. Rossi, ecc. Poi cap. 3 e fig. 2, nel 44 a.C. Fine."], r)
    assert out == ["Il Dottor Rossi, eccetera. Poi capitolo 3 e figura 2, nel 44 avanti Cristo. Fine."]
    assert (r.contatori["abb_titoli"], r.contatori["abb_eccetera"], r.contatori["abb_riferimenti"],
            r.contatori["abb_era"]) == (1, 1, 2, 1)


def test_i_conti_dei_caratteri_quadrano():
    prima = ["Il Dott. Rossi, ecc. Poi cap. 3, nel 44 a. C. e ad es. oggi, cfr. pag. 5."]
    r = Rapporto()
    dopo = espandi_abbreviazioni(prima, r)
    assert non_spazi(prima[0]) - r.car_tolti + r.car_aggiunti == non_spazi(dopo[0])


@pytest.mark.parametrize("gruppo, testo", [
    ("eccetera", "mele ecc."), ("titoli", "Dott. Rossi"), ("riferimenti", "cap. 3"), ("esempio", "ad es. un cane"),
    ("confronta", "cfr. Rossi"), ("circa", "ca. 50"), ("era", "44 a.C."),
])
def test_si_puo_disattivare_un_gruppo(gruppo, testo):
    assert gruppo in GRUPPI
    assert esp(testo, disattive=frozenset({gruppo})) == testo
    assert esp(testo) != testo


def test_idempotente():
    una = esp("Il Dott. Rossi, ecc. Poi cap. 3, nel 44 a. C. e p. es. oggi, cfr. pag. 5, ecc.")
    assert esp(una) == una


def test_senza_abbreviazioni_il_testo_non_cambia():
    t = "Era una sera d'autunno e la città dormiva già. K. camminava lungo il fiume."
    r = Rapporto()
    assert espandi_abbreviazioni([t], r) == [t] and not r.contatori


def test_nella_pipeline():
    c = Chapter("C", "Il Dott. Rossi comprò mele, pere, ecc. Poi lesse cap. 3.\n\nFine, ecc.", 0, "txt:x")
    p = prepara_capitolo(c)
    assert p.paragrafi == ["Il Dottor Rossi comprò mele, pere, eccetera. Poi lesse capitolo tre.", "Fine, eccetera."]
    assert p.rapporto.contatori["abb_eccetera"] == 2  # il «3» lo legge in lettere il passo 2d
    off = prepara_capitolo(c, Opzioni(regole_disattive=frozenset(GRUPPI)))
    assert off.paragrafi[1] == "Fine, ecc."
