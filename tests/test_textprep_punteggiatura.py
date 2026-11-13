# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Test del passo 2e, regola 1: virgolette e apostrofi."""
import pytest

from extractors.modelli import Chapter
from textprep import Opzioni, Rapporto, prepara_capitolo
from textprep.modelli import non_spazi
from textprep.punteggiatura import REGOLE
from textprep.punteggiatura import normalizza_punteggiatura as _normalizza


def normalizza_punteggiatura(paragrafi, rapporto, disattive=frozenset(), parentesi_come="lascia"):
    """Nei test delle regole 1-5 il punto mancante (regola 6) è disattivato: ogni test misura solo la sua regola.
    La regola 6 si prova più sotto, con `_normalizza` direttamente."""
    return _normalizza(paragrafi, rapporto, frozenset(disattive) | {"punto"}, parentesi_come)


def norm(testo, **kw):
    return normalizza_punteggiatura([testo], Rapporto(), **kw)[0]


# ---------- virgolette ----------

@pytest.mark.parametrize("prima, dopo", [
    ("“Vieni” disse", "«Vieni» disse"),
    ('"Vieni" disse', "«Vieni» disse"),
    ("«Vieni» disse", "«Vieni» disse"),                                   # già in forma finale
    ("“Dice ‘ciao’ a tutti” e partì", "«Dice “ciao” a tutti» e partì"),  # citazione dentro citazione
    ("«Dice “ciao” a tutti»", "«Dice “ciao” a tutti»"),
    ("«Dice \"ciao\" a tutti»", "«Dice “ciao” a tutti»"),
    ("Disse: „ciao“ e partì", "Disse: «ciao» e partì"),
    ("(“sì”) e basta", "(«sì») e basta"),                                  # apertura dopo parentesi
])
def test_virgolette_unificate(prima, dopo):
    assert norm(prima) == dopo


# ---------- apostrofi ----------

@pytest.mark.parametrize("prima, dopo", [
    ("L’amico d’infanzia dell’autore", "L'amico d'infanzia dell'autore"),
    ("Nel ’45 e po’ dopo", "Nel '45 e po' dopo"),
    ("È l´amico", "È l'amico"),
    ("“L’amico” disse", "«L'amico» disse"),                               # ’ tra lettere non chiude
    ("“Dice ‘l’amico’ a tutti”", "«Dice “l'amico” a tutti»"),
])
def test_apostrofi(prima, dopo):
    assert norm(prima) == dopo


def test_accento_grave_isolato_non_e_un_apostrofo():
    assert norm("a `b` c") == "a `b` c"


# ---------- casi da non toccare / da rivedere ----------

@pytest.mark.parametrize("testo", ['Misura 5" e basta', 'Uno " solo'])
def test_virgolette_dritte_dispari_restano(testo):
    r = Rapporto()
    assert normalizza_punteggiatura([testo], r)[0] == testo
    assert r.contatori["pun_virgolette_da_rivedere"] == 1
    assert len(r.da_rivedere) == 1 and r.da_rivedere[0].regola == "pun_virgolette"


@pytest.mark.parametrize("prima, dopo", [
    ("“Non chiusa", "«Non chiusa"),
    ("Chiusa” senza", "Chiusa» senza"),
])
def test_non_bilanciate_si_convertono_e_si_segnalano(prima, dopo):
    r = Rapporto()
    assert normalizza_punteggiatura([prima], r)[0] == dopo
    assert r.contatori["pun_virgolette_da_rivedere"] == 1
    assert r.da_rivedere[0].paragrafo == 0


def test_paragrafo_bilanciato_non_finisce_in_da_rivedere():
    r = Rapporto()
    normalizza_punteggiatura(["“Vieni” disse", "Poi uscì."], r)
    assert not r.da_rivedere and "pun_virgolette_da_rivedere" not in r.contatori


def test_indice_del_paragrafo_nella_nota():
    r = Rapporto()
    normalizza_punteggiatura(["Tutto bene.", "“Aperta", "Fine."], r)
    assert [n.paragrafo for n in r.da_rivedere] == [1]


# ---------- rapporto, regole disattivabili ----------

def test_disattivare_le_virgolette():
    assert norm("“Vieni” disse", disattive=frozenset({"virgolette"})) == "“Vieni” disse"


def test_disattivare_gli_apostrofi():
    assert norm("L’amico", disattive=frozenset({"apostrofi"})) == "L’amico"


def test_contatori_del_rapporto():
    r = Rapporto()
    normalizza_punteggiatura(["“L’amico” disse"], r)
    assert r.contatori["pun_virgolette"] == 2 and r.contatori["pun_apostrofi"] == 1


def test_nessun_carattere_perso_o_aggiunto():
    testo = "“Dice ‘l’amico’ a tutti” e \"poi\" «via», nel ’45."
    r = Rapporto()
    dopo = normalizza_punteggiatura([testo], r)[0]
    assert len(dopo) == len(testo) and non_spazi(dopo) == non_spazi(testo)
    assert r.car_tolti == 0 and r.car_aggiunti == 0


def test_ripetibile():
    una = norm("“Dice ‘l’amico’ a tutti” e \"poi\" nel ’45")
    assert norm(una) == una


# ---------- nella pipeline ----------

def test_nella_pipeline_dopo_i_numeri():
    c = Chapter(titolo="Uno", testo="“Nel ’45 c’erano 3 case”, disse.", ordine=1, origine="txt")
    p = prepara_capitolo(c)
    assert p.paragrafi == ["«Nel quarantacinque c'erano tre case», disse."]
    assert p.rapporto.contatori["pun_virgolette"] == 2


def test_nella_pipeline_regola_disattivata():
    c = Chapter(titolo="Uno", testo="“Vieni” disse.", ordine=1, origine="txt")
    p = prepara_capitolo(c, Opzioni(regole_disattive=frozenset({"virgolette"})))
    assert p.testo == "“Vieni” disse."


# ---------- citazioni su più paragrafi (si guarda un solo paragrafo avanti) ----------

def norm_par(paragrafi, **kw):
    r = Rapporto()
    return normalizza_punteggiatura(paragrafi, r, **kw), r


def test_citazione_ripresa_con_apertura_non_si_segnala():  # uso italiano
    out, r = norm_par(["«Prima parte,", "«seconda parte,", "«terza» fine."])
    assert out == ["«Prima parte,", "«seconda parte,", "«terza» fine."] and not r.da_rivedere


def test_citazione_ripresa_con_apertura_diversa_dalla_chiusura():
    out, r = norm_par(["“Prima parte,", "“seconda parte.”"])
    assert out == ["«Prima parte,", "«seconda parte.»"] and not r.da_rivedere


def test_citazione_chiusa_nel_paragrafo_dopo_non_si_segnala():  # uso inglese
    out, r = norm_par(["“Prima parte,", "seconda parte.” Poi uscì."])
    assert out == ["«Prima parte,", "seconda parte.» Poi uscì."] and not r.da_rivedere


def test_citazione_annidata_riportata_si_chiude_una_a_una():
    out, r = norm_par(["“Dice «ciao,", "ancora» e basta”"])
    assert out == ["«Dice «ciao,", "ancora» e basta»"] and not r.da_rivedere


def test_citazione_mai_chiusa_si_segnala_il_paragrafo_di_apertura():
    out, r = norm_par(["Inizio.", "“Prima parte,", "Altro paragrafo.", "Fine."])
    assert [n.paragrafo for n in r.da_rivedere] == [1] and r.contatori["pun_virgolette_da_rivedere"] == 1


def test_citazione_aperta_a_fine_testo_si_segnala():
    out, r = norm_par(["Inizio.", "“Prima parte,"])
    assert [n.paragrafo for n in r.da_rivedere] == [1]


def test_chiusura_orfana_si_segnala_anche_dopo_paragrafo_chiuso():
    out, r = norm_par(["Prima.", "Chiusa” senza"])
    assert out[1] == "Chiusa» senza" and [n.paragrafo for n in r.da_rivedere] == [1]


def test_riporto_di_un_solo_paragrafo():
    out, r = norm_par(["“a", "b", "c”"])  # si guarda un solo paragrafo avanti: due segnalazioni
    assert sorted(n.paragrafo for n in r.da_rivedere) == [0, 2]


def test_nessun_doppione_nelle_segnalazioni():
    out, r = norm_par(['Uno " solo, “aperta'])
    assert len(r.da_rivedere) == 1 and r.contatori["pun_virgolette_da_rivedere"] == 1


def test_riporto_con_virgolette_disattivate():
    out, r = norm_par(["“Prima parte,", "seconda”"], disattive=frozenset({"virgolette"}))
    assert out == ["“Prima parte,", "seconda”"] and not r.da_rivedere


def test_ripetibile_su_piu_paragrafi():
    una, _ = norm_par(["“Prima parte,", "seconda parte.”", "«Poi,", "«fine»"])
    due, r = norm_par(una)
    assert una == due and not r.da_rivedere


# ---------- trattini d'inciso (regola 2) ----------

@pytest.mark.parametrize("prima, dopo", [
    ("parola - parola", "parola – parola"),
    ("parola — parola", "parola – parola"),
    ("parola – parola", "parola – parola"),                       # già nella forma finale
    ("Torino - Milano e Roma - Napoli", "Torino – Milano e Roma – Napoli"),
    ("disse -, e uscì", "disse –, e uscì"),                        # inciso chiuso da un segno
    ("andò — «Torno» — e uscì", "andò – «Torno» – e uscì"),
    ("andò -«Torno»", "andò –«Torno»"),
    ("e basta -", "e basta –"),                                    # a fine paragrafo
])
def test_trattini_incisi_unificati(prima, dopo):
    assert norm(prima) == dopo


@pytest.mark.parametrize("testo", [
    "socio-economico e anti-fascista",                             # tra lettere
    "- Vieni, disse",                                              # inizio paragrafo: dialogo o elenco
    "— Vieni, disse",
    "una -parola attaccata",
    "pre- e post-guerra",
    "riga +------+ di tabella",                                   # sequenze di trattini
    "uno -- due",
    "(-) e basta",
])
def test_trattini_che_non_si_toccano(testo):
    assert norm(testo) == testo


def test_trattini_rapporto_e_conti():
    r = Rapporto()
    dopo = normalizza_punteggiatura(["a - b — c – d"], r)[0]
    assert dopo == "a – b – c – d"
    assert r.contatori["pun_trattini"] == 2  # il terzo era già «–»
    assert non_spazi(dopo) == non_spazi("a - b — c – d") and r.car_tolti == 0


def test_trattini_disattivabili():
    assert norm("a - b", disattive=frozenset({"trattini"})) == "a - b"


def test_trattini_ripetibile():
    una = norm("a - b — c, -, d")
    assert norm(una) == una


def test_regole_conosciute():
    assert REGOLE == ("virgolette", "apostrofo_caporale", "apostrofi", "trattini", "puntini", "parentesi", "spazi", "punto")


# ---------- puntini (regola 3) ----------

@pytest.mark.parametrize("prima, dopo", [
    ("Disse...", "Disse…"),
    ("E poi... basta", "E poi… basta"),
    ("«Non so...»", "«Non so…»"),
    ("Che?... Boh", "Che?… Boh"),
    ("Già… basta", "Già… basta"),                                # già nella forma finale
    ("Uno... due... tre", "Uno… due… tre"),
])
def test_puntini_unificati(prima, dopo):
    assert norm(prima) == dopo


@pytest.mark.parametrize("prima, dopo", [
    ("Il testo (...) continua", "Il testo … continua"),
    ("Il testo [...] continua", "Il testo … continua"),
    ("Il testo ( ... ) continua", "Il testo … continua"),
    ("Il testo (…) continua", "Il testo … continua"),
    ("Fine (...).", "Fine …."),
    ("Il testo (...] continua", "Il testo (…] continua"),        # parentesi diverse: solo i puntini
])
def test_omissioni_tra_parentesi(prima, dopo):
    assert norm(prima) == dopo


@pytest.mark.parametrize("testo", ["uno.. due", "uno.... due", "Capitolo ........ pagina", "vai in ../cartella"])
def test_punti_dubbi_non_si_toccano_e_si_segnalano(testo):
    r = Rapporto()
    assert normalizza_punteggiatura([testo], r)[0] == testo
    assert r.contatori["pun_puntini_da_rivedere"] == 1
    assert r.da_rivedere[0].regola == "pun_puntini" and r.da_rivedere[0].paragrafo == 0


def test_puntini_normali_non_si_segnalano():
    r = Rapporto()
    normalizza_punteggiatura(["Uno... due (...) tre…"], r)
    assert not r.da_rivedere and "pun_puntini_da_rivedere" not in r.contatori


def test_un_solo_avviso_per_paragrafo():
    r = Rapporto()
    normalizza_punteggiatura(["uno.. due.... tre"], r)
    assert r.contatori["pun_puntini_da_rivedere"] == 1 and len(r.da_rivedere) == 1


def test_puntini_rapporto_e_conti():
    r = Rapporto()
    prima = "a... b (...) c… d"
    dopo = normalizza_punteggiatura([prima], r)[0]
    assert dopo == "a… b … c… d"
    assert r.contatori["pun_puntini"] == 1 and r.contatori["pun_puntini_omissioni"] == 1
    assert r.car_tolti == non_spazi(prima) - non_spazi(dopo) == 2 + 4 and r.car_aggiunti == 0


def test_puntini_disattivabili():
    assert norm("a... b (...) c", disattive=frozenset({"puntini"})) == "a... b (...) c"


def test_puntini_ripetibile():
    una = norm("a... b (...) c.. d")
    assert norm(una) == una


# ---------- parentesi (regola 4, opzione parentesi_come) ----------

def par(testo, come, **kw):
    return normalizza_punteggiatura([testo], Rapporto(), parentesi_come=come, **kw)[0]


def test_parentesi_predefinito_della_funzione_e_trattini():
    assert _normalizza(["Il gatto (nero) dorme."], Rapporto(), frozenset({"punto"})) == ["Il gatto – nero – dorme."]


def test_parentesi_lascia_non_cambia_nulla():
    r = Rapporto()
    out = normalizza_punteggiatura(["Il gatto (nero) dorme (molto)."], r, parentesi_come="lascia")
    assert out == ["Il gatto (nero) dorme (molto)."]
    assert "pun_parentesi" not in r.contatori and "pun_parentesi_lasciate" not in r.contatori


@pytest.mark.parametrize("prima, dopo", [
    ("Il gatto (nero) dorme", "Il gatto, nero, dorme"),
    ("Il gatto (nero), dorme", "Il gatto, nero, dorme"),            # la chiusura sparisce: c'è già una virgola
    ("Il gatto dorme (molto).", "Il gatto dorme, molto."),
    ("Il gatto (nero) dorme (molto) bene", "Il gatto, nero, dorme, molto, bene"),
    ("Il gatto ( nero ) dorme", "Il gatto, nero, dorme"),
    ("Il gatto (molto nero e grosso) dorme", "Il gatto, molto nero e grosso, dorme"),
])
def test_parentesi_come_virgole(prima, dopo):
    assert par(prima, "virgole") == dopo


@pytest.mark.parametrize("prima, dopo", [
    ("Il gatto (nero) dorme", "Il gatto – nero – dorme"),
    ("Il gatto dorme (molto).", "Il gatto dorme – molto."),
    ("Il gatto (nero); dorme", "Il gatto – nero; dorme"),
])
def test_parentesi_come_trattini(prima, dopo):
    assert par(prima, "trattini") == dopo


@pytest.mark.parametrize("testo", [
    "(Nota) subito",                                      # inizio paragrafo
    "Fine del testo (nota)",                              # chiude il paragrafo
    "Il gatto (nero. Poi dorme) bene",                    # frase dentro
    "Il gatto (nero: bene) dorme",
    "Il gatto («nero») dorme",                            # virgolette dentro
    "Il gatto (nero (scuro) e grosso) dorme",             # annidata
    "Il gatto (uno due tre quattro cinque sei sette otto nove dieci undici) dorme",  # lunga
    "Il gatto () dorme",                                  # vuota
    "Fine. (nota) poi",                                   # dopo un segno
    "Il gatto, (nero) dorme",
    "Il gatto [nero] dorme",                              # quadre
    "Il gatto(nero) dorme",                               # attaccata
    "Il gatto (nero)dorme",
    "Il gatto (a",                                        # sbilanciata
])
@pytest.mark.parametrize("come", ["virgole", "trattini"])
def test_parentesi_che_non_si_toccano(testo, come):
    assert par(testo, come) == testo


def test_parentesi_nessuna_nota_per_quelle_lasciate():
    r = Rapporto()
    normalizza_punteggiatura(["Il gatto (nero. Poi dorme) bene", "(Nota) subito"], r, parentesi_come="virgole")
    assert not r.da_rivedere and r.contatori["pun_parentesi_lasciate"] == 1


@pytest.mark.parametrize("come", ["virgole", "trattini"])
def test_parentesi_conti_dei_caratteri(come):
    r = Rapporto()
    prima = "Il gatto (nero) dorme (molto)."
    dopo = normalizza_punteggiatura([prima], r, parentesi_come=come)[0]
    assert r.contatori["pun_parentesi"] == 2 and r.contatori["pun_parentesi_chiusura_tolta"] == 1
    assert r.car_tolti == non_spazi(prima) - non_spazi(dopo) == 1 and r.car_aggiunti == 0


@pytest.mark.parametrize("come", ["virgole", "trattini"])
def test_parentesi_ripetibile(come):
    una = par("Il gatto (nero) dorme (molto) e (poi) basta.", come)
    assert par(una, come) == una


def test_parentesi_disattivabili():
    assert par("Il gatto (nero) dorme", "virgole", disattive=frozenset({"parentesi"})) == "Il gatto (nero) dorme"


def test_parentesi_valore_non_valido():
    with pytest.raises(ValueError, match="parentesi_come"):
        par("a (b) c", "boh")


def test_parentesi_nella_pipeline():
    c = Chapter(titolo="Uno", testo="Il gatto (nero) dorme.", ordine=1, origine="txt")
    assert Opzioni().parentesi_come == "trattini"
    assert prepara_capitolo(c).testo == "Il gatto – nero – dorme."
    assert prepara_capitolo(c, Opzioni(parentesi_come="lascia")).testo == "Il gatto (nero) dorme."
    assert prepara_capitolo(c, Opzioni(parentesi_come="virgole")).testo == "Il gatto, nero, dorme."
    assert prepara_capitolo(c, Opzioni(parentesi_come="trattini")).testo == "Il gatto – nero – dorme."


# ---------- spazi attorno ai segni (regola 5) ----------

@pytest.mark.parametrize("prima, dopo", [
    ("perché ?", "perché?"),
    ("Vieni qui !", "Vieni qui!"),
    ("uno , due ; tre : quattro", "uno, due; tre: quattro"),
    ("Fine .", "Fine."),
    ("Fine . Poi", "Fine. Poi"),
    ("Dopo tre  ?", "Dopo tre?"),                                   # più spazi
    ("« Ciao » disse", "«Ciao» disse"),
    ("disse « Ciao ! » e", "disse «Ciao!» e"),
    ("« Sì », rispose", "«Sì», rispose"),
    ("« Sì ».", "«Sì»."),
    ("« testo “ nidificato ” fine »", "«testo “nidificato” fine»"),
    ("( testo )", "(testo)"),
    ("a ( b ) c", "a (b) c"),
    ("«« Sì »»", "««Sì»»"),
])
def test_spazi_di_troppo_tolti(prima, dopo):
    assert norm(prima) == dopo


@pytest.mark.parametrize("testo", [
    "un file .odt e un file .doc",                          # il punto davanti a lettere
    "parola … altra",                                       # lo spazio davanti ai puntini è voluto
    "parola … .",
    "a .. b",
    "«Ciao» disse «Via»",
    "( )",
    "disse «Ciao»",
    "uno, due; tre: quattro? sì!",
    "prezzo – cinque euro",
    "Il gatto (nero) dorme",
])
def test_spazi_che_non_si_toccano(testo):
    assert norm(testo) == testo


def test_spazi_rapporto_e_conti():
    r = Rapporto()
    prima = "« Ciao ! » disse perché ? e ( ok )."
    dopo = normalizza_punteggiatura([prima], r)[0]
    assert dopo == "«Ciao!» disse perché? e (ok)."
    assert r.contatori["pun_spazi_segni"] == 2 and r.contatori["pun_spazi_virgolette"] == 2
    assert r.contatori["pun_spazi_parentesi"] == 2
    assert non_spazi(dopo) == non_spazi(prima) and r.car_tolti == 0 and r.car_aggiunti == 0


def test_spazi_disattivabili():
    assert norm("perché ? « Sì »", disattive=frozenset({"spazi"})) == "perché ? « Sì »"


def test_spazi_ripetibile():
    una = norm("« Ciao ! » disse perché ? e ( ok ) . Poi")
    assert norm(una) == una


def test_spazi_con_la_regola_delle_parentesi():
    r = Rapporto()
    out = normalizza_punteggiatura(["Il gatto ( nero ) dorme ."], r, parentesi_come="virgole")[0]
    assert out == "Il gatto, nero, dorme."


def test_spazi_nella_pipeline():
    c = Chapter(titolo="Uno", testo="« Dove vai ? » chiese .", ordine=1, origine="txt")
    assert prepara_capitolo(c).testo == "«Dove vai?» chiese."


# ---------- punto mancante e titolo parlato (regola 6) ----------

def punto(paragrafi, **kw):
    r = Rapporto()
    return _normalizza(paragrafi, r, **kw), r


@pytest.mark.parametrize("prima, dopo", [
    (["Titolo", "Inizia il testo."], ["Titolo.", "Inizia il testo."]),
    (["Una frase breve", "«Disse» lui."], ["Una frase breve.", "«Disse» lui."]),
    (["Una frase breve", "– Disse lui."], ["Una frase breve.", "– Disse lui."]),
    (["Ultima riga"], ["Ultima riga."]),
    (["Prima", "Seconda"], ["Prima.", "Seconda."]),
    (["Una frase breve", "Poi 2 volte."], ["Una frase breve.", "Poi 2 volte."]),
])
def test_punto_aggiunto(prima, dopo):
    assert punto(prima)[0] == dopo


@pytest.mark.parametrize("paragrafi", [
    ["una frase che", "continua qui."],                      # il paragrafo dopo comincia con una minuscola
    ["una frase che", "«e poi» disse."],                      # anche dopo un'apertura
    ["una frase che", "– e poi disse."],                      # e dopo un trattino
    ["Disse:", "Sì."],
    ["Uno,", "Due."],
    ["Uno;", "Due."],
    ["Vedi (la nota)", "Poi."],
    ["Disse «sì»", "Poi."],
    ["Già finita.", "Poi."],
    ["Che?", "Poi."],
    ["Eh…", "Poi."],
])
def test_punto_non_aggiunto(paragrafi):
    assert punto(paragrafi)[0] == paragrafi


def test_punto_rapporto_e_conti():
    r = Rapporto()
    prima = ["Titolo", "Testo che continua", "e basta"]
    dopo = _normalizza(prima, r)
    assert dopo == ["Titolo.", "Testo che continua", "e basta."]
    assert r.contatori["pun_punto_aggiunto"] == 2 and r.contatori["pun_punto_frase_continua"] == 1
    assert r.car_aggiunti == 2 == non_spazi("".join(dopo)) - non_spazi("".join(prima)) and r.car_tolti == 0


def test_punto_disattivabile():
    assert punto(["Titolo", "Testo."], disattive=frozenset({"punto"}))[0] == ["Titolo", "Testo."]


def test_punto_ripetibile():
    una = punto(["Titolo", "Testo che continua", "e basta"])[0]
    assert punto(una)[0] == una


def test_punto_nella_pipeline():
    c = Chapter(titolo="Uno", testo="Titolo\n\nTesto qui.", ordine=1, origine="txt")
    assert prepara_capitolo(c).paragrafi == ["Titolo.", "Testo qui."]


def tit(titolo, **kw):
    c = Chapter(titolo=titolo, testo="Una frase.", ordine=1, origine="txt", **kw)
    return prepara_capitolo(c)


@pytest.mark.parametrize("titolo, parlato", [
    ("Capitolo XIV", "Capitolo quattordicesimo."),
    ("Capitolo 3", "Capitolo tre."),
    ("Il 1998: un anno", "Il millenovecentonovantotto: un anno."),
    ("Introduzione", "Introduzione."),
    ("  Introduzione \n ", "Introduzione."),
    ("Dove vai?", "Dove vai?"),                                  # chiude già
    ("CAPITOLO PRIMO.", "CAPITOLO PRIMO."),
    ("I PROMESSI SPOSI", "I PROMESSI SPOSI."),                    # maiuscolo: non si tocca
    ("Cap. 5 (parte seconda)", "Capitolo cinque (parte seconda)"),
])
def test_titolo_parlato(titolo, parlato):
    assert tit(titolo).titolo_parlato == parlato


def test_titolo_originale_non_cambia():
    assert tit("Capitolo XIV").titolo == "Capitolo XIV"


def test_titolo_parlato_vuoto_se_il_capitolo_non_si_legge():
    p = tit("Capitolo XIV", tipo="indice")
    assert not p.letto and p.titolo_parlato == ""


def test_titolo_parlato_vuoto_se_il_titolo_e_vuoto():
    assert tit("   ").titolo_parlato == ""


def test_titolo_parlato_senza_punto_se_disattivato():
    c = Chapter(titolo="Introduzione", testo="Una frase.", ordine=1, origine="txt")
    assert prepara_capitolo(c, Opzioni(regole_disattive=frozenset({"punto"}))).titolo_parlato == "Introduzione"


def test_titolo_con_solo_un_romano_resta_cosi_limite_noto():
    # I romani si leggono solo in contesto (capitolo, parte, secolo...): un titolo fatto solo di «XIV» non cambia.
    assert tit("XIV").titolo_parlato == "XIV."


def test_i_conti_del_testo_non_includono_il_titolo():
    p = tit("Capitolo XIV")
    assert not [k for k in p.rapporto.contatori if k.startswith(("num_", "abb_", "pun_"))]


# ---------- apostrofo seguito da caporale ----------

@pytest.mark.parametrize("prima, dopo", [
    ("Parlò dell'« egemonia » di allora.", "Parlò dell'egemonia di allora."),
    ("Parlò dell'«egemonia» di allora.", "Parlò dell'egemonia di allora."),
    ("Parlò dell’« egemonia culturale », di allora.", "Parlò dell'egemonia culturale, di allora."),
    ("Parlò dell’“egemonia” di allora.", "Parlò dell'egemonia di allora."),
    ("L'« egemonia »", "L'egemonia"),
    ("Parlò dell'«egemonia». Poi uscì.", "Parlò dell'egemonia. Poi uscì."),
    ("Disse «l'« egemonia » è finita» e uscì.", "Disse «l'egemonia è finita» e uscì."),  # dentro un'altra citazione
])
def test_apostrofo_seguito_da_caporale_si_toglie(prima, dopo):
    r = Rapporto()
    assert normalizza_punteggiatura([prima], r)[0] == dopo
    assert r.contatori["pun_apostrofo_caporale"] == 1
    assert r.car_tolti == non_spazi(prima) - non_spazi(dopo)


@pytest.mark.parametrize("testo", [
    "Parlò di « egemonia » di allora.",                    # apertura dopo spazio: citazione normale
    "Parlò dell'« egemonia « interna » » di allora.",      # altre virgolette dentro
    "Parlò dell'« egemonia di allora.",                    # senza chiusura
    "Parlò dell'« » di allora.",                           # vuota
    "Disse '« ciao » a tutti.",                            # l'apostrofo non segue una lettera
])
def test_apostrofo_caporale_casi_lasciati(testo):
    r = Rapporto()
    out = normalizza_punteggiatura([testo], r, disattive={"apostrofi", "spazi"})[0]
    assert "pun_apostrofo_caporale" not in r.contatori
    assert out.count("«") >= 1


def test_apostrofo_caporale_con_citazione_su_due_paragrafi_si_lascia():
    r = Rapporto()
    out = normalizza_punteggiatura(["Parlò dell'« egemonia", "culturale » di allora."], r)
    assert "pun_apostrofo_caporale" not in r.contatori
    assert out[0].count("«") == 1


def test_apostrofo_caporale_si_disattiva():
    assert "apostrofo_caporale" in REGOLE
    r = Rapporto()
    out = normalizza_punteggiatura(["Parlò dell'« egemonia » di allora."], r, disattive={"apostrofo_caporale"})[0]
    assert out == "Parlò dell'« egemonia» di allora."  # limite noto di 2e: lo spazio dopo una « attaccata a una lettera resta
    assert "pun_apostrofo_caporale" not in r.contatori and "pun_apostrofo_caporale_lasciate" not in r.contatori


def test_apostrofo_caporale_lasciata_si_conta():
    r = Rapporto()
    normalizza_punteggiatura(["Parlò dell'« egemonia « interna » » di allora."], r)
    assert r.contatori["pun_apostrofo_caporale_lasciate"] == 1


def test_apostrofo_caporale_due_coppie_nello_stesso_paragrafo():
    r = Rapporto()
    out = normalizza_punteggiatura(["Dell'« egemonia » e dell'« idea » insieme."], r)[0]
    assert out == "Dell'egemonia e dell'idea insieme." and r.contatori["pun_apostrofo_caporale"] == 2
