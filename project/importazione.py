# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 6c-1: lettura e validazione di una sorgente da importare come libro «solo audio». Non scrive nulla nei progetti.

La sorgente è uno zip, una cartella o uno o più file audio sciolti. Le regole sono quelle dell'importatore dell'app Android
(BookSharingManager.importBookZip, copiate in tests/android_importer.py): con `metadata.json` valido i capitoli sono quelli del
suo array, nell'ordine dell'array; senza, si legge `info.txt` e si prendono i file audio ordinati per le cifre iniziali e poi per
nome. Copertina: la prima tra cover.jpg, cover.png, cover.jpeg, riconosciuta dal contenuto (la `cover.jpg` dell'Android è un PNG).

Differenze volute rispetto all'Android, che salta o ignora in silenzio:
- un capitolo di `metadata.json` il cui file audio manca = ERRORE, e niente si importa;
- formati audio solo quelli dell'Android (.mp3 .wav .m4a .aac .ogg); .opus e .m4b sono rifiutati con un messaggio chiaro, e un
  file di quei tipi trovato nella ricerca per nome è un errore, mai ignorato; nei file sciolti, un file di altro tipo è un errore;
- due capitoli che puntano allo stesso file audio = errore (l'Android li accetta);
- `metadata.json` illeggibile o senza capitoli: si ripiega sui nomi dei file COME l'Android, ma con un avviso;
- un file di testo indicato e mancante: il capitolo si importa senza testo, con un avviso;
- titolo predefinito: il nome della cartella (o dello zip, o della cartella madre dei file sciolti) invece di «Audiolibro importato».

Sicurezza: percorsi che escono dalla cartella (zip slip), assoluti, con «\\», «:» o caratteri di controllo; zip cifrati o con
compressione insolita; nomi che differiscono solo per le maiuscole (collidono su Windows); troppe voci; dimensione totale oltre
il tetto; i link simbolici di una cartella si ignorano. Le dimensioni dichiarate da uno zip possono mentire: ogni lettura in
memoria è limitata, e chi copia (6c-2) deve contare i byte davvero letti.

La durata (`durata_ms`) è quella di `metadata.json` se positiva, altrimenti `None`: la leggerà FFprobe dal file copiato (6c-2).
I messaggi sono in italiano e non contengono testo del libro né percorsi.
"""
from __future__ import annotations

import json
import os
import re
import stat
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import BinaryIO, Callable, Sequence

from audio.copertina import valida_copertina
from audio.errori import CopertinaNonValida
from audio.ffmpeg import Ffmpeg, esegui

from messaggi import t

from .errori import ImportazioneAnnullata, ImportazioneNonValida

ESTENSIONI_AUDIO = (".mp3", ".wav", ".m4a", ".aac", ".ogg")
ESTENSIONI_RIFIUTATE = (".opus", ".m4b")
NOMI_COPERTINA = ("cover.jpg", "cover.png", "cover.jpeg")
TITOLO_PREDEFINITO = "Audiolibro importato"
AUTORE_PREDEFINITO = "Autore sconosciuto"
LINGUA_PREDEFINITA = "it"
MAX_TITOLO = 500
MAX_VOCI = 10_000
MAX_BYTE_TOTALI = 4 * 1024 ** 3
MAX_BYTE_JSON = 5 * 1024 ** 2
MAX_BYTE_TESTO = 5 * 1024 ** 2
MAX_BYTE_INFO = 1024 ** 2
MAX_BYTE_COPERTINA = 10 * 1024 ** 2
_COMPRESSIONI = (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)


@dataclass(frozen=True)
class CapitoloDaImportare:
    titolo: str
    file_audio: str  # nome nella sorgente
    estensione: str  # minuscola, col punto
    byte: int  # dichiarati dalla sorgente
    durata_ms: int | None  # None = da leggere dal file
    testo: str | None
    caratteri: int  # unità UTF-16, come Kotlin


class Sorgente:
    """Accesso ai file della sorgente per nome (zip, cartella o file sciolti). Va chiusa."""

    def __init__(self, voci: dict[str, int], aprire, chiudere=None):
        self._voci = voci
        self._aprire = aprire
        self._chiudere = chiudere

    @property
    def nomi(self) -> list[str]:
        return list(self._voci)

    def dimensione(self, nome: str) -> int:
        return self._voci[nome]

    def apri(self, nome: str) -> BinaryIO:
        try:
            return self._aprire(nome)
        except (OSError, ValueError, KeyError, zipfile.BadZipFile, RuntimeError, NotImplementedError):
            raise ImportazioneNonValida(t("imp_file_illeggibile")) from None

    def leggi(self, nome: str, massimo: int) -> bytes:
        """I byte del file; oltre `massimo` (anche se la sorgente ne dichiara meno) è un errore."""
        with self.apri(nome) as f:
            try:
                dati = f.read(massimo + 1)
            except (OSError, zipfile.BadZipFile, RuntimeError, NotImplementedError, EOFError):
                raise ImportazioneNonValida(t("imp_file_illeggibile")) from None
        if len(dati) > massimo:
            raise ImportazioneNonValida(t("imp_file_troppo_grande"))
        return dati

    def chiudi(self) -> None:
        if self._chiudere:
            self._chiudere()
            self._chiudere = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.chiudi()


@dataclass
class LibroDaImportare:
    titolo: str
    autore: str
    lingua: str
    id_condivisione: str | None
    capitoli: list[CapitoloDaImportare]
    sorgente: Sorgente
    copertina: bytes | None = None
    tipo_copertina: str | None = None  # "jpeg" | "png"
    avvisi: list[str] = field(default_factory=list)

    def chiudi(self) -> None:
        self.sorgente.chiudi()


# ------------------------------------------------------------------------------------------------ sorgenti

def _utf16(testo: str) -> int:
    return len(testo.encode("utf-16-le", errors="surrogatepass")) // 2


def _nome_valido(nome: str) -> bool:
    if not nome or nome.startswith("/") or "\\" in nome or ":" in nome or any(ord(c) < 32 for c in nome):
        return False
    return ".." not in nome.split("/")


def _controlla_voci(nomi: list[str], byte_dichiarati: int) -> None:
    if len(nomi) > MAX_VOCI:
        raise ImportazioneNonValida(t("imp_troppi_file"))
    visti: set[str] = set()
    for n in nomi:
        if not _nome_valido(n):
            raise ImportazioneNonValida(t("imp_percorso_non_valido"))
        k = n.lower()
        if k in visti:
            raise ImportazioneNonValida(t("imp_nomi_doppi"))
        visti.add(k)
    if byte_dichiarati > MAX_BYTE_TOTALI:
        raise ImportazioneNonValida(t("imp_troppo_grande"))


def _da_zip(percorso: Path) -> tuple[Sorgente, str]:
    try:
        z = zipfile.ZipFile(percorso)
    except (zipfile.BadZipFile, OSError):
        raise ImportazioneNonValida(t("imp_zip_illeggibile")) from None
    try:
        voci: dict[str, zipfile.ZipInfo] = {}
        for v in z.infolist():
            if v.is_dir():
                continue
            if v.flag_bits & 0x1:
                raise ImportazioneNonValida(t("imp_zip_password"))
            if v.compress_type not in _COMPRESSIONI:
                raise ImportazioneNonValida(t("imp_zip_compressione"))
            voci[v.filename] = v
        _controlla_voci(list(voci), sum(v.file_size for v in voci.values()))
    except BaseException:
        z.close()
        raise
    return Sorgente({n: v.file_size for n, v in voci.items()}, lambda n: z.open(voci[n]), z.close), percorso.stem


def _da_cartella(percorso: Path) -> tuple[Sorgente, str]:
    voci: dict[str, Path] = {}
    try:
        for radice, cartelle, files in os.walk(percorso, followlinks=False):
            cartelle[:] = [c for c in cartelle if not (Path(radice) / c).is_symlink()]
            for f in files:
                p = Path(radice) / f
                if p.is_symlink():
                    continue
                voci[p.relative_to(percorso).as_posix()] = p
                if len(voci) > MAX_VOCI:
                    raise ImportazioneNonValida(t("imp_troppi_file"))
        dimensioni = {n: p.stat().st_size for n, p in voci.items()}
    except OSError:
        raise ImportazioneNonValida(t("imp_cartella_illeggibile")) from None
    _controlla_voci(list(voci), sum(dimensioni.values()))
    return Sorgente(dimensioni, lambda n: open(voci[n], "rb")), percorso.name


def _da_file(percorsi: list[Path]) -> tuple[Sorgente, str]:
    voci: dict[str, Path] = {}
    for p in percorsi:
        ext = p.suffix.lower()
        if ext in ESTENSIONI_RIFIUTATE:
            raise ImportazioneNonValida(_messaggio_rifiutato(ext))
        if ext not in ESTENSIONI_AUDIO:
            raise ImportazioneNonValida(t("imp_formato_non_supportato", ext=ext or t("imp_del_file"), elenco=_elenco_formati()))
        if not p.is_file() or p.is_symlink():
            raise ImportazioneNonValida(t("imp_file_inesistente"))
        if p.name in voci:
            raise ImportazioneNonValida(t("imp_file_nomi_uguali"))
        voci[p.name] = p
    try:
        dimensioni = {n: p.stat().st_size for n, p in voci.items()}
    except OSError:
        raise ImportazioneNonValida(t("imp_file_non_leggibile")) from None
    _controlla_voci(list(voci), sum(dimensioni.values()))
    madri = {p.parent for p in percorsi}
    return Sorgente(dimensioni, lambda n: open(voci[n], "rb")), (next(iter(madri)).name if len(madri) == 1 else "")


def _elenco_formati() -> str:
    return " ".join(ESTENSIONI_AUDIO)


def _messaggio_rifiutato(ext: str) -> str:
    return t("imp_formato_android", ext=ext, elenco=_elenco_formati())


# ------------------------------------------------------------------------------------------------ regole Android

def _indice(nome: str) -> int:
    m = re.match(r"^(\d+)", nome)
    return int(m.group(1)) if m else 9999


def _pulito(valore, massimo: int = MAX_TITOLO) -> str | None:
    """Stringa da un campo di testo: spazi tolti, troncata; vuota = None. Non stringa = ValueError."""
    if valore is None:
        return None
    if not isinstance(valore, str):
        raise ValueError("campo non testuale")
    valore = "".join(c for c in valore if c >= " " and c != "\x7f").strip()
    return valore[:massimo] or None


def _elenco(numeri: list[int]) -> str:
    return ", ".join(str(n) for n in numeri[:10]) + ("…" if len(numeri) > 10 else "")


def _leggi_metadata(dati: bytes):
    """(campi del libro, voci dei capitoli) oppure None se illeggibile o senza capitoli."""
    try:
        j = json.loads(dati.decode("utf-8"))
        if not isinstance(j, dict):
            raise ValueError
        campi = {"titolo": _pulito(j.get("title")), "autore": _pulito(j.get("author")), "lingua": _pulito(j.get("language"), 35),
                 "id": _pulito(j.get("id"), 100)}
        grezzi = j.get("chapters")
        if grezzi is None:
            grezzi = []
        if not isinstance(grezzi, list):
            raise ValueError
        voci = []
        for i, c in enumerate(grezzi):
            if not isinstance(c, dict):
                raise ValueError
            titolo = _pulito(c.get("title")) or f"Capitolo {i + 1}"
            audio, testo = c.get("audioFile", ""), c.get("textFile", "")
            if not isinstance(audio, str) or not isinstance(testo, str):
                raise ValueError
            voci.append((titolo, audio, testo, max(int(c.get("durationMs", 0)), 0), max(int(c.get("characterCount", 0)), 0)))
    except (ValueError, TypeError, UnicodeDecodeError, RecursionError):
        return None
    return (campi, voci) if voci else None


def _controlla_audio(nome: str) -> str:
    ext = os.path.splitext(nome)[1].lower()
    if ext in ESTENSIONI_RIFIUTATE:
        raise ImportazioneNonValida(_messaggio_rifiutato(ext))
    if ext not in ESTENSIONI_AUDIO:
        raise ImportazioneNonValida(t("imp_audio_formato", elenco=_elenco_formati()))
    return ext


def _testo_di(sorgente: Sorgente, nome: str) -> tuple[str, int]:
    try:
        testo = sorgente.leggi(nome, MAX_BYTE_TESTO).decode("utf-8")
    except UnicodeDecodeError:
        raise ImportazioneNonValida(t("imp_testo_non_utf8")) from None
    return testo, _utf16(testo)


def _da_metadata(sorgente: Sorgente, campi, voci, avvisi: list[str]) -> list[CapitoloDaImportare]:
    nomi = set(sorgente.nomi)
    mancanti = [i + 1 for i, v in enumerate(voci) if v[1] not in nomi]
    if mancanti:
        raise ImportazioneNonValida(t("imp_mancano_audio", n=len(mancanti), elenco=_elenco(mancanti)))
    usati: set[str] = set()
    capitoli, senza_testo = [], 0
    for titolo, audio, nome_testo, durata, caratteri in voci:
        ext = _controlla_audio(audio)
        if audio.lower() in usati:
            raise ImportazioneNonValida(t("imp_capitoli_stesso_file"))
        usati.add(audio.lower())
        testo = None
        if nome_testo:
            if nome_testo in nomi:
                testo, caratteri = _testo_di(sorgente, nome_testo)
            else:
                senza_testo += 1
        capitoli.append(CapitoloDaImportare(titolo, audio, ext, sorgente.dimensione(audio), durata or None, testo, caratteri))
    if senza_testo:
        avvisi.append(t("imp_avviso_senza_testo", n=senza_testo))
    return capitoli


def _da_nomi(sorgente: Sorgente) -> tuple[list[CapitoloDaImportare], dict]:
    nomi = sorgente.nomi
    insieme = set(nomi)
    info: dict = {}
    if "info.txt" in insieme:
        for riga in sorgente.leggi("info.txt", MAX_BYTE_INFO).decode("utf-8", errors="replace").splitlines():
            r = riga.strip()
            valore = _pulito(r.split(":", 1)[1], MAX_TITOLO) if ":" in r else None
            basso = r.lower()
            if not valore:
                continue
            if basso.startswith(("titolo:", "title:")):
                info["titolo"] = valore
            elif basso.startswith(("autore:", "author:")):
                info["autore"] = valore
            elif basso.startswith(("lingua:", "language:")):
                info["lingua"] = valore[:35]
    rifiutati = [n for n in nomi if n.lower().endswith(ESTENSIONI_RIFIUTATE)]
    if rifiutati:
        raise ImportazioneNonValida(_messaggio_rifiutato(os.path.splitext(rifiutati[0])[1].lower()))
    audio = sorted((n for n in nomi if n.lower().endswith(ESTENSIONI_AUDIO)),
                   key=lambda n: (_indice(n.rsplit("/", 1)[-1]), n.rsplit("/", 1)[-1]))
    capitoli = []
    for idx, n in enumerate(audio):
        base = n.rsplit("/", 1)[-1].rsplit(".", 1)[0]
        titolo = (re.sub(r"^[0-9]+[_-]?", "", base).replace("_", " ").strip() or f"Capitolo {idx + 1}")[:MAX_TITOLO]
        vicino, numerato = n.rsplit(".", 1)[0] + ".txt", f"chapter_{idx + 1}.txt"
        nome_testo = vicino if vicino in insieme else (numerato if numerato in insieme else None)
        testo, caratteri = _testo_di(sorgente, nome_testo) if nome_testo else (None, 0)
        capitoli.append(CapitoloDaImportare(titolo, n, os.path.splitext(n)[1].lower(), sorgente.dimensione(n), None, testo, caratteri))
    return capitoli, info


def _copertina(sorgente: Sorgente, avvisi: list[str]) -> tuple[bytes, str] | None:
    nome = next((n for n in NOMI_COPERTINA if n in sorgente.nomi), None)
    if nome is None:
        return None
    try:
        dati = sorgente.leggi(nome, MAX_BYTE_COPERTINA)
        return dati, valida_copertina(dati).tipo
    except (CopertinaNonValida, ImportazioneNonValida) as e:
        avvisi.append(t("imp_avviso_copertina", motivo=e))
        return None


# ------------------------------------------------------------------------------------------------ ingresso

def leggi_sorgente(percorso: str | Path | Sequence[str | Path]) -> LibroDaImportare:
    """Legge e valida la sorgente. `percorso` è uno zip, una cartella, un file audio o un elenco di file audio. Il risultato tiene
    aperta la sorgente: chiamare `chiudi()` (o `with libro.sorgente`). Errori: ImportazioneNonValida."""
    if isinstance(percorso, (str, Path)):
        p = Path(percorso)
        if p.is_dir():
            sorgente, nome_base = _da_cartella(p)
        elif p.is_file() and p.suffix.lower() == ".zip":
            sorgente, nome_base = _da_zip(p)
        elif p.is_file():
            sorgente, nome_base = _da_file([p])
        else:
            raise ImportazioneNonValida(t("imp_sorgente_inesistente"))
    else:
        elenco = [Path(x) for x in percorso]
        if not elenco:
            raise ImportazioneNonValida(t("imp_niente_da_importare"))
        sorgente, nome_base = _da_file(elenco)
    try:
        avvisi: list[str] = []
        campi, capitoli = {}, []
        if "metadata.json" in sorgente.nomi:
            letto = _leggi_metadata(sorgente.leggi("metadata.json", MAX_BYTE_JSON))
            if letto:
                campi = {k: v for k, v in letto[0].items() if v}
                capitoli = _da_metadata(sorgente, letto[0], letto[1], avvisi)
            else:
                avvisi.append(t("imp_avviso_metadata"))
        if not capitoli:
            capitoli, info = _da_nomi(sorgente)
            campi = {**campi, **info}
        if not capitoli:
            raise ImportazioneNonValida(t("imp_nessun_capitolo"))
        if sum(c.byte for c in capitoli) > MAX_BYTE_TOTALI:
            raise ImportazioneNonValida(t("imp_libro_troppo_grande"))
        copertina = _copertina(sorgente, avvisi)
        return LibroDaImportare(
            titolo=campi.get("titolo") or _pulito(nome_base) or TITOLO_PREDEFINITO,
            autore=campi.get("autore") or AUTORE_PREDEFINITO,
            lingua=campi.get("lingua") or LINGUA_PREDEFINITA,
            id_condivisione=campi.get("id"),
            capitoli=capitoli, sorgente=sorgente,
            copertina=copertina[0] if copertina else None, tipo_copertina=copertina[1] if copertina else None,
            avvisi=avvisi)
    except BaseException:
        sorgente.chiudi()
        raise


def copia_audio(sorgente: Sorgente, nome: str, destinazione: Path, attesi: int, residuo: int,
                annulla: Callable[[], bool] | None = None) -> int:
    """Copia un file della sorgente in `destinazione` (via .parziale + os.replace) contando i byte DAVVERO letti.
    Più dei dichiarati o del residuo totale, o meno dei dichiarati = errore. Restituisce i byte copiati."""
    parziale = destinazione.with_name(destinazione.name + ".parziale")
    totale, limite = 0, min(attesi, residuo)
    try:
        with sorgente.apri(nome) as src, open(parziale, "wb") as dst:
            while blocco := src.read(1024 * 1024):
                if annulla and annulla():
                    raise ImportazioneAnnullata()
                totale += len(blocco)
                if totale > limite:
                    raise ImportazioneNonValida(t("imp_audio_oltre_dichiarato"))
                dst.write(blocco)
        if totale != attesi:
            raise ImportazioneNonValida(t("imp_audio_piu_corto"))
        os.replace(parziale, destinazione)
    except (OSError, zipfile.BadZipFile, RuntimeError, EOFError):
        raise ImportazioneNonValida(t("imp_copia_fallita")) from None
    finally:
        parziale.unlink(missing_ok=True)
    return totale


def durata_ms_file(ffmpeg: Ffmpeg, file: Path, timeout_s: float = 60.0) -> int:
    """Durata letta da FFprobe; file illeggibile o di durata nulla = errore."""
    codice, uscita, _ = esegui([str(ffmpeg.ffprobe), "-v", "error", "-select_streams", "a:0",
                                "-show_entries", "format=duration", "-of", "json", str(file)], timeout_s)
    try:
        ms = round(float(json.loads(uscita)["format"]["duration"]) * 1000)
    except (ValueError, KeyError, TypeError):
        ms = 0
    if codice != 0 or ms <= 0:
        raise ImportazioneNonValida(t("imp_audio_non_leggibile"))
    return ms
