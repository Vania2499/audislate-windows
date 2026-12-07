# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 6d: funzioni per l'interfaccia (la Fase 7 le collega al trascinamento e ai pulsanti). Nessuna dipendenza da PySide6.

- `importa_percorsi`: importa come libri «solo audio» ciò che l'utente trascina o sceglie. Ogni cartella e ogni zip è un libro; tutti i
  file audio sciolti insieme sono un solo libro. Un libro che fallisce non ferma gli altri: l'esito dice quali sono falliti e perché.
- `mostra_in_esplora`: apre Esplora file su una cartella o con un file selezionato.

I messaggi sono in italiano e non contengono testo del libro né percorsi (delle sorgenti si dà solo il nome).
"""
from __future__ import annotations

import os
import re
import shutil
import sqlite3
import subprocess
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Sequence

from audio.copertina import MAX_BYTE as MAX_BYTE_COPERTINA, normalizza_copertina
from audio.errori import CodificaAnnullata, CopertinaNonValida
from audio.ffmpeg import Ffmpeg, trova_ffmpeg
from extractor import FORMATI, RIFIUTATI, ExtractionError, extract
from engines.errori import ImpostazioneNonValida
from engines.modelli import lingua_della_voce
from textprep import prepara_libro, titolo_parlato
from textprep.lingue.validazione import PacchettoLinguaError
from textprep.modelli import Opzioni
from textprep.spezzoni import spezza

from .blocco import NOME_FILE as NOME_BLOCCO, occupato
from .compressione import (FILE_COPERTINA_RIDOTTA, FILE_COPERTINA_UTENTE, EsitoM4b, OpzioniCompressione, OpzioniM4b, aggiorna_copertina_libro, comprimi_libro, crea_m4b_libro, nome_sicuro)
from .condivisione import EsitoEsportazione, esporta_zip, leggi_testo_capitolo
from .db import FILE_STATO, Configurazione, Progetto, cartella_progetti
from .registro import registro
from .errori import (CompressioneObsoleta, ErroreProgetto, EsportazioneAnnullata, ImportazioneAnnullata, LavoroGiaAttivo,
                     LibroIncompleto)
from .impostazioni import leggi as leggi_impostazioni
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


def e_testo(percorso: str | Path) -> bool:
    p = Path(percorso)
    return p.is_file() and p.suffix.lower() in (*FORMATI, *RIFIUTATI)


def crea_libri_da_testo(percorsi: Sequence[str | Path], *, radice: str | Path | None = None,
                        configurazione: Configurazione | None = None, annulla: Callable[[], bool] | None = None,
                        ora: Callable[[], float] = time.time) -> EsitoImportazione:
    """Crea un progetto per ogni libro di testo (EPUB, DOCX, PDF, MD, TXT): estrazione, preparazione, `Progetto.crea`.
    La voce è quella delle Impostazioni, se `configurazione` manca. Un libro che fallisce non ferma gli altri.
    I messaggi sono in italiano e non contengono testo del libro (delle sorgenti si dà solo il nome)."""
    if not percorsi:
        raise ErroreProgetto("Non c'è niente da importare.")
    radice = Path(radice) if radice is not None else cartella_progetti()
    configurazione = configurazione or leggi_impostazioni().impostazioni.configurazione_nuovo_libro()
    importati: list[LibroImportato] = []
    falliti: list[ImportazioneFallita] = []
    for x in percorsi:
        sorgente = Path(x)
        if annulla is not None and annulla():
            return EsitoImportazione(importati, falliti, annullato=True)
        cartella = None
        try:
            libro = extract(sorgente)
            # la lingua viene dalla voce: mai le regole italiane per una voce di un'altra lingua
            preparato = prepara_libro(libro, Opzioni(lingua=lingua_della_voce(configurazione.voce)))
            if not any(c.letto for c in preparato.capitoli):
                raise ErroreProgetto("Nel libro non c'è testo da leggere.")
            radice.mkdir(parents=True, exist_ok=True)
            cartella = _cartella_nuova(radice, libro.titolo)
            progetto = Progetto.crea(cartella, preparato, configurazione, copertina=libro.copertina, ora=ora)
            try:
                importati.append(LibroImportato(cartella, libro.titolo, len(preparato.capitoli),
                                                list(preparato.avvisi) + list(progetto.avvisi)))
            finally:
                progetto.chiudi()
        except (ExtractionError, ErroreProgetto, PacchettoLinguaError, ImpostazioneNonValida) as e:
            falliti.append(ImportazioneFallita(sorgente.name, str(e)))
            _pulisci_nuova(cartella)
        except OSError:
            falliti.append(ImportazioneFallita(sorgente.name, "Non riesco a leggere o a scrivere i file (disco pieno o file non accessibile)."))
            _pulisci_nuova(cartella)
        except Exception as e:  # nessun testo del libro: solo il tipo
            falliti.append(ImportazioneFallita(sorgente.name, f"Il libro non si può leggere ({type(e).__name__})."))
            _pulisci_nuova(cartella)
    return EsitoImportazione(importati, falliti)


def _pulisci_nuova(cartella: Path | None) -> None:
    """Toglie la cartella appena inventata se il progetto non è nato (il nome è nuovo: non c'è altro dentro)."""
    if cartella is not None and cartella.is_dir() and not (cartella / FILE_STATO).exists():
        shutil.rmtree(cartella, ignore_errors=True)


def importa_libri(percorsi: Sequence[str | Path], *, radice: str | Path | None = None,
                  configurazione: Configurazione | None = None, ffmpeg: Ffmpeg | None = None,
                  annulla: Callable[[], bool] | None = None, ora: Callable[[], float] = time.time) -> EsitoImportazione:
    """Punto d'ingresso della Libreria: i file di testo diventano libri da convertire, il resto (zip, cartelle, audio)
    libri «solo audio». Gli esiti si sommano."""
    inizio = ora()
    esito = _importa_libri(percorsi, radice, configurazione, ffmpeg, annulla, ora)
    registro().info("Importazione: %d libri, %d falliti, annullata=%s, %.1f s", len(esito.importati), len(esito.falliti),
                    esito.annullato, ora() - inizio)
    return esito


def _importa_libri(percorsi, radice, configurazione, ffmpeg, annulla, ora) -> EsitoImportazione:
    testo = [p for p in percorsi if e_testo(p)]
    resto = [p for p in percorsi if not e_testo(p)]
    if not testo:
        return importa_percorsi(percorsi, radice=radice, ffmpeg=ffmpeg, annulla=annulla, ora=ora)
    da_testo = crea_libri_da_testo(testo, radice=radice, configurazione=configurazione, annulla=annulla, ora=ora)
    if not resto or da_testo.annullato:
        return da_testo
    audio = importa_percorsi(resto, radice=radice, ffmpeg=ffmpeg, annulla=annulla, ora=ora)
    return EsitoImportazione(da_testo.importati + audio.importati, da_testo.falliti + audio.falliti, audio.annullato)


@dataclass(frozen=True)
class EsitoCompressione:
    fatti: int = 0
    riusati: int = 0
    obsoleti: int = 0  # file da rifare, non toccati: servono la conferma dell'utente e rifai=True
    non_pronti: int = 0  # capitoli letti non ancora completati
    m4b: EsitoM4b | None = None
    avvisi: list[str] = field(default_factory=list)
    annullato: bool = False


@dataclass(frozen=True)
class EsitoEsportazioneLibro:
    esito: EsitoEsportazione | None  # None se annullata: nessun file creato
    annullato: bool = False


def _solo_audio(progetto: Progetto) -> bool:
    return progetto.libro().origine == "importato"


def comprimi_libro_azione(cartella: str | Path, *, opzioni: OpzioniCompressione | None = None, m4b: bool = False,
                          rifai: bool = False, ffmpeg: Ffmpeg | None = None, annulla: Callable[[], bool] | None = None,
                          avanzamento: Callable[[int, int], None] | None = None) -> EsitoCompressione:
    """Comprime i capitoli completati di un libro (e, con `m4b=True`, crea anche il M4B se il libro è finito).
    Se FFmpeg manca, solleva l'errore di `trova_ffmpeg` (in italiano) prima di aprire il progetto. L'annullamento non solleva:
    `annullato=True` e i file già fatti restano. Gli altri errori escono com'erano (già in italiano, senza testo del libro).
    I file obsoleti non si toccano (si contano in `obsoleti`) a meno di `rifai=True`."""
    ff = ffmpeg or trova_ffmpeg()
    opzioni = opzioni or leggi_impostazioni().impostazioni.opzioni_compressione()
    with Progetto.apri(cartella) as progetto:
        if _solo_audio(progetto):
            raise ErroreProgetto("Questo libro è solo audio: non si comprime.")
        try:
            r = comprimi_libro(progetto, ff, opzioni, rifai_obsoleti=rifai, annulla=annulla, avanzamento=avanzamento)
        except CodificaAnnullata:
            return EsitoCompressione(annullato=True)
        avvisi = list(r.avvisi)
        obsoleti = len(r.obsoleti)
        esito_m4b = None
        if m4b:
            try:
                esito_m4b = crea_m4b_libro(progetto, ff, OpzioniM4b(None, opzioni.normalizza), rifai=rifai, annulla=annulla)
            except CodificaAnnullata:
                return EsitoCompressione(len(r.fatti), len(r.riusati), obsoleti, len(r.non_pronti), None, avvisi, annullato=True)
            except LibroIncompleto as e:
                avvisi.append(str(e))
            except CompressioneObsoleta as e:
                obsoleti += len(e.obsoleti)
        registro().info("Compressione: %d fatti, %d riusati, %d obsoleti, M4B=%s", len(r.fatti), len(r.riusati), obsoleti,
                        esito_m4b is not None)
        return EsitoCompressione(len(r.fatti), len(r.riusati), obsoleti, len(r.non_pronti), esito_m4b, avvisi)


def esporta_libro_azione(cartella: str | Path, destinazione: str | Path, *, formato: str | None = None, solo_pronti: bool = False,
                         annulla: Callable[[], bool] | None = None,
                         avanzamento: Callable[[int, int], None] | None = None) -> EsitoEsportazioneLibro:
    """Esporta il libro in uno zip nel formato dell'app Android. Il formato è quello delle Impostazioni se manca.
    L'annullamento non solleva: `annullato=True` e nessun file creato. Gli altri errori escono com'erano."""
    formato = formato or leggi_impostazioni().impostazioni.formato
    with Progetto.apri(cartella) as progetto:
        try:
            esito = esporta_zip(progetto, destinazione, formato=formato, solo_pronti=solo_pronti, annulla=annulla,
                                avanzamento=avanzamento)
        except EsportazioneAnnullata:
            return EsitoEsportazioneLibro(None, annullato=True)
    registro().info("Esportazione zip completata (formato %s)", formato)
    return EsitoEsportazioneLibro(esito)


def elimina_libro(cartella: str | Path, *, radice: str | Path | None = None) -> None:
    """Cancella la cartella del progetto e basta (gli zip esportati altrove non si toccano). Rifiuta se la cartella non è
    un progetto direttamente sotto la radice o se una conversione è in corso. Gli errori non contengono testo del libro."""
    radice_p = Path(radice) if radice is not None else cartella_progetti()
    try:
        p = Path(cartella).resolve()
        base = radice_p.resolve()
    except OSError:
        raise ErroreProgetto("Il libro non si trova più.") from None
    if p.parent != base or not p.is_dir() or not (p / FILE_STATO).is_file():
        raise ErroreProgetto("Questa cartella non è un libro della libreria: non la elimino.")
    if occupato(p / NOME_BLOCCO):
        raise ErroreProgetto("C'è una conversione in corso per questo libro: annullala prima di eliminarlo.")
    try:
        shutil.rmtree(p)
    except OSError:
        raise ErroreProgetto("Non riesco a eliminare tutti i file del libro: forse sono aperti in un altro programma. "
                             "Chiudili e riprova.") from None
    registro().info("Libro eliminato")


@dataclass(frozen=True)
class TestoCapitolo:
    titolo: str
    testo: str  # paragrafi separati da una riga vuota (come nello zip per l'Android)
    modificabile: bool
    motivo: str = ""  # perché è in sola lettura (vuoto se modificabile)


LATO_COPERTINA_UTENTE = 1000


@dataclass(frozen=True)
class EsitoCopertina:
    aggiornati: int = 0  # file compressi (capitoli e M4B) in cui la copertina è stata sostituita senza ricodificare
    da_rifare: int = 0  # file compressi non toccati perché opzioni, tag o audio erano già diversi (o il file è sparito)
    annullato: bool = False  # la copertina è collegata comunque; i file non ancora aggiornati restano «da rifare»
    avvisi: list[str] = field(default_factory=list)


def scegli_copertina_azione(cartella: str | Path, immagine: str | Path, *, ffmpeg: Ffmpeg | None = None,
                            opzioni: OpzioniCompressione | None = None, annulla: Callable[[], bool] | None = None,
                            avanzamento: Callable[[int, int], None] | None = None) -> EsitoCopertina:
    """Collega al libro la copertina scelta dall'utente (JPEG o PNG): la riduce a un JPEG di al massimo 1000 px per lato
    (immagine intera su quadrato nero, come per le altre copertine), la salva in `copertina_utente.jpg` e ha la priorità su
    quella dell'EPUB. Poi mette la copertina nuova nei file compressi già fatti senza ricodificarli (W3), con
    `avanzamento(fatti, totale)` e annullamento (non solleva: `annullato=True`). I file che non si possono aggiornare restano
    «da rifare» (l'impronta include la copertina). Gli errori sono in italiano; se la copertina non è valida quella di prima resta."""
    ff = ffmpeg or trova_ffmpeg()
    try:
        with open(immagine, "rb") as f:
            dati = f.read(MAX_BYTE_COPERTINA + 1)
    except OSError:
        raise ErroreProgetto("Non riesco a leggere l'immagine scelta.") from None
    with Progetto.apri(cartella) as p:
        try:
            normalizza_copertina(ff, dati, p.cartella / FILE_COPERTINA_UTENTE, lato_max=LATO_COPERTINA_UTENTE)
        except CopertinaNonValida as e:
            msg = str(e).strip()
            raise ErroreProgetto(msg[:1].upper() + msg[1:] + ("" if msg.endswith(".") else ".")) from None
        p.imposta_copertina(FILE_COPERTINA_UTENTE)
        (p.cartella / FILE_COPERTINA_RIDOTTA).unlink(missing_ok=True)  # la vecchia ridotta non vale più
        registro().info("Copertina scelta dall'utente impostata")
        if _solo_audio(p):  # i file importati si riesportano com'erano: non si riscrivono
            return EsitoCopertina()
        opzioni = opzioni or leggi_impostazioni().impostazioni.opzioni_compressione()
        try:
            r = aggiorna_copertina_libro(p, ff, opzioni, annulla=annulla, avanzamento=avanzamento)
        except CodificaAnnullata:
            return EsitoCopertina(annullato=True)
    registro().info("Copertina nei file compressi: %d aggiornati, %d da rifare", len(r.aggiornati), len(r.da_rifare))
    return EsitoCopertina(len(r.aggiornati), len(r.da_rifare), avvisi=list(r.avvisi))


def leggi_capitolo_azione(cartella: str | Path, ordine: int) -> TestoCapitolo:
    """Il testo letto di un capitolo, per mostrarlo. Modificabile solo se il capitolo è «da fare», «in errore» o escluso (senza testo) e nessuna
    conversione tiene il libro. Gli errori sono in italiano e senza testo del libro."""
    with Progetto.apri(cartella) as p:
        cap = p.capitolo(ordine)
        testo = "" if cap.stato == "escluso" else leggi_testo_capitolo(p, ordine)
    if occupato(Path(cartella) / NOME_BLOCCO):
        return TestoCapitolo(cap.titolo, testo, False, "C'è una conversione in corso: il testo non si può modificare ora.")
    if cap.stato not in ("da_fare", "errore", "escluso"):
        return TestoCapitolo(cap.titolo, testo, False, "Il capitolo è già convertito: il testo è solo da leggere.")
    return TestoCapitolo(cap.titolo, testo, True)


MAX_TITOLO = 200  # caratteri


def _titolo_letto(p: Progetto, titolo: str) -> str:
    """Il titolo come si legge, con le regole della lingua della voce del libro."""
    try:
        return titolo_parlato(titolo, Opzioni(lingua=lingua_della_voce(p.libro().configurazione.voce)))
    except PacchettoLinguaError:
        raise ErroreProgetto("Non riesco a preparare il titolo nella lingua di questo libro.") from None


def salva_testo_capitolo_azione(cartella: str | Path, ordine: int, testo: str, titolo: str | None = None) -> int:
    """Salva il testo modificato: i paragrafi (righe vuote) si rispezzano come alla creazione del libro. Restituisce il numero
    di spezzoni. `titolo`: il nuovo titolo del capitolo (None = invariato); il titolo parlato si ricalcola con le regole della
    lingua del libro. Rifiuta se una conversione è in corso o se il capitolo è già convertito."""
    if occupato(Path(cartella) / NOME_BLOCCO):
        raise ErroreProgetto("C'è una conversione in corso: il testo non si può modificare ora.")
    if titolo is not None:
        titolo = " ".join(titolo.split())
        if len(titolo) > MAX_TITOLO:
            raise ErroreProgetto(f"Il titolo è troppo lungo: al massimo {MAX_TITOLO} caratteri.")
    paragrafi = [" ".join(r.split()) for r in re.split(r"\n\s*\n", testo)]
    paragrafi = [r for r in paragrafi if r]
    spezzoni = spezza(paragrafi, Opzioni().limite_spezzone)
    with Progetto.apri(cartella) as p:
        parlato = _titolo_letto(p, titolo) if titolo else None
        p.sostituisci_testo_capitolo(ordine, spezzoni, titolo, parlato)
    registro().info("Testo di un capitolo modificato (%d spezzoni)", len(spezzoni))
    return len(spezzoni)


def _da_attivare(p: Progetto, ordini: Sequence[int]) -> dict[int, str]:
    """I capitoli esclusi tra `ordini` con il loro titolo come si legge (se la lettura dei titoli è accesa)."""
    leggi = p.libro().configurazione.leggi_titolo
    esclusi = [c for c in (p.capitolo(o) for o in ordini) if c.stato == "escluso"]
    return {c.ordine: (_titolo_letto(p, c.titolo) if leggi else "") for c in esclusi}


def attiva_capitoli_azione(cartella: str | Path, ordini: Sequence[int]) -> int:
    """Prima di una conversione: i capitoli esclusi scelti (senza testo) diventano «da fare» e si legge il loro titolo.
    Se uno non ha niente da leggere si solleva un errore e non cambia nulla. Restituisce quanti ne ha attivati."""
    if occupato(Path(cartella) / NOME_BLOCCO):
        raise LavoroGiaAttivo()
    with Progetto.apri(cartella) as p:
        attivi = _da_attivare(p, ordini)
        vuoti = [o for o, t in attivi.items() if not t.strip()]
        if vuoti:
            raise ErroreProgetto(f"Il capitolo {vuoti[0]} non ha né titolo né testo da leggere: togli la spunta o scrivi il testo.")
        for o, t in attivi.items():
            p.attiva_capitolo_escluso(o, t)
    return len(attivi)


def caratteri_titoli_esclusi(cartella: str | Path, ordini: Sequence[int]) -> int:
    """Caratteri dei titoli che si leggeranno per i capitoli esclusi scelti (servono alla quota Google)."""
    with Progetto.apri(cartella) as p:
        return sum(len(t.strip()) for t in _da_attivare(p, ordini).values())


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
