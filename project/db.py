# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 4a: stato del libro in SQLite.

Una cartella di progetto contiene `stato.sqlite`, `spezzoni/cap_NNNN/NNNNNN.wav` (audio di ogni spezzone, Fase 4b) e
`capitoli/cap_NNNN.wav` (capitolo finito). Il testo degli spezzoni sta nel database: riprendere non dipende dal file
sorgente né dalla versione di textprep. Il database è sul computer dell'utente; i messaggi di errore e i log non
contengono mai testo del libro.

Tabelle:
- libro: una sola riga (titolo, autore, lingua, motore, voce, configurazione).
- capitolo: stato da_fare | in_corso | completato | errore | escluso, contatori, file finito.
- spezzone: l'elenco completo di ciò che il motore deve dire (titolo parlato compreso, indice 0) con la pausa dopo;
  quando è sintetizzato: file, durata, impronta (SHA-256 di ciò che ha prodotto l'audio, calcolata dalla Fase 4b),
  secondi di lavoro.
- libro porta anche `id_condivisione` (UUID stabile, per le esportazioni) e `origine` (creato | importato).
- lavoro: una conversione richiesta (elenco di capitoli), con stato, pid e battito. Uno solo può essere attivo.
- compresso: il M4A o Opus di un capitolo completato (file in `audio/`, byte, durata, normalizzazione, impronta).
- audio_importato: i capitoli di un libro IMPORTATO (solo audio: file, durata, testo); un libro importato non ha capitoli né spezzoni.
- m4b: il M4B del libro, una sola riga, ammesso solo a libro completo. Un file compresso obsoleto si segnala
  (verifica_compressi) e si rifà solo dopo conferma: il database non cancella né rifà niente in silenzio.

Tutte le scritture sono transazioni brevi (BEGIN IMMEDIATE); il database è in modalità WAL, così l'interfaccia legge
mentre il processo di elaborazione scrive.
"""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import time
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterator

from audio.copertina import valida_copertina
from audio.errori import CopertinaNonValida
from audio.ffmpeg import Ffmpeg
from engines.capitolo import PAUSA_PARAGRAFO_S, PAUSA_SPEZZONE_S, PAUSA_TITOLO_S
from engines.errori import ImpostazioneNonValida
from engines.modelli import trova_voce
from percorsi import radice_dati
from textprep.modelli import PreparedBook

from .importazione import MAX_BYTE_TOTALI, LibroDaImportare, copia_audio, durata_ms_file
from .errori import (CapitoloSconosciuto, ErroreProgetto, ImpostazioneProgettoNonValida,LavoroGiaAttivo, ProgettoCorrotto,
                     ProgettoGiaEsistente, ProgettoNonTrovato, StatoNonValido, VersioneNonSupportata)

VERSIONE_FORMATO = 2  # 2 (Fase 6): id di condivisione, origine del libro, audio importato; la migrazione da 1 è in _migra
FILE_STATO = "stato.sqlite"

STATI_CAPITOLO = ("da_fare", "in_corso", "completato", "errore", "escluso")
ORIGINI_LIBRO = ("creato", "importato")  # creato = convertito da questa app; importato = solo audio, da uno zip o una cartella
FORMATI_COMPRESSI = ("m4a", "opus")  # i file compressi di un capitolo; il M4B del libro ha la sua tabella
STATI_LAVORO = ("in_attesa", "in_corso", "in_pausa", "completato", "annullato", "errore", "interrotto")
STATI_LAVORO_ATTIVI = ("in_attesa", "in_corso", "in_pausa")
MAX_MESSAGGIO = 300  # caratteri: un messaggio d'errore più lungo si taglia


def _elenco_sql(valori: tuple[str, ...]) -> str:
    return ", ".join(f"'{v}'" for v in valori)


_SCHEMA = f"""
CREATE TABLE libro (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    titolo TEXT NOT NULL, autore TEXT NOT NULL, lingua TEXT NOT NULL,
    motore TEXT NOT NULL, voce TEXT NOT NULL, configurazione TEXT NOT NULL,
    creato_il REAL NOT NULL,
    copertina TEXT,
    id_condivisione TEXT NOT NULL,
    origine TEXT NOT NULL DEFAULT 'creato' CHECK (origine IN ({_elenco_sql(ORIGINI_LIBRO)}))
);
CREATE TABLE capitolo (
    ordine INTEGER PRIMARY KEY,
    titolo TEXT NOT NULL,
    stato TEXT NOT NULL CHECK (stato IN ({_elenco_sql(STATI_CAPITOLO)})),
    motivo TEXT NOT NULL DEFAULT '',
    spezzoni_totali INTEGER NOT NULL DEFAULT 0,
    caratteri_totali INTEGER NOT NULL DEFAULT 0,
    file TEXT,
    durata_s REAL,
    lavoro_s REAL,
    errore TEXT NOT NULL DEFAULT '',
    aggiornato_il REAL NOT NULL
);
CREATE TABLE spezzone (
    capitolo INTEGER NOT NULL REFERENCES capitolo(ordine) ON DELETE CASCADE,
    indice INTEGER NOT NULL,
    ruolo TEXT NOT NULL CHECK (ruolo IN ('titolo', 'testo')),
    testo TEXT NOT NULL,
    paragrafo INTEGER NOT NULL,
    fine_paragrafo INTEGER NOT NULL,
    pausa_dopo_s REAL NOT NULL,
    file TEXT,
    durata_s REAL,
    impronta TEXT,
    lavoro_s REAL,
    fatto_il REAL,
    PRIMARY KEY (capitolo, indice)
);
CREATE TABLE lavoro (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    creato_il REAL NOT NULL,
    stato TEXT NOT NULL CHECK (stato IN ({_elenco_sql(STATI_LAVORO)})),
    capitoli TEXT NOT NULL,
    pid INTEGER,
    battito REAL,
    errore TEXT NOT NULL DEFAULT '',
    capitolo_corrente INTEGER,
    alimentazione TEXT NOT NULL DEFAULT ''
);
CREATE UNIQUE INDEX un_solo_lavoro_attivo ON lavoro((1)) WHERE stato IN ({_elenco_sql(STATI_LAVORO_ATTIVI)});
"""

_SCHEMA_AGGIUNTE = f"""
CREATE TABLE IF NOT EXISTS compresso (
    capitolo INTEGER NOT NULL REFERENCES capitolo(ordine) ON DELETE CASCADE,
    formato TEXT NOT NULL CHECK (formato IN ({_elenco_sql(FORMATI_COMPRESSI)})),
    file TEXT NOT NULL,
    bitrate_kbps INTEGER NOT NULL,
    byte INTEGER NOT NULL,
    durata_s REAL NOT NULL,
    normalizzato INTEGER NOT NULL DEFAULT 0,
    lufs_dopo REAL,
    impronta TEXT NOT NULL,
    creato_il REAL NOT NULL,
    PRIMARY KEY (capitolo, formato)
);
CREATE TABLE IF NOT EXISTS m4b (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    file TEXT NOT NULL,
    bitrate_kbps INTEGER NOT NULL,
    byte INTEGER NOT NULL,
    durata_s REAL NOT NULL,
    capitoli INTEGER NOT NULL,
    normalizzato INTEGER NOT NULL DEFAULT 0,
    lufs_dopo REAL,
    impronta TEXT NOT NULL,
    creato_il REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS audio_importato (
    ordine INTEGER PRIMARY KEY,
    titolo TEXT NOT NULL,
    file TEXT NOT NULL,
    durata_ms INTEGER NOT NULL,
    byte INTEGER NOT NULL,
    caratteri INTEGER NOT NULL DEFAULT 0,
    testo_file TEXT
);
"""
_SCHEMA += _SCHEMA_AGGIUNTE

def _istruzioni(sql: str) -> list[str]:
    """Le istruzioni di uno script, una per una (executescript chiude da sé la transazione: nella migrazione non va bene)."""
    return [x.strip() for x in sql.split(";") if x.strip()]


def _migra(con: sqlite3.Connection) -> None:
    """Da formato 1 a 2, in una sola transazione: o tutto o niente. La versione si rilegge DENTRO il blocco, perché un altro
    processo (la conversione) può aprire lo stesso progetto nello stesso momento e migrarlo per primo."""
    con.execute("BEGIN IMMEDIATE")
    try:
        if con.execute("PRAGMA user_version").fetchone()[0] == 1:
            con.execute("ALTER TABLE libro ADD COLUMN id_condivisione TEXT")
            con.execute(f"ALTER TABLE libro ADD COLUMN origine TEXT NOT NULL DEFAULT 'creato' "
                        f"CHECK (origine IN ({_elenco_sql(ORIGINI_LIBRO)}))")
            con.execute("UPDATE libro SET id_condivisione = ? WHERE id_condivisione IS NULL", (str(uuid.uuid4()),))
            for istruzione in _istruzioni(_SCHEMA_AGGIUNTE):  # i progetti nati prima della 5f non hanno compresso e m4b
                con.execute(istruzione)
            con.execute("PRAGMA user_version = 2")
        con.execute("COMMIT")
    except BaseException:
        con.execute("ROLLBACK")
        raise


_COLONNE_CAPITOLO = ("ordine, titolo, stato, motivo, spezzoni_totali, caratteri_totali, file, durata_s, lavoro_s, errore")
_COLONNE_LAVORO = "id, stato, capitoli, pid, battito, errore, capitolo_corrente, alimentazione"
_AZZERA_SPEZZONE = "file = NULL, durata_s = NULL, impronta = NULL, lavoro_s = NULL, fatto_il = NULL"
_AZZERA_CAPITOLO = "file = NULL, durata_s = NULL, lavoro_s = NULL"


def _pausa(ruolo: str, fine_paragrafo: bool, ultimo: bool) -> float:
    """Pausa dopo uno spezzone: nessuna all'ultimo del capitolo, poi per titolo, fine paragrafo o spezzone interno."""
    if ultimo:
        return 0.0
    if ruolo == "titolo":
        return PAUSA_TITOLO_S
    return PAUSA_PARAGRAFO_S if fine_paragrafo else PAUSA_SPEZZONE_S


@dataclass(frozen=True)
class Configurazione:
    """Ciò che cambia l'audio e quindi deve restare uguale per riprendere (la voce decide anche il motore)."""
    voce: str
    leggi_titolo: bool = True
    disattive_adattamento: tuple[str, ...] = ()
    thread: int | None = None  # None = predefinito del motore
    provider: str = "cpu"

    def a_json(self) -> str:
        return json.dumps({"voce": self.voce, "leggi_titolo": self.leggi_titolo,
                           "disattive_adattamento": sorted(self.disattive_adattamento), "thread": self.thread,
                           "provider": self.provider}, sort_keys=True)

    @classmethod
    def da_json(cls, testo: str) -> "Configurazione":
        d = json.loads(testo)
        return cls(d["voce"], d["leggi_titolo"], tuple(d["disattive_adattamento"]), d["thread"], d["provider"])


@dataclass(frozen=True)
class RigaLibro:
    titolo: str
    autore: str
    lingua: str
    motore: str
    configurazione: Configurazione
    id_condivisione: str = ""  # lo stesso in ogni esportazione del libro (metadata.json «id»)
    origine: str = "creato"


@dataclass(frozen=True)
class RigaCapitolo:
    ordine: int
    titolo: str
    stato: str
    motivo: str
    spezzoni_totali: int
    caratteri_totali: int
    file: str | None
    durata_s: float | None
    lavoro_s: float | None
    errore: str


@dataclass(frozen=True)
class RigaCompresso:
    """Il file M4A o Opus di un capitolo. L'impronta (calcolata da project.compressione) riassume WAV, opzioni, tag e
    copertina: se cambia, il file è obsoleto."""
    capitolo: int
    formato: str
    file: str
    bitrate_kbps: int
    byte: int
    durata_s: float
    normalizzato: bool
    lufs_dopo: float | None
    impronta: str


@dataclass(frozen=True)
class RigaAudioImportato:
    """Un capitolo di un libro importato («solo audio»): file in audio/NN.ext, testo opzionale in audio/NN.txt."""
    ordine: int
    titolo: str
    file: str
    durata_ms: int
    byte: int
    caratteri: int
    testo_file: str | None


@dataclass(frozen=True)
class RigaM4b:
    file: str
    bitrate_kbps: int
    byte: int
    durata_s: float
    capitoli: int
    normalizzato: bool
    lufs_dopo: float | None
    impronta: str


@dataclass(frozen=True)
class Obsoleto:
    """Un file compresso da rifare, con il motivo in italiano. `capitolo` è None per il M4B, `formato` è «m4b» per lui."""
    capitolo: int | None
    formato: str
    motivo: str


@dataclass(frozen=True)
class RigaSpezzone:
    capitolo: int
    indice: int
    ruolo: str
    testo: str
    paragrafo: int
    fine_paragrafo: bool
    pausa_dopo_s: float
    file: str | None
    durata_s: float | None
    impronta: str | None
    lavoro_s: float | None


@dataclass(frozen=True)
class RigaLavoro:
    id: int
    stato: str
    capitoli: tuple[int, ...]
    pid: int | None
    battito: float | None
    errore: str
    capitolo_corrente: int | None = None
    alimentazione: str = ""  # «rete», «batteria» o «sconosciuta» (project.energia)


def _riga_lavoro(r: tuple) -> RigaLavoro:
    return RigaLavoro(r[0], r[1], tuple(json.loads(r[2])), r[3], r[4], r[5], r[6], r[7])


def cartella_progetti() -> Path:
    """<radice dati>\\progetti (%LOCALAPPDATA%\\Audislate o, se portable, `dati` accanto all'exe)."""
    return radice_dati() / "progetti"


def percorso_spezzone(capitolo: int, indice: int) -> str:
    """Percorso relativo alla cartella del progetto."""
    return f"spezzoni/cap_{capitolo:04d}/{indice:06d}.wav"


def percorso_capitolo(capitolo: int) -> str:
    return f"capitoli/cap_{capitolo:04d}.wav"


def _relativo_sicuro(percorso: str) -> str:
    """Solo percorsi relativi dentro la cartella del progetto: niente assoluti, niente «..»."""
    p = Path(percorso)
    if not percorso or p.is_absolute() or p.drive or ".." in p.parts or percorso.startswith(("/", "\\")):
        raise ImpostazioneProgettoNonValida("Il percorso del file deve essere relativo alla cartella del progetto.")
    return percorso.replace("\\", "/")


def _taglia(messaggio: str) -> str:
    messaggio = " ".join(messaggio.split())
    return messaggio if len(messaggio) <= MAX_MESSAGGIO else messaggio[:MAX_MESSAGGIO - 1] + "…"


def _connetti(percorso: Path) -> sqlite3.Connection:
    con = sqlite3.connect(percorso, isolation_level=None, timeout=5.0)  # transazioni a mano (BEGIN IMMEDIATE)
    con.execute("PRAGMA journal_mode = WAL")
    con.execute("PRAGMA synchronous = NORMAL")
    con.execute("PRAGMA foreign_keys = ON")
    con.execute("PRAGMA busy_timeout = 5000")
    return con


class Progetto:
    """Un libro in corso di conversione. Ogni processo apre il proprio oggetto (non si condivide fra thread)."""

    def __init__(self, cartella: Path, con: sqlite3.Connection, ora: Callable[[], float]):
        self.cartella = cartella
        self._con = con
        self._ora = ora
        self.avvisi: list[str] = []  # messaggi per l'utente nati alla creazione (non si salvano), per esempio copertina scartata

    # ---------------------------------------------------------------- creare e aprire

    @classmethod
    def crea(cls, cartella: str | Path, libro: PreparedBook, configurazione: Configurazione, *,
             copertina: bytes | None = None, ora: Callable[[], float] = time.time) -> "Progetto":
        """Crea il progetto. `copertina` (i byte di un JPEG o PNG, di solito quella dell'EPUB) si controlla senza decodificarla e si
        salva com'è in `copertina_originale.jpg|png`; una copertina non valida NON blocca il libro: si ignora e si dice in `avvisi`."""
        cartella = Path(cartella)
        try:
            modello, _ = trova_voce(configurazione.voce)
        except ImpostazioneNonValida as e:
            raise ImpostazioneProgettoNonValida(str(e)) from None
        if (cartella / FILE_STATO).exists():
            raise ProgettoGiaEsistente()
        cartella.mkdir(parents=True, exist_ok=True)
        (cartella / "spezzoni").mkdir(exist_ok=True)
        (cartella / "capitoli").mkdir(exist_ok=True)
        con = _connetti(cartella / FILE_STATO)
        p = cls(cartella, con, ora)
        file_copertina: str | None = None
        try:
            con.executescript(_SCHEMA)
            con.execute(f"PRAGMA user_version = {VERSIONE_FORMATO}")
            if copertina is not None:
                try:
                    file_copertina = "copertina_originale" + valida_copertina(copertina).estensione
                    temporaneo = cartella / (file_copertina + ".parziale")
                    temporaneo.write_bytes(copertina)
                    os.replace(temporaneo, cartella / file_copertina)
                except CopertinaNonValida as e:
                    file_copertina = None
                    p.avvisi.append(f"{e} Il libro si converte senza copertina.")
                except OSError:
                    file_copertina = None
                    p.avvisi.append("Non riesco a salvare la copertina. Il libro si converte senza copertina.")
            with p._scrittura():
                t = ora()
                con.execute("INSERT INTO libro (id, titolo, autore, lingua, motore, voce, configurazione, creato_il, copertina, id_condivisione) "
                            "VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                            (libro.titolo, libro.autore, libro.lingua, modello.motore, configurazione.voce,
                             configurazione.a_json(), t, file_copertina, str(uuid.uuid4())))
                for c in libro.capitoli:
                    p._inserisci_capitolo(c, configurazione, t)
        except BaseException:
            con.close()
            for suffisso in ("", "-wal", "-shm"):
                (cartella / (FILE_STATO + suffisso)).unlink(missing_ok=True)
            for avanzo in cartella.glob("copertina_originale.*"):
                avanzo.unlink(missing_ok=True)
            raise
        return p

    @classmethod
    def crea_importato(cls, cartella: str | Path, libro: LibroDaImportare, ffmpeg: Ffmpeg, *,
                       ora: Callable[[], float] = time.time, annulla: Callable[[], bool] | None = None) -> "Progetto":
        """Libro «solo audio»: copia i file in audio/, legge le durate, salva tutto in una transazione.
        Se qualcosa fallisce o si annulla, non resta nulla di ciò che questa chiamata ha creato."""
        cartella = Path(cartella)
        if (cartella / FILE_STATO).exists():
            raise ProgettoGiaEsistente()
        creata = not cartella.exists()
        cartella.mkdir(parents=True, exist_ok=True)
        (cartella / "audio").mkdir(exist_ok=True)
        scritti: list[Path] = []
        con = None
        try:
            righe, residuo = [], MAX_BYTE_TOTALI
            for ordine, c in enumerate(libro.capitoli, 1):
                rel = f"audio/{ordine:02d}{c.estensione}"
                scritti.append(cartella / rel)
                byte = copia_audio(libro.sorgente, c.file_audio, cartella / rel, c.byte, residuo, annulla)
                residuo -= byte
                sondata = durata_ms_file(ffmpeg, cartella / rel)  # controlla sempre che il file sia audio
                durata = c.durata_ms if c.durata_ms and c.durata_ms > 0 else sondata
                testo_file = None
                if c.testo is not None:
                    testo_file = f"audio/{ordine:02d}.txt"
                    scritti.append(cartella / testo_file)
                    (cartella / testo_file).write_text(c.testo, encoding="utf-8", newline="")
                righe.append((ordine, c.titolo, rel, durata, byte, c.caratteri, testo_file))
            file_copertina = None
            if libro.copertina is not None:  # già validata in 6c-1
                try:
                    file_copertina = "copertina_originale" + valida_copertina(libro.copertina).estensione
                    scritti.append(cartella / file_copertina)
                    (cartella / file_copertina).write_bytes(libro.copertina)
                except (CopertinaNonValida, OSError):
                    file_copertina = None
            con = _connetti(cartella / FILE_STATO)
            p = cls(cartella, con, ora)
            p.avvisi = list(libro.avvisi)
            con.executescript(_SCHEMA)
            con.execute(f"PRAGMA user_version = {VERSIONE_FORMATO}")
            with p._scrittura():
                con.execute("INSERT INTO libro (id, titolo, autore, lingua, motore, voce, configurazione, creato_il, "
                            "copertina, id_condivisione, origine) VALUES (1, ?, ?, ?, 'importato', '', ?, ?, ?, ?, 'importato')",
                            (libro.titolo, libro.autore, libro.lingua, Configurazione(voce="").a_json(), ora(),
                             file_copertina, libro.id_condivisione or str(uuid.uuid4())))
                con.executemany("INSERT INTO audio_importato (ordine, titolo, file, durata_ms, byte, caratteri, testo_file) "
                                "VALUES (?, ?, ?, ?, ?, ?, ?)", righe)
            return p
        except BaseException:
            if con is not None:
                con.close()
            if creata:
                shutil.rmtree(cartella, ignore_errors=True)
            else:
                for suffisso in ("", "-wal", "-shm"):
                    (cartella / (FILE_STATO + suffisso)).unlink(missing_ok=True)
                for f in scritti:
                    f.unlink(missing_ok=True)
                try:
                    (cartella / "audio").rmdir()
                except OSError:
                    pass
            raise

    def _inserisci_capitolo(self, c, configurazione: Configurazione, t: float) -> None:
        elementi: list[tuple[str, str, int, bool]] = []  # (ruolo, testo, paragrafo, fine_paragrafo)
        if c.letto and c.spezzoni:
            if configurazione.leggi_titolo and c.titolo_parlato.strip():
                elementi.append(("titolo", c.titolo_parlato, -1, False))
            elementi += [("testo", s.testo, s.paragrafo, s.fine_paragrafo) for s in c.spezzoni]
        if not elementi:
            motivo = c.motivo_esclusione if not c.letto else "Capitolo senza testo"
            self._con.execute("INSERT INTO capitolo (ordine, titolo, stato, motivo, aggiornato_il) "
                              "VALUES (?, ?, 'escluso', ?, ?)", (c.ordine, c.titolo, _taglia(motivo), t))
            return
        self._con.execute(
            "INSERT INTO capitolo (ordine, titolo, stato, spezzoni_totali, caratteri_totali, aggiornato_il) "
            "VALUES (?, ?, 'da_fare', ?, ?, ?)", (c.ordine, c.titolo, len(elementi), sum(len(e[1]) for e in elementi), t))
        ultimo = len(elementi) - 1
        for indice, (ruolo, testo, paragrafo, fine) in enumerate(elementi):
            pausa = _pausa(ruolo, fine, indice == ultimo)
            self._con.execute(
                "INSERT INTO spezzone (capitolo, indice, ruolo, testo, paragrafo, fine_paragrafo, pausa_dopo_s) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)", (c.ordine, indice, ruolo, testo, paragrafo, int(fine), pausa))

    @classmethod
    def apri(cls, cartella: str | Path, *, ora: Callable[[], float] = time.time) -> "Progetto":
        cartella = Path(cartella)
        if not (cartella / FILE_STATO).is_file():
            raise ProgettoNonTrovato()
        con = None
        try:
            con = _connetti(cartella / FILE_STATO)
            versione = con.execute("PRAGMA user_version").fetchone()[0]
            if versione > VERSIONE_FORMATO:
                raise VersioneNonSupportata(versione, VERSIONE_FORMATO)
            if versione == 1:
                _migra(con)
                versione = con.execute("PRAGMA user_version").fetchone()[0]
            if versione != VERSIONE_FORMATO or con.execute("SELECT COUNT(*) FROM libro").fetchone()[0] != 1:
                raise ProgettoCorrotto("formato non riconosciuto")
        except sqlite3.DatabaseError as e:
            if con is not None:
                con.close()
            raise ProgettoCorrotto(type(e).__name__) from None
        except BaseException:
            if con is not None:
                con.close()
            raise
        return cls(cartella, con, ora)

    def chiudi(self) -> None:
        self._con.close()

    def __enter__(self) -> "Progetto":
        return self

    def __exit__(self, *exc) -> None:
        self.chiudi()

    # ---------------------------------------------------------------- transazioni e percorsi

    @contextmanager
    def _scrittura(self) -> Iterator[sqlite3.Connection]:
        self._con.execute("BEGIN IMMEDIATE")
        try:
            yield self._con
        except BaseException:
            self._con.execute("ROLLBACK")
            raise
        else:
            self._con.execute("COMMIT")

    def percorso(self, relativo: str) -> Path:
        return self.cartella / _relativo_sicuro(relativo)

    # ---------------------------------------------------------------- lettura

    def libro(self) -> RigaLibro:
        r = self._con.execute("SELECT titolo, autore, lingua, motore, configurazione, id_condivisione, origine FROM libro").fetchone()
        return RigaLibro(r[0], r[1], r[2], r[3], Configurazione.da_json(r[4]), r[5], r[6])

    def copertina(self) -> Path | None:
        """Il file della copertina originale salvata alla creazione, o None se non c'è (o è sparito)."""
        r = self._con.execute("SELECT copertina FROM libro").fetchone()
        if not r or not r[0]:
            return None
        f = self.percorso(r[0])
        return f if f.is_file() else None

    def imposta_copertina(self, nome_file: str) -> None:
        """Collega al libro il file di copertina `nome_file` (relativo alla cartella del progetto, deve esistere)."""
        if not self.percorso(nome_file).is_file():
            raise ErroreProgetto("Il file della copertina non c'è.")
        with self._scrittura() as con:
            con.execute("UPDATE libro SET copertina = ?", (nome_file,))

    def audio_importati(self) -> list[RigaAudioImportato]:
        """I capitoli di un libro importato, in ordine (vuoto per un libro creato qui)."""
        return [RigaAudioImportato(*r) for r in self._con.execute(
            "SELECT ordine, titolo, file, durata_ms, byte, caratteri, testo_file FROM audio_importato ORDER BY ordine")]

    def capitoli(self) -> list[RigaCapitolo]:
        return [RigaCapitolo(*r) for r in self._con.execute(
            f"SELECT {_COLONNE_CAPITOLO} FROM capitolo ORDER BY ordine")]

    def capitolo(self, ordine: int) -> RigaCapitolo:
        r = self._con.execute(f"SELECT {_COLONNE_CAPITOLO} FROM capitolo WHERE ordine = ?", (ordine,)).fetchone()
        if r is None:
            raise CapitoloSconosciuto(ordine)
        return RigaCapitolo(*r)

    def spezzoni(self, ordine: int) -> list[RigaSpezzone]:
        self.capitolo(ordine)
        return [RigaSpezzone(r[0], r[1], r[2], r[3], r[4], bool(r[5]), r[6], r[7], r[8], r[9], r[10])
                for r in self._con.execute(
                    "SELECT capitolo, indice, ruolo, testo, paragrafo, fine_paragrafo, pausa_dopo_s, file, durata_s, "
                    "impronta, lavoro_s FROM spezzone WHERE capitolo = ? ORDER BY indice", (ordine,))]

    def prossimi(self, n: int) -> list[int]:
        """Ordini dei primi `n` capitoli ancora da convertire (da_fare, in_corso o in errore da ritentare), in ordine.
        Completati ed esclusi non contano."""
        if n < 0:
            raise ImpostazioneProgettoNonValida("Il numero di capitoli non può essere negativo.")
        return [r[0] for r in self._con.execute(
            "SELECT ordine FROM capitolo WHERE stato IN ('da_fare', 'in_corso', 'errore') ORDER BY ordine LIMIT ?", (n,))]

    def velocita_recente(self, quanti: int, min_caratteri: int) -> list[tuple[int, float, float]]:
        """(caratteri, secondi di lavoro, secondi di audio) degli ultimi `quanti` spezzoni sintetizzati di almeno
        `min_caratteri` caratteri e con audio, dal più recente. Valgono anche quelli di capitoli finiti (i dati restano
        dopo la liberazione dei file). Serve alla stima del tempo (project.stima)."""
        return [(r[0], r[1], r[2]) for r in self._con.execute(
            "SELECT LENGTH(testo), lavoro_s, durata_s FROM spezzone WHERE impronta IS NOT NULL AND lavoro_s > 0 "
            "AND durata_s > 0 AND LENGTH(testo) >= ? AND fatto_il IS NOT NULL ORDER BY fatto_il DESC LIMIT ?",
            (min_caratteri, quanti))]

    def da_fare(self, capitoli: list[int] | None = None) -> tuple[int, int, int, float]:
        """(capitoli, spezzoni, caratteri, secondi di pausa) di ciò che manca: gli spezzoni senza impronta dei
        capitoli da fare, in corso o in errore (tutti, oppure solo quelli dell'elenco). Completati ed esclusi non
        contano."""
        filtro, parametri = "", ()
        if capitoli is not None:
            filtro = f" AND c.ordine IN ({', '.join('?' * len(capitoli))})" if capitoli else " AND 0"
            parametri = tuple(capitoli)
        n_cap = self._con.execute(
            "SELECT COUNT(*) FROM capitolo c WHERE c.stato IN ('da_fare', 'in_corso', 'errore')" + filtro, parametri).fetchone()[0]
        spz, car, pausa = self._con.execute(
            "SELECT COUNT(*), COALESCE(SUM(LENGTH(s.testo)), 0), COALESCE(SUM(s.pausa_dopo_s), 0) FROM spezzone s "
            "JOIN capitolo c ON c.ordine = s.capitolo WHERE s.impronta IS NULL "
            "AND c.stato IN ('da_fare', 'in_corso', 'errore')" + filtro, parametri).fetchone()
        return n_cap, spz, car, pausa

    def spezzone_valido(self, ordine: int, indice: int, impronta: str) -> bool:
        """Lo spezzone è già sintetizzato con questa impronta e il suo file esiste: si può riusare."""
        r = self._con.execute("SELECT file, impronta FROM spezzone WHERE capitolo = ? AND indice = ?",
                              (ordine, indice)).fetchone()
        return bool(r and r[0] and r[1] == impronta and self.percorso(r[0]).is_file())

    # ---------------------------------------------------------------- scrittura sui capitoli

    def segna_spezzone(self, ordine: int, indice: int, file: str, durata_s: float, impronta: str,
                       lavoro_s: float) -> None:
        """Registra uno spezzone sintetizzato (da chiamare dopo la rinomina atomica del file) e porta il capitolo
        a in_corso."""
        file = _relativo_sicuro(file)
        if not self.percorso(file).is_file():
            raise StatoNonValido(f"Il file dello spezzone {indice} del capitolo {ordine} non esiste.")
        if durata_s < 0 or lavoro_s < 0 or not impronta:  # durata 0: sola punteggiatura, audio vuoto lecito
            raise ImpostazioneProgettoNonValida("Durata, tempo di lavoro e impronta dello spezzone non sono validi.")
        with self._scrittura() as con:
            cap = self.capitolo(ordine)
            if cap.stato not in ("da_fare", "in_corso", "errore"):
                raise StatoNonValido(f"Il capitolo {ordine} è «{cap.stato}»: non si registrano spezzoni.")
            cur = con.execute("UPDATE spezzone SET file = ?, durata_s = ?, impronta = ?, lavoro_s = ?, fatto_il = ? "
                              "WHERE capitolo = ? AND indice = ?",
                              (file, durata_s, impronta, lavoro_s, self._ora(), ordine, indice))
            if cur.rowcount != 1:
                raise StatoNonValido(f"Lo spezzone {indice} del capitolo {ordine} non esiste.")
            con.execute("UPDATE capitolo SET stato = 'in_corso', errore = '', aggiornato_il = ? WHERE ordine = ?",
                        (self._ora(), ordine))

    def invalida_spezzone(self, ordine: int, indice: int) -> None:
        """Dimentica l'audio di uno spezzone (impronta diversa o file mancante). Cancella il file se c'è."""
        with self._scrittura() as con:
            r = con.execute("SELECT file FROM spezzone WHERE capitolo = ? AND indice = ?", (ordine, indice)).fetchone()
            if r is None:
                raise StatoNonValido(f"Lo spezzone {indice} del capitolo {ordine} non esiste.")
            con.execute(f"UPDATE spezzone SET {_AZZERA_SPEZZONE} WHERE capitolo = ? AND indice = ?", (ordine, indice))
        if r[0]:
            self.percorso(r[0]).unlink(missing_ok=True)

    def libera_spezzoni(self, ordine: int) -> None:
        """A capitolo finito cancella i file degli spezzoni (spazio su disco). Restano nel DB durata, impronta e secondi
        di lavoro (servono alla stima del tempo); si azzera solo il campo del file, così verifica_coerenza non li
        scambia per file spariti. Se il capitolo finito perde il suo file, si rifà da capo."""
        with self._scrittura() as con:
            cap = self.capitolo(ordine)
            if cap.stato != "completato":
                raise StatoNonValido(f"Il capitolo {ordine} è «{cap.stato}»: gli spezzoni si liberano solo a capitolo completato.")
            file = [r[0] for r in con.execute("SELECT file FROM spezzone WHERE capitolo = ? AND file IS NOT NULL", (ordine,))]
            con.execute("UPDATE spezzone SET file = NULL WHERE capitolo = ?", (ordine,))
        for f in file:
            self.percorso(f).unlink(missing_ok=True)
        try:
            self.percorso(f"spezzoni/cap_{ordine:04d}").rmdir()
        except OSError:
            pass

    def completa_capitolo(self, ordine: int, file: str, durata_s: float) -> None:
        """Il WAV del capitolo è scritto (rinomina già fatta) e tutti gli spezzoni hanno il loro audio."""
        file = _relativo_sicuro(file)
        if not self.percorso(file).is_file():
            raise StatoNonValido(f"Il file del capitolo {ordine} non esiste.")
        with self._scrittura() as con:
            cap = self.capitolo(ordine)
            if cap.stato not in ("da_fare", "in_corso", "errore"):
                raise StatoNonValido(f"Il capitolo {ordine} è «{cap.stato}»: non si può completare.")
            mancanti, lavoro = con.execute("SELECT COUNT(*) - COUNT(file), COALESCE(SUM(lavoro_s), 0) FROM spezzone "
                                           "WHERE capitolo = ?", (ordine,)).fetchone()
            if mancanti:
                raise StatoNonValido(f"Al capitolo {ordine} mancano {mancanti} spezzoni: non si può completare.")
            con.execute("UPDATE capitolo SET stato = 'completato', file = ?, durata_s = ?, lavoro_s = ?, errore = '', "
                        "aggiornato_il = ? WHERE ordine = ?", (file, durata_s, lavoro, self._ora(), ordine))

    def segna_errore(self, ordine: int, messaggio: str) -> None:
        """Il capitolo si è fermato per un errore: gli spezzoni già fatti restano, il messaggio è senza testo."""
        with self._scrittura() as con:
            cap = self.capitolo(ordine)
            if cap.stato in ("completato", "escluso"):
                raise StatoNonValido(f"Il capitolo {ordine} è «{cap.stato}»: non può andare in errore.")
            con.execute("UPDATE capitolo SET stato = 'errore', errore = ?, aggiornato_il = ? WHERE ordine = ?",
                        (_taglia(messaggio), self._ora(), ordine))

    def azzera_capitolo(self, ordine: int) -> None:
        """Annullamento di un capitolo: cancella gli spezzoni sintetizzati e il file finito e lo riporta a da_fare.
        Un capitolo escluso non si azzera: StatoNonValido."""
        with self._scrittura() as con:
            cap = self.capitolo(ordine)
            if cap.stato == "escluso":
                raise StatoNonValido(f"Il capitolo {ordine} è escluso: non c'è niente da azzerare.")
            file = [r[0] for r in con.execute(
                "SELECT file FROM spezzone WHERE capitolo = ? AND file IS NOT NULL", (ordine,))]
            if cap.file:
                file.append(cap.file)
            # i file compressi derivano dal WAV che si cancella: vanno con lui (il M4B no: lo segnala verifica_compressi)
            file += [r[0] for r in con.execute("SELECT file FROM compresso WHERE capitolo = ?", (ordine,))]
            con.execute("DELETE FROM compresso WHERE capitolo = ?", (ordine,))
            con.execute(f"UPDATE spezzone SET {_AZZERA_SPEZZONE} WHERE capitolo = ?", (ordine,))
            con.execute(f"UPDATE capitolo SET stato = 'da_fare', {_AZZERA_CAPITOLO}, errore = '', aggiornato_il = ? "
                        "WHERE ordine = ?", (self._ora(), ordine))
        for f in file:
            self.percorso(f).unlink(missing_ok=True)
        try:
            self.percorso(f"spezzoni/cap_{ordine:04d}").rmdir()
        except OSError:
            pass  # cartella non vuota o già assente: niente da fare

    def sostituisci_testo_capitolo(self, ordine: int, spezzoni: list, titolo: str | None = None,
                                   titolo_parlato: str | None = None) -> None:
        """Sostituisce il testo letto di un capitolo ancora da fare, in errore o escluso con nuovi spezzoni
        (`textprep.modelli.Spezzone`). Cancella l'audio parziale e rinumera gli spezzoni; aggiorna i totali.
        `titolo`: il nuovo titolo del capitolo (None = invariato). `titolo_parlato`: il titolo come si legge (None = resta
        quello che c'è); si legge solo se la configurazione legge i titoli.
        Un capitolo escluso con un testo nuovo diventa «da fare» e il motivo si cancella; senza testo resta escluso (si
        cambia solo il titolo) e il titolo si legge se il capitolo è scelto per la conversione (`attiva_capitolo_escluso`).
        Un capitolo da fare senza testo ma con il titolo da leggere legge solo il titolo.
        Completati e in corso non si toccano (StatoNonValido); senza né titolo né testo da leggere è un errore."""
        spezzoni = [s for s in spezzoni if s.testo.strip()]
        if titolo is not None:
            titolo = " ".join(titolo.split())
            if not titolo:
                raise StatoNonValido("Il titolo non può essere vuoto.")
        leggi = self.libro().configurazione.leggi_titolo
        file: list[str] = []
        with self._scrittura() as con:
            cap = self.capitolo(ordine)
            if cap.stato not in ("da_fare", "errore", "escluso"):
                raise StatoNonValido(f"Il capitolo {ordine} è «{cap.stato}»: il testo si modifica solo se è da fare.")
            riga_titolo = con.execute("SELECT testo FROM spezzone WHERE capitolo = ? AND ruolo = 'titolo'", (ordine,)).fetchone()
            if titolo_parlato is None:
                parlato = riga_titolo[0] if riga_titolo else ""
            else:
                parlato = titolo_parlato.strip() if leggi else ""
            if not spezzoni and cap.stato == "escluso":
                if titolo is not None:  # resta escluso: cambia solo il titolo
                    con.execute("UPDATE capitolo SET titolo = ?, aggiornato_il = ? WHERE ordine = ?",
                                (titolo, self._ora(), ordine))
                return
            elementi = [("titolo", parlato, -1, False)] if parlato else []
            elementi += [("testo", s.testo, s.paragrafo, s.fine_paragrafo) for s in spezzoni]
            if not elementi:
                raise StatoNonValido("Il capitolo non ha né titolo né testo da leggere.")
            file = [r[0] for r in con.execute(
                "SELECT file FROM spezzone WHERE capitolo = ? AND file IS NOT NULL", (ordine,))]
            con.execute("DELETE FROM spezzone WHERE capitolo = ?", (ordine,))
            ultimo = len(elementi) - 1
            for indice, (ruolo, testo, paragrafo, fine) in enumerate(elementi):
                con.execute(
                    "INSERT INTO spezzone (capitolo, indice, ruolo, testo, paragrafo, fine_paragrafo, pausa_dopo_s) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (ordine, indice, ruolo, testo, paragrafo, int(fine), _pausa(ruolo, fine, indice == ultimo)))
            con.execute("UPDATE capitolo SET stato = 'da_fare', errore = '', motivo = '', titolo = COALESCE(?, titolo), "
                        "spezzoni_totali = ?, caratteri_totali = ?, "
                        f"{_AZZERA_CAPITOLO}, aggiornato_il = ? WHERE ordine = ?",
                        (titolo, len(elementi), sum(len(e[1]) for e in elementi), self._ora(), ordine))
        for f in file:
            self.percorso(f).unlink(missing_ok=True)
        try:
            self.percorso(f"spezzoni/cap_{ordine:04d}").rmdir()
        except OSError:
            pass

    def attiva_capitolo_escluso(self, ordine: int, titolo_parlato: str) -> None:
        """Un capitolo escluso e senza testo, scelto per la conversione, diventa «da fare» con il solo titolo da leggere.
        StatoNonValido se non è escluso o se non c'è niente da leggere (titolo vuoto o lettura dei titoli spenta)."""
        parlato = titolo_parlato.strip() if self.libro().configurazione.leggi_titolo else ""
        with self._scrittura() as con:
            cap = self.capitolo(ordine)
            if cap.stato != "escluso":
                raise StatoNonValido(f"Il capitolo {ordine} è «{cap.stato}»: non è escluso.")
            if con.execute("SELECT 1 FROM spezzone WHERE capitolo = ?", (ordine,)).fetchone():
                raise StatoNonValido(f"Il capitolo {ordine} ha già degli spezzoni.")
            if not parlato:
                raise StatoNonValido(f"Il capitolo {ordine} non ha né titolo né testo da leggere.")
            con.execute("INSERT INTO spezzone (capitolo, indice, ruolo, testo, paragrafo, fine_paragrafo, pausa_dopo_s) "
                        "VALUES (?, 0, 'titolo', ?, -1, 0, ?)", (ordine, parlato, _pausa("titolo", False, True)))
            con.execute("UPDATE capitolo SET stato = 'da_fare', errore = '', motivo = '', spezzoni_totali = 1, "
                        f"caratteri_totali = ?, {_AZZERA_CAPITOLO}, aggiornato_il = ? WHERE ordine = ?",
                        (len(parlato), self._ora(), ordine))

    def verifica_coerenza(self) -> list[int]:
        """Da chiamare all'apertura: un capitolo «completato» il cui file non c'è più torna a da_fare (si rifà); uno
        spezzone il cui file non c'è più torna da sintetizzare. Restituisce gli ordini dei capitoli toccati."""
        toccati: set[int] = set()
        with self._scrittura() as con:
            for ordine, file in con.execute("SELECT ordine, file FROM capitolo WHERE stato = 'completato'").fetchall():
                if not file or not self.percorso(file).is_file():
                    con.execute(f"UPDATE capitolo SET stato = 'da_fare', {_AZZERA_CAPITOLO}, aggiornato_il = ? "
                                "WHERE ordine = ?", (self._ora(), ordine))
                    toccati.add(ordine)
            for ordine, indice, file in con.execute(
                    "SELECT capitolo, indice, file FROM spezzone WHERE file IS NOT NULL").fetchall():
                if not self.percorso(file).is_file():
                    con.execute(f"UPDATE spezzone SET {_AZZERA_SPEZZONE} WHERE capitolo = ? AND indice = ?",
                                (ordine, indice))
                    toccati.add(ordine)
            for ordine in toccati:
                con.execute(
                    "UPDATE capitolo SET stato = CASE WHEN EXISTS "
                    "(SELECT 1 FROM spezzone WHERE capitolo = ? AND file IS NOT NULL) THEN 'in_corso' ELSE 'da_fare' END "
                    "WHERE ordine = ? AND stato IN ('da_fare', 'in_corso')", (ordine, ordine))
        return sorted(toccati)

    # ---------------------------------------------------------------- file compressi (Fase 5f)

    def segna_compresso(self, ordine: int, formato: str, file: str, *, bitrate_kbps: int, byte: int, durata_s: float,
                        impronta: str, normalizzato: bool = False, lufs_dopo: float | None = None) -> None:
        """Registra il M4A o Opus di un capitolo (già scritto, rinomina fatta). Solo per un capitolo completato; un
        file registrato prima per lo stesso capitolo e formato si sostituisce."""
        if formato not in FORMATI_COMPRESSI:
            raise ImpostazioneProgettoNonValida(f"Formato non valido: {formato}.")
        file = _relativo_sicuro(file)
        if not self.percorso(file).is_file():
            raise StatoNonValido(f"Il file compresso del capitolo {ordine} non esiste.")
        with self._scrittura() as con:
            cap = self.capitolo(ordine)
            if cap.stato != "completato":
                raise StatoNonValido(f"Il capitolo {ordine} è «{cap.stato}»: si comprime solo un capitolo completato.")
            con.execute("INSERT OR REPLACE INTO compresso (capitolo, formato, file, bitrate_kbps, byte, durata_s, "
                        "normalizzato, lufs_dopo, impronta, creato_il) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (ordine, formato, file, bitrate_kbps, byte, durata_s, int(normalizzato), lufs_dopo, impronta,
                         self._ora()))

    @staticmethod
    def _riga_compresso(r: tuple) -> RigaCompresso:
        return RigaCompresso(r[0], r[1], r[2], r[3], r[4], r[5], bool(r[6]), r[7], r[8])

    _COLONNE_COMPRESSO = "capitolo, formato, file, bitrate_kbps, byte, durata_s, normalizzato, lufs_dopo, impronta"

    def compresso(self, ordine: int, formato: str) -> RigaCompresso | None:
        r = self._con.execute(f"SELECT {self._COLONNE_COMPRESSO} FROM compresso WHERE capitolo = ? AND formato = ?",
                              (ordine, formato)).fetchone()
        return self._riga_compresso(r) if r else None

    def compressi(self, formato: str | None = None) -> list[RigaCompresso]:
        if formato is None:
            righe = self._con.execute(f"SELECT {self._COLONNE_COMPRESSO} FROM compresso ORDER BY capitolo, formato")
        else:
            righe = self._con.execute(f"SELECT {self._COLONNE_COMPRESSO} FROM compresso WHERE formato = ? "
                                      "ORDER BY capitolo", (formato,))
        return [self._riga_compresso(r) for r in righe.fetchall()]

    def compresso_valido(self, ordine: int, formato: str, impronta: str) -> bool:
        """Vero solo se c'è la riga, l'impronta è uguale e il file esiste ancora."""
        riga = self.compresso(ordine, formato)
        return bool(riga and riga.impronta == impronta and self.percorso(riga.file).is_file())

    def elimina_compresso(self, ordine: int, formato: str) -> None:
        """Toglie riga e file (per rifarlo, dopo la conferma dell'utente). Se non c'è, non fa niente."""
        with self._scrittura() as con:
            r = con.execute("SELECT file FROM compresso WHERE capitolo = ? AND formato = ?", (ordine, formato)).fetchone()
            con.execute("DELETE FROM compresso WHERE capitolo = ? AND formato = ?", (ordine, formato))
        if r:
            self.percorso(r[0]).unlink(missing_ok=True)

    def segna_m4b(self, file: str, *, bitrate_kbps: int, byte: int, durata_s: float, capitoli: int, impronta: str,
                  normalizzato: bool = False, lufs_dopo: float | None = None) -> None:
        """Registra il M4B del libro (già scritto). Solo se tutti i capitoli letti (non esclusi) sono completati e ce n'è
        almeno uno; un M4B registrato prima si sostituisce."""
        file = _relativo_sicuro(file)
        if not self.percorso(file).is_file():
            raise StatoNonValido("Il file M4B non esiste.")
        with self._scrittura() as con:
            letti, mancanti = con.execute("SELECT COUNT(*), COALESCE(SUM(stato != 'completato'), 0) FROM capitolo "
                                          "WHERE stato != 'escluso'").fetchone()
            if not letti:
                raise StatoNonValido("Non ci sono capitoli letti: il M4B non si può creare.")
            if mancanti:
                raise StatoNonValido(f"Mancano {mancanti} capitoli da completare: il M4B si crea a libro finito.")
            con.execute("INSERT OR REPLACE INTO m4b (id, file, bitrate_kbps, byte, durata_s, capitoli, normalizzato, "
                        "lufs_dopo, impronta, creato_il) VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (file, bitrate_kbps, byte, durata_s, capitoli, int(normalizzato), lufs_dopo, impronta,
                         self._ora()))

    _COLONNE_M4B = "file, bitrate_kbps, byte, durata_s, capitoli, normalizzato, lufs_dopo, impronta"

    def m4b(self) -> RigaM4b | None:
        r = self._con.execute(f"SELECT {self._COLONNE_M4B} FROM m4b").fetchone()
        return RigaM4b(r[0], r[1], r[2], r[3], r[4], bool(r[5]), r[6], r[7]) if r else None

    def m4b_valido(self, impronta: str) -> bool:
        riga = self.m4b()
        return bool(riga and riga.impronta == impronta and self.percorso(riga.file).is_file())

    def elimina_m4b(self) -> None:
        with self._scrittura() as con:
            r = con.execute("SELECT file FROM m4b").fetchone()
            con.execute("DELETE FROM m4b")
        if r:
            self.percorso(r[0]).unlink(missing_ok=True)

    def verifica_compressi(self) -> list[Obsoleto]:
        """Da chiamare all'apertura. SEGNALA, senza toccare niente, i file compressi da rifare: file sparito, capitolo
        non più completato (il suo audio è stato azzerato o va rifatto). L'altro motivo di obsolescenza, l'impronta
        diversa (WAV, opzioni, tag o copertina cambiati), lo vede project.compressione confrontando l'impronta attesa.
        Il M4B è obsoleto anche se un capitolo letto non è più completato."""
        obsoleti: list[Obsoleto] = []
        stato = {o: s for o, s in self._con.execute("SELECT ordine, stato FROM capitolo")}
        for r in self.compressi():
            if not self.percorso(r.file).is_file():
                obsoleti.append(Obsoleto(r.capitolo, r.formato, "Il file non c'è più."))
            elif stato.get(r.capitolo) != "completato":
                obsoleti.append(Obsoleto(r.capitolo, r.formato, "Il capitolo va rifatto: il suo audio non c'è più."))
        m = self.m4b()
        if m is not None:
            if not self.percorso(m.file).is_file():
                obsoleti.append(Obsoleto(None, "m4b", "Il file non c'è più."))
            elif any(s not in ("completato", "escluso") for s in stato.values()):
                obsoleti.append(Obsoleto(None, "m4b", "Un capitolo va rifatto: il libro non è più completo."))
        return obsoleti

    # ---------------------------------------------------------------- lavori

    def nuovo_lavoro(self, capitoli: list[int]) -> int:
        """Registra una conversione richiesta. Solo una alla volta: se un'altra è attiva, LavoroGiaAttivo."""
        if self.libro().origine == "importato":
            raise StatoNonValido("Un libro importato ha solo audio: non si può convertire.")
        if not capitoli or len(set(capitoli)) != len(capitoli):
            raise ImpostazioneProgettoNonValida("L'elenco dei capitoli deve avere almeno un capitolo, senza ripetizioni.")
        for ordine in capitoli:
            cap = self.capitolo(ordine)
            if cap.stato in ("completato", "escluso"):
                raise StatoNonValido(f"Il capitolo {ordine} è «{cap.stato}»: non si converte.")
        try:
            with self._scrittura() as con:
                cur = con.execute("INSERT INTO lavoro (creato_il, stato, capitoli) VALUES (?, 'in_attesa', ?)",
                                  (self._ora(), json.dumps(list(capitoli))))
                return cur.lastrowid
        except sqlite3.IntegrityError:
            raise LavoroGiaAttivo() from None

    def lavoro(self, id_lavoro: int) -> RigaLavoro:
        r = self._con.execute(f"SELECT {_COLONNE_LAVORO} FROM lavoro WHERE id = ?", (id_lavoro,)).fetchone()
        if r is None:
            raise StatoNonValido(f"La conversione {id_lavoro} non esiste.")
        return _riga_lavoro(r)

    def lavoro_attivo(self) -> RigaLavoro | None:
        r = self._con.execute(f"SELECT {_COLONNE_LAVORO} FROM lavoro "
                              f"WHERE stato IN ({_elenco_sql(STATI_LAVORO_ATTIVI)})").fetchone()
        return _riga_lavoro(r) if r else None

    def aggiorna_lavoro(self, id_lavoro: int, stato: str, *, pid: int | None = None, errore: str = "") -> None:
        """Cambia lo stato di una conversione e fa il battito. Da uno stato finale non si torna indietro."""
        if stato not in STATI_LAVORO:
            raise ImpostazioneProgettoNonValida(f"Stato di conversione sconosciuto: «{stato}».")
        with self._scrittura() as con:
            attuale = self.lavoro(id_lavoro)
            if attuale.stato not in STATI_LAVORO_ATTIVI:
                raise StatoNonValido(f"La conversione {id_lavoro} è «{attuale.stato}»: non cambia più.")
            con.execute("UPDATE lavoro SET stato = ?, pid = COALESCE(?, pid), battito = ?, errore = ? WHERE id = ?",
                        (stato, pid, self._ora(), _taglia(errore), id_lavoro))

    def aggiorna_avanzamento(self, id_lavoro: int, capitolo_corrente: int | None = None,
                             alimentazione: str | None = None) -> None:
        """Il capitolo su cui lavora il processo e l'alimentazione del computer; fa anche il battito."""
        with self._scrittura() as con:
            con.execute("UPDATE lavoro SET capitolo_corrente = COALESCE(?, capitolo_corrente), "
                        "alimentazione = COALESCE(?, alimentazione), battito = ? WHERE id = ? "
                        f"AND stato IN ({_elenco_sql(STATI_LAVORO_ATTIVI)})",
                        (capitolo_corrente, alimentazione, self._ora(), id_lavoro))

    def avanzamento_capitolo(self, ordine: int) -> tuple[int, int]:
        """(spezzoni fatti, spezzoni totali). Si conta l'impronta, non il file: resta anche dopo che i file di un
        capitolo finito sono stati liberati."""
        self.capitolo(ordine)
        fatti, totale = self._con.execute("SELECT COUNT(impronta), COUNT(*) FROM spezzone WHERE capitolo = ?",
                                          (ordine,)).fetchone()
        return fatti, totale

    def battito(self, id_lavoro: int) -> None:
        """Il processo dice di essere vivo."""
        with self._scrittura() as con:
            con.execute(f"UPDATE lavoro SET battito = ? WHERE id = ? AND stato IN ({_elenco_sql(STATI_LAVORO_ATTIVI)})",
                        (self._ora(), id_lavoro))

    def interrompi_lavori_attivi(self, motivo: str) -> list[int]:
        """Porta a «interrotto» ogni conversione ancora attiva. Da usare solo quando si è SICURI che nessun processo la
        sta eseguendo (project.blocco). I capitoli già fatti restano."""
        with self._scrittura() as con:
            ids = [r[0] for r in con.execute(f"SELECT id FROM lavoro WHERE stato IN ({_elenco_sql(STATI_LAVORO_ATTIVI)})")]
            for i in ids:
                con.execute("UPDATE lavoro SET stato = 'interrotto', errore = ? WHERE id = ?", (_taglia(motivo), i))
        return ids

    def interrompi_orfani(self, scadenza_s: float) -> list[int]:
        """Una conversione attiva senza battito da più di `scadenza_s` secondi (il processo è morto, l'app è stata
        chiusa) passa a «interrotto»; i capitoli già fatti restano. Restituisce gli id interrotti."""
        limite = self._ora() - scadenza_s
        with self._scrittura() as con:
            ids = [r[0] for r in con.execute(
                f"SELECT id FROM lavoro WHERE stato IN ({_elenco_sql(STATI_LAVORO_ATTIVI)}) "
                "AND COALESCE(battito, creato_il) < ?", (limite,))]
            for i in ids:
                con.execute("UPDATE lavoro SET stato = 'interrotto', errore = 'Il processo non rispondeva più' "
                            "WHERE id = ?", (i,))
        return ids
