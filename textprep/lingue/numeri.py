# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Numeri in lettere dai pacchetti lingua (Fase L4a: cardinali «germanica»; L5a: cardinali «romanza»; L5c: cardinali «composta»).

Le tabelle sono nel pacchetto; qui c'è solo l'algoritmo. num2words non è una dipendenza: serve solo come oracolo nei test.
"""
from __future__ import annotations

import re

from ..modelli import Rapporto
from .validazione import PacchettoLingua

FAMIGLIE_IMPLEMENTATE = ("germanica", "romanza", "composta")


class NumeroNonSupportatoError(ValueError):
    """Numero fuori dall'intervallo gestito dalle tabelle, o famiglia non ancora implementata. Messaggio in italiano."""


def _sotto_mille(n: int, t: dict) -> str:
    """1 <= n <= 999, senza «and» iniziale."""
    parti: list[str] = []
    centinaia, resto = divmod(n, 100)
    if centinaia:
        parti.append(f"{t['unita'][centinaia]} {t['cento']}")
    if resto:
        if centinaia and t.get("e"):
            parti.append(t["e"])
        parti.append(_sotto_cento(resto, t))
    return " ".join(parti)


def _sotto_cento(n: int, t: dict) -> str:
    if n < 20:
        return t["unita"][n]
    decina, unita = divmod(n, 10)
    nome = t["decine"][decina - 2]
    return nome if unita == 0 else f"{nome}{t['legame_decine']}{t['unita'][unita]}"


def cardinale(n: int, tabelle: dict) -> str:
    """Numero intero in lettere, secondo le tabelle `numeri.cardinali` di un pacchetto già validato."""
    if type(n) is not int:
        raise TypeError("cardinale() vuole un intero")
    famiglia = tabelle.get("famiglia")
    if famiglia not in FAMIGLIE_IMPLEMENTATE:
        raise NumeroNonSupportatoError("Numeri in lettere non ancora disponibili per questa famiglia di lingue.")
    if famiglia == "romanza":
        return _cardinale_romanza(n, tabelle)
    if famiglia == "composta":
        return _cardinale_composta(n, tabelle)
    if n < 0:
        return f"{tabelle['meno']} {cardinale(-n, tabelle)}"
    if n < 20:
        return tabelle["unita"][n]
    scale = tabelle["scale"]
    if n >= 1000 ** (len(scale) + 1):
        raise NumeroNonSupportatoError("Numero troppo grande per essere letto in lettere.")
    gruppi: list[tuple[int, int]] = []  # (valore del gruppo, indice di scala; 0 = unità)
    resto = n
    for i in range(len(scale), 0, -1):
        gruppo, resto = divmod(resto, 1000 ** i)
        if gruppo:
            gruppi.append((gruppo, i))
    if resto:
        gruppi.append((resto, 0))
    parti: list[str] = []
    for gruppo, i in gruppi:
        if i == 0:
            # «and» davanti all'ultimo gruppo se è sotto 100 e c'è qualcosa prima (one thousand and one)
            if tabelle.get("e") and gruppo < 100 and parti:
                parti.append(tabelle["e"])
            parti.append(_sotto_mille(gruppo, tabelle))
        else:
            parti.append(f"{_sotto_mille(gruppo, tabelle)} {scale[i - 1]}")
    return " ".join(parti)


def _sotto_cento_romanza(n: int, t: dict, plurale: bool) -> str:
    """0 <= n <= 99. `plurale`: il numero è l'ultima parola prima di un nome (quatre-vingts)."""
    unita = t["unita"]
    if n < len(unita):
        return unita[n]
    decina, u = divmod(n, 10)
    if t.get("vigesimale") and decina in (7, 9):
        base = t["decine"][decina - 3]  # 70 = 60 + 10..19, 90 = 80 + 10..19
        if decina == 7 and u == 1 and t.get("et"):
            return f"{base} {t['et']} {unita[11]}"
        return f"{base}{t['legame_decine']}{unita[10 + u]}"
    nome = t["decine"][decina - 2]
    if u == 0:
        return t["plurale_ottanta"] if plurale and decina == 8 and t.get("plurale_ottanta") else nome
    if u == 1 and t.get("et") and decina <= 6:
        return f"{nome} {t['et']} {unita[1]}"
    return f"{nome}{t['legame_decine']}{unita[u]}"


def _sotto_mille_romanza(n: int, t: dict, plurale: bool) -> str:
    """1 <= n <= 999."""
    centinaia, resto = divmod(n, 100)
    parti: list[str] = []
    if centinaia:
        if "centinaia" in t:
            parti.append(t["cento_esatto"] if n == 100 and t.get("cento_esatto") else t["centinaia"][centinaia - 1])
        elif centinaia == 1:
            parti.append(t["cento"])
        else:
            cento = t["cento_plurale"] if plurale and resto == 0 and t.get("cento_plurale") else t["cento"]
            parti.append(f"{t['unita'][centinaia]} {cento}")
    if resto:
        parti.append(_sotto_cento_romanza(resto, t, plurale))
    return " ".join(parti)


def _cardinale_romanza(n: int, t: dict, plurale: bool = True) -> str:
    if n < 0:
        return f"{t['meno']} {_cardinale_romanza(-n, t, plurale)}"
    scale = t["scale"]
    if n >= 10 ** (scale[-1]["e"] + 3):
        raise NumeroNonSupportatoError("Numero troppo grande per essere letto in lettere.")
    parti: list[str] = []
    resto = n
    for sc in reversed(scale):
        q, resto = divmod(resto, 10 ** sc["e"])
        if not q:
            continue
        pl = "p" in sc
        if q == 1 and sc.get("uno_omesso"):
            parti.append(sc["s"])
            continue
        testo = _cardinale_romanza(q, t, pl)
        ultima = testo.rsplit(" ", 1)
        if t.get("apocope") and ultima[-1] in t["apocope"]:
            testo = " ".join(ultima[:-1] + [t["apocope"][ultima[-1]]])
        parti.append(f"{testo} {sc['p'] if pl and q != 1 else sc['s']}")
    if resto or not parti:
        parti.append(t["unita"][0] if n == 0 else _sotto_mille_romanza(resto, t, plurale))
    return " ".join(parti)


def _sotto_cento_composta(n: int, t: dict, finale: bool) -> str:
    """1 <= n <= 99 in una parola. `finale`: il numero chiude il discorso (eins); altrimenti la forma che si lega (ein)."""
    if n < 20:
        return t["unita"][n] if n != 1 or finale else t["ein"]
    decina, u = divmod(n, 10)
    nome = t["decine"][decina - 2]
    if u == 0:
        return nome
    return f"{t['ein'] if u == 1 else t['unita'][u]}{t['und']}{nome}"


def _sotto_mille_composta(n: int, t: dict, finale: bool) -> str:
    """1 <= n <= 999 in una parola."""
    centinaia, resto = divmod(n, 100)
    parola = ""
    if centinaia:
        parola = (t["ein"] if centinaia == 1 else t["unita"][centinaia]) + t["hundert"]
    if resto:
        parola += _sotto_cento_composta(resto, t, finale)
    return parola


def _sotto_milione_composta(n: int, t: dict, finale: bool) -> str:
    """1 <= n <= 999.999 in una parola (eintausendzweihundert)."""
    migliaia, resto = divmod(n, 1000)
    parola = ""
    if migliaia:
        parola = _sotto_mille_composta(migliaia, t, False) + t["tausend"]
    if resto:
        parola += _sotto_mille_composta(resto, t, finale)
    return parola


def _cardinale_composta(n: int, t: dict) -> str:
    if n < 0:
        return f"{t['meno']} {_cardinale_composta(-n, t)}"
    if n == 0:
        return t["unita"][0]
    scale = t["scale"]
    if n >= 10 ** (scale[-1]["e"] + 3):
        raise NumeroNonSupportatoError("Numero troppo grande per essere letto in lettere.")
    parti: list[str] = []
    resto = n
    for sc in reversed(scale):
        q, resto = divmod(resto, 10 ** sc["e"])
        if not q:
            continue
        if q == 1:
            parti.append(f"{t['eine']} {sc['s']}")
        else:
            davanti = _cardinale_composta(q, t) if q >= 10 ** 6 else _sotto_milione_composta(q, t, False)
            if davanti.endswith(t["ein"]):  # le scale sono femminili: hunderteine Millionen
                davanti = davanti[:-len(t["ein"])] + t["eine"]
            parti.append(f"{davanti} {sc['p']}")
    if resto:
        parti.append(_sotto_milione_composta(resto, t, True))
    return " ".join(parti)


def _applica_finale(parola: str, coppie: list) -> str:
    """Prima coppia [da, a] che corrisponde alla fine della parola («da» vuoto: sempre); nessuna: parola invariata."""
    for da, a in coppie:
        if parola.endswith(da):
            return parola[:len(parola) - len(da)] + a
    return parola


def _ordinale_additivo(n: int, t: dict, femminile: bool) -> str:
    """Ordinale costruito dalle tabelle (spagnolo): 1-999, 1000 e 1.000.000; altri valori non supportati."""
    if n == 1_000_000:
        parole = [t["milione"]]
    elif n == 1000:
        parole = [t["mille"]]
    elif 1 <= n <= 999:
        c, r = divmod(n, 100)
        parole = [t["centinaia"][c - 1]] if c else []
        if r >= 20:
            parole.append(t["decine"][r // 10 - 2])
            if r % 10:
                parole.append(t["unita"][r % 10 - 1])
        elif r:
            parole.append(t["unita"][r - 1])
    else:
        raise NumeroNonSupportatoError("Ordinale non disponibile per questo numero.")
    if femminile and "finale" in t.get("femminile", {}):
        parole = [_applica_finale(p, t["femminile"]["finale"]) for p in parole]
    return " ".join(parole)


def ordinale(n: int, pacchetto: PacchettoLingua, femminile: bool = False) -> str:
    """Ordinale in lettere (n >= 1 o 0 se la tabella lo ha).

    Tre modi, secondo `numeri.ordinali`: `costruzione: additiva` (tabelle proprie, spagnolo); altrimenti il cardinale con
    l'ultima parola sostituita da `ultima_parola`, oppure trasformata da `finale` (coppie [da, a], francese);
    `intero` dà le forme dei numeri speciali («1» → premier). `femminile` usa `femminile.intero` e `femminile.finale`.
    """
    if type(n) is not int:
        raise TypeError("ordinale() vuole un intero")
    if n < 0:
        raise NumeroNonSupportatoError("Un numero ordinale non può essere negativo.")
    tabelle = pacchetto.numeri.get("ordinali")
    if not tabelle:
        raise NumeroNonSupportatoError("Questo pacchetto lingua non ha le tabelle degli ordinali.")
    if tabelle.get("costruzione") == "additiva":
        return _ordinale_additivo(n, tabelle, femminile)
    fem = tabelle.get("femminile", {}) if femminile else {}
    speciale = fem.get("intero", {}).get(str(n)) or tabelle.get("intero", {}).get(str(n))
    if speciale:
        return speciale
    testo = cardinale_di_pacchetto(n, pacchetto)
    legame = pacchetto.numeri["cardinali"]["legame_decine"]
    # l'ultima parola è dopo l'ultimo spazio o legame (twenty-one, one hundred and one)
    inizio = max(testo.rfind(" ") + 1, testo.rfind(legame) + len(legame) if legame and legame in testo else 0)
    ultima = testo[inizio:]
    if ultima in tabelle.get("ultima_parola", {}):
        sostituita = tabelle["ultima_parola"][ultima]
    elif "finale" in tabelle:
        sostituita = _applica_finale(ultima, tabelle["finale"])
    else:
        raise NumeroNonSupportatoError("Ordinale non disponibile: la tabella del pacchetto è incompleta.")
    return testo[:inizio] + sostituita


def anno(n: int, pacchetto: PacchettoLingua) -> str:
    """Anno 1000-9999 letto a coppie (1998 → nineteen ninety-eight); altri valori come cardinali.

    Regola come num2words: cardinale se le centinaia sono multiple di 10 e le ultime due cifre sotto 10 (2000-2009, 3005),
    «hundred» se le ultime due cifre sono 00, «oh» davanti alle unità (1905 → nineteen oh five).
    """
    if type(n) is not int:
        raise TypeError("anno() vuole un intero")
    if n < 0:
        raise NumeroNonSupportatoError("Un anno non può essere negativo.")
    t = pacchetto.numeri.get("anni")
    if not t:
        raise NumeroNonSupportatoError("Questo pacchetto lingua non ha le tabelle degli anni.")
    stile = t.get("stile", "coppie")
    if stile == "cardinale":
        return cardinale_di_pacchetto(n, pacchetto)
    if stile == "centinaia":
        # tedesco: 1100-1999 a centinaia (neunzehnhundertachtundneunzig); altri anni come cardinali
        if not 1100 <= n <= 1999:
            return cardinale_di_pacchetto(n, pacchetto)
        c = pacchetto.numeri["cardinali"]
        alte, basse = divmod(n, 100)
        parola = c["unita"][alte] + c["hundert"]
        return parola + _sotto_cento_composta(basse, c, True) if basse else parola
    if not 1000 <= n <= 9999:
        return cardinale_di_pacchetto(n, pacchetto)
    alte, basse = divmod(n, 100)
    if alte % 10 == 0 and basse < 10:
        return cardinale_di_pacchetto(n, pacchetto)
    card = pacchetto.numeri["cardinali"]
    testa = cardinale(alte, card)
    if basse == 0:
        return f"{testa} {card['cento']}"
    if basse < 10:
        return f"{testa} {t['oh']} {cardinale(basse, card)}"
    return f"{testa} {cardinale(basse, card)}"


_DECIMALE = re.compile(r"^(-?)(\d+)(?:\.(\d+))?$")


def decimale(testo: str, pacchetto: PacchettoLingua) -> str:
    """Numero con parte decimale facoltativa, nella forma «-3.14» (punto come separatore): cifre decimali lette una a una."""
    t = pacchetto.numeri.get("decimali")
    if not t:
        raise NumeroNonSupportatoError("Questo pacchetto lingua non ha le tabelle dei decimali.")
    m = _DECIMALE.match(testo) if isinstance(testo, str) else None
    if not m:
        raise NumeroNonSupportatoError("Numero decimale non riconosciuto: servono solo cifre e al massimo un punto.")
    segno, intera, frazione = m.groups()
    card = pacchetto.numeri["cardinali"]
    parole = [cardinale(int(intera), card)]
    if frazione:
        parole.append(t["punto"])
        parole.extend(card["unita"][int(c)] for c in frazione)
    testo_finale = " ".join(parole)
    return f"{card['meno']} {testo_finale}" if segno else testo_finale


def percento(testo: str, pacchetto: PacchettoLingua) -> str:
    """Numero (intero o decimale, come in `decimale`) seguito dalla parola del pacchetto per «percento»."""
    t = pacchetto.numeri.get("percento")
    if not t:
        raise NumeroNonSupportatoError("Questo pacchetto lingua non ha la parola per il percento.")
    return f"{decimale(testo, pacchetto)} {t['parola']}"


_IMPORTO = re.compile(r"^(\d+)(?:\.(\d{1,2}))?$")


def importo(testo: str, simbolo: str, pacchetto: PacchettoLingua) -> str:
    """Importo «12.99» con il simbolo di valuta («$»): 12.99 → twelve dollars and ninety-nine cents.

    Solo cifre e un punto, al massimo due decimali (un decimale solo vale decine: «1.5» = 1.50). Sotto l'unità: solo la sottounità.
    """
    t = pacchetto.numeri.get("valute")
    if not t:
        raise NumeroNonSupportatoError("Questo pacchetto lingua non ha le tabelle delle valute.")
    voce = t["simboli"].get(simbolo)
    if voce is None:
        raise NumeroNonSupportatoError("Simbolo di valuta non presente nel pacchetto lingua.")
    m = _IMPORTO.match(testo) if isinstance(testo, str) else None
    if not m:
        raise NumeroNonSupportatoError("Importo non riconosciuto: servono solo cifre e al massimo due decimali dopo il punto.")
    intera, frazione = int(m.group(1)), int((m.group(2) or "").ljust(2, "0") or 0)
    card = pacchetto.numeri["cardinali"]
    coppie = t.get("finale_uno", [])

    def davanti_nome(n: int) -> str:
        # es «uno» → «un», de «eins» → «ein» davanti al nome della valuta
        testo_n = cardinale(n, card)
        for da, a in coppie:
            if testo_n.endswith(da):
                return testo_n[:-len(da)] + a
        return testo_n

    parti: list[str] = []
    if intera or not frazione:
        if intera and intera % 1_000_000 == 0 and "dopo_scala" in voce:  # fr «deux millions d'euros», es «dos millones de euros»
            parti.append(f"{cardinale(intera, card)} {voce['dopo_scala']}")
        else:
            parti.append(f"{davanti_nome(intera)} {voce['s'] if intera == 1 else voce['p']}")
    if frazione:
        parti.append(f"{davanti_nome(frazione)} {voce['sub_s'] if frazione == 1 else voce['sub_p']}")
    return f" {t['e']} ".join(parti)


def orario(ore: int, minuti: int, pacchetto: PacchettoLingua) -> str:
    """Orario a 24 ore (0-23, 0-59) in lettere secondo i modelli del pacchetto; 0:00 e 12:00 hanno parole proprie se presenti."""
    if type(ore) is not int or type(minuti) is not int:
        raise TypeError("orario() vuole due interi")
    t = pacchetto.numeri.get("orari")
    if not t:
        raise NumeroNonSupportatoError("Questo pacchetto lingua non ha i modelli degli orari.")
    if not (0 <= ore <= 23 and 0 <= minuti <= 59):
        raise NumeroNonSupportatoError("Orario non valido: ore da 0 a 23, minuti da 0 a 59.")
    card = pacchetto.numeri["cardinali"]
    if minuti == 0:
        if ore == 0 and t.get("mezzanotte"):
            return t["mezzanotte"]
        if ore == 12 and t.get("mezzogiorno"):
            return t["mezzogiorno"]
    chiave = "in_punto" if minuti == 0 else "minuti_sotto_10" if minuti < 10 else "minuti"
    speciale = t.get("ore_speciali", {}).get(str(ore))  # es fr «une heure», es «la una»: modelli propri per quell'ora
    modello = (speciale or t)[chiave]
    testo_ore = cardinale(ore, card)
    if not speciale:
        for da, a in t.get("ore_finale_uno", []):  # es «veintiuno» → «veintiuna», fr «et un» → «et une»
            if testo_ore.endswith(da):
                testo_ore = testo_ore[:-len(da)] + a
                break
    return modello.replace("{h}", testo_ore).replace("{m}", cardinale(minuti, card))


def cardinale_di_pacchetto(n: int, pacchetto: PacchettoLingua) -> str:
    tabelle = pacchetto.numeri.get("cardinali")
    if not tabelle:
        raise NumeroNonSupportatoError("Questo pacchetto lingua non ha le tabelle dei numeri.")
    return cardinale(n, tabelle)


_ROMANO_1_99 = re.compile(r"(?=[IVXL])(XL|L?X{0,3})(IX|IV|V?I{0,3})")
_VALORI_ROMANI = {"I": 1, "V": 5, "X": 10, "L": 50}


def romano_a_intero(testo: str) -> int | None:
    """Valore di un numero romano scritto in forma canonica da 1 a 99 (solo maiuscole); None se non lo è."""
    if not _ROMANO_1_99.fullmatch(testo):
        return None
    totale = 0
    for i, c in enumerate(testo):
        v = _VALORI_ROMANI[c]
        totale += -v if i + 1 < len(testo) and _VALORI_ROMANI[testo[i + 1]] > v else v
    return totale


_CACHE: dict[tuple[str, int], tuple[PacchettoLingua, object]] = {}


def _parole_scala(card: dict) -> list[str]:
    """Parole delle scale (thousand, million…): elenco di testi (germanica) o di voci {s, p} (romanza)."""
    if card.get("famiglia") == "germanica":
        return list(card["scale"])
    return sorted({w for sc in card["scale"] for w in (sc["s"], sc.get("p")) if w}, key=len, reverse=True)


def _in_cache(tipo: str, pacchetto: PacchettoLingua, crea):
    """Regex compilata una volta per pacchetto (il pacchetto non è hashable: si usa id, tenendo il riferimento)."""
    chiave = (tipo, id(pacchetto))
    voce = _CACHE.get(chiave)
    if voce is None or voce[0] is not pacchetto:
        voce = (pacchetto, crea(pacchetto))
        _CACHE[chiave] = voce
    return voce[1]


def _compila_romani(pacchetto: PacchettoLingua) -> re.Pattern:
    parole = sorted({v for w in pacchetto.romani["dopo"] for v in (w, w.upper())}, key=len, reverse=True)
    return re.compile(r"\b(" + "|".join(re.escape(w) for w in parole) + r")(\s+)([IVXL]+)(?![\w'’])")


def _registra(rapporto: Rapporto | None, categoria: str, prima: str, dopo: str) -> None:
    if rapporto is not None and dopo != prima:
        rapporto.conta(f"num_{categoria}")
        rapporto.misura(prima, dopo)


def espandi_romani(testo: str, pacchetto: PacchettoLingua, rapporto: Rapporto | None = None,
                   disattive: frozenset[str] = frozenset()) -> str:
    """Scrive in lettere i romani 1-99 che seguono una parola del pacchetto (`romani.dopo`, con l'iniziale maiuscola
    o tutta maiuscola, es. «Chapter XIV»). Una «I» o una «C» altrove, o dopo una parola minuscola («the book I read»),
    non si tocca. Conta ogni sostituzione come `num_romano`; la categoria «romano» in `disattive` spegne il passo."""
    r = pacchetto.romani
    if not r or "romano" in disattive:
        return testo
    rx = _in_cache("romani", pacchetto, _compila_romani)

    def cambia(m: re.Match) -> str:
        n = romano_a_intero(m[3])
        if n is None:
            return m.group()
        lettere = ordinale(n, pacchetto) if r["come"] == "ordinale" else cardinale_di_pacchetto(n, pacchetto)
        _registra(rapporto, "romano", m[3], lettere)
        return m[1] + m[2] + lettere

    return rx.sub(cambia, testo)


def _compila_numeri(pacchetto: PacchettoLingua) -> tuple[re.Pattern, str, frozenset]:
    n = pacchetto.numeri
    dec = pacchetto.separatori.get("decimali", ".")
    singoli = {s for s in pacchetto.separatori.get("migliaia", []) if len(s) == 1 and s != dec}
    migl = singoli  # tutti i separatori delle migliaia (anche gli spazi): si tolgono per leggere il numero
    visibili = {s for s in singoli if not s.isspace()}
    # Punto e virgola proteggono sempre un numero dal taglio («1.234» in fr/es non diventa «un.due…»); gli spazi no.
    cls = "".join(re.escape(c) for c in {dec, ",", ".", *visibili})
    mig_cls = "".join(re.escape(c) for c in migl)
    num = rf"\d{{1,3}}(?:[{mig_cls}]\d{{3}})+|\d+" if migl else r"\d+"
    dec_rx = re.escape(dec)
    lim = rf"(?<![\w/:])(?<!\d[{cls}])"
    fine = rf"(?!\w|[/:]|[{cls}]\d)"
    scale = "|".join(re.escape(s) for s in _parole_scala(n["cardinali"]))
    alt: list[str] = []
    simboli = n.get("valute", {}).get("simboli", {})
    if simboli:
        sim = "".join(re.escape(s) for s in simboli)
        alt.append(rf"(?P<vs>[{sim}])(?P<vn>(?:{num})(?:{dec_rx}\d+)?)(?:(?P<vsc>\s+(?:{scale}))\b|{fine})")
    if simboli:
        alt.append(rf"{lim}(?P<vm>(?:{num})(?:{dec_rx}\d+)?)[   ]?(?P<vt>[{sim}])(?!\w)")
    alt.append(rf"{lim}(?P<tl>\d+(?:-\d+){{2,}})(?!\w)")
    if "orari" in n:
        alt.append(rf"{lim}(?P<oh>[01]?\d|2[0-3]):(?P<om>[0-5]\d)(?!\d|:|\s?[AaPp]\.?[Mm]\b)")
    if "percento" in n:
        alt.append(rf"{lim}(?P<pc>(?:{num})(?:{dec_rx}\d+)?)\s?%")
    ordinali = n.get("ordinali", {})
    suffissi = ordinali.get("suffissi")
    if suffissi:
        tutti = list(suffissi) + [s for s in ordinali.get("femminile", {}).get("suffissi", []) if s not in suffissi]
        punto = r"\.?" if ordinali.get("punto_suffisso") else ""
        alt.append(rf"{lim}(?P<on>\d+){punto}(?P<os>(?i:{'|'.join(re.escape(s) for s in tutti)}))(?!\w)")
    ctx = n.get("anni", {}).get("contesto")
    if ctx:
        prep = "|".join(re.escape(w) for w in ctx["dopo"])
        mesi = "|".join(re.escape(w) for w in ctx["mesi"])
        alt.append(rf"(?P<cx>(?i:\b(?:{prep})\b)\s+|\b(?:{mesi})\s+)(?P<an>1\d{{3}}|20\d{{2}}){fine}(?!%)")
    if "decimali" in n:
        alt.append(rf"{lim}(?P<dc>(?:{num}){dec_rx}\d+){fine}")
    alt.append(rf"{lim}(?P<cd>{num}){fine}")
    return re.compile("|".join(alt)), dec, frozenset(migl)


_CATEGORIE = (("vs", "valuta"), ("vt", "valuta"), ("oh", "orario"), ("pc", "percento"), ("on", "ordinale"), ("an", "anno"),
              ("dc", "decimale"))


def espandi_numeri(testo: str, pacchetto: PacchettoLingua, rapporto: Rapporto | None = None,
                   disattive: frozenset[str] = frozenset()) -> str:
    """Scrive in lettere i numeri del testo in una sola passata (ogni numero è letto una volta sola).

    Ordine: valute, sequenze con trattini (telefoni, date: invariate), orari (senza AM/PM: invariati), percento, ordinali
    con suffisso, anni (solo 1000-2099 dopo una preposizione o un mese del pacchetto), decimali, cardinali. Un numero
    che non si può leggere (troppo grande, formato dubbio) resta com'è: il testo non si perde mai.
    Con `rapporto` conta ogni sostituzione come `num_<categoria>` (valuta, orario, percento, ordinale, anno, decimale,
    cardinale); una categoria in `disattive` lascia il testo com'è.
    """
    if "cardinali" not in pacchetto.numeri:
        return testo
    rx, dec, migl = _in_cache("numeri", pacchetto, _compila_numeri)
    valute = pacchetto.numeri.get("valute", {}).get("simboli", {})

    def pulito(s: str) -> str:
        return "".join("." if c == dec else c for c in s if c not in migl)

    def cambia(m: re.Match) -> str:
        g = m.groupdict()
        categoria = next((nome for gr, nome in _CATEGORIE if g.get(gr)), "cardinale" if g.get("cd") else "")
        if categoria in disattive:
            return m.group()
        try:
            nuovo = converti(m, g)
        except ValueError:  # include NumeroNonSupportatoError e interi troppo lunghi
            return m.group()
        if categoria:
            _registra(rapporto, categoria, m.group(), nuovo)
        return nuovo

    def converti(m: re.Match, g: dict) -> str:
        if g.get("vs"):
            voce = valute[g["vs"]]
            numero = pulito(g.get("vn"))
            if g.get("vsc"):
                return f"{decimale(numero, pacchetto)} {g['vsc'].strip()} {voce.get('dopo_scala', voce['p'])}"
            return importo(numero, g.get("vs"), pacchetto)
        if g.get("vt"):
            return importo(pulito(g.get("vm")), g.get("vt"), pacchetto)
        if g.get("tl"):
            return g.get("tl")
        if g.get("oh"):
            return orario(int(g.get("oh")), int(g.get("om")), pacchetto)
        if g.get("pc"):
            return percento(pulito(g.get("pc")), pacchetto)
        if g.get("on"):
            fem = g["os"].lower() in pacchetto.numeri["ordinali"].get("femminile", {}).get("suffissi", [])
            return ordinale(int(g.get("on")), pacchetto, fem)
        if g.get("an"):
            return g.get("cx") + anno(int(g.get("an")), pacchetto)
        if g.get("dc"):
            return decimale(pulito(g.get("dc")), pacchetto)
        cifre = pulito(g.get("cd"))
        if len(cifre) > 1 and cifre[0] == "0":
            return m.group()
        return cardinale_di_pacchetto(int(cifre), pacchetto)

    return rx.sub(cambia, testo)


def espandi_numeri_lingua(paragrafi: list[str], pacchetto: PacchettoLingua, rapporto: Rapporto,
                          disattive: frozenset[str] = frozenset()) -> list[str]:
    """Paragrafi con romani e numeri scritti in lettere secondo il pacchetto. Conta `num_<categoria>` nel rapporto;
    `disattive` contiene nomi di categoria («romano», «valuta», «orario», …)."""
    return [espandi_numeri(espandi_romani(p, pacchetto, rapporto, disattive), pacchetto, rapporto, disattive)
            for p in paragrafi]
