"""Fase 6d: funzioni per l'interfaccia (la Fase 7 le collega al trascinamento e ai pulsanti). Nessuna dipendenza da PySide6.

- `importa_percorsi`: importa come libri «solo audio» ciò che l'utente trascina o sceglie. Ogni cartella e ogni zip è un libro; tutti i
  file audio sciolti insieme sono un solo libro. Un libro che fallisce non ferma gli altri: l'esito dice quali sono falliti e perché.
- `mostra_in_esplora`: apre Esplora file su una cartella o con un file selezionato.

I messaggi sono in italiano e non contengono testo del libro né percorsi (delle sorgenti si dà solo il nome).
"""
from __future__ import annotations

import os
import sqlite3
import subprocess
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Sequence

from audio.ffmpeg import Ffmpeg, trova_ffmpeg

from .compressione import nome_sicuro
from .db import FILE_STATO, Progetto, cartella_progetti
from .errori import ErroreProgetto, ImportazioneAnnullata
from .importazione import leggi_sorgente

MAX_TITOLO_CARTELLA = 40


@dataclass(frozen=True)
class LibroImportato:
    cartella: Path
    titolo: str
    capitoli: int
    avvisi: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class ImportazioneFallita:
    sorgente: str  # solo il nome (file o cartella), mai il percorso
    messaggio: str


@dataclass(frozen=True)
class EsitoImportazione:
    importati: list[LibroImportato] = field(default_factory=list)
    falliti: list[ImportazioneFallita] = field(default_factory=list)
    annullato: bool = False


def _id_esistenti(radice: Path) -> set[str]:
    """Gli `id_condivisione` dei progetti già in libreria, letti in sola lettura (senza migrare né modificare nulla)."""
    trovati: set[str] = set()
    if not radice.is_dir():
        return trovati
    for stato in radice.glob(f"*/{FILE_STATO}"):
        con = None
        try:
            con = sqlite3.connect(f"{stato.as_uri()}?mode=ro", uri=True, timeout=2)
            riga = con.execute("SELECT id_condivisione FROM libro LIMIT 1").fetchone()
            if riga and riga[0]:
                trovati.add(riga[0])
        except sqlite3.Error:
            pass  # progetto in formato 1, corrotto o occupato: non conta come doppione
        finally:
            if con is not None:
                con.close()
    return trovati


def _gruppi(percorsi: Sequence[str | Path]) -> list[tuple[str, str | Path | list[Path]]]:
    """(nome per i messaggi, sorgente): una voce per cartella o zip, una sola per tutti i file sciolti."""
    gruppi: list[tuple[str, str | Path | list[Path]]] = []
    sciolti: list[Path] = []
    for x in percorsi:
        p = Path(x)
        if p.is_dir() or (p.is_file() and p.suffix.lower() == ".zip"):
            gruppi.append((p.name, p))
        else:
            sciolti.append(p)
    if sciolti:
        gruppi.append((sciolti[0].name if len(sciolti) == 1 else f"{sciolti[0].name} e altri {len(sciolti) - 1}", sciolti))
    return gruppi


def _cartella_nuova(radice: Path, titolo: str) -> Path:
    base = nome_sicuro(titolo, MAX_TITOLO_CARTELLA, "libro")
    while True:
        c = radice / f"{base}_{uuid.uuid4().hex[:8]}"
        if not c.exists():
            return c


def importa_percorsi(percorsi: Sequence[str | Path], *, radice: str | Path | None = None, ffmpeg: Ffmpeg | None = None,
                     annulla: Callable[[], bool] | None = None, ora: Callable[[], float] = time.time) -> EsitoImportazione:
    """Importa i libri. Se FFmpeg non c'è, solleva l'errore di `trova_ffmpeg` (in italiano) senza importare nulla.
    Un libro con lo stesso id di condivisione di uno già in libreria si importa lo stesso, con un nuovo id e un avviso."""
    if not percorsi:
        raise ErroreProgetto("Non c'è niente da importare.")
    radice = Path(radice) if radice is not None else cartella_progetti()
    gruppi = _gruppi(percorsi)
    ff = ffmpeg or trova_ffmpeg()
    noti = _id_esistenti(radice)
    importati: list[LibroImportato] = []
    falliti: list[ImportazioneFallita] = []
    for nome, sorgente in gruppi:
        if annulla is not None and annulla():
            return EsitoImportazione(importati, falliti, annullato=True)
        libro = None
        try:
            libro = leggi_sorgente(sorgente)
            avvisi = list(libro.avvisi)
            if libro.id_condivisione and libro.id_condivisione in noti:
                libro.id_condivisione = str(uuid.uuid4())
                avvisi.append("Hai già in libreria un libro con lo stesso identificativo: questo è stato aggiunto come libro nuovo.")
            radice.mkdir(parents=True, exist_ok=True)
            cartella = _cartella_nuova(radice, libro.titolo)
            progetto = Progetto.crea_importato(cartella, libro, ff, ora=ora, annulla=annulla)
            try:
                id_nuovo = progetto.libro().id_condivisione
                importati.append(LibroImportato(cartella, libro.titolo, len(libro.capitoli), avvisi))
                noti.add(id_nuovo)
            finally:
                progetto.chiudi()
        except ImportazioneAnnullata:
            return EsitoImportazione(importati, falliti, annullato=True)
        except ErroreProgetto as e:
            falliti.append(ImportazioneFallita(nome, str(e)))
        except OSError:
            falliti.append(ImportazioneFallita(nome, "Non riesco a leggere o a scrivere i file (disco pieno o file non accessibile)."))
        finally:
            if libro is not None:
                libro.chiudi()
    return EsitoImportazione(importati, falliti)


def _lancia(comando: list[str]) -> None:
    subprocess.Popen(comando)  # explorer.exe esce con 1 anche se riesce: non si controlla il codice


def mostra_in_esplora(percorso: str | Path, *, lancia: Callable[[list[str]], None] | None = None) -> None:
    """Un file: Esplora si apre sulla sua cartella col file selezionato. Una cartella: si apre."""
    p = Path(percorso)
    if p.is_dir():
        comando = ["explorer", os.path.normpath(p)]
    elif p.is_file():
        comando = ["explorer", f"/select,{os.path.normpath(p)}"]
    else:
        raise ErroreProgetto("Il file o la cartella non esiste più.")
    try:
        (lancia or _lancia)(comando)
    except OSError:
        raise ErroreProgetto("Non riesco ad aprire Esplora file.") from None
