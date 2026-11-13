# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 5d: tutto il libro in un solo file M4B con i capitoli (AAC-LC).

`crea_m4b(ffmpeg, capitoli, destinazione, tag, copertina)` unisce i WAV dei capitoli con il demuxer `concat` e li codifica UNA volta
sola: nessun vuoto né scatto tra i capitoli (unendo file AAC già codificati ci sarebbero). I capitoli si scrivono nel file dei
metadati con inizio e fine in millisecondi ricavati dal numero esatto di campioni di ogni WAV (contigui); FFmpeg li scrive nei due
formati standard, Nero (`chpl`) e traccia di capitoli QuickTime (il flusso «data» che compare è questa traccia). Marchio `M4B `,
flag di audiolibro (`media_type=2`), `+faststart` (l'indice in testa al file, a costo di una riscrittura: serve spazio temporaneo
pari a circa il doppio), copertina come immagine allegata.
Dopo la codifica si rilegge tutto (ffprobe: codec, durata, capitoli uno per uno, marchio, tag, copertina byte per byte) e si
decodifica fino in fondo; solo allora rinomina atomica. Misurato: 282 s di audio in circa 3,5 s, capitoli con scarto 0 ms.
Quali capitoli entrano (per esempio «solo se tutti completati») lo decide il chiamante: qui si costruisce da un elenco.
Solo AAC: Opus dentro MP4 è poco supportato dai lettori di audiolibri.
"""
from __future__ import annotations

import json
import os
import shutil
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Sequence

from .codifica import SUFFISSO_TEMPORANEO, InfoWav, Opzioni, _estrai_copertina, _lancia, classifica_errore, leggi_wav
from .copertina import valida_copertina
from .errori import CodificaFallita, CopertinaNonValida, ImpostazioneAudioNonValida, WavNonValido
from .ffmpeg import Ffmpeg, esegui
from .normalizzazione import (MOTIVO_NON_MISURABILE, TOLLERANZA_PICCO_DB, EsitoNormalizzazione, Normalizzazione, catena_applica, controlla_volume,
                              filtro_misura, interpreta_misura, misura_volume, modo_usato)
from .tag import GENERE, escape_ffmetadata, lingua_iso3, pulisci

TOLLERANZA_DURATA_S = 0.1  # sul totale
TOLLERANZA_CAPITOLO_MS = 50
FATTORE_SPAZIO = 2.5  # +faststart riscrive il file: serve circa il doppio, più un margine


@dataclass(frozen=True)
class CapitoloM4b:
    wav: Path
    titolo: str


@dataclass(frozen=True)
class TagLibro:
    titolo: str
    autore: str = ""
    lingua: str = ""
    genere: str = GENERE


@dataclass(frozen=True)
class PuntoCapitolo:
    inizio_ms: int
    fine_ms: int
    titolo: str  # già pulito


@dataclass(frozen=True)
class RisultatoM4b:
    percorso: Path
    capitoli: int
    durata_s: float  # letta con ffprobe
    byte: int
    secondi_lavoro: float
    bitrate_kbps: int
    con_copertina: bool
    normalizzazione: EsitoNormalizzazione | None = None


# ----------------------------------------------------------------------------------- calcoli (senza FFmpeg)
def calcola_capitoli(capitoli: Sequence[CapitoloM4b]) -> tuple[int, list[PuntoCapitolo], float]:
    """(frequenza comune, capitoli con inizio e fine in ms, durata totale in secondi). Tempi dai campioni esatti, contigui."""
    if not capitoli:
        raise ImpostazioneAudioNonValida("Serve almeno un capitolo per fare il M4B.")
    frequenza: int | None = None
    punti: list[PuntoCapitolo] = []
    cumulati = 0
    for n, c in enumerate(capitoli, 1):
        try:
            info: InfoWav = leggi_wav(Path(c.wav))
        except WavNonValido as e:
            raise WavNonValido(f"capitolo {n}, {str(e).split(': ', 1)[-1].rstrip('.')}") from None
        if frequenza is None:
            frequenza = info.frequenza
        elif info.frequenza != frequenza:
            raise WavNonValido(f"i capitoli non hanno tutti la stessa frequenza (il {n} è diverso: servirebbe la stessa voce per tutto il libro)")
        inizio = round(cumulati * 1000 / frequenza)
        cumulati += info.frame
        punti.append(PuntoCapitolo(inizio, round(cumulati * 1000 / frequenza), pulisci(c.titolo) or f"Capitolo {n}"))
    return frequenza, punti, cumulati / frequenza


def elenco_concat(wav: Sequence[Path]) -> str:
    """Il file per il demuxer concat: un `file '...'` per riga, barre normali, apostrofi con l'escape `'\\''`."""
    righe = []
    for p in wav:
        nome = str(Path(p).resolve()).replace("\\", "/").replace("'", "'\\''")
        righe.append(f"file '{nome}'")
    return "\n".join(righe) + "\n"


def scrivi_metadati_m4b(tag: TagLibro, punti: Sequence[PuntoCapitolo]) -> str:
    righe = [";FFMETADATA1"]
    titolo, autore, genere = pulisci(tag.titolo), pulisci(tag.autore), pulisci(tag.genere)
    for chiave, valore in (("title", titolo), ("album", titolo), ("artist", autore), ("album_artist", autore), ("genre", genere)):
        if valore:
            righe.append(f"{chiave}={escape_ffmetadata(valore)}")
    righe.append("media_type=2")  # flag «audiolibro» (atomo stik)
    for p in punti:
        righe += ["[CHAPTER]", "TIMEBASE=1/1000", f"START={p.inizio_ms}", f"END={p.fine_ms}", f"title={escape_ffmetadata(p.titolo)}"]
    return "\n".join(righe) + "\n"


def comando_m4b(ffmpeg: Ffmpeg, lista: Path, metadati: Path, uscita: Path, bitrate_kbps: int, *, copertina: Path | None = None,
                lingua: str = "", progresso: Path | None = None, filtro: str | None = None, frequenza_uscita: int | None = None,
                log: str = "error") -> list[str]:
    ingressi = ["-f", "concat", "-safe", "0", "-i", str(lista), "-f", "ffmetadata", "-i", str(metadati)]
    mappe = ["-map", "0:a:0"]
    if copertina is not None:
        ingressi += ["-i", str(copertina)]
        mappe += ["-map", "2:v:0", "-c:v", "copy", "-disposition:v", "attached_pic"]
    lingua3 = lingua_iso3(lingua)
    comando = [str(ffmpeg.ffmpeg), "-hide_banner", "-nostdin", "-loglevel", log, "-nostats"]
    if progresso is not None:
        comando += ["-progress", str(progresso), "-stats_period", "0.5"]
    comando += ["-y", *ingressi, *mappe, "-map_metadata", "1", "-map_chapters", "1"]
    if filtro:  # normalizzazione: SEMPRE `-ar`, o loudnorm scrive a 192 kHz
        comando += ["-af", filtro, "-ar", str(frequenza_uscita)]
    comando += ["-c:a", "aac", "-b:a", f"{bitrate_kbps}k"]
    if lingua3:
        comando += ["-metadata:s:a:0", f"language={lingua3}"]
    return comando + ["-brand", "M4B ", "-movflags", "+faststart", "-f", "ipod", str(uscita)]


def _frazione_fatta(progresso: Path, durata_s: float) -> float | None:
    """L'ultimo `out_time_us` scritto da FFmpeg diviso la durata, tra 0 e 1."""
    try:
        with open(progresso, "rb") as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - 4096))
            coda = f.read().decode("utf-8", errors="replace")
    except OSError:
        return None
    for riga in reversed(coda.splitlines()):
        if riga.startswith("out_time_us="):
            try:
                return min(1.0, max(0.0, int(riga.split("=", 1)[1]) / 1_000_000 / durata_s))
            except ValueError:
                return None
    return None


# ----------------------------------------------------------------------------------- controllo del risultato
def _controlla_m4b(ffmpeg: Ffmpeg, file: Path, frequenza: int, durata_s: float, punti: Sequence[PuntoCapitolo], tag: TagLibro,
                   copertina: bytes | None, appoggio: Path, timeout_s: float) -> float:
    codice, uscita, _ = esegui([str(ffmpeg.ffprobe), "-v", "error", "-show_format", "-show_streams", "-show_chapters", "-of", "json",
                                str(file)], timeout_s)
    try:
        dati = json.loads(uscita)
        flussi, durata = dati["streams"], float(dati["format"]["duration"])
    except (ValueError, KeyError, TypeError):
        raise CodificaFallita("il file prodotto non è valido") from None
    audio = next((f for f in flussi if f.get("codec_type") == "audio"), None)
    if (codice != 0 or audio is None or audio.get("codec_name") != "aac" or int(audio.get("channels", 0)) != 1
            or int(audio.get("sample_rate", 0)) != frequenza):
        raise CodificaFallita("il file prodotto non è valido")
    if abs(durata - durata_s) > TOLLERANZA_DURATA_S:
        raise CodificaFallita("il file prodotto ha una durata diversa da quella dei capitoli")
    letti = dati.get("chapters", [])
    if len(letti) != len(punti):
        raise CodificaFallita("i capitoli nel file prodotto non sono quelli attesi")
    for c, p in zip(letti, punti):
        try:
            inizio, fine = round(float(c["start_time"]) * 1000), round(float(c["end_time"]) * 1000)
        except (KeyError, ValueError, TypeError):
            raise CodificaFallita("i capitoli nel file prodotto non sono leggibili") from None
        if (abs(inizio - p.inizio_ms) > TOLLERANZA_CAPITOLO_MS or abs(fine - p.fine_ms) > TOLLERANZA_CAPITOLO_MS
                or c.get("tags", {}).get("title") != p.titolo):
            raise CodificaFallita("un capitolo nel file prodotto è fuori posto o ha un titolo diverso")
    tag_formato = {k.lower(): v for k, v in dati["format"].get("tags", {}).items()}
    if tag_formato.get("major_brand", "").strip() != "M4B":
        raise CodificaFallita("il file prodotto non ha il marchio M4B")
    titolo, autore, genere = pulisci(tag.titolo), pulisci(tag.autore), pulisci(tag.genere)
    attesi = {"title": titolo, "album": titolo, "artist": autore, "album_artist": autore, "genre": genere, "media_type": "2"}
    if any(v and tag_formato.get(k) != v for k, v in attesi.items()):
        raise CodificaFallita("i tag nel file prodotto non coincidono con quelli dati")
    lingua = lingua_iso3(tag.lingua)
    if lingua and audio.get("tags", {}).get("language") != lingua:
        raise CodificaFallita("la lingua nel file prodotto non coincide con quella data")
    if copertina is not None:
        if not any(f.get("codec_type") == "video" and f.get("disposition", {}).get("attached_pic") == 1 for f in flussi):
            raise CodificaFallita("la copertina non è nel file prodotto")
        if _estrai_copertina(ffmpeg, file, appoggio, timeout_s) != copertina:
            raise CodificaFallita("la copertina nel file prodotto non coincide con quella data")
    codice, _, errori = esegui([str(ffmpeg.ffmpeg), "-hide_banner", "-nostdin", "-v", "error", "-i", str(file), "-f", "null", "-"], timeout_s)
    if codice != 0 or errori.strip():
        raise CodificaFallita("il file prodotto non si decodifica fino in fondo")
    return durata


# ----------------------------------------------------------------------------------- il M4B
def crea_m4b(ffmpeg: Ffmpeg, capitoli: Sequence[CapitoloM4b], destinazione: str | Path, tag: TagLibro, copertina: str | Path | None = None,
             bitrate_kbps: int | None = None, *, normalizza: Normalizzazione | None = None,
             annulla: Callable[[], bool] | None = None,
             avanzamento: Callable[[float], None] | None = None, timeout_s: float | None = None) -> RisultatoM4b:
    destinazione = Path(destinazione)
    formato, bitrate = Opzioni("m4a", bitrate_kbps).risolvi()  # stessi limiti dell'AAC dei capitoli (32-192 kbps, predefinito 64)
    frequenza, punti, durata_s = calcola_capitoli(capitoli)
    dati_copertina: bytes | None = None
    if copertina is not None:
        copertina = Path(copertina)
        try:
            dati_copertina = copertina.read_bytes()
        except OSError:
            raise CopertinaNonValida("il file della copertina non si legge") from None
        if valida_copertina(dati_copertina).tipo != "jpeg":
            raise CopertinaNonValida("da incorporare serve un JPEG: usa normalizza_copertina")
    if any(Path(c.wav).resolve() == destinazione.resolve() for c in capitoli):
        raise ImpostazioneAudioNonValida("La destinazione non può essere uno dei file di partenza.")
    try:
        destinazione.parent.mkdir(parents=True, exist_ok=True)
        servono = max(int(durata_s * bitrate * 1000 / 8 * FATTORE_SPAZIO), 2_000_000)
        liberi = shutil.disk_usage(destinazione.parent).free
    except OSError:
        raise CodificaFallita("non riesco a usare la cartella di destinazione") from None
    if liberi < servono:
        raise CodificaFallita(f"spazio su disco insufficiente: servono circa {servono // 1_048_576 + 1} MB")
    nome = destinazione.name
    parziale, lista, metadati, progresso, appoggio = (destinazione.with_name(f"{nome}{suffisso}{SUFFISSO_TEMPORANEO}")
                                                      for suffisso in ("", ".lista", ".meta", ".progresso", ".cop"))
    for avanzo in (parziale, lista, metadati, progresso, appoggio):
        avanzo.unlink(missing_ok=True)  # avanzi di un'interruzione brutale
    limite = timeout_s if timeout_s is not None else 30 + durata_s / 5
    inizio = time.perf_counter()
    try:
        lista.write_text(elenco_concat([Path(c.wav) for c in capitoli]), encoding="utf-8", newline="\n")
        metadati.write_text(scrivi_metadati_m4b(tag, punti), encoding="utf-8", newline="\n")
        # con la normalizzazione la misura è il primo 60% del lavoro (corre a circa 60 volte il tempo reale, la codifica a circa 130)
        scala = {"da": 0.0, "per": 1.0}
        ultimo = {"f": -1.0}

        def al_passo() -> None:
            if avanzamento is not None:
                f = _frazione_fatta(progresso, durata_s)
                if f is not None:
                    f = scala["da"] + scala["per"] * f
                    if f > ultimo["f"]:
                        ultimo["f"] = f
                        avanzamento(f)

        filtro, misura, esito = None, None, None
        if normalizza is not None:
            scala.update(da=0.0, per=0.6)
            codice, uscita_misura = _lancia([str(ffmpeg.ffmpeg), "-hide_banner", "-nostdin", "-nostats", "-loglevel", "info", "-progress",
                                             str(progresso), "-stats_period", "0.5", "-f", "concat", "-safe", "0", "-i", str(lista), "-af",
                                             filtro_misura(normalizza), "-f", "null", "-"], limite, annulla, al_passo)
            if codice != 0:
                raise CodificaFallita(classifica_errore(codice, uscita_misura))
            misura = interpreta_misura(uscita_misura)
            if misura is None:
                esito = EsitoNormalizzazione(False, motivo=MOTIVO_NON_MISURABILE)
            else:
                filtro = catena_applica(normalizza, misura, frequenza)
            scala.update(da=0.6 if filtro else 0.0, per=0.4 if filtro else 1.0)
            progresso.unlink(missing_ok=True)
        comando = comando_m4b(ffmpeg, lista, metadati, parziale, bitrate, copertina=copertina, lingua=tag.lingua, progresso=progresso,
                              filtro=filtro, frequenza_uscita=frequenza, log="info" if filtro else "error")
        codice, errore = _lancia(comando, limite, annulla, al_passo)
        if codice != 0:
            raise CodificaFallita(classifica_errore(codice, errore))
        if avanzamento is not None:
            avanzamento(1.0)
        durata = _controlla_m4b(ffmpeg, parziale, frequenza, durata_s, punti, tag, dati_copertina, appoggio, max(limite, 60))
        if filtro is not None:
            try:
                dopo, picco = controlla_volume(misura_volume(ffmpeg, parziale, max(limite, 60)), normalizza)
            except ValueError as e:
                raise CodificaFallita(str(e)) from None
            esito = EsitoNormalizzazione(True, misura.input_i, dopo, modo_usato(errore), picco_dopo_dbtp=picco,
                                         picco_oltre_il_limite=picco > normalizza.picco_dbtp + TOLLERANZA_PICCO_DB)
        byte = parziale.stat().st_size
        os.replace(parziale, destinazione)
    except OSError:
        raise CodificaFallita("non riesco a salvare il file M4B") from None
    finally:
        for avanzo in (parziale, lista, metadati, progresso, appoggio):
            avanzo.unlink(missing_ok=True)
    return RisultatoM4b(destinazione, len(punti), durata, byte, time.perf_counter() - inizio, bitrate, dati_copertina is not None,
                        normalizzazione=esito)
