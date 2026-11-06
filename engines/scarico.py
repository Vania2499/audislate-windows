"""Passo 3b: scarico dei modelli nella cartella dati dell'utente, con controllo SHA-256, ripresa ed estrazione sicura.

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
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Callable

from .errori import ErroreScarico, ModelloCorrotto, ScaricoAnnullato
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


def cartella_dati() -> Path:
    """Cartella dei modelli: %LOCALAPPDATA%\\Audislate\\modelli (nessun percorso personale nel codice)."""
    base = os.environ.get("LOCALAPPDATA")
    return (Path(base) if base else Path.home() / "AppData" / "Local") / "Audislate" / "modelli"


def cartella_modello(definizione: DefinizioneModello, radice: str | Path | None = None) -> Path:
    return (Path(radice) if radice else cartella_dati()) / definizione.cartella


def modello_presente(definizione: DefinizioneModello, radice: str | Path | None = None) -> bool:
    """Vero se la cartella del modello esiste con tutti i file attesi. Non rifà lo SHA-256 (vedi `scarica_modello`:
    la cartella finale nasce solo da un archivio verificato, con rinomina atomica)."""
    c = cartella_modello(definizione, radice)
    return c.is_dir() and all((c / f).exists() for f in definizione.file_attesi)


def _megabyte(n: int) -> str:
    return f"{n / 1_048_576:.0f} MB"


def _controlla_annulla(annulla: FunzioneAnnulla | None) -> None:
    if annulla is not None and annulla():
        raise ScaricoAnnullato()


def _spazio_sufficiente(radice: Path, d: DefinizioneModello, gia_scaricati: int) -> None:
    servono = int((d.byte_archivio - gia_scaricati + d.byte_estratti) * MARGINE_SPAZIO)
    liberi = shutil.disk_usage(radice).free
    if liberi < servono:
        raise ErroreScarico(f"Spazio insufficiente per «{d.nome}»: servono circa {_megabyte(servono)}, "
                            f"ne restano {_megabyte(liberi)}. Libera spazio e riprova.")


def _inizio_content_range(valore: str | None) -> int | None:
    """«bytes 100-999/1000» → 100."""
    try:
        return int((valore or "").split()[1].split("-")[0])
    except (IndexError, ValueError):
        return None


def _scarica(url: str, parziale: Path, d: DefinizioneModello, avanzamento: FunzioneAvanzamento | None,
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
                avvisa(0, "Il server non accetta la ripresa: riparto dall'inizio.")
                continue
            raise ErroreScarico(f"Il server ha risposto con errore {e.code} scaricando «{d.nome}». "
                                "Riprova più tardi.") from None
        except (urllib.error.URLError, OSError, http.client.HTTPException):
            raise ErroreScarico(f"Connessione non riuscita scaricando «{d.nome}». Controlla la rete e riprova: "
                                "lo scarico riprenderà da dove era arrivato.") from None
        break
    with risposta:
        if fatti and risposta.status == 206 and _inizio_content_range(risposta.headers.get("Content-Range")) == fatti:
            modo = "ab"
        else:
            if fatti:  # il server ha ignorato la ripresa (risposta completa)
                avvisa(0, "Il server non supporta la ripresa: riparto dall'inizio.")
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
            raise ErroreScarico(f"Scarico di «{d.nome}» interrotto. Riprova: riprenderà da dove era arrivato.") from None
    if fatti > d.byte_archivio:
        parziale.unlink(missing_ok=True)
        raise ModelloCorrotto(d.nome, "il file scaricato è più grande del previsto")
    if fatti < d.byte_archivio:
        raise ErroreScarico(f"Scarico di «{d.nome}» incompleto ({_megabyte(fatti)} di {_megabyte(d.byte_archivio)}). "
                            "Riprova: riprenderà da dove era arrivato.")


def _verifica(parziale: Path, d: DefinizioneModello, avanzamento: FunzioneAvanzamento | None,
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
        raise ModelloCorrotto(d.nome, "il file scaricato non corrisponde allo SHA-256 atteso")


def _controlla_membro(m: tarfile.TarInfo, d: DefinizioneModello) -> None:
    nome = m.name
    if nome.startswith(("/", "\\")) or "\\" in nome or ":" in nome:
        raise ModelloCorrotto(d.nome, "l'archivio contiene percorsi non ammessi")
    parti = PurePosixPath(nome).parts
    if not parti or ".." in parti or parti[0] != d.cartella:
        raise ModelloCorrotto(d.nome, "l'archivio contiene file fuori dalla cartella prevista")
    if not (m.isfile() or m.isdir()):
        raise ModelloCorrotto(d.nome, "l'archivio contiene elementi non ammessi (link o file speciali)")


def _estrai(parziale: Path, radice: Path, d: DefinizioneModello, avanzamento: FunzioneAvanzamento | None,
            annulla: FunzioneAnnulla | None) -> Path:
    temporanea = radice / f".estrazione-{d.cartella}"
    shutil.rmtree(temporanea, ignore_errors=True)
    temporanea.mkdir(parents=True)
    try:
        fatti = 0
        try:
            with tarfile.open(parziale, "r:bz2") as t:
                for m in t:
                    _controlla_annulla(annulla)
                    _controlla_membro(m, d)
                    fatti += m.size
                    if fatti > d.byte_estratti:
                        raise ModelloCorrotto(d.nome, "l'archivio si espande più del previsto")
                    t.extract(m, temporanea, filter="data")
                    if avanzamento:
                        avanzamento(Avanzamento("estrazione", fatti, d.byte_estratti))
        except (tarfile.TarError, EOFError, OSError):
            raise ModelloCorrotto(d.nome, "l'archivio non si legge") from None
        estratta = temporanea / d.cartella
        mancanti = [f for f in d.file_attesi if not (estratta / f).exists()]
        if mancanti:
            raise ModelloCorrotto(d.nome, "mancano file dopo l'estrazione: " + ", ".join(mancanti))
        finale = radice / d.cartella
        if finale.exists():  # cartella incompleta di un tentativo precedente
            shutil.rmtree(finale)
        os.replace(estratta, finale)
        return finale
    finally:
        shutil.rmtree(temporanea, ignore_errors=True)


def scarica_modello(definizione: DefinizioneModello, radice: str | Path | None = None, *, url: str | None = None,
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
        raise ErroreScarico(f"Non riesco a creare la cartella dei modelli ({radice.name}).") from None
    parziale = radice / f"{definizione.cartella}.tar.bz2.part"
    _spazio_sufficiente(radice, definizione, parziale.stat().st_size if parziale.exists() else 0)
    _scarica(url or definizione.url, parziale, definizione, avanzamento, annulla, timeout)
    _verifica(parziale, definizione, avanzamento, annulla)
    cartella = _estrai(parziale, radice, definizione, avanzamento, annulla)
    parziale.unlink(missing_ok=True)
    return cartella
