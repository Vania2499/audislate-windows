# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Funzioni condivise dagli estrattori di testo semplice (TXT e MD).

Qui si ESTRAE soltanto: nessuna pulizia del testo (Fase 2).
"""
from __future__ import annotations

import codecs
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from charset_normalizer import from_bytes

from .modelli import Chapter, ExtractionError

SOGLIA_TESTO_INIZIALE = 500  # caratteri: oltre, il testo prima del primo titolo è "incerto"
DIM_BLOCCO = 20000  # caratteri circa per blocco quando non ci sono titoli
SOGLIA_LUNGO = 80_000  # caratteri: un capitolo "capitolo" più lungo si divide in parti
DIM_PARTE = 40_000  # caratteri circa per parte
SOGLIA_TITOLO_BREVE = 100  # caratteri: sotto, un capitolo seguito da un capitolo vero è un probabile titolo di parte
MOTIVO_TITOLO_BREVE = "Capitolo molto breve prima di un capitolo vero: probabile titolo di parte"

# Tipo del capitolo dedotto dal titolo (titolo intero, senza punteggiatura finale). Usato da EPUB e PDF.
TIPI_DA_TITOLO = [
    # «indice», «indici», «sommario» e gli indici di fine libro (nomi, luoghi, volume...). Non il solo «index».
    (re.compile(
        r"(indic[ei]|sommario|table of contents|contents|"
        r"indice (dei contenuti|dei capitoli|generale|analitico|del volume|del libro|dell['’]opera|"
        r"dei nomi|dei luoghi|dei nomi e dei luoghi|dei nomi e delle cose notevoli|"
        r"delle illustrazioni|delle tavole|degli autori))", re.I), "indice"),
    (re.compile(r"(copertina|cover)", re.I), "copertina"),
    (re.compile(r"(frontespizio|title ?page)", re.I), "frontespizio"),
    (re.compile(r"(note|note al testo|note dell'autore|notes|endnotes|footnotes)", re.I), "note"),
    (re.compile(r"(colophon|copyright|ringraziamenti|dedica|acknowledg\w+)", re.I), "altro"),
]


MOTIVO_TIPO_DA_TITOLO = "Tipo dedotto dal titolo"


def tipo_da_titolo(titolo: str) -> str:
    """Tipo dedotto dal titolo («indice», «note»...), stringa vuota se il titolo non lo indica."""
    t = titolo.strip().rstrip(".:;").strip()
    return next((tipo for rx, tipo in TIPI_DA_TITOLO if rx.fullmatch(t)), "")


_BOM = [
    (codecs.BOM_UTF32_LE, "utf-32"),  # prima di UTF-16: BOM_UTF32_LE inizia come BOM_UTF16_LE
    (codecs.BOM_UTF32_BE, "utf-32"),
    (codecs.BOM_UTF8, "utf-8-sig"),
    (codecs.BOM_UTF16_LE, "utf-16"),
    (codecs.BOM_UTF16_BE, "utf-16"),
]


@dataclass
class TitoloRilevato:
    inizio: int  # indice (da 0) della riga del titolo
    fine: int  # indice della prima riga dopo il titolo
    titolo: str
    incerto: bool = False
    motivo: str = ""


def leggi_byte(percorso: Path) -> bytes:
    try:
        return percorso.read_bytes()
    except FileNotFoundError:
        raise ExtractionError(f"File non trovato: {percorso.name}") from None
    except OSError as e:
        raise ExtractionError(f"Impossibile leggere il file «{percorso.name}»: {e.strerror or e}") from None


# Codifiche a 8 bit: charset_normalizer dà spesso chaos 0 a più codifiche (cp1252, cp1250, cp1257, cp1258...) e ne sceglie
# una che per l'italiano rovina le vocali accentate (cp1258: segni combinanti staccati, ś ṛ ṭ). Si guarda il contenuto.
CHAOS_TOLLERANZA = 0.05  # candidate considerate: chaos entro questa distanza dalla migliore
SOSPETTO_ALTO = 0.2  # la scelta di charset_normalizer si cambia solo se più di così dei caratteri non ASCII sono strani
SOSPETTO_BASSO = 0.05  # ...e solo per una candidata che ne ha meno di così
_LETTERE_ACCETTATE = frozenset("àèéìòùÀÈÉÌÒÙáíóúÁÍÓÚâêîôûÂÊÎÔÛäëïöüÄËÏÖÜçÇñÑß")
_PUNTEGGIATURA_ACCETTATA = frozenset("°«»€·•")


def _sospetto(testo: str) -> float:
    """Quota dei caratteri non ASCII (dopo l'NFC) che un testo italiano non contiene: segni combinanti rimasti, lettere
    rare (ś ṛ ŕ ě...), simboli (¹ ³ ¿), carattere di sostituzione. 0 se non ci sono caratteri non ASCII."""
    non_ascii = [c for c in unicodedata.normalize("NFC", testo) if ord(c) > 127]
    if not non_ascii:
        return 0.0
    strani = sum(1 for c in non_ascii
                 if not (c in _LETTERE_ACCETTATE or c in _PUNTEGGIATURA_ACCETTATA or 0x2000 <= ord(c) <= 0x206F))
    return strani / len(non_ascii)


def _scegli_codifica(candidate):
    """La migliore secondo charset_normalizer, a meno che dia testo non italiano e un'altra candidata alla pari dia
    testo italiano. Con una sola candidata, o se nessuna è chiaramente meglio, non cambia nulla."""
    elenco = list(candidate)
    if not elenco:
        return None
    migliore = elenco[0]
    if _sospetto(str(migliore)) <= SOSPETTO_ALTO:
        return migliore
    alla_pari = [m for m in elenco[1:] if m.chaos <= migliore.chaos + CHAOS_TOLLERANZA]
    punteggi = [(_sospetto(str(m)), i, m) for i, m in enumerate(alla_pari)]
    punteggi = [x for x in punteggi if x[0] <= SOSPETTO_BASSO]
    return min(punteggi, key=lambda x: (x[0], x[1]))[2] if punteggi else migliore


def decodifica(dati: bytes, nome: str) -> tuple[str, str]:
    """Restituisce (testo, nome della codifica). Errore chiaro se non è testo leggibile."""
    for bom, codifica in _BOM:
        if dati.startswith(bom):
            try:
                return dati.decode(codifica), codifica
            except UnicodeDecodeError:
                raise ExtractionError(f"Il file «{nome}» ha una codifica non valida.") from None

    if b"\x00" in dati:
        # Testo UTF-16/32 senza BOM, oppure file binario.
        m = from_bytes(dati).best()
        if m is not None and m.encoding.startswith(("utf_16", "utf_32")):
            return str(m), m.encoding
        raise ExtractionError(f"Il file «{nome}» non sembra un file di testo.")

    try:
        return dati.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        pass

    m = _scegli_codifica(from_bytes(dati))
    if m is not None:
        return str(m), m.encoding
    try:
        return dati.decode("cp1252"), "cp1252"
    except UnicodeDecodeError:
        raise ExtractionError(
            f"Non riesco a riconoscere la codifica del file «{nome}». "
            "Salvalo come UTF-8 e riprova."
        ) from None


def avviso_codifica(codifica: str) -> list[str]:
    if codifica.lower().replace("_", "-") in ("utf-8", "utf-8-sig", "ascii"):
        return []
    return [f"Codifica del file rilevata: {codifica}. Controlla che accenti e apostrofi siano corretti."]


def a_righe(testo: str) -> list[str]:
    return testo.replace("\r\n", "\n").replace("\r", "\n").split("\n")


def costruisci_capitoli(righe: list[str], titoli: list[TitoloRilevato], prefisso: str) -> list[Chapter]:
    """Capitoli = testo tra un titolo e il successivo. Il testo prima del primo titolo
    diventa un capitolo di tipo "altro". Nessuna riga viene scartata."""
    n = len(righe)
    capitoli: list[Chapter] = []
    primo = titoli[0].inizio if titoli else n

    iniziale = "\n".join(righe[:primo]).strip()
    if iniziale:
        lungo = len(iniziale) > SOGLIA_TESTO_INIZIALE
        capitoli.append(Chapter(
            "Testo iniziale", iniziale, 0, f"{prefisso}:righe 1-{primo}", tipo="altro",
            incerto=lungo,
            motivo_incerto="Testo lungo prima del primo titolo" if lungo else "",
        ))

    for k, t in enumerate(titoli):
        fine = titoli[k + 1].inizio if k + 1 < len(titoli) else n
        testo = "\n".join(righe[t.fine:fine]).strip()
        incerto, motivo = t.incerto, t.motivo
        tipo = tipo_da_titolo(t.titolo)  # «Indice dei Capitoli», «Note»...: come per EPUB e PDF
        if tipo:
            motivo = f"{motivo}; {MOTIVO_TIPO_DA_TITOLO}" if motivo else MOTIVO_TIPO_DA_TITOLO
            incerto = True
        if not testo:
            motivo = f"{motivo}; capitolo senza testo" if motivo else "Capitolo senza testo"
            incerto = True
        capitoli.append(Chapter(
            t.titolo, testo, len(capitoli), f"{prefisso}:righe {t.inizio + 1}-{fine}",
            tipo=tipo or "capitolo", incerto=incerto, motivo_incerto=motivo,
        ))
    return capitoli


def dividi_in_blocchi(righe: list[str], dimensione: int) -> list[tuple[int, int]]:
    """Intervalli di righe [a, b) di circa `dimensione` caratteri, tagliati tra paragrafi.
    Un paragrafo più lungo di `dimensione` resta intero (nessun taglio a metà frase)."""
    n = len(righe)
    paragrafi: list[tuple[int, int]] = []
    inizio = i = 0
    while i < n:
        while i < n and righe[i].strip():
            i += 1
        while i < n and not righe[i].strip():
            i += 1
        paragrafi.append((inizio, i))
        inizio = i

    blocchi: list[tuple[int, int]] = []
    ini, dim = 0, 0
    for a, b in paragrafi:
        d = sum(len(r) + 1 for r in righe[a:b])
        if dim > 0 and dim + d > dimensione:
            blocchi.append((ini, a))
            ini, dim = a, 0
        dim += d
    if dim > 0 or not blocchi:
        blocchi.append((ini, n))
    return blocchi


def lunghezza_paragrafi(paras: list[str]) -> int:
    """Caratteri del testo ottenuto unendo i paragrafi con una riga vuota."""
    return sum(len(p) for p in paras) + 2 * max(len(paras) - 1, 0)


def parti_per_paragrafi(paras: list[str], dimensione: int = DIM_PARTE) -> list[tuple[int, int]]:
    """Intervalli di paragrafi [a, b) di circa `dimensione` caratteri. Un paragrafo più lungo resta intero;
    una coda troppo piccola (sotto un quarto) si unisce alla parte precedente."""
    parti: list[list[int]] = []
    inizio, dim = 0, 0
    for i, p in enumerate(paras):
        if dim > 0 and dim + len(p) + 2 > dimensione:
            parti.append([inizio, i])
            inizio, dim = i, 0
        dim += len(p) + 2
    parti.append([inizio, len(paras)])
    if len(parti) > 1 and lunghezza_paragrafi(paras[parti[-1][0]:]) < dimensione // 4:
        coda = parti.pop()
        parti[-1][1] = coda[1]
    return [(a, b) for a, b in parti]


def marca_titoli_brevi(capitoli: list[Chapter]) -> None:
    """Capitoli di tipo "capitolo" sotto SOGLIA_TITOLO_BREVE caratteri, in serie e seguiti da un capitolo
    normale (es. pagine con il titolo di una parte): diventano "frontespizio", incerti. Il testo resta.
    Stessa regola dell'EPUB, applicata ai capitoli già costruiti."""
    i = 0
    while i < len(capitoli):
        if capitoli[i].tipo != "capitolo" or len(capitoli[i].testo) >= SOGLIA_TITOLO_BREVE:
            i += 1
            continue
        j = i
        while j < len(capitoli) and capitoli[j].tipo == "capitolo" and len(capitoli[j].testo) < SOGLIA_TITOLO_BREVE:
            j += 1
        if j < len(capitoli) and capitoli[j].tipo == "capitolo":  # la serie finisce su un capitolo normale
            for c in capitoli[i:j]:
                c.tipo = "frontespizio"
                c.incerto = True
                c.motivo_incerto = (f"{c.motivo_incerto}; {MOTIVO_TITOLO_BREVE}" if c.motivo_incerto
                                    else MOTIVO_TITOLO_BREVE)
        i = j


def dividi_capitoli_lunghi(capitoli: list[Chapter]) -> list[Chapter]:
    """Divide i capitoli di tipo "capitolo" oltre SOGLIA_LUNGO a confini di paragrafo (riga vuota), in parti da
    circa DIM_PARTE caratteri («<titolo> – Parte N»). Le parti sono incerte; il testo non cambia, solo si taglia.
    Rinumera `ordine`."""
    out: list[Chapter] = []
    for c in capitoli:
        paras = c.testo.split("\n\n")
        parti = parti_per_paragrafi(paras) if c.tipo == "capitolo" and len(c.testo) > SOGLIA_LUNGO else []
        if len(parti) < 2:
            out.append(c)
            continue
        motivo = "Capitolo molto lungo diviso a confini di paragrafo (circa 40.000 caratteri)"
        for n, (a, b) in enumerate(parti, 1):
            out.append(Chapter(
                f"{c.titolo} – Parte {n}", "\n\n".join(paras[a:b]).strip(), 0,
                f"{c.origine}[parte {n}/{len(parti)}]", c.tipo, True,
                f"{c.motivo_incerto}; {motivo}" if c.motivo_incerto else motivo))
    for k, c in enumerate(out):
        c.ordine = k
    return out


def capitoli_a_blocchi(righe: list[str], prefisso: str, dimensione: int) -> list[Chapter]:
    blocchi = [(a, b) for a, b in dividi_in_blocchi(righe, dimensione) if "".join(righe[a:b]).strip()]
    unico = len(blocchi) == 1
    return [
        Chapter(
            "Testo" if unico else f"Blocco {k}",
            "\n".join(righe[a:b]).strip(), k - 1, f"{prefisso}:righe {a + 1}-{b}",
            incerto=not unico,
            motivo_incerto="" if unico else "Capitoli non trovati: testo diviso in blocchi di dimensione fissa",
        )
        for k, (a, b) in enumerate(blocchi, 1)
    ]
