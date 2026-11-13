# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""COPIA IN PYTHON delle regole di importazione dell'app Android, per i test della Fase 6.

Riproduce `BookSharingManager.importBookZip` (C:\\Audislate\\epubaudiocast\\...\\utils\\BookSharingManager.kt) com'è stato letto. NON è
l'app: prova solo che lo zip rispetta le regole che abbiamo letto. Che l'app lo accetti davvero lo prova solo il telefono.
Differenze volute: niente database né file (lavora in memoria) e la durata che l'Android leggerebbe dal file con
MediaMetadataRetriever, quando `durationMs` è 0, qui resta `None`.

Regole copiate:
- tutte le voci si estraggono; un nome che esce dalla cartella (zip slip) è un errore;
- con metadata.json valido: titolo, autore e lingua dai suoi campi (predefiniti «Audiolibro importato», «Autore sconosciuto», «it»),
  i capitoli NELL'ORDINE DELL'ARRAY; un capitolo il cui `audioFile` non esiste nello zip è SALTATO senza avviso; il file di testo
  si usa solo se esiste;
- senza capitoli validi (json assente, illeggibile o vuoto): info.txt per Titolo/Autore/Lingua (anche Title/Author/Language,
  maiuscole e minuscole indifferenti) e i file audio .mp3 .wav .m4a .aac .ogg ordinati per le cifre iniziali (9999 se non ci
  sono) e poi per nome; titolo dal nome del file senza cifre iniziali e con «_» → spazio, «Capitolo N» se vuoto; testo da
  `<nome>.txt` o `chapter_N.txt`;
- nessun capitolo: errore;
- copertina: il primo tra cover.jpg, cover.png, cover.jpeg;
- caratteri del capitolo: la lunghezza (in unità UTF-16) del testo se c'è, altrimenti `characterCount`.
"""
from __future__ import annotations

import json
import re
import zipfile
from dataclasses import dataclass, field

ESTENSIONI_AUDIO = (".mp3", ".wav", ".m4a", ".aac", ".ogg")


class ImportazioneAndroidFallita(Exception):
    pass


@dataclass
class CapitoloAndroid:
    titolo: str
    audio: str
    testo: str | None
    durata_ms: int | None  # None = l'Android la leggerebbe dal file
    caratteri: int


@dataclass
class LibroAndroid:
    titolo: str = "Audiolibro importato"
    autore: str = "Autore sconosciuto"
    lingua: str = "it"
    capitoli: list[CapitoloAndroid] = field(default_factory=list)
    copertina: str | None = None
    id: str | None = None


def _utf16(t: str) -> int:
    return len(t.encode("utf-16-le")) // 2


def _indice(nome: str) -> int:
    m = re.match(r"^(\d+)", nome)
    return int(m.group(1)) if m else 9999


def importa_come_android(percorso_zip) -> LibroAndroid:
    z = zipfile.ZipFile(percorso_zip)
    file = {}
    for v in z.infolist():
        nome = v.filename
        if nome.startswith("/") or ".." in nome.replace("\\", "/").split("/"):
            raise ImportazioneAndroidFallita("percorso voce ZIP non valido")
        if not v.is_dir():
            file[nome] = v
    leggi = lambda n: z.read(file[n])

    libro = LibroAndroid()
    if "metadata.json" in file:
        try:
            j = json.loads(leggi("metadata.json").decode("utf-8"))
            libro.titolo = j.get("title", libro.titolo)
            libro.autore = j.get("author", libro.autore)
            libro.lingua = j.get("language", libro.lingua)
            libro.id = j.get("id")
            capitoli = j.get("chapters")
            if capitoli:
                for i, c in enumerate(capitoli):
                    titolo = c.get("title", f"Capitolo {i + 1}")
                    audio = c.get("audioFile", "")
                    testo = c.get("textFile", "")
                    durata = int(c.get("durationMs", 0))
                    caratteri = int(c.get("characterCount", 0))
                    if audio in file:
                        t = testo if testo and testo in file else None
                        libro.capitoli.append(CapitoloAndroid(titolo, audio, t, durata if durata > 0 else None, caratteri))
        except Exception:  # come l'Android: json illeggibile = si ripiega su info.txt
            libro.capitoli.clear()

    if not libro.capitoli:
        if "info.txt" in file:
            for riga in leggi("info.txt").decode("utf-8").splitlines():
                r = riga.strip()
                basso = r.lower()
                valore = r.split(":", 1)[1].strip() if ":" in r else ""
                if basso.startswith(("titolo:", "title:")) and valore:
                    libro.titolo = valore
                elif basso.startswith(("autore:", "author:")) and valore:
                    libro.autore = valore
                elif basso.startswith(("lingua:", "language:")) and valore:
                    libro.lingua = valore
        audio = sorted((n for n in file if n.lower().endswith(ESTENSIONI_AUDIO)),
                       key=lambda n: (_indice(n.rsplit("/", 1)[-1]), n.rsplit("/", 1)[-1]))
        for idx, n in enumerate(audio):
            base = n.rsplit("/", 1)[-1].rsplit(".", 1)[0]
            titolo = re.sub(r"^[0-9]+[_-]?", "", base).replace("_", " ").strip() or f"Capitolo {idx + 1}"
            vicino = n.rsplit(".", 1)[0] + ".txt"
            testo = vicino if vicino in file else (f"chapter_{idx + 1}.txt" if f"chapter_{idx + 1}.txt" in file else None)
            lunghezza = _utf16(leggi(testo).decode("utf-8")) if testo else 0
            libro.capitoli.append(CapitoloAndroid(titolo, n, testo, None, lunghezza))

    if not libro.capitoli:
        raise ImportazioneAndroidFallita("Nessun capitolo o file audio trovato nell'archivio ZIP.")

    for c in libro.capitoli:
        if c.testo:
            c.caratteri = _utf16(leggi(c.testo).decode("utf-8"))
    libro.copertina = next((n for n in ("cover.jpg", "cover.png", "cover.jpeg") if n in file), None)
    return libro
