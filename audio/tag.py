# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 5c: tag dei capitoli (titolo, album, autore, traccia, genere, lingua) per M4A e per Opus.

M4A: i tag si passano a FFmpeg come argomenti `-metadata` (title, album, artist, album_artist, track «n/N», genre) più la lingua
sul flusso audio. Opus: commenti Vorbis (TITLE, ARTIST, ALBUM, ALBUMARTIST, TRACKNUMBER, TRACKTOTAL, GENRE, LANGUAGE) scritti
in un file di metadati con l'escape dei caratteri speciali di FFmpeg, insieme alla copertina (blocco immagine standard).
I valori vengono dal libro: si puliscono (niente caratteri di controllo, spazi compressi, al massimo 200 caratteri) e quelli vuoti
si omettono. «N» è il numero dei capitoli letti, non l'ordine grezzo del libro (che ha buchi).
"""
from __future__ import annotations

import unicodedata
from dataclasses import dataclass

GENERE = "Audiolibro"
MAX_VALORE = 200

# Codici di lingua da due a tre lettere (ISO 639-1 → 639-2/T) per le lingue più probabili in un libro. Gli altri si omettono:
# meglio nessuna lingua che una sbagliata.
LINGUE = {"it": "ita", "en": "eng", "fr": "fra", "de": "deu", "es": "spa", "pt": "por", "ca": "cat", "nl": "nld", "ru": "rus",
          "pl": "pol", "la": "lat", "el": "ell", "ro": "ron", "sv": "swe", "da": "dan", "no": "nor", "fi": "fin", "cs": "ces",
          "hu": "hun", "tr": "tur", "ja": "jpn", "zh": "zho", "ar": "ara", "he": "heb", "uk": "ukr"}
_TRE_LETTERE = set(LINGUE.values())


@dataclass(frozen=True)
class Tag:
    titolo: str  # il titolo del capitolo
    album: str = ""  # il titolo del libro
    autore: str = ""
    traccia: int | None = None  # posto del capitolo tra quelli letti, da 1
    totale: int | None = None  # quanti sono
    lingua: str = ""  # «it», «it-IT», «ita»...
    genere: str = GENERE


def pulisci(valore: str, massimo: int = MAX_VALORE) -> str:
    """Senza caratteri di controllo (a capo compresi), con gli spazi compressi, tagliato a `massimo` caratteri."""
    senza = "".join(" " if unicodedata.category(c) in ("Cc", "Cf", "Zl", "Zp") else c for c in str(valore))
    return " ".join(senza.split())[:massimo].rstrip()


def lingua_iso3(codice: str) -> str:
    """«it» → «ita»; «it-IT» → «ita»; «ITA» → «ita»; sconosciuta → stringa vuota."""
    base = pulisci(codice).lower().replace("_", "-").split("-")[0]
    return LINGUE.get(base, base if base in _TRE_LETTERE else "")


def campi(tag: Tag) -> dict[str, str]:
    """Chiavi nel nome che usa M4A (title, album, artist, album_artist, track, genre), senza i valori vuoti. Se il titolo è
    vuoto ma si conosce il posto, «Capitolo n»."""
    titolo = pulisci(tag.titolo) or (f"Capitolo {tag.traccia}" if tag.traccia else "")
    autore = pulisci(tag.autore)
    traccia = ""
    if tag.traccia and tag.traccia > 0:
        traccia = f"{tag.traccia}/{tag.totale}" if tag.totale and tag.totale >= tag.traccia else str(tag.traccia)
    voci = {"title": titolo, "album": pulisci(tag.album), "artist": autore, "album_artist": autore, "track": traccia,
            "genre": pulisci(tag.genere)}
    return {k: v for k, v in voci.items() if v}


def argomenti_m4a(tag: Tag) -> list[str]:
    """Gli argomenti di FFmpeg: ogni tag è un argomento a sé (nessuna shell di mezzo, quindi nessun problema di virgolette)."""
    argomenti: list[str] = []
    for chiave, valore in campi(tag).items():
        argomenti += ["-metadata", f"{chiave}={valore}"]
    lingua = lingua_iso3(tag.lingua)
    if lingua:
        argomenti += ["-metadata:s:a:0", f"language={lingua}"]
    return argomenti


def _escape(testo: str) -> str:
    """Il formato ffmetadata vuole il backslash davanti a «=», «;», «#», «\\» e all'a capo."""
    return "".join("\\" + c if c in "=;#\\\n" else c for c in testo)


escape_ffmetadata = _escape  # nome pubblico, per chi scrive altri file di metadati (M4B)


def campi_vorbis(tag: Tag) -> dict[str, str]:
    """Gli stessi tag con i nomi standard dei commenti Vorbis/Opus."""
    c = campi(tag)
    voci = {"TITLE": c.get("title", ""), "ARTIST": c.get("artist", ""), "ALBUM": c.get("album", ""),
            "ALBUMARTIST": c.get("album_artist", ""), "GENRE": c.get("genre", ""), "LANGUAGE": lingua_iso3(tag.lingua)}
    if tag.traccia and tag.traccia > 0:
        voci["TRACKNUMBER"] = str(tag.traccia)
        if tag.totale and tag.totale >= tag.traccia:
            voci["TRACKTOTAL"] = str(tag.totale)
    return {k: v for k, v in voci.items() if v}


def testo_ffmetadata(tag: Tag, immagine_base64: str | None = None) -> str:
    """Il file di metadati per FFmpeg (`-f ffmetadata -i file -map_metadata 1`), con l'eventuale copertina come blocco
    immagine standard (METADATA_BLOCK_PICTURE)."""
    righe = [";FFMETADATA1"]
    if immagine_base64:
        righe.append(f"METADATA_BLOCK_PICTURE={_escape(immagine_base64)}")
    righe += [f"{k}={_escape(v)}" for k, v in campi_vorbis(tag).items()]
    return "\n".join(righe) + "\n"
