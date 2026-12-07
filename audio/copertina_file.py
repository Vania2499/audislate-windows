# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase W3a: sostituire la copertina dentro un file già compresso (M4A, M4B, Opus) SENZA ricodificare l'audio.

`riscrivi_copertina(ffmpeg, file, copertina, formato, tag=...)` copia i pacchetti audio com'erano (`-c copy`), mette il nuovo
JPEG come `attached_pic` (M4A/M4B) o come blocco immagine (Opus) e tiene tag, lingua e capitoli. Scrive in un `.parziale` e
prima di sostituire l'originale controlla: audio identico (impronta MD5 dei pacchetti), durata uguale, decodifica completa, copertina
identica a quella data, tag e capitoli rimasti. Se qualcosa non torna il file di prima resta com'era. Gli errori sono in italiano e
mai con l'errore grezzo di FFmpeg (contiene percorsi e titoli).

Per l'Opus i tag vanno ridati (`tag`): si riscrivono con la copertina nello stesso file di metadati della codifica.
"""
from __future__ import annotations

import json
import os
import shutil
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from messaggi import t

from .codifica import (FORMATI, SUFFISSO_TEMPORANEO, _controlla_tag_e_copertina, _estrai_copertina, _lancia, classifica_errore)
from .copertina import blocco_immagine_base64, valida_copertina
from .errori import CodificaFallita, CopertinaNonValida, ImpostazioneAudioNonValida
from .ffmpeg import Ffmpeg, esegui
from .tag import Tag, testo_ffmetadata

FORMATI_RISCRIVIBILI = ("m4a", "m4b", "opus")
TOLLERANZA_DURATA_S = 0.01  # senza ricodifica la durata non deve cambiare


@dataclass(frozen=True)
class RisultatoCopertina:
    percorso: Path
    byte: int
    secondi_lavoro: float


def _impronta_audio(ffmpeg: Ffmpeg, file: Path, timeout_s: float) -> str:
    """MD5 dei pacchetti audio così come sono nel file (nessuna decodifica): uguale prima e dopo = audio non toccato."""
    codice, uscita, _ = esegui([str(ffmpeg.ffmpeg), "-hide_banner", "-nostdin", "-loglevel", "error", "-i", str(file), "-map", "0:a:0",
                                "-c", "copy", "-f", "md5", "-"], timeout_s)
    if codice != 0 or not uscita.strip().startswith("MD5="):
        raise CodificaFallita(t("audio_cf_audio"))
    return uscita.strip()


def _sonda(ffmpeg: Ffmpeg, file: Path, timeout_s: float) -> dict:
    codice, uscita, _ = esegui([str(ffmpeg.ffprobe), "-v", "error", "-show_format", "-show_streams", "-show_chapters", "-of", "json",
                                str(file)], timeout_s)
    try:
        dati = json.loads(uscita)
        dati["streams"], dati["format"]
    except (ValueError, KeyError, TypeError):
        raise CodificaFallita(t("audio_cf_file")) from None
    if codice != 0:
        raise CodificaFallita(t("audio_cf_file"))
    return dati


def _durata(dati: dict) -> float:
    try:
        return float(dati["format"]["duration"])
    except (KeyError, ValueError, TypeError):
        raise CodificaFallita(t("audio_cf_durata")) from None


def _tag_audio(dati: dict) -> dict[str, str]:
    audio = next((f for f in dati["streams"] if f.get("codec_type") == "audio"), {})
    return {k.lower(): v for k, v in {**dati["format"].get("tags", {}), **audio.get("tags", {})}.items()}


def _capitoli(dati: dict) -> list[tuple[str, str, str]]:
    return [(c.get("start_time", ""), c.get("end_time", ""), (c.get("tags") or {}).get("title", "")) for c in dati.get("chapters", [])]


def comando_riscrittura(ffmpeg: Ffmpeg, file: Path, copertina: Path, uscita: Path, formato: str, *, metadati: Path | None = None) -> list[str]:
    """M4A/M4B: il file e il JPEG come ingressi, solo l'audio del primo (via la vecchia copertina), tag e capitoli copiati dal
    primo. Opus: i tag e la copertina vengono dal file di metadati (ingresso 1), come nella codifica."""
    base = [str(ffmpeg.ffmpeg), "-hide_banner", "-nostdin", "-loglevel", "error", "-nostats", "-y", "-i", str(file)]
    if formato == "opus":
        if metadati is None:
            raise ImpostazioneAudioNonValida(t("audio_opus_servono_tag"))
        return [*base, "-f", "ffmetadata", "-i", str(metadati), "-map", "0:a:0", "-map_metadata", "1", "-map_chapters", "-1",
                "-c", "copy", "-f", FORMATI["opus"].contenitore, str(uscita)]
    comando = [*base, "-i", str(copertina), "-map", "0:a:0", "-map", "1:v:0", "-map_metadata", "0", "-map_chapters", "0",
               "-c", "copy", "-disposition:v:0", "attached_pic"]
    if formato == "m4b":
        comando += ["-brand", "M4B "]
    return [*comando, "-movflags", "+faststart", "-f", FORMATI["m4a"].contenitore, str(uscita)]


def riscrivi_copertina(ffmpeg: Ffmpeg, file: str | Path, copertina: str | Path, formato: str, *, tag: Tag | None = None,
                       annulla: Callable[[], bool] | None = None, timeout_s: float | None = None) -> RisultatoCopertina:
    """Sostituisce la copertina di `file` con `copertina` (un JPEG, come quello di `normalizza_copertina`).
    `formato`: «m4a», «m4b» o «opus». Per «opus» `tag` è obbligatorio (si riscrivono con la copertina).
    Errori: CopertinaNonValida, CodificaFallita, CodificaAnnullata, ImpostazioneAudioNonValida; il file non cambia se falliscono."""
    file, copertina = Path(file), Path(copertina)
    if formato not in FORMATI_RISCRIVIBILI:
        raise ImpostazioneAudioNonValida(t("audio_formato_non_adatto", formato=formato, elenco=", ".join(FORMATI_RISCRIVIBILI)))
    if formato == "opus" and tag is None:
        raise ImpostazioneAudioNonValida(t("audio_opus_servono_tag"))
    try:
        dati_copertina = copertina.read_bytes()
    except OSError:
        raise CopertinaNonValida(t("audio_copertina_non_si_legge")) from None
    info = valida_copertina(dati_copertina)
    if info.tipo != "jpeg":
        raise CopertinaNonValida(t("audio_copertina_non_jpeg"))
    if not file.is_file():
        raise CodificaFallita(t("audio_cf_non_trovato"))

    try:
        dimensione = file.stat().st_size
        liberi = shutil.disk_usage(file.parent).free
    except OSError:
        raise CodificaFallita(t("audio_cf_cartella")) from None
    servono = int((dimensione + len(dati_copertina)) * 1.2) + 1_000_000
    if liberi < servono:
        raise CodificaFallita(t("audio_spazio_insufficiente", mb=servono // 1_048_576 + 1))

    parziale = file.with_name(file.name + SUFFISSO_TEMPORANEO)
    metadati = file.with_name(file.name + ".meta" + SUFFISSO_TEMPORANEO)
    appoggio = file.with_name(file.name + ".cop" + SUFFISSO_TEMPORANEO)
    parziale.unlink(missing_ok=True)  # avanzo di un'interruzione brutale
    limite = timeout_s if timeout_s is not None else 60 + dimensione / 2_000_000
    inizio = time.perf_counter()
    try:
        prima = _sonda(ffmpeg, file, limite)
        impronta_prima = _impronta_audio(ffmpeg, file, limite)
        if formato == "opus":
            metadati.write_text(testo_ffmetadata(tag, blocco_immagine_base64(dati_copertina, info)), encoding="utf-8", newline="\n")
        codice, errore = _lancia(comando_riscrittura(ffmpeg, file, copertina, parziale, formato, metadati=metadati), limite, annulla)
        if codice != 0:
            raise CodificaFallita(classifica_errore(codice, errore))

        dopo = _sonda(ffmpeg, parziale, limite)
        if abs(_durata(dopo) - _durata(prima)) > TOLLERANZA_DURATA_S:
            raise CodificaFallita(t("audio_cf_durata_diversa"))
        if _impronta_audio(ffmpeg, parziale, limite) != impronta_prima:
            raise CodificaFallita(t("audio_cf_audio_diverso"))
        codice, _, errori = esegui([str(ffmpeg.ffmpeg), "-hide_banner", "-nostdin", "-v", "error", "-i", str(parziale), "-f", "null", "-"],
                                   limite)
        if codice != 0 or errori.strip():
            raise CodificaFallita(t("audio_out_non_decodifica"))
        if formato == "opus":
            _controlla_tag_e_copertina(ffmpeg, parziale, FORMATI["opus"], tag, dati_copertina, appoggio, limite)
        else:
            _controlla_tag_e_copertina(ffmpeg, parziale, FORMATI["m4a"], None, dati_copertina, appoggio, limite)
            if _tag_audio(dopo) != _tag_audio(prima):
                raise CodificaFallita(t("audio_cf_tag_diversi"))
            if _capitoli(dopo) != _capitoli(prima):
                raise CodificaFallita(t("audio_cf_capitoli_diversi"))
        byte = parziale.stat().st_size
        os.replace(parziale, file)
    except OSError:
        raise CodificaFallita(t("audio_salvataggio")) from None
    finally:
        for avanzo in (parziale, metadati, appoggio):
            avanzo.unlink(missing_ok=True)
    return RisultatoCopertina(file, byte, time.perf_counter() - inizio)
