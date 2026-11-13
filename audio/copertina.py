# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 5c: la copertina del libro. Controllo, riduzione a un JPEG piccolo e blocco immagine per Opus.

La copertina arriva da un EPUB (file non fidato). Prima di ogni altra cosa si controlla con codice nostro, senza decodificarla:
firma (solo JPEG e PNG), dimensione massima, dimensioni lette dall'intestazione, file non troncato. Poi, UNA volta per libro,
FFmpeg (processo a parte) la riduce a un JPEG standard di al massimo 800 px: tutti i capitoli la incorporano senza ricodificare
(misurato: 2000×3000 da 370 KB → 800 px in 26 KB; incorporata in 90 capitoli sono circa 2,3 MB invece di circa 33 MB).
La decodifica dell'immagine non fidata resta quindi in un solo punto: quella riduzione.
"""
from __future__ import annotations

import base64
import os
import struct
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .errori import CopertinaNonValida
from .ffmpeg import CREATE_NO_WINDOW, Ffmpeg

MAX_BYTE = 10 * 1024 * 1024
MAX_LATO = 10_000  # pixel, per lato
MAX_AREA = 50_000_000  # pixel
LATO_RIDOTTO = 800
QUALITA_JPEG = 4  # scala di FFmpeg: da 2 (migliore) a 31; 4 dà circa 26 KB per 800×533
TIMEOUT_S = 60
_FIRMA_PNG = b"\x89PNG\r\n\x1a\n"
_SOF = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}
_FINE_PNG = bytes.fromhex("0000000049454e44ae426082")


@dataclass(frozen=True)
class InfoCopertina:
    tipo: str  # «jpeg» o «png»
    larghezza: int
    altezza: int

    @property
    def mime(self) -> str:
        return "image/jpeg" if self.tipo == "jpeg" else "image/png"

    @property
    def estensione(self) -> str:
        return ".jpg" if self.tipo == "jpeg" else ".png"


def _dimensioni_jpeg(d: bytes) -> tuple[int, int]:
    i = 2
    while i + 4 <= len(d):
        if d[i] != 0xFF:
            raise CopertinaNonValida("il JPEG è danneggiato")
        marcatore = d[i + 1]
        if marcatore == 0xFF:  # riempimento
            i += 1
            continue
        if marcatore in (0xD8, 0x01) or 0xD0 <= marcatore <= 0xD7:  # senza lunghezza
            i += 2
            continue
        lunghezza = struct.unpack(">H", d[i + 2:i + 4])[0]
        if marcatore in _SOF:
            if i + 9 > len(d):
                break
            altezza, larghezza = struct.unpack(">HH", d[i + 5:i + 9])
            return larghezza, altezza
        if marcatore == 0xDA:  # dati dell'immagine: le dimensioni dovevano essere già comparse
            break
        i += 2 + lunghezza
    raise CopertinaNonValida("non trovo le dimensioni del JPEG")


def valida_copertina(dati: bytes) -> InfoCopertina:
    """Solo JPEG e PNG interi, di dimensioni ragionevoli. Non decodifica l'immagine."""
    if not isinstance(dati, (bytes, bytearray)) or not dati:
        raise CopertinaNonValida("la copertina è vuota")
    if len(dati) > MAX_BYTE:
        raise CopertinaNonValida("la copertina è troppo grande (oltre 10 MB)")
    if dati[:3] == b"\xff\xd8\xff":
        tipo = "jpeg"
        larghezza, altezza = _dimensioni_jpeg(bytes(dati))
        fine = dati.rfind(b"\xff\xd9")  # marcatore di fine immagine: deve esserci, in coda (qualche byte di coda si tollera)
        if fine == -1 or fine < len(dati) - 64:
            raise CopertinaNonValida("il JPEG è troncato")
    elif dati[:8] == _FIRMA_PNG:
        tipo = "png"
        if len(dati) < 33 or dati[12:16] != b"IHDR":
            raise CopertinaNonValida("il PNG è danneggiato")
        larghezza, altezza = struct.unpack(">II", dati[16:24])
        if not dati.endswith(_FINE_PNG):
            raise CopertinaNonValida("il PNG è troncato")
    else:
        raise CopertinaNonValida("la copertina deve essere un'immagine JPEG o PNG")
    if not (1 <= larghezza <= MAX_LATO and 1 <= altezza <= MAX_LATO) or larghezza * altezza > MAX_AREA:
        raise CopertinaNonValida("le dimensioni della copertina non sono ragionevoli")
    return InfoCopertina(tipo, larghezza, altezza)


def normalizza_copertina(ffmpeg: Ffmpeg, dati: bytes, destinazione: str | Path, *, lato_max: int = LATO_RIDOTTO,
                         qualita: int = QUALITA_JPEG, timeout_s: float = TIMEOUT_S, quadrata: bool = True) -> InfoCopertina:
    """Scrive in `destinazione` un JPEG standard (4:2:0) di al massimo `lato_max` px per lato. Con `quadrata` (predefinito)
    l'immagine intera è centrata su un quadrato nero (lato = il maggiore dei due): nella cornice quadrata dell'app Android
    (ContentScale.Crop) così non si taglia niente. Se `destinazione` esiste già non si tocca in caso di errore. Restituisce le
    informazioni del file prodotto."""
    sorgente = valida_copertina(dati)
    destinazione = Path(destinazione)
    ingresso = destinazione.with_name(destinazione.name + ".in" + sorgente.estensione + ".parziale")
    uscita = destinazione.with_name(destinazione.name + ".parziale")
    try:
        destinazione.parent.mkdir(parents=True, exist_ok=True)
        ingresso.write_bytes(dati)
        filtro = (f"scale='min({lato_max},iw)':'min({lato_max},ih)':force_original_aspect_ratio=decrease")
        if quadrata:
            filtro += ",pad=w='max(iw,ih)':h='max(iw,ih)':x='(ow-iw)/2':y='(oh-ih)/2':color=black"
        filtro += ",format=yuvj420p"
        comando = [str(ffmpeg.ffmpeg), "-hide_banner", "-nostdin", "-loglevel", "error", "-nostats", "-y", "-i", str(ingresso),
                   "-vf", filtro, "-frames:v", "1", "-c:v", "mjpeg", "-q:v", str(qualita), "-f", "mjpeg", str(uscita)]
        with tempfile.TemporaryFile() as err:
            try:
                r = subprocess.run(comando, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=err, timeout=timeout_s,
                                   creationflags=CREATE_NO_WINDOW if sys.platform == "win32" else 0)
            except subprocess.TimeoutExpired:
                raise CopertinaNonValida("la riduzione della copertina è troppo lenta") from None
        if r.returncode != 0 or not uscita.is_file():
            raise CopertinaNonValida("non riesco a ridurre la copertina")
        info = valida_copertina(uscita.read_bytes())
        if info.tipo != "jpeg" or max(info.larghezza, info.altezza) > lato_max:
            raise CopertinaNonValida("la copertina ridotta non è valida")
        os.replace(uscita, destinazione)
        return info
    except OSError:
        raise CopertinaNonValida("non riesco a salvare la copertina") from None
    finally:
        ingresso.unlink(missing_ok=True)
        uscita.unlink(missing_ok=True)


def blocco_immagine_base64(dati: bytes, info: InfoCopertina) -> str:
    """Il blocco «picture» di FLAC/Vorbis (tipo 3, copertina anteriore), in base64, per METADATA_BLOCK_PICTURE di Opus."""
    mime = info.mime.encode("ascii")
    blocco = (struct.pack(">I", 3) + struct.pack(">I", len(mime)) + mime + struct.pack(">I", 0)
              + struct.pack(">IIII", info.larghezza, info.altezza, 24, 0) + struct.pack(">I", len(dati)) + dati)
    return base64.b64encode(blocco).decode("ascii")
