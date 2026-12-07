# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 5a: FFmpeg. Trovarlo, controllare che vada bene e, se manca, scaricarlo con controllo SHA-256.

Perché una build precisa: FFmpeg è un programma esterno che lanciamo come processo a parte. Si usa una build LGPL
statica della versione stabile 9.0.2 (BtbN, release con data: il contenuto di una release datata non cambia, diversamente
dall'indirizzo «latest»). Il SHA-256 qui sotto è stato calcolato da noi sull'archivio scaricato e coincide con quello
pubblicato nel `checksums.sha256` della stessa release (stessa fonte: protegge da download corrotti, non da una
fonte compromessa). RISCHIO NOTO: BtbN cancella le release vecchie dopo un certo tempo, quindi l'indirizzo potrebbe
sparire; in quel caso lo scarico dà un errore chiaro e basta indicare un'altra build verificata (o un FFmpeg già presente).

Dove si cerca (nell'ordine): la cartella dati dell'utente (%LOCALAPPDATA%\\Audislate\\strumenti), la cartella `strumenti` accanto
all'app (sviluppo, ignorata da git), poi il PATH. Ogni candidato si controlla: versione, licenza dalla configurazione
(`--enable-nonfree` = rifiutato; `--enable-gpl` = va per provare ma NON si distribuisce), codificatori `aac` e `libopus`,
e una codifica di prova di mezzo secondo di silenzio per ciascuno.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from engines.scarico import FunzioneAnnulla, FunzioneAvanzamento, scarica_archivio
from percorsi import radice_dati

from messaggi import t

from .errori import FfmpegMancante, FfmpegNonAdatto, FfmpegNonParte

RADICE_APP = Path(__file__).resolve().parent.parent
CREATE_NO_WINDOW = 0x08000000
TIMEOUT_S = 60

LGPL, GPL = "lgpl", "gpl"
CODIFICATORI_NECESSARI = ("aac", "libopus")
FILTRI_UTILI = ("loudnorm", "ebur128")  # servono alla normalizzazione (5e): si registra se ci sono, non si pretendono


@dataclass(frozen=True)
class DefinizioneStrumento:
    """Come DefinizioneModello per il codice di scarico (engines.scarico.Archivio), ma per un programma."""
    id: str
    nome: str
    url: str
    sha256_archivio: str  # minuscolo
    byte_archivio: int
    byte_estratti: int  # somma dei file dopo l'estrazione: tetto contro le bombe di decompressione
    cartella: str  # unica cartella radice dell'archivio
    file_attesi: tuple[str, ...]
    formato: str = "zip"
    tipo: str = "strumento"
    note: str = ""


FFMPEG_9_0_2 = DefinizioneStrumento(
    id="ffmpeg_9_0_2_lgpl_win64",
    nome="FFmpeg 9.0.2 (LGPL)",
    url=("https://github.com/BtbN/FFmpeg-Builds/releases/download/autobuild-2026-11-07-12-47/"
         "ffmpeg-n9.0.2-48-gd4070a14ce-win64-lgpl-9.0.zip"),
    sha256_archivio="7a347fb3220968b63fc7e025ed78370588726e0d0bf2bd0445d3f8f2387c36db",
    byte_archivio=168_879_811,
    byte_estratti=411_796_630,
    cartella="ffmpeg-n9.0.2-48-gd4070a14ce-win64-lgpl-9.0",
    file_attesi=("bin/ffmpeg.exe", "bin/ffprobe.exe"),
    note="Build statica LGPL, ramo stabile 9.0, release autobuild-2026-11-07-12-47 di BtbN/FFmpeg-Builds.",
)


@dataclass(frozen=True)
class Ffmpeg:
    ffmpeg: Path
    ffprobe: Path
    versione: str  # per esempio «n9.0.2-48-gd4070a14ce-20261107»
    licenza: str  # LGPL o GPL (nonfree si rifiuta)
    filtri: frozenset[str]  # tra FILTRI_UTILI quelli presenti

    @property
    def distribuibile(self) -> bool:
        """Una build GPL va bene per provare ma non si distribuisce con l'app."""
        return self.licenza == LGPL


def cartella_strumenti() -> Path:
    """<radice dati>\\strumenti: %LOCALAPPDATA%\\Audislate o, in modalità portable, `dati` accanto all'exe."""
    return radice_dati() / "strumenti"


Esecutore = Callable[[list[str], float], tuple[int, str, str]]


def esegui(comando: list[str], timeout: float = TIMEOUT_S) -> tuple[int, str, str]:
    """(codice di uscita, stdout, stderr) senza finestra e con un tempo massimo."""
    try:
        r = subprocess.run(comando, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
                           creationflags=CREATE_NO_WINDOW if sys.platform == "win32" else 0, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        raise FfmpegNonParte(t("audio_ff_non_risponde")) from None
    except OSError as e:
        raise FfmpegNonParte(type(e).__name__) from None
    return r.returncode, r.stdout, r.stderr


# ----------------------------------------------------------------------------------- lettura dell'output di FFmpeg
def leggi_versione(uscita: str) -> str:
    m = re.search(r"^ffmpeg version (\S+)", uscita, re.M)
    if not m:
        raise FfmpegNonAdatto(t("audio_ff_versione"))
    return m.group(1)


def leggi_licenza(uscita: str) -> str:
    """Dalla riga «configuration:». nonfree = rifiutato; gpl = si può provare; altrimenti LGPL."""
    m = re.search(r"^configuration:(.*)$", uscita, re.M)
    if not m:
        raise FfmpegNonAdatto(t("audio_ff_configurazione"))
    flag = set(m.group(1).split())
    if "--enable-nonfree" in flag:
        raise FfmpegNonAdatto(t("audio_ff_nonfree"))
    return GPL if "--enable-gpl" in flag else LGPL


def leggi_nomi(uscita: str) -> set[str]:
    """I nomi nelle liste di `-encoders` e `-filters`: «A....D aac  AAC (Advanced Audio Coding)», «T.C loudnorm …»."""
    return {m.group(1) for m in re.finditer(r"^\s*[A-Z.]{2,8}\s+(\w\S*)\s", uscita, re.M)}  # «=» delle legende non è un nome


# ----------------------------------------------------------------------------------- controllo di un candidato
_verificati: dict[tuple[str, int, int], Ffmpeg] = {}


def verifica_ffmpeg(percorso: str | Path, *, esecutore: Esecutore | None = None) -> Ffmpeg:
    """Controlla che `percorso` (ffmpeg.exe, con ffprobe.exe accanto) vada bene. Errori in audio.errori."""
    p = Path(percorso)
    ffprobe = p.with_name("ffprobe" + p.suffix)
    if not p.is_file() or not ffprobe.is_file():
        raise FfmpegNonAdatto(t("audio_ff_mancano_exe"))
    usa_cache = esecutore is None  # con un esecutore dato (prove) non si usa né si riempie la cache
    esecutore = esecutore or esegui
    chiave = (str(p.resolve()), p.stat().st_mtime_ns, p.stat().st_size)
    if usa_cache and chiave in _verificati:
        return _verificati[chiave]
    base = [str(p), "-hide_banner"]
    codice, uscita, _ = esecutore(base + ["-version"], TIMEOUT_S)
    if codice != 0:
        raise FfmpegNonParte(t("audio_ff_codice", codice=codice))
    versione, licenza = leggi_versione(uscita), leggi_licenza(uscita)
    codice, uscita, _ = esecutore(base + ["-encoders"], TIMEOUT_S)
    codificatori = leggi_nomi(uscita) if codice == 0 else set()
    mancanti = [c for c in CODIFICATORI_NECESSARI if c not in codificatori]
    if mancanti:
        raise FfmpegNonAdatto(t("audio_ff_mancano_codificatori", elenco=", ".join(mancanti)))
    codice, uscita, _ = esecutore(base + ["-filters"], TIMEOUT_S)
    filtri = frozenset(f for f in FILTRI_UTILI if codice == 0 and f in leggi_nomi(uscita))
    for codificatore in CODIFICATORI_NECESSARI:  # una codifica vera, di mezzo secondo di silenzio
        codice, _, _ = esecutore(base + ["-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", "0.5",
                                          "-c:a", codificatore, "-f", "null", "-"], TIMEOUT_S)
        if codice != 0:
            raise FfmpegNonAdatto(t("audio_ff_prova_fallita", codificatore=codificatore))
    trovato = Ffmpeg(p, ffprobe, versione, licenza, filtri)
    if usa_cache:
        _verificati[chiave] = trovato
    return trovato


def _candidati(extra: tuple[Path, ...]) -> list[Path]:
    trovati: list[Path] = []
    for radice in (*extra, cartella_strumenti(), RADICE_APP / "strumenti"):
        if radice.is_dir():
            predefinito = radice / FFMPEG_9_0_2.cartella / "bin" / "ffmpeg.exe"
            altri = sorted(radice.glob("ffmpeg*/bin/ffmpeg.exe"))
            trovati += [c for c in ([predefinito] + altri) if c.is_file() and c not in trovati]
    nel_path = shutil.which("ffmpeg")
    if nel_path and Path(nel_path) not in trovati:
        trovati.append(Path(nel_path))
    return trovati


def trova_ffmpeg(*, extra: tuple[Path, ...] = (), esecutore: Esecutore | None = None) -> Ffmpeg:
    """Il primo FFmpeg che va bene. Se nessuno c'è: FfmpegMancante; se ce ne sono ma nessuno va bene, l'errore del primo."""
    primo_errore: Exception | None = None
    for candidato in _candidati(extra):
        try:
            return verifica_ffmpeg(candidato, esecutore=esecutore)
        except (FfmpegNonAdatto, FfmpegNonParte) as e:
            primo_errore = primo_errore or e
    raise primo_errore or FfmpegMancante()


def scarica_ffmpeg(radice: str | Path | None = None, *, definizione: DefinizioneStrumento = FFMPEG_9_0_2,
                   url: str | None = None, avanzamento: FunzioneAvanzamento | None = None,
                   annulla: FunzioneAnnulla | None = None) -> Ffmpeg:
    """Porta FFmpeg nella cartella degli strumenti (o in `radice`) con controllo SHA-256 e lo verifica."""
    cartella = scarica_archivio(definizione, radice or cartella_strumenti(), url=url, avanzamento=avanzamento, annulla=annulla)
    return verifica_ffmpeg(cartella / "bin" / "ffmpeg.exe")
