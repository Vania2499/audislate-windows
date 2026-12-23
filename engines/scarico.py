# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Passo 3b: scarico dei modelli nella cartella dati dell'utente, con controllo SHA-256, ripresa ed estrazione sicura.
Dal passo 5a vale anche per gli strumenti (FFmpeg): l'archivio può essere `tar.bz2` (modelli) o `zip` (strumenti), e una
definizione con `tipo = "strumento"` dà errori con il testo giusto.

Percorso: `scarica_modello(definizione)` → cartella del modello pronta. Passi:
1. se il modello è già presente (tutti i file attesi) non si fa nulla;
2. controllo dello spazio libero;
3. download in `<cartella>.tar.bz2.part` con ripresa (intestazione `Range`); se il server la ignora si riparte da
   zero e lo si dice; un download interrotto o annullato lascia il `.part` per riprendere;
4. SHA-256 dell'archivio PRIMA di estrarre: se non coincide si cancella il `.part` e si solleva ModelloCorrotto;
5. estrazione in una cartella temporanea, controllando ogni elemento (solo file e cartelle, niente percorsi assoluti
   o con «..», niente link, una sola cartella radice uguale a quella attesa, somma dei byte entro il previsto), poi
   controllo dei file attesi e rinomina: mai un modello a metà nella cartella finale.
Il tag `tts-models` della release è modificabile: se un file cambia, lo SHA fissato nel catalogo lo segnala.
Nessuna dipendenza esterna (urllib, tarfile, hashlib). Gli errori sono in engines.errori, in italiano.
"""
from __future__ import annotations

import hashlib
import http.client
import os
import shutil
import tarfile
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Callable, Protocol

from percorsi import radice_dati

from messaggi import t
from .errori import ErroreScarico, ModelloCorrotto, ScaricoAnnullato, StrumentoCorrotto
from .modelli import DefinizioneModello

BLOCCO = 64 * 1024
TIMEOUT_S = 30
MARGINE_SPAZIO = 1.05  # spazio libero richiesto = (archivio + estratto) * margine


@dataclass(frozen=True)
class Avanzamento:
    fase: str  # "scarico", "verifica" o "estrazione"
    fatti: int  # byte
    totale: int  # byte
    messaggio: str = ""  # avvisi (per esempio: il server non supporta la ripresa)


FunzioneAvanzamento = Callable[[Avanzamento], None]
FunzioneAnnulla = Callable[[], bool]


class Archivio(Protocol):
    """Ciò che serve per scaricare e estrarre: DefinizioneModello (tar.bz2) o DefinizioneStrumento (audio.ffmpeg, zip).
    Gli attributi facoltativi `formato` («tar.bz2» o «zip») e `tipo` («modello» o «strumento») hanno i valori predefiniti
    dei modelli."""
    nome: str
    cartella: str
    url: str
    sha256_archivio: str
    byte_archivio: int
    byte_estratti: int
    file_attesi: tuple[str, ...]


def _formato(d: Archivio) -> str:
    return getattr(d, "formato", "tar.bz2")


def _corrotto(d: Archivio, dettaglio: str) -> ModelloCorrotto:
    return (StrumentoCorrotto if getattr(d, "tipo", "modello") == "strumento" else ModelloCorrotto)(d.nome, dettaglio)


def cartella_dati() -> Path:
    """Cartella dei modelli: <radice dati>\\modelli (%LOCALAPPDATA%\\Audislate o, se portable, `dati` accanto all'exe)."""
    return radice_dati() / "modelli"


# Cartelle di voci sostituite (partivano da «lessac»): l'app non le usa più.
CARTELLE_SUPERATE = ("vits-piper-it_IT-paola-medium", "vits-piper-de_DE-thorsten-medium")


def rimuovi_modelli_superati(radice: str | Path | None = None) -> int:
    """Cancella le cartelle dei modelli superati, solo quelle con questi nomi esatti. Ritorna quante ne ha tolte.
    Se non riesce (file in uso) lascia stare: si riprova al prossimo avvio."""
    base = Path(radice) if radice else cartella_dati()
    tolte = 0
    for nome in CARTELLE_SUPERATE:
        cartella = base / nome
        if cartella.is_dir():
            shutil.rmtree(cartella, ignore_errors=True)
            tolte += not cartella.exists()
    return tolte


def cartella_modello(definizione: Archivio, radice: str | Path | None = None) -> Path:
    return (Path(radice) if radice else cartella_dati()) / definizione.cartella


def modello_presente(definizione: Archivio, radice: str | Path | None = None) -> bool:
    """Vero se la cartella del modello esiste con tutti i file attesi. Non rifà lo SHA-256 (vedi `scarica_modello`:
    la cartella finale nasce solo da un archivio verificato, con rinomina atomica)."""
    c = cartella_modello(definizione, radice)
    return c.is_dir() and all((c / f).exists() for f in definizione.file_attesi)


def _megabyte(n: int) -> str:
    return f"{n / 1_048_576:.0f} MB"


def _controlla_annulla(annulla: FunzioneAnnulla | None) -> None:
    if annulla is not None and annulla():
        raise ScaricoAnnullato()


def _spazio_sufficiente(radice: Path, d: Archivio, gia_scaricati: int) -> None:
    servono = int((d.byte_archivio - gia_scaricati + d.byte_estratti) * MARGINE_SPAZIO)
    liberi = shutil.disk_usage(radice).free
    if liberi < servono:
        raise ErroreScarico(t("spazio_insufficiente", nome=d.nome, servono=_megabyte(servono), restano=_megabyte(liberi)))


def _inizio_content_range(valore: str | None) -> int | None:
    """«bytes 100-999/1000» → 100."""
    try:
        return int((valore or "").split()[1].split("-")[0])
    except (IndexError, ValueError):
        return None


def _scarica(url: str, parziale: Path, d: Archivio, avanzamento: FunzioneAvanzamento | None,
             annulla: FunzioneAnnulla | None, timeout: float) -> None:
    def avvisa(fatti: int, messaggio: str = "") -> None:
        if avanzamento:
            avanzamento(Avanzamento("scarico", fatti, d.byte_archivio, messaggio))

    fatti = parziale.stat().st_size if parziale.exists() else 0
    if fatti > d.byte_archivio:  # più grande del previsto: non può essere un archivio buono
        parziale.unlink()
        fatti = 0
    if fatti == d.byte_archivio:  # già tutto: si verifica
        return
    for tentativo in range(2):  # il secondo giro serve solo se il server rifiuta la ripresa (416)
        intestazioni = {"User-Agent": "Audislate"}
        if fatti:
            intestazioni["Range"] = f"bytes={fatti}-"
        try:
            risposta = urllib.request.urlopen(urllib.request.Request(url, headers=intestazioni), timeout=timeout)
        except urllib.error.HTTPError as e:
            if e.code == 416 and fatti and tentativo == 0:  # il server non accetta il punto di ripresa
                parziale.unlink(missing_ok=True)
                fatti = 0
                avvisa(0, t("ripresa_non_accettata"))
                continue
            raise ErroreScarico(t("server_errore", codice=e.code, nome=d.nome)) from None
        except (urllib.error.URLError, OSError, http.client.HTTPException):
            raise ErroreScarico(t("connessione_fallita", nome=d.nome)) from None
        break
    with risposta:
        if fatti and risposta.status == 206 and _inizio_content_range(risposta.headers.get("Content-Range")) == fatti:
            modo = "ab"
        else:
            if fatti:  # il server ha ignorato la ripresa (risposta completa)
                avvisa(0, t("ripresa_non_supportata"))
            modo, fatti = "wb", 0
        try:
            with open(parziale, modo) as f:
                while True:
                    _controlla_annulla(annulla)
                    blocco = risposta.read(BLOCCO)
                    if not blocco:
                        break
                    f.write(blocco)
                    fatti += len(blocco)
                    avvisa(fatti)
                    if fatti > d.byte_archivio:
                        break
        except (OSError, http.client.HTTPException):
            raise ErroreScarico(t("scarico_interrotto", nome=d.nome)) from None
    if fatti > d.byte_archivio:
        parziale.unlink(missing_ok=True)
        raise _corrotto(d, t("file_piu_grande"))
    if fatti < d.byte_archivio:
        raise ErroreScarico(t("scarico_incompleto", nome=d.nome, fatti=_megabyte(fatti), totale=_megabyte(d.byte_archivio)))


def _verifica(parziale: Path, d: Archivio, avanzamento: FunzioneAvanzamento | None,
              annulla: FunzioneAnnulla | None) -> None:
    h = hashlib.sha256()
    fatti = 0
    with open(parziale, "rb") as f:
        while blocco := f.read(BLOCCO * 16):
            _controlla_annulla(annulla)
            h.update(blocco)
            fatti += len(blocco)
            if avanzamento:
                avanzamento(Avanzamento("verifica", fatti, d.byte_archivio))
    if h.hexdigest() != d.sha256_archivio.lower():
        parziale.unlink(missing_ok=True)  # un archivio sbagliato non si riprende: si riscarica da zero
        raise _corrotto(d, t("sha_diverso"))


def _controlla_nome(nome: str, d: Archivio) -> None:
    if nome.startswith(("/", "\\")) or "\\" in nome or ":" in nome:
        raise _corrotto(d, t("archivio_percorsi"))
    parti = PurePosixPath(nome).parts
    if not parti or ".." in parti or parti[0] != d.cartella:
        raise _corrotto(d, t("archivio_fuori_cartella"))


def _controlla_membro(m: tarfile.TarInfo, d: Archivio) -> None:
    _controlla_nome(m.name, d)
    if not (m.isfile() or m.isdir()):
        raise _corrotto(d, t("archivio_elementi"))


def _estrai_tar(parziale: Path, temporanea: Path, d: Archivio, avanzamento: FunzioneAvanzamento | None,
                annulla: FunzioneAnnulla | None) -> None:
    fatti = 0
    try:
        with tarfile.open(parziale, "r:bz2") as tar:
            for m in tar:
                _controlla_annulla(annulla)
                _controlla_membro(m, d)
                fatti += m.size
                if fatti > d.byte_estratti:
                    raise _corrotto(d, t("archivio_troppo_grande"))
                tar.extract(m, temporanea, filter="data")
                if avanzamento:
                    avanzamento(Avanzamento("estrazione", fatti, d.byte_estratti))
    except (tarfile.TarError, EOFError, OSError):
        raise _corrotto(d, t("archivio_illeggibile")) from None


def _estrai_zip(parziale: Path, temporanea: Path, d: Archivio, avanzamento: FunzioneAvanzamento | None,
                annulla: FunzioneAnnulla | None) -> None:
    """Solo file e cartelle dentro la cartella radice attesa; niente cifrati, link o file speciali; ogni file si copia a
    blocchi contando i byte davvero scritti (non solo quelli dichiarati)."""
    fatti = 0
    try:
        with zipfile.ZipFile(parziale) as z:
            voci = z.infolist()
            for v in voci:
                _controlla_nome(v.filename, d)
                tipo = (v.external_attr >> 16) & 0o170000
                if v.flag_bits & 0x1:
                    raise _corrotto(d, t("archivio_cifrato"))
                if tipo not in (0, 0o100000, 0o040000) or (tipo == 0 and v.external_attr & 0x400):  # 0x400: reparse point
                    raise _corrotto(d, t("archivio_elementi"))
            if sum(v.file_size for v in voci) > d.byte_estratti:
                raise _corrotto(d, t("archivio_troppo_grande"))
            radice_sicura = temporanea.resolve()
            for v in voci:
                _controlla_annulla(annulla)
                destinazione = (temporanea / v.filename).resolve()
                # difesa in più: _controlla_nome già esclude «..», percorsi assoluti e radici diverse, quindi qui non dovrebbe
                # scattare mai (nessun test la raggiunge: è voluto)
                if radice_sicura not in destinazione.parents and destinazione != radice_sicura:
                    raise _corrotto(d, t("archivio_fuori_cartella"))
                if v.is_dir():
                    destinazione.mkdir(parents=True, exist_ok=True)
                    continue
                destinazione.parent.mkdir(parents=True, exist_ok=True)
                with z.open(v) as sorgente, open(destinazione, "wb") as f:
                    while blocco := sorgente.read(BLOCCO * 16):
                        _controlla_annulla(annulla)
                        fatti += len(blocco)
                        if fatti > d.byte_estratti:
                            raise _corrotto(d, t("archivio_troppo_grande"))
                        f.write(blocco)
                        if avanzamento:
                            avanzamento(Avanzamento("estrazione", fatti, d.byte_estratti))
    except (zipfile.BadZipFile, EOFError, OSError, NotImplementedError, RuntimeError):
        raise _corrotto(d, t("archivio_illeggibile")) from None


def _estrai(parziale: Path, radice: Path, d: Archivio, avanzamento: FunzioneAvanzamento | None,
            annulla: FunzioneAnnulla | None) -> Path:
    temporanea = radice / f".estrazione-{d.cartella}"
    shutil.rmtree(temporanea, ignore_errors=True)
    temporanea.mkdir(parents=True)
    try:
        formato = _formato(d)
        if formato == "tar.bz2":
            _estrai_tar(parziale, temporanea, d, avanzamento, annulla)
        elif formato == "zip":
            _estrai_zip(parziale, temporanea, d, avanzamento, annulla)
        else:
            raise ValueError(f"Formato di archivio sconosciuto: «{formato}».")
        estratta = temporanea / d.cartella
        mancanti = [f for f in d.file_attesi if not (estratta / f).exists()]
        if mancanti:
            raise _corrotto(d, t("mancano_file", elenco=", ".join(mancanti)))
        finale = radice / d.cartella
        if finale.exists():  # cartella incompleta di un tentativo precedente
            shutil.rmtree(finale)
        os.replace(estratta, finale)
        return finale
    finally:
        shutil.rmtree(temporanea, ignore_errors=True)


def scarica_archivio(definizione: Archivio, radice: str | Path | None = None, *, url: str | None = None,
                    avanzamento: FunzioneAvanzamento | None = None, annulla: FunzioneAnnulla | None = None,
                    timeout: float = TIMEOUT_S) -> Path:
    """Porta il modello nella cartella dati (o in `radice`) e restituisce la sua cartella. Se c'è già, non fa nulla.
    `annulla()` si chiama a ogni blocco: se restituisce vero lo scarico si ferma (ScaricoAnnullato) e il `.part`
    resta per riprendere. `url` serve ai test (server locale)."""
    radice = Path(radice) if radice else cartella_dati()
    if modello_presente(definizione, radice):
        return radice / definizione.cartella
    try:
        radice.mkdir(parents=True, exist_ok=True)
    except OSError:
        raise ErroreScarico(t("cartella_destinazione", nome=radice.name)) from None
    parziale = radice / f"{definizione.cartella}.{_formato(definizione)}.part"
    _spazio_sufficiente(radice, definizione, parziale.stat().st_size if parziale.exists() else 0)
    _scarica(url or definizione.url, parziale, definizione, avanzamento, annulla, timeout)
    _verifica(parziale, definizione, avanzamento, annulla)
    cartella = _estrai(parziale, radice, definizione, avanzamento, annulla)
    parziale.unlink(missing_ok=True)
    return cartella


scarica_modello = scarica_archivio  # nome storico (passo 3b)
