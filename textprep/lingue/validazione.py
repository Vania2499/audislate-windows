# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Validazione di un pacchetto lingua già letto dal JSON (schema 1).

Gli errori sono in italiano e nominano solo il campo, mai il valore.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

SCHEMA = 1
LINGUE_AMMESSE = ("en", "fr", "es", "de")
STATI = ("sperimentale", "verificato")
MAX_TESTO = 200
INDIZI = ("numero", "numero_o_romano")
FAMIGLIE_NUMERI = ("germanica", "romanza", "composta")
_VERSIONE =re.compile(r"^\d+\.\d+\.\d+$")

_CHIAVI_RADICE = {"schema", "lingua", "versione", "stato", "revisione", "motori", "separatori", "abbreviazioni", "numeri", "romani"}
_OBBLIGATORIE = ("schema", "lingua", "versione", "stato", "revisione")
_MOTORI = ("kokoro", "piper")
# tipo -> (campi obbligatori, campi facoltativi)
_TIPI_ABBREVIAZIONE: dict[str, tuple[set[str], set[str]]] = {
    "fissa": ({"espansione"}, set()),
    "chiude_frase": ({"espansione"}, set()),
    "titolo": ({"davanti_nome", "sola"}, {"punto"}),
    "riferimento": ({"indizio", "espansione"}, {"plurale"}),
    "solo_prima_di_minuscola_o_cifra": ({"espansione"}, set()),
}


class PacchettoLinguaError(Exception):
    """Pacchetto lingua non valido o non leggibile. Il messaggio è in italiano."""


@dataclass(frozen=True)
class PacchettoLingua:
    lingua: str
    versione: str
    stato: str
    revisione: dict
    motori: dict
    separatori: dict
    abbreviazioni: tuple
    numeri: dict
    romani: dict


def _errore(campo: str, motivo: str) -> PacchettoLinguaError:
    return PacchettoLinguaError(f"Pacchetto lingua non valido: campo «{campo}» {motivo}.")


def _controlla_testi(valore: Any, percorso: str) -> None:
    if isinstance(valore, str):
        if len(valore) > MAX_TESTO:
            raise _errore(percorso, f"ha un testo più lungo di {MAX_TESTO} caratteri")
    elif isinstance(valore, list):
        for i, v in enumerate(valore):
            _controlla_testi(v, f"{percorso}[{i}]")
    elif isinstance(valore, dict):
        for k, v in valore.items():
            if len(k) > MAX_TESTO:
                raise _errore(percorso, "ha una chiave troppo lunga")
            _controlla_testi(v, f"{percorso}.{k}")


def _dizionario(valore: Any, campo: str) -> dict:
    if not isinstance(valore, dict):
        raise _errore(campo, "deve essere un oggetto")
    return valore


def _stringa(valore: Any, campo: str) -> str:
    if not isinstance(valore, str) or not valore.strip():
        raise _errore(campo, "deve essere un testo non vuoto")
    return valore


_SIGLA = re.compile(r"^[^\W\d_]+(\.[^\W\d_]+)*$")


def _sigla(valore: Any, campo: str) -> str:
    """Solo lettere, con punti interni facoltativi; mai un punto finale (lo aggiunge il motore)."""
    if not isinstance(valore, str) or not _SIGLA.match(valore):
        raise _errore(campo, "deve contenere solo lettere, con punti solo all'interno e nessun punto finale")
    return valore


def _solo_chiavi(d: dict, ammesse: set[str], campo: str) -> None:
    for k in d:
        if k not in ammesse:
            raise _errore(f"{campo}.{k}", "non è previsto")


def _valida_abbreviazione(ab: Any, campo: str) -> None:
    ab = _dizionario(ab, campo)
    _sigla(ab.get("sigla"), f"{campo}.sigla")
    tipo = ab.get("tipo")
    if not isinstance(tipo, str) or tipo not in _TIPI_ABBREVIAZIONE:
        raise _errore(f"{campo}.tipo", "ha un tipo sconosciuto")
    if "." in ab["sigla"] and tipo != "fissa":
        raise _errore(f"{campo}.sigla", "può avere punti interni solo nel tipo «fissa»")
    obbligatori, facoltativi = _TIPI_ABBREVIAZIONE[tipo]
    _solo_chiavi(ab, {"sigla", "tipo", "maiuscole"} | obbligatori | facoltativi, campo)
    if "maiuscole" in ab and not isinstance(ab["maiuscole"], bool):
        raise _errore(f"{campo}.maiuscole", "deve essere vero o falso")
    if "punto" in ab and (tipo != "titolo" or ab["punto"] != "facoltativo"):
        raise _errore(f"{campo}.punto", "è ammesso solo «facoltativo», solo nel tipo «titolo»")
    for c in sorted(obbligatori):
        if c not in ab:
            raise _errore(f"{campo}.{c}", "manca")
    if tipo == "titolo":
        _stringa(ab["davanti_nome"], f"{campo}.davanti_nome")
        if ab["sola"] is not None:
            _stringa(ab["sola"], f"{campo}.sola")
        return
    _stringa(ab["espansione"], f"{campo}.espansione")
    if tipo == "riferimento":
        if ab["indizio"] not in INDIZI:
            raise _errore(f"{campo}.indizio", "ha un valore non ammesso")
        if "plurale" in ab:
            p = _dizionario(ab["plurale"], f"{campo}.plurale")
            _solo_chiavi(p, {"sigla", "espansione"}, f"{campo}.plurale")
            _sigla(p.get("sigla"), f"{campo}.plurale.sigla")
            if "." in p["sigla"]:
                raise _errore(f"{campo}.plurale.sigla", "non può avere punti interni")
            _stringa(p.get("espansione"), f"{campo}.plurale.espansione")


def _elenco_di_testi(valore: Any, campo: str, lunghezza: int | None = None) -> None:
    if not isinstance(valore, list) or (lunghezza is not None and len(valore) != lunghezza):
        raise _errore(campo, "deve essere un elenco" + (f" di {lunghezza} voci" if lunghezza else ""))
    for i, v in enumerate(valore):
        _stringa(v, f"{campo}[{i}]")


def _valida_cardinali_romanza(c: dict, campo: str) -> None:
    _solo_chiavi(c, {"famiglia", "meno", "unita", "decine", "legame_decine", "vigesimale", "et", "plurale_ottanta", "cento",
                     "cento_plurale", "centinaia", "cento_esatto", "apocope", "scale"}, campo)
    _stringa(c.get("meno"), f"{campo}.meno")
    if not isinstance(c.get("legame_decine"), str):
        raise _errore(f"{campo}.legame_decine", "deve essere un testo (anche vuoto)")
    unita = c.get("unita")
    _elenco_di_testi(unita, f"{campo}.unita")
    if len(unita) not in (20, 30):
        raise _errore(f"{campo}.unita", "deve avere 20 o 30 voci")
    _elenco_di_testi(c.get("decine"), f"{campo}.decine", 8)
    if "vigesimale" in c and not isinstance(c["vigesimale"], bool):
        raise _errore(f"{campo}.vigesimale", "deve essere vero o falso")
    for k in ("et", "plurale_ottanta", "cento", "cento_plurale", "cento_esatto"):
        if k in c:
            _stringa(c[k], f"{campo}.{k}")
    if ("cento" in c) == ("centinaia" in c):
        raise _errore(f"{campo}.cento", "serve «cento» oppure «centinaia», non entrambi")
    if "centinaia" in c:
        _elenco_di_testi(c["centinaia"], f"{campo}.centinaia", 9)
    elif "cento_esatto" in c:
        raise _errore(f"{campo}.cento_esatto", "si usa solo con «centinaia»")
    if "apocope" in c:
        a = _dizionario(c["apocope"], f"{campo}.apocope")
        for k, v in a.items():
            _stringa(k, f"{campo}.apocope")
            _stringa(v, f"{campo}.apocope.{k}")
    scale = c.get("scale")
    if not isinstance(scale, list) or not scale:
        raise _errore(f"{campo}.scale", "deve essere un elenco non vuoto")
    ultimo = 0
    for i, sc in enumerate(scale):
        voce = f"{campo}.scale[{i}]"
        sc = _dizionario(sc, voce)
        _solo_chiavi(sc, {"e", "s", "p", "uno_omesso"}, voce)
        e = sc.get("e")
        if type(e) is not int or e < 3 or e % 3 or e <= ultimo:
            raise _errore(f"{voce}.e", "deve essere un multiplo di 3, crescente, da 3 in su")
        ultimo = e
        _stringa(sc.get("s"), f"{voce}.s")
        if "p" in sc:
            _stringa(sc["p"], f"{voce}.p")
        if "uno_omesso" in sc and not isinstance(sc["uno_omesso"], bool):
            raise _errore(f"{voce}.uno_omesso", "deve essere vero o falso")


def _valida_cardinali_composta(c: dict, campo: str) -> None:
    _solo_chiavi(c, {"famiglia", "meno", "unita", "decine", "und", "ein", "eine", "hundert", "tausend", "scale"}, campo)
    for k in ("meno", "und", "ein", "eine", "hundert", "tausend"):
        _stringa(c.get(k), f"{campo}.{k}")
    _elenco_di_testi(c.get("unita"), f"{campo}.unita", 20)
    _elenco_di_testi(c.get("decine"), f"{campo}.decine", 8)
    scale = c.get("scale")
    if not isinstance(scale, list) or not scale:
        raise _errore(f"{campo}.scale", "deve essere un elenco non vuoto")
    ultimo = 3
    for i, sc in enumerate(scale):
        voce = f"{campo}.scale[{i}]"
        sc = _dizionario(sc, voce)
        _solo_chiavi(sc, {"e", "s", "p"}, voce)
        e = sc.get("e")
        if type(e) is not int or e < 6 or e % 3 or e <= ultimo:
            raise _errore(f"{voce}.e", "deve essere un multiplo di 3, crescente, da 6 in su")
        ultimo = e
        _stringa(sc.get("s"), f"{voce}.s")
        _stringa(sc.get("p"), f"{voce}.p")


def _valida_cardinali(c: Any, campo: str) -> None:
    c = _dizionario(c, campo)
    famiglia = c.get("famiglia")
    if famiglia not in FAMIGLIE_NUMERI:
        raise _errore(f"{campo}.famiglia", "ha un valore non ammesso")
    if famiglia == "romanza":
        _valida_cardinali_romanza(c, campo)
        return
    if famiglia == "composta":
        _valida_cardinali_composta(c, campo)
        return
    _solo_chiavi(c, {"famiglia", "meno", "unita", "decine", "legame_decine", "cento", "e", "scale"}, campo)
    for k in ("meno", "cento"):
        _stringa(c.get(k), f"{campo}.{k}")
    if "e" in c and c["e"] is not None:
        _stringa(c["e"], f"{campo}.e")
    if not isinstance(c.get("legame_decine"), str):
        raise _errore(f"{campo}.legame_decine", "deve essere un testo (anche vuoto)")
    _elenco_di_testi(c.get("unita"), f"{campo}.unita", 20)
    _elenco_di_testi(c.get("decine"), f"{campo}.decine", 8)
    _elenco_di_testi(c.get("scale"), f"{campo}.scale")
    if not c["scale"]:
        raise _errore(f"{campo}.scale", "non può essere vuoto")


def _valida_intero_ordinale(v: Any, campo: str) -> None:
    v = _dizionario(v, campo)
    for k, x in v.items():
        if not k.isdigit():
            raise _errore(campo, "le chiavi devono essere numeri")
        _stringa(x, f"{campo}.{k}")


def _valida_coppie_finale(coppie: Any, campo: str) -> None:
    if not isinstance(coppie, list) or not coppie or not all(
            isinstance(c, list) and len(c) == 2 and all(isinstance(x, str) for x in c) for c in coppie):
        raise _errore(campo, "deve essere un elenco non vuoto di coppie [da, a] di testi («da» vuoto vale per qualsiasi parola)")


def _valida_ordinali(o: Any, campo: str, cardinali: Any) -> None:
    o = _dizionario(o, campo)
    _solo_chiavi(o, {"ultima_parola", "suffissi", "intero", "finale", "femminile", "punto_suffisso", "costruzione",
                     "unita", "decine", "centinaia", "mille", "milione"}, campo)
    if "suffissi" in o:
        _elenco_di_testi(o["suffissi"], f"{campo}.suffissi")
        if not o["suffissi"] or not all(x.isalpha() for x in o["suffissi"]):
            raise _errore(f"{campo}.suffissi", "deve essere un elenco non vuoto di parole")
    if "punto_suffisso" in o and not isinstance(o["punto_suffisso"], bool):
        raise _errore(f"{campo}.punto_suffisso", "deve essere vero o falso")
    if "femminile" in o:
        f = _dizionario(o["femminile"], f"{campo}.femminile")
        _solo_chiavi(f, {"suffissi", "intero", "finale"}, f"{campo}.femminile")
        if "suffissi" in f:
            _elenco_di_testi(f["suffissi"], f"{campo}.femminile.suffissi")
            if not f["suffissi"] or not all(x.isalpha() for x in f["suffissi"]):
                raise _errore(f"{campo}.femminile.suffissi", "deve essere un elenco non vuoto di parole")
        if "intero" in f:
            _valida_intero_ordinale(f["intero"], f"{campo}.femminile.intero")
        if "finale" in f:
            _valida_coppie_finale(f["finale"], f"{campo}.femminile.finale")
    if "intero" in o:
        _valida_intero_ordinale(o["intero"], f"{campo}.intero")
    if "finale" in o:
        _valida_coppie_finale(o["finale"], f"{campo}.finale")
    if "costruzione" in o:
        if o["costruzione"] != "additiva":
            raise _errore(f"{campo}.costruzione", "deve essere «additiva»")
        for k, n in (("unita", 19), ("decine", 8), ("centinaia", 9)):
            _elenco_di_testi(o.get(k), f"{campo}.{k}")
            if len(o[k]) != n or not all(o[k][i] for i in range(n)):
                raise _errore(f"{campo}.{k}", f"deve avere {n} voci di testo non vuote")
        _stringa(o.get("mille"), f"{campo}.mille")
        _stringa(o.get("milione"), f"{campo}.milione")
        return
    if "ultima_parola" not in o and "finale" not in o:
        raise _errore(f"{campo}.ultima_parola", "serve «ultima_parola» o «finale»")
    mappa = o.get("ultima_parola", {})
    mappa = _dizionario(mappa, f"{campo}.ultima_parola")
    for k, v in mappa.items():
        _stringa(v, f"{campo}.ultima_parola.{k}")
    if isinstance(cardinali, dict) and cardinali.get("famiglia") == "germanica":
        parole = set(cardinali["unita"]) | set(cardinali["decine"]) | set(cardinali["scale"]) | {cardinali["cento"]}
        if parole - set(mappa):
            raise _errore(f"{campo}.ultima_parola", "non copre tutte le parole dei cardinali")


def _valida_parole(valore: Any, campo: str, chiave: str) -> None:
    """Blocco con una sola parola obbligatoria (anni.oh, decimali.punto, percento.parola)."""
    v = _dizionario(valore, campo)
    _solo_chiavi(v, {chiave}, campo)
    _stringa(v.get(chiave), f"{campo}.{chiave}")


def _valida_anni(a: Any, campo: str, cardinali: Any = None) -> None:
    a = _dizionario(a, campo)
    _solo_chiavi(a, {"stile", "oh", "contesto"}, campo)
    stile = a.get("stile", "coppie")
    if stile not in ("coppie", "cardinale", "centinaia"):
        raise _errore(f"{campo}.stile", "deve essere «coppie», «cardinale» o «centinaia»")
    if stile == "coppie":
        _stringa(a.get("oh"), f"{campo}.oh")
    elif "oh" in a:
        raise _errore(f"{campo}.oh", "serve solo con lo stile «coppie»")
    if stile == "centinaia" and not (isinstance(cardinali, dict) and cardinali.get("famiglia") == "composta"):
        raise _errore(f"{campo}.stile", "«centinaia» richiede cardinali della famiglia «composta»")
    if "contesto" in a:
        c = _dizionario(a["contesto"], f"{campo}.contesto")
        _solo_chiavi(c, {"dopo", "mesi"}, f"{campo}.contesto")
        for k in ("dopo", "mesi"):
            _elenco_di_testi(c.get(k), f"{campo}.contesto.{k}")
            if not c[k] or not all(x.isalpha() for x in c[k]):
                raise _errore(f"{campo}.contesto.{k}", "deve essere un elenco non vuoto di parole")


def _valida_valute(v: Any, campo: str) -> None:
    v = _dizionario(v, campo)
    _solo_chiavi(v, {"e", "simboli", "finale_uno"}, campo)
    _stringa(v.get("e"), f"{campo}.e")
    if "finale_uno" in v:
        coppie = v["finale_uno"]
        if not isinstance(coppie, list) or not coppie or not all(
                isinstance(c, list) and len(c) == 2 and all(isinstance(x, str) and x for x in c) for c in coppie):
            raise _errore(f"{campo}.finale_uno", "deve essere un elenco non vuoto di coppie [da, a] di testi")
    simboli = _dizionario(v.get("simboli"), f"{campo}.simboli")
    if not simboli:
        raise _errore(f"{campo}.simboli", "non può essere vuoto")
    for s, voce in simboli.items():
        if len(s) != 1 or s.isalnum():
            raise _errore(f"{campo}.simboli", "ha un simbolo che non è un solo carattere non alfanumerico")
        voce = _dizionario(voce, f"{campo}.simboli.{s}")
        _solo_chiavi(voce, {"s", "p", "sub_s", "sub_p", "dopo_scala"}, f"{campo}.simboli.{s}")
        for k in ("s", "p", "sub_s", "sub_p"):
            _stringa(voce.get(k), f"{campo}.simboli.{s}.{k}")
        if "dopo_scala" in voce:
            _stringa(voce["dopo_scala"], f"{campo}.simboli.{s}.dopo_scala")


def _valida_orari(o: Any, campo: str) -> None:
    o = _dizionario(o, campo)
    _solo_chiavi(o, {"in_punto", "minuti_sotto_10", "minuti", "mezzanotte", "mezzogiorno", "ore_speciali", "ore_finale_uno"}, campo)
    for k, segnaposto in (("in_punto", ("{h}",)), ("minuti_sotto_10", ("{h}", "{m}")), ("minuti", ("{h}", "{m}"))):
        modello = _stringa(o.get(k), f"{campo}.{k}")
        for sp in segnaposto:
            if sp not in modello:
                raise _errore(f"{campo}.{k}", f"deve contenere {sp}")
    for k in ("mezzanotte", "mezzogiorno"):
        if o.get(k) is not None:
            _stringa(o[k], f"{campo}.{k}")
    if "ore_speciali" in o:
        sp = _dizionario(o["ore_speciali"], f"{campo}.ore_speciali")
        for ora, modelli in sp.items():
            if not (isinstance(ora, str) and ora.isdigit() and 0 <= int(ora) <= 23):
                raise _errore(f"{campo}.ore_speciali", "le chiavi devono essere ore da 0 a 23")
            modelli = _dizionario(modelli, f"{campo}.ore_speciali.{ora}")
            _solo_chiavi(modelli, {"in_punto", "minuti_sotto_10", "minuti"}, f"{campo}.ore_speciali.{ora}")
            for k in ("in_punto", "minuti_sotto_10", "minuti"):
                m = _stringa(modelli.get(k), f"{campo}.ore_speciali.{ora}.{k}")
                if k != "in_punto" and "{m}" not in m:
                    raise _errore(f"{campo}.ore_speciali.{ora}.{k}", "deve contenere {m}")
    if "ore_finale_uno" in o:
        coppie = o["ore_finale_uno"]
        if (not isinstance(coppie, list) or not coppie
                or not all(isinstance(c, list) and len(c) == 2 and all(isinstance(x, str) and x for x in c) for c in coppie)):
            raise _errore(f"{campo}.ore_finale_uno", "deve essere un elenco non vuoto di coppie [da, a] di testi")


def _valida_romani(r: Any, campo: str) -> None:
    r = _dizionario(r, campo)
    _solo_chiavi(r, {"dopo", "come"}, campo)
    if not r:
        return
    _elenco_di_testi(r.get("dopo"), f"{campo}.dopo")
    if not r["dopo"]:
        raise _errore(f"{campo}.dopo", "non può essere vuoto")
    for i, parola in enumerate(r["dopo"]):
        if not parola.strip() or not parola.replace(" ", "").isalpha() or not parola[0].isupper():
            raise _errore(f"{campo}.dopo[{i}]", "deve essere una parola con l'iniziale maiuscola")
    if r.get("come") not in ("cardinale", "ordinale"):
        raise _errore(f"{campo}.come", "deve essere «cardinale» o «ordinale»")


def valida_pacchetto(dati: Any) -> PacchettoLingua:
    """Controlla il dizionario letto dal JSON e restituisce il pacchetto, o solleva PacchettoLinguaError."""
    dati = _dizionario(dati, "(radice)")
    _solo_chiavi(dati, _CHIAVI_RADICE, "")
    for c in _OBBLIGATORIE:
        if c not in dati:
            raise _errore(c, "manca")
    _controlla_testi(dati, "")
    if type(dati["schema"]) is not int or dati["schema"] != SCHEMA:
        raise _errore("schema", f"deve essere {SCHEMA}: pacchetto di una versione non supportata")
    if dati["lingua"] not in LINGUE_AMMESSE:
        raise _errore("lingua", "ha un codice non ammesso")
    if not isinstance(dati["versione"], str) or not _VERSIONE.match(dati["versione"]):
        raise _errore("versione", "deve avere la forma numero.numero.numero")
    if dati["stato"] not in STATI:
        raise _errore("stato", "ha un valore non ammesso")
    rev = _dizionario(dati["revisione"], "revisione")
    _solo_chiavi(rev, {"madrelingua", "ascolto"}, "revisione")
    for c in ("madrelingua", "ascolto"):
        if not isinstance(rev.get(c), bool):
            raise _errore(f"revisione.{c}", "deve essere vero o falso")
    if dati["stato"] == "verificato" and not rev["madrelingua"]:
        raise _errore("stato", "non può essere «verificato» senza la revisione di un madrelingua")
    motori = _dizionario(dati.get("motori", {}), "motori")
    _solo_chiavi(motori, set(_MOTORI), "motori")
    for nome, m in motori.items():
        m = _dizionario(m, f"motori.{nome}")
        _solo_chiavi(m, {"lang"}, f"motori.{nome}")
        _stringa(m.get("lang"), f"motori.{nome}.lang")
    sep = _dizionario(dati.get("separatori", {}), "separatori")
    _solo_chiavi(sep, {"migliaia", "decimali"}, "separatori")
    if "migliaia" in sep:
        mig = sep["migliaia"]
        if not isinstance(mig, list):
            raise _errore("separatori.migliaia", "deve essere un elenco")
        for i, s in enumerate(mig):  # possono essere spazi (anche non separabili)
            if not isinstance(s, str) or not s:
                raise _errore(f"separatori.migliaia[{i}]", "deve essere un testo non vuoto")
    if "decimali" in sep:
        _stringa(sep["decimali"], "separatori.decimali")
    abbr = dati.get("abbreviazioni", [])
    if not isinstance(abbr, list):
        raise _errore("abbreviazioni", "deve essere un elenco")
    viste: set[str] = set()
    for i, ab in enumerate(abbr):
        _valida_abbreviazione(ab, f"abbreviazioni[{i}]")
        sigle = [ab["sigla"]] + ([ab["plurale"]["sigla"]] if "plurale" in ab else [])
        for s in sigle:
            chiave = s if ab.get("maiuscole") else s.lower()
            if chiave in viste:
                raise _errore(f"abbreviazioni[{i}].sigla", "è già usata da un'altra abbreviazione")
            viste.add(chiave)
    numeri = _dizionario(dati.get("numeri", {}), "numeri")  # L4a: solo «cardinali» è controllato; il resto arriva con L4b-L4c
    if "cardinali" in numeri:
        _valida_cardinali(numeri["cardinali"], "numeri.cardinali")
    if "ordinali" in numeri:
        _valida_ordinali(numeri["ordinali"], "numeri.ordinali", numeri.get("cardinali"))
    if "anni" in numeri:
        _valida_anni(numeri["anni"], "numeri.anni", numeri.get("cardinali"))
    for blocco, chiave in (("decimali", "punto"), ("percento", "parola")):
        if blocco in numeri:
            _valida_parole(numeri[blocco], f"numeri.{blocco}", chiave)
    if "valute" in numeri:
        _valida_valute(numeri["valute"], "numeri.valute")
    if "orari" in numeri:
        _valida_orari(numeri["orari"], "numeri.orari")
    romani = _dizionario(dati.get("romani", {}), "romani")
    _valida_romani(romani, "romani")
    return PacchettoLingua(
        lingua=dati["lingua"], versione=dati["versione"], stato=dati["stato"], revisione=dict(rev), motori=dict(motori),
        separatori=dict(sep), abbreviazioni=tuple(abbr), numeri=dict(numeri), romani=dict(romani),
    )
