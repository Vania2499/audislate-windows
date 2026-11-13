# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 6b: esportazione di un libro (zip, cartella, M4B) nel formato dell'app Android.

Il formato è quello letto da BookSharingManager.kt (e confrontato con uno zip vero esportato dall'app): tutte le voci alla
radice, senza cartelle: `info.txt` (per l'uomo), `metadata.json` (version 1, id, title, author, language, totalDurationMs,
chapters[{chapterIndex, title, audioFile, textFile, durationMs, characterCount}]), `cover.jpg` (se c'è una copertina) e, per
ogni capitolo, `NN_titolo.ext` e `NN_titolo.txt`. Qui NN è la POSIZIONE tra i capitoli esportati (come l'Android, che rinumera
comunque all'importazione), non l'ordine del progetto: i file nel progetto restano `ordine+1`.

Si esportano i file già compressi e registrati (project.compressione): niente FFmpeg, niente ricompressione. Che siano ancora
aggiornati rispetto a opzioni, tag e copertina lo dice `compressione.da_rifare`, da chiamare prima; qui si controlla solo che i
file ci siano. I capitoli letti senza file compresso non si saltano in silenzio: EsportazioneIncompleta, a meno di
`solo_pronti=True` (si esportano quelli pronti e il risultato dice quali sono saltati). Un file sparito è CompressioneObsoleta.

Il testo di ogni capitolo è ricostruito dagli spezzoni (paragrafi separati da una riga vuota, titolo parlato escluso): è il testo
letto davvero, con i numeri in lettere. `characterCount` conta unità UTF-16 come `String.length` di Kotlin, perché l'Android lo
ricalcola così. La scrittura è atomica (`.parziale` e poi rinomina), annullabile, e un file già presente non si tocca se
qualcosa va storto. Nessun messaggio contiene testo del libro né percorsi.

Libri importati (origine «importato», Fase 6c-3): si esportano com'erano, con l'estensione originale di ogni file e il testo dove
c'è (`audio/NN.txt`); il parametro `formato` non conta. Senza testo: nessun `.txt` e `textFile` vuoto (l'Android lo accetta).

Limiti: Opus e M4B non sono provati sull'app Android (il M4A è il formato sicuro); zip oltre 4 GB non provati; la copertina è quella ridotta a 800 px se c'è, altrimenti l'originale.
"""
from __future__ import annotations

import errno
import json
import os
import shutil
import time
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from audio.copertina import valida_copertina
from audio.errori import CopertinaNonValida
from audio.tag import pulisci

from .compressione import FILE_COPERTINA_RIDOTTA, nome_sicuro
from .db import Obsoleto, Progetto, RigaCapitolo, RigaCompresso
from .errori import (CompressioneObsoleta, EsportazioneAnnullata, EsportazioneIncompleta, EsportazioneNonValida,
                     ImpostazioneProgettoNonValida)

ESTENSIONI = {"m4a": ".m4a", "opus": ".opus"}
MAX_TITOLO = 500
MAX_TITOLO_ZIP = 35
AVVISO_OPUS = "Opus non è ancora provato sull'app Android: il M4A è il formato sicuro."
GENERATORE = "Audislate per Windows"
BLOCCO_COPIA = 1024 * 1024


@dataclass(frozen=True)
class EsitoEsportazione:
    percorso: Path
    capitoli: int
    saltati: list[int] = field(default_factory=list)  # ordini dei capitoli letti non esportati (solo con solo_pronti=True)
    byte: int = 0
    durata_s: float = 0.0
    avvisi: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class _Voce:
    posizione: int  # da 1, tra i capitoli esportati
    file: str  # percorso relativo del file audio nel progetto
    titolo: str
    nome_audio: str
    nome_testo: str | None  # None: il capitolo non ha testo (libro importato senza .txt): nessun file e textFile vuoto
    testo: str | None
    caratteri: int  # unità UTF-16, come Kotlin
    durata_ms: int


def nome_zip(titolo_libro: str) -> str:
    """Il nome che propone l'app Android: `<titolo sanificato, 35 caratteri>_audiolibro.zip`."""
    return f"{nome_sicuro(titolo_libro, MAX_TITOLO_ZIP, 'audiolibro')}_audiolibro.zip"


def _unita_utf16(testo: str) -> int:
    return len(testo.encode("utf-16-le")) // 2


def leggi_testo_capitolo(progetto: Progetto, ordine: int) -> str:
    """Il testo letto del capitolo: gli spezzoni dello stesso paragrafo uniti con uno spazio, i paragrafi con una riga vuota."""
    paragrafi: dict[int, list[str]] = {}
    for s in progetto.spezzoni(ordine):
        if s.ruolo == "testo":
            paragrafi.setdefault(s.paragrafo, []).append(s.testo)
    return "\n\n".join(" ".join(parti) for _, parti in sorted(paragrafi.items()))


def _voci_importate(progetto: Progetto, avvisi: list[str]) -> list[_Voce]:
    """Un libro importato si esporta com'è: i file audio con la loro estensione (nessuna ricompressione) e, dove c'è, il testo."""
    righe = progetto.audio_importati()
    if not righe:
        raise EsportazioneNonValida("Non ci sono capitoli: non c'è niente da esportare.")
    sparito = [Obsoleto(r.ordine, Path(r.file).suffix.lstrip("."), "Il file non c'è più.")
               for r in righe if not progetto.percorso(r.file).is_file()]
    if sparito:
        raise CompressioneObsoleta(sparito)
    voci = []
    senza_testo = 0
    for posizione, r in enumerate(righe, start=1):
        titolo = pulisci(r.titolo, MAX_TITOLO) or f"Capitolo {posizione}"
        base = f"{posizione:02d}_{nome_sicuro(titolo)}"
        testo = None
        if r.testo_file:
            try:
                testo = progetto.percorso(r.testo_file).read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                senza_testo += 1
        voci.append(_Voce(posizione, r.file, titolo, base + Path(r.file).suffix, base + ".txt" if testo is not None else None,
                          testo, _unita_utf16(testo) if testo is not None else r.caratteri, r.durata_ms))
    if senza_testo:
        avvisi.append(f"{senza_testo} testi non si sono potuti leggere: escono senza testo.")
    return voci


def _voci(progetto: Progetto, formato: str, solo_pronti: bool, avvisi: list[str]) -> tuple[list[_Voce], list[int]]:
    if progetto.libro().origine != "creato":
        return _voci_importate(progetto, avvisi), []  # il formato scelto non conta: non si ricomprime
    if formato not in ESTENSIONI:
        raise ImpostazioneProgettoNonValida(f"Formato non valido: {formato}. Scegli tra {', '.join(ESTENSIONI)}.")
    letti = [c for c in progetto.capitoli() if c.stato != "escluso"]
    if not letti:
        raise EsportazioneNonValida("Non ci sono capitoli letti: non c'è niente da esportare.")
    pronti: list[tuple[RigaCapitolo, RigaCompresso]] = []
    mancanti: list[int] = []
    sparito: list[Obsoleto] = []
    for c in letti:
        r = progetto.compresso(c.ordine, formato) if c.stato == "completato" else None
        if r is None:
            mancanti.append(c.ordine)
        elif not progetto.percorso(r.file).is_file():
            sparito.append(Obsoleto(c.ordine, formato, "Il file non c'è più."))
        else:
            pronti.append((c, r))
    if sparito:
        raise CompressioneObsoleta(sparito)
    if not pronti or (mancanti and not solo_pronti):
        raise EsportazioneIncompleta(mancanti, len(letti))
    voci = []
    for posizione, (c, r) in enumerate(pronti, start=1):
        titolo = pulisci(c.titolo, MAX_TITOLO) or f"Capitolo {posizione}"
        base = f"{posizione:02d}_{nome_sicuro(titolo)}"
        testo = leggi_testo_capitolo(progetto, c.ordine)
        voci.append(_Voce(posizione, r.file, titolo, base + ESTENSIONI[formato], base + ".txt", testo, _unita_utf16(testo),
                          round(r.durata_s * 1000)))
    return voci, mancanti


def _copertina(progetto: Progetto, avvisi: list[str]) -> tuple[str, Path] | None:
    """(nome nello zip, file): la copertina ridotta se c'è (sempre JPEG), altrimenti l'originale con il nome giusto per il suo tipo
    (l'importatore Android cerca cover.jpg, cover.png e cover.jpeg)."""
    ridotta = progetto.cartella / FILE_COPERTINA_RIDOTTA
    candidati = [ridotta] if ridotta.is_file() else []
    originale = progetto.copertina()
    if originale is not None:
        candidati.append(originale)
    for f in candidati:
        try:
            tipo = valida_copertina(f.read_bytes()).tipo
        except (OSError, CopertinaNonValida):
            continue
        return ("cover.jpg" if tipo == "jpeg" else "cover.png"), f
    if candidati:
        avvisi.append("La copertina non si può usare: l'esportazione esce senza copertina.")
    return None


def _durata_totale(voci: list[_Voce]) -> str:
    totale = sum(v.durata_ms for v in voci)
    return f"{totale // 3_600_000}h {(totale % 3_600_000) // 60_000}m"


def _info_txt(progetto: Progetto, voci: list[_Voce], ora: Callable[[], float]) -> str:
    libro = progetto.libro()
    righe = [f"Titolo: {pulisci(libro.titolo, MAX_TITOLO)}", f"Autore: {pulisci(libro.autore, MAX_TITOLO)}",
             f"Lingua: {libro.lingua or 'it'}", f"Capitoli: {len(voci)}", f"Durata totale: {_durata_totale(voci)}",
             f"Generato con: {GENERATORE}", f"Data esportazione: {time.strftime('%Y-%m-%d %H:%M', time.localtime(ora()))}", "",
             "Elenco capitoli:"]
    for v in voci:
        sec = v.durata_ms // 1000
        righe.append(f"{v.posizione}. {v.titolo} ({sec // 60}m {sec % 60}s)")
    return "\n".join(righe) + "\n"


def _metadata_json(progetto: Progetto, voci: list[_Voce]) -> str:
    libro = progetto.libro()
    return json.dumps({
        "version": 1,
        "id": libro.id_condivisione,
        "title": pulisci(libro.titolo, MAX_TITOLO),
        "author": pulisci(libro.autore, MAX_TITOLO),
        "language": libro.lingua or "it",
        "totalDurationMs": sum(v.durata_ms for v in voci),
        "chapters": [{"chapterIndex": v.posizione - 1, "title": v.titolo, "audioFile": v.nome_audio, "textFile": v.nome_testo or "",
                      "durationMs": v.durata_ms, "characterCount": v.caratteri} for v in voci],
    }, ensure_ascii=False, indent=2)


def _messaggio_errore(e: OSError) -> str:
    if getattr(e, "errno", None) == errno.ENOSPC:
        return "Spazio insufficiente sul disco di destinazione."
    if isinstance(e, PermissionError):
        return "Non ho il permesso di scrivere nella destinazione."
    return "Non riesco a scrivere nella destinazione."


def _controlla_spazio(destinazione: Path, necessari: int) -> None:
    cartella = destinazione.parent
    while not cartella.exists() and cartella != cartella.parent:
        cartella = cartella.parent
    try:
        liberi = shutil.disk_usage(cartella).free
    except OSError:
        return  # non si riesce a misurare: si prova a scrivere, un errore vero arriverà
    margine = necessari + necessari // 50 + 1_000_000
    if liberi < margine:
        raise EsportazioneNonValida(f"Spazio insufficiente nella destinazione: servono circa {margine // 1_000_000 + 1} MB.")


def _prepara(progetto: Progetto, formato: str, solo_pronti: bool, ora: Callable[[], float]):
    avvisi: list[str] = []
    voci, saltati = _voci(progetto, formato, solo_pronti, avvisi)
    if formato == "opus" and progetto.libro().origine == "creato":
        avvisi.append(AVVISO_OPUS)
    if saltati:
        avvisi.append(f"{len(saltati)} capitoli non sono pronti e non sono stati esportati.")
    copertina = _copertina(progetto, avvisi)
    testi = [("info.txt", _info_txt(progetto, voci, ora)), ("metadata.json", _metadata_json(progetto, voci))]
    return voci, saltati, avvisi, copertina, testi


def _byte(progetto: Progetto, voci: list[_Voce], copertina, testi) -> int:
    return (sum(progetto.percorso(v.file).stat().st_size + (len(v.testo.encode("utf-8")) if v.testo is not None else 0)
                for v in voci)
            + sum(len(t.encode("utf-8")) for _, t in testi) + (copertina[1].stat().st_size if copertina else 0))


def _controlla_annullo(annulla: Callable[[], bool] | None) -> None:
    if annulla is not None and annulla():
        raise EsportazioneAnnullata()


def esporta_zip(progetto: Progetto, destinazione: str | Path, *, formato: str = "m4a", solo_pronti: bool = False,
                annulla: Callable[[], bool] | None = None, avanzamento: Callable[[int, int], None] | None = None,
                ora: Callable[[], float] = time.time) -> EsitoEsportazione:
    """Scrive lo zip nel formato dell'app Android in `destinazione` (un file; il nome suggerito è `nome_zip`). Un file già presente
    si sostituisce solo a cose fatte. `avanzamento(fatti, totale)` dopo ogni capitolo."""
    voci, saltati, avvisi, copertina, testi = _prepara(progetto, formato, solo_pronti, ora)
    destinazione = Path(destinazione)
    _controlla_spazio(destinazione, _byte(progetto, voci, copertina, testi))
    parziale = destinazione.with_name(destinazione.name + ".parziale")
    try:
        destinazione.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(parziale, "w", zipfile.ZIP_DEFLATED) as z:
            for nome, contenuto in testi:
                z.writestr(nome, contenuto.encode("utf-8"), compresslevel=6)
            if copertina:
                z.write(copertina[1], copertina[0], compresslevel=6)
            for i, v in enumerate(voci):
                _controlla_annullo(annulla)
                z.write(progetto.percorso(v.file), v.nome_audio, compresslevel=1)  # già compresso: poco da guadagnare
                if v.testo is not None:
                    z.writestr(v.nome_testo, v.testo.encode("utf-8"), compresslevel=6)
                if avanzamento:
                    avanzamento(i + 1, len(voci))
        os.replace(parziale, destinazione)
    except OSError as e:
        raise EsportazioneNonValida(_messaggio_errore(e)) from None
    finally:
        parziale.unlink(missing_ok=True)
    return EsitoEsportazione(destinazione, len(voci), saltati, destinazione.stat().st_size,
                             sum(v.durata_ms for v in voci) / 1000, avvisi)


def esporta_cartella(progetto: Progetto, destinazione: str | Path, *, formato: str = "m4a", solo_pronti: bool = False,
                     annulla: Callable[[], bool] | None = None, avanzamento: Callable[[int, int], None] | None = None,
                     ora: Callable[[], float] = time.time) -> EsitoEsportazione:
    """Gli stessi file dello zip, in una cartella NUOVA (se esiste già: errore, per non mescolare). Si scrive in una cartella
    temporanea e si rinomina alla fine."""
    voci, saltati, avvisi, copertina, testi = _prepara(progetto, formato, solo_pronti, ora)
    destinazione = Path(destinazione)
    if destinazione.exists():
        raise EsportazioneNonValida("La cartella di destinazione esiste già: scegli un nome nuovo.")
    _controlla_spazio(destinazione, _byte(progetto, voci, copertina, testi))
    temporanea = destinazione.with_name(destinazione.name + ".parziale")
    try:
        if temporanea.exists():
            shutil.rmtree(temporanea)
        temporanea.mkdir(parents=True)
        for nome, contenuto in testi:
            (temporanea / nome).write_text(contenuto, encoding="utf-8", newline="")
        if copertina:
            shutil.copyfile(copertina[1], temporanea / copertina[0])
        for i, v in enumerate(voci):
            _controlla_annullo(annulla)
            shutil.copyfile(progetto.percorso(v.file), temporanea / v.nome_audio)
            if v.testo is not None:
                (temporanea / v.nome_testo).write_text(v.testo, encoding="utf-8", newline="")
            if avanzamento:
                avanzamento(i + 1, len(voci))
        os.replace(temporanea, destinazione)
    except OSError as e:
        raise EsportazioneNonValida(_messaggio_errore(e)) from None
    finally:
        shutil.rmtree(temporanea, ignore_errors=True)
    return EsitoEsportazione(destinazione, len(voci), saltati, sum(f.stat().st_size for f in destinazione.iterdir()),
                             sum(v.durata_ms for v in voci) / 1000, avvisi)


def esporta_m4b(progetto: Progetto, destinazione: str | Path, *,
                annulla: Callable[[], bool] | None = None) -> EsitoEsportazione:
    """Copia il M4B del libro (già creato con `compressione.crea_m4b_libro`) in `destinazione`. La copertina e i capitoli sono già
    dentro il file. Il nome è libero: nel lettore di Windows `.m4b` non ha un'app associata, mentre lo stesso file con
    estensione `.m4a` si riproduce (provato a mano nella Fase 5f)."""
    riga = progetto.m4b()
    if riga is None:
        raise EsportazioneNonValida("Il M4B di questo libro non è stato ancora creato.")
    segnalati = [o for o in progetto.verifica_compressi() if o.formato == "m4b"]
    if segnalati:
        raise CompressioneObsoleta(segnalati)
    sorgente = progetto.percorso(riga.file)
    destinazione = Path(destinazione)
    _controlla_spazio(destinazione, sorgente.stat().st_size)
    parziale = destinazione.with_name(destinazione.name + ".parziale")
    try:
        destinazione.parent.mkdir(parents=True, exist_ok=True)
        with open(sorgente, "rb") as da, open(parziale, "wb") as a:
            while blocco := da.read(BLOCCO_COPIA):
                _controlla_annullo(annulla)
                a.write(blocco)
        os.replace(parziale, destinazione)
    except OSError as e:
        raise EsportazioneNonValida(_messaggio_errore(e)) from None
    finally:
        parziale.unlink(missing_ok=True)
    return EsitoEsportazione(destinazione, riga.capitoli, [], destinazione.stat().st_size, riga.durata_s, [])
