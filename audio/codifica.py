"""Fase 5b: un capitolo WAV compresso in M4A (AAC-LC) oppure Opus con FFmpeg.

`comprimi_wav(ffmpeg, wav, destinazione, opzioni)` controlla il WAV, lancia FFmpeg (senza finestra, senza input da tastiera,
solo errori) scrivendo in un `.parziale`, controlla il risultato con ffprobe e con una decodifica completa, e solo allora
rinomina: mai un file a metà, e un file già presente non si tocca se qualcosa va storto. Si può annullare (il processo si
termina e il `.parziale` si cancella) e ha un tempo massimo. Gli errori sono in italiano e MAI con l'errore grezzo di
FFmpeg (contiene percorsi e titoli): il motivo lo scriviamo noi.

Misurato in 5b su un WAV di 94 s (24 kHz mono): AAC 64 kbps in 1,2 s (circa 79 volte il tempo reale), 830.759 byte, durata
identica; Opus 32 kbps in 1,0 s, 373.056 byte, 48 kHz (FFmpeg ricampiona) e durata +6,5 ms (ritardo iniziale di Opus).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .errori import CodificaAnnullata, CodificaFallita, ImpostazioneAudioNonValida, WavNonValido
from .ffmpeg import CREATE_NO_WINDOW, Ffmpeg, esegui

SUFFISSO_TEMPORANEO = ".parziale"  # come project.sintesi
TOLLERANZA_DURATA_S = 0.05  # differenza ammessa tra la durata del WAV e quella del file compresso
MARGINE_SPAZIO = 1.2
PASSO_CONTROLLO_S = 0.1
MAX_STDERR = 20_000  # byte dell'errore di FFmpeg che si leggono (servono solo a classificarlo)


@dataclass(frozen=True)
class FormatoAudio:
    nome: str
    estensione: str
    codec: str  # codificatore di FFmpeg
    nome_codec: str  # come lo chiama ffprobe
    contenitore: str  # muxer di FFmpeg (esplicito: il file temporaneo non ha l'estensione giusta)
    predefinito_kbps: int
    minimo_kbps: int
    massimo_kbps: int
    extra: tuple[str, ...] = ()


FORMATI = {
    "m4a": FormatoAudio("m4a", ".m4a", "aac", "aac", "ipod", 64, 32, 192, ("-movflags", "+faststart")),
    "opus": FormatoAudio("opus", ".opus", "libopus", "opus", "opus", 32, 16, 128),
}


@dataclass(frozen=True)
class Opzioni:
    formato: str = "m4a"
    bitrate_kbps: int | None = None  # None = il predefinito del formato (AAC 64, Opus 32)

    def risolvi(self) -> tuple[FormatoAudio, int]:
        if self.formato not in FORMATI:
            raise ImpostazioneAudioNonValida(f"Formato audio sconosciuto: «{self.formato}». Scegli tra {', '.join(FORMATI)}.")
        f = FORMATI[self.formato]
        b = f.predefinito_kbps if self.bitrate_kbps is None else self.bitrate_kbps
        if not isinstance(b, int) or isinstance(b, bool) or not f.minimo_kbps <= b <= f.massimo_kbps:
            raise ImpostazioneAudioNonValida(
                f"Il bitrate per {f.nome} deve essere tra {f.minimo_kbps} e {f.massimo_kbps} kbps.")
        return f, b


@dataclass(frozen=True)
class InfoWav:
    frequenza: int
    frame: int

    @property
    def durata_s(self) -> float:
        return self.frame / self.frequenza


@dataclass(frozen=True)
class RisultatoCodifica:
    percorso: Path
    formato: str
    bitrate_kbps: int
    durata_s: float  # quella del file compresso, letta con ffprobe
    durata_wav_s: float
    byte: int
    secondi_lavoro: float


def leggi_wav(percorso: Path) -> InfoWav:
    """Il WAV dei nostri motori: PCM 16 bit mono con almeno un campione."""
    try:
        with wave.open(str(percorso), "rb") as w:
            canali, larghezza, frequenza, frame, compressione = (w.getnchannels(), w.getsampwidth(), w.getframerate(),
                                                                 w.getnframes(), w.getcomptype())
    except FileNotFoundError:
        raise WavNonValido("il file non si trova") from None
    except (wave.Error, EOFError, OSError):
        raise WavNonValido("non è un WAV leggibile") from None
    if compressione != "NONE" or larghezza != 2:
        raise WavNonValido("deve essere PCM a 16 bit")
    if canali != 1:
        raise WavNonValido("deve essere mono")
    if frequenza <= 0 or frame <= 0:
        raise WavNonValido("non contiene audio")
    return InfoWav(frequenza, frame)


def comando_codifica(ffmpeg: Ffmpeg, wav: Path, uscita: Path, formato: FormatoAudio, bitrate_kbps: int) -> list[str]:
    return [str(ffmpeg.ffmpeg), "-hide_banner", "-nostdin", "-loglevel", "error", "-nostats", "-y", "-i", str(wav),
            "-map", "0:a:0", "-c:a", formato.codec, "-b:a", f"{bitrate_kbps}k", *formato.extra, "-f", formato.contenitore,
            str(uscita)]


def classifica_errore(codice: int, stderr: str) -> str:
    """Un motivo scritto da noi: l'errore di FFmpeg contiene percorsi e titoli e non si mostra mai."""
    t = stderr.lower()
    if "no space left" in t:
        return "lo spazio su disco è esaurito"
    if "permission denied" in t or "access is denied" in t:
        return "non riesco a scrivere il file di destinazione"
    if "invalid data found" in t or "could not find codec parameters" in t:
        return "il file WAV non è valido"
    if "no such file or directory" in t:
        return "un file necessario non si trova"
    return f"FFmpeg ha dato errore (codice {codice})"


def _lancia(comando: list[str], timeout_s: float, annulla: Callable[[], bool] | None) -> tuple[int, str]:
    """Esegue il comando fermandosi se arriva l'annullamento o scade il tempo. Restituisce (codice, errore di FFmpeg)."""
    with tempfile.TemporaryFile() as err:
        processo = subprocess.Popen(comando, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=err,
                                    creationflags=CREATE_NO_WINDOW if sys.platform == "win32" else 0)
        try:
            inizio = time.monotonic()
            while processo.poll() is None:
                if annulla is not None and annulla():
                    raise CodificaAnnullata()
                if time.monotonic() - inizio > timeout_s:
                    raise CodificaFallita("FFmpeg è troppo lento")
                time.sleep(PASSO_CONTROLLO_S)
        finally:
            if processo.poll() is None:
                processo.kill()
                processo.wait(timeout=10)
        err.seek(0)
        return processo.returncode, err.read(MAX_STDERR).decode("utf-8", errors="replace")


def _controlla_risultato(ffmpeg: Ffmpeg, file: Path, formato: FormatoAudio, wav: InfoWav, timeout_s: float) -> float:
    """ffprobe (codec, canali, durata) e decodifica completa senza errori. Restituisce la durata del file compresso."""
    codice, uscita, _ = esegui([str(ffmpeg.ffprobe), "-v", "error", "-select_streams", "a:0", "-show_entries",
                                "stream=codec_name,sample_rate,channels:format=duration", "-of", "json", str(file)], timeout_s)
    try:
        dati = json.loads(uscita)
        flusso, durata = dati["streams"][0], float(dati["format"]["duration"])
    except (ValueError, KeyError, IndexError, TypeError):
        raise CodificaFallita("il file prodotto non è valido") from None
    if codice != 0 or flusso.get("codec_name") != formato.nome_codec or int(flusso.get("channels", 0)) != 1:
        raise CodificaFallita("il file prodotto non è valido")
    if formato.nome == "m4a" and int(flusso.get("sample_rate", 0)) != wav.frequenza:
        raise CodificaFallita("il file prodotto ha una frequenza diversa da quella attesa")
    if abs(durata - wav.durata_s) > TOLLERANZA_DURATA_S:
        raise CodificaFallita("il file prodotto ha una durata diversa da quella del capitolo")
    codice, _, errori = esegui([str(ffmpeg.ffmpeg), "-hide_banner", "-nostdin", "-v", "error", "-i", str(file), "-f", "null", "-"],
                               timeout_s)
    if codice != 0 or errori.strip():
        raise CodificaFallita("il file prodotto non si decodifica fino in fondo")
    return durata


def comprimi_wav(ffmpeg: Ffmpeg, wav: str | Path, destinazione: str | Path, opzioni: Opzioni | None = None, *,
                 annulla: Callable[[], bool] | None = None, timeout_s: float | None = None) -> RisultatoCodifica:
    """Comprime `wav` in `destinazione` (l'estensione giusta la mette il chiamante: `.m4a` o `.opus`)."""
    wav, destinazione = Path(wav), Path(destinazione)
    formato, bitrate = (opzioni or Opzioni()).risolvi()
    info = leggi_wav(wav)
    if wav.resolve() == destinazione.resolve():
        raise ImpostazioneAudioNonValida("La destinazione non può essere il file di partenza.")
    try:
        destinazione.parent.mkdir(parents=True, exist_ok=True)
        servono = max(int(info.durata_s * bitrate * 1000 / 8 * MARGINE_SPAZIO), 1_000_000)
        liberi = shutil.disk_usage(destinazione.parent).free
    except OSError:
        raise CodificaFallita("non riesco a usare la cartella di destinazione") from None
    if liberi < servono:
        raise CodificaFallita(f"spazio su disco insufficiente: servono circa {servono // 1_048_576 + 1} MB")
    parziale = destinazione.with_name(destinazione.name + SUFFISSO_TEMPORANEO)
    parziale.unlink(missing_ok=True)  # avanzo di un'interruzione brutale
    limite = timeout_s if timeout_s is not None else 30 + info.durata_s / 5
    inizio = time.perf_counter()
    try:
        codice, errore = _lancia(comando_codifica(ffmpeg, wav, parziale, formato, bitrate), limite, annulla)
        if codice != 0:
            raise CodificaFallita(classifica_errore(codice, errore))
        durata = _controlla_risultato(ffmpeg, parziale, formato, info, max(limite, 30))
        byte = parziale.stat().st_size
        os.replace(parziale, destinazione)
    except OSError:
        raise CodificaFallita("non riesco a salvare il file compresso") from None
    finally:
        parziale.unlink(missing_ok=True)
    return RisultatoCodifica(destinazione, formato.nome, bitrate, durata, info.durata_s, byte, time.perf_counter() - inizio)
