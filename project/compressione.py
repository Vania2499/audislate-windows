# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 5f-2: dal WAV dei capitoli ai file compressi (M4A, Opus) e al M4B del libro, dentro il progetto.

I file stanno in `audio/` con il nome che usa l'app Android, `NN_titolo.ext`, dove NN è l'ordine del capitolo nel progetto
più 1 (stabile se si escludono capitoli) e il titolo ha ogni carattere fuori da [a-zA-Z0-9_-] sostituito da «_» (al
massimo 35 caratteri; vuoto = «capitolo»).

Un file compresso già fatto NON si sostituisce in silenzio: se audio, opzioni, tag o copertina sono cambiati (o il file è
sparito) si solleva CompressioneObsoleta; l'interfaccia lo segnala e, se l'utente conferma, si richiama con `rifai`. Il
vecchio file resta finché il nuovo non è pronto e registrato.

L'impronta (SHA-256) riassume ciò che determina il file: formato, bitrate, normalizzazione, titolo del capitolo, libro,
autore, lingua, posto e totale, byte della copertina ridotta, e del WAV dimensione e numero di frame (non l'hash intero:
più veloce). Limite noto: un capitolo rifatto con lo stesso testo e un motore non ripetibile ha di solito dimensione e
frame quasi uguali ma non sempre identici; se coincidono il file compresso resta quello del primo audio, senza danno
percepibile. Thread, percorsi e date non contano.

Nessun errore e nessun avviso contiene testo del libro (solo numeri, formati e ordini).
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from audio.codifica import SUFFISSO_TEMPORANEO, Opzioni, _estrai_copertina, comprimi_wav, leggi_wav
from audio.copertina import normalizza_copertina, valida_copertina
from audio.copertina_file import riscrivi_copertina
from audio.errori import CodificaAnnullata, CodificaFallita, CopertinaNonValida
from audio.ffmpeg import Ffmpeg
from audio.m4b import CapitoloM4b, TagLibro, crea_m4b
from audio.normalizzazione import EsitoNormalizzazione, Normalizzazione
from audio.tag import Tag

from .copertina_predefinita import file_predefinito
from .db import Obsoleto, Progetto
from messaggi import t

from .errori import CompressioneObsoleta, LibroIncompleto, StatoNonValido, nome_stato

CARTELLA_AUDIO = "audio"
FILE_COPERTINA_RIDOTTA = "copertina_800.jpg"
FILE_COPERTINA_UTENTE = "copertina_utente.jpg"  # scelta dall'utente: già ridotta (max 1000 px), si usa com'è
VERSIONE_IMPRONTA = "c1"
MAX_TITOLO_FILE = 35  # come l'app Android
MAX_TITOLO_M4B = 60



@dataclass(frozen=True)
class OpzioniCompressione:
    formato: str = "m4a"  # «m4a» o «opus»
    bitrate_kbps: int | None = None  # None = il predefinito del formato (AAC 64, Opus 32)
    normalizza: Normalizzazione | None = None  # None = spenta


@dataclass(frozen=True)
class OpzioniM4b:
    bitrate_kbps: int | None = None  # None = 64
    normalizza: Normalizzazione | None = None


@dataclass(frozen=True)
class EsitoCapitolo:
    ordine: int
    percorso: Path
    riusato: bool  # il file c'era già ed era valido: FFmpeg non è stato chiamato
    byte: int
    durata_s: float
    secondi_lavoro: float  # 0 se riusato
    normalizzazione: EsitoNormalizzazione | None = None  # None se spenta o file riusato (vale quello registrato)


@dataclass(frozen=True)
class RiepilogoLibro:
    fatti: list[int] = field(default_factory=list)
    riusati: list[int] = field(default_factory=list)
    obsoleti: list[Obsoleto] = field(default_factory=list)  # non toccati: da rifare dopo la conferma
    non_pronti: list[int] = field(default_factory=list)  # capitoli letti non ancora completati
    avvisi: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class EsitoM4b:
    percorso: Path
    riusato: bool
    byte: int
    durata_s: float
    capitoli: int
    secondi_lavoro: float
    normalizzazione: EsitoNormalizzazione | None = None


# ---------------------------------------------------------------- nomi e impronte

def nome_sicuro(titolo: str, massimo: int = MAX_TITOLO_FILE, vuoto: str = "capitolo") -> str:
    """Come l'app Android: fuori da [a-zA-Z0-9_-] diventa «_», al massimo `massimo` caratteri, vuoto = `vuoto`."""
    nome = re.sub(r"[^a-zA-Z0-9_-]", "_", titolo)[:massimo]
    return nome if nome.strip() else vuoto


def nome_file_capitolo(ordine: int, titolo: str, estensione: str) -> str:
    return f"{ordine + 1:02d}_{nome_sicuro(titolo)}{estensione}"


def nome_file_m4b(titolo_libro: str) -> str:
    return f"{nome_sicuro(titolo_libro, MAX_TITOLO_M4B)}.m4b"


def _sha(parti) -> str:
    h = hashlib.sha256()
    for p in parti:
        h.update(str(p).encode("utf-8"))
        h.update(b"\x1f")
    return h.hexdigest()


def _testo_normalizzazione(n: Normalizzazione | None) -> str:
    return "-" if n is None else f"{n.obiettivo_lufs}/{n.picco_dbtp}/{n.lra}"


def _hash_copertina(copertina: Path | None) -> str:
    return "-" if copertina is None else hashlib.sha256(copertina.read_bytes()).hexdigest()


def _firma_wav(wav: Path) -> str:
    return f"{wav.stat().st_size}:{leggi_wav(wav).frame}"


def _letti(progetto: Progetto) -> list[int]:
    """Gli ordini dei capitoli che si leggono (non esclusi), in ordine."""
    return [c.ordine for c in progetto.capitoli() if c.stato != "escluso"]


def _wav_del_capitolo(progetto: Progetto, ordine: int) -> Path:
    cap = progetto.capitolo(ordine)
    if cap.stato != "completato" or not cap.file:
        raise StatoNonValido(t("prj_stato_comprimi", ordine=ordine, stato=nome_stato(cap.stato)))
    wav = progetto.percorso(cap.file)
    if not wav.is_file():
        raise StatoNonValido(t("cmp_wav_sparito", ordine=ordine))
    return wav


def _tag_capitolo(progetto: Progetto, ordine: int, letti: list[int]) -> Tag:
    libro = progetto.libro()
    return Tag(titolo=progetto.capitolo(ordine).titolo, album=libro.titolo, autore=libro.autore, traccia=letti.index(ordine) + 1,
               totale=len(letti), lingua=libro.lingua)


def _impronta_capitolo(tag: Tag, formato: str, bitrate: int, normalizza: Normalizzazione | None, copertina: Path | None, wav: Path) -> str:
    return _sha([VERSIONE_IMPRONTA, "capitolo", formato, bitrate, _testo_normalizzazione(normalizza), tag.titolo, tag.album,
                 tag.autore, tag.lingua, tag.traccia, tag.totale, _hash_copertina(copertina), _firma_wav(wav)])


def _impronta_m4b(progetto: Progetto, bitrate: int, normalizza: Normalizzazione | None, copertina: Path | None,
                  elenco: list[tuple[int, str, Path]]) -> str:
    libro = progetto.libro()
    parti = [VERSIONE_IMPRONTA, "m4b", bitrate, _testo_normalizzazione(normalizza), libro.titolo, libro.autore, libro.lingua,
             _hash_copertina(copertina)]
    for ordine, titolo, wav in elenco:
        parti += [ordine, titolo, _firma_wav(wav)]
    return _sha(parti)


# ---------------------------------------------------------------- copertina

def prepara_copertina(progetto: Progetto, ffmpeg: Ffmpeg) -> Path | None:
    """Riduce la copertina originale a un JPEG quadrato di al massimo 800 px (immagine intera su fondo nero), UNA volta per
    libro (`copertina_800.jpg`; si riusa se è più recente dell'originale, valida e quadrata). Senza copertina: la copertina predefinita
    Audislate con titolo e autore (`project.copertina_predefinita`; i libri importati «solo audio» no: si riesportano com'erano).
    Con una copertina che non si riesce a ridurre, o se la predefinita non si può disegnare: None."""
    originale = progetto.copertina()
    if originale is None:
        if progetto.libro().origine == "importato":
            return None
        return file_predefinito(progetto)
    if originale.name == FILE_COPERTINA_UTENTE:  # priorità alla scelta dell'utente: già un JPEG ridotto
        try:
            return originale if valida_copertina(originale.read_bytes()).tipo == "jpeg" else None
        except (OSError, CopertinaNonValida):
            return None
    uscita = progetto.cartella / FILE_COPERTINA_RIDOTTA
    try:
        if uscita.is_file() and uscita.stat().st_mtime >= originale.stat().st_mtime:
            vecchia = valida_copertina(uscita.read_bytes())
            # una ridotta non quadrata è della versione precedente: si rifà (la cornice dell'Android è quadrata)
            if vecchia.tipo == "jpeg" and vecchia.larghezza == vecchia.altezza:
                return uscita
    except (OSError, CopertinaNonValida):
        pass
    try:
        normalizza_copertina(ffmpeg, originale.read_bytes(), uscita)
    except (OSError, CopertinaNonValida):
        return None
    return uscita


def _avviso_copertina(progetto: Progetto, copertina: Path | None) -> list[str]:
    if copertina is None and progetto.copertina() is not None:
        return [t("cmp_avviso_copertina")]
    return []


def _crea_cartella_audio(progetto: Progetto) -> None:
    try:
        (progetto.cartella / CARTELLA_AUDIO).mkdir(exist_ok=True)
    except OSError:
        raise CodificaFallita(t("cmp_cartella")) from None


def _controlla_annullo(annulla: Callable[[], bool] | None) -> None:
    if annulla is not None and annulla():
        raise CodificaAnnullata()


# ---------------------------------------------------------------- capitoli

def comprimi_capitolo(progetto: Progetto, ffmpeg: Ffmpeg, ordine: int, opzioni: OpzioniCompressione | None = None, *,
                      copertina: Path | None = None, rifai: bool = False,
                      annulla: Callable[[], bool] | None = None) -> EsitoCapitolo:
    """Comprime il WAV di un capitolo completato in `audio/NN_titolo.ext` e lo registra. `copertina` è il JPEG ridotto di
    `prepara_copertina` (None = senza copertina). Un file già registrato e valido si riusa (0 chiamate a FFmpeg); uno
    obsoleto solleva CompressioneObsoleta, a meno di `rifai=True` (dopo la conferma dell'utente)."""
    opzioni = opzioni or OpzioniCompressione()
    formato, bitrate = Opzioni(opzioni.formato, opzioni.bitrate_kbps).risolvi()
    wav = _wav_del_capitolo(progetto, ordine)
    tag = _tag_capitolo(progetto, ordine, _letti(progetto))
    impronta = _impronta_capitolo(tag, formato.nome, bitrate, opzioni.normalizza, copertina, wav)

    precedente = progetto.compresso(ordine, formato.nome)
    if precedente is not None:
        if progetto.compresso_valido(ordine, formato.nome, impronta):
            return EsitoCapitolo(ordine, progetto.percorso(precedente.file), True, precedente.byte, precedente.durata_s, 0.0)
        if not rifai:
            motivo = t("cmp_motivo_cambiato") if progetto.percorso(precedente.file).is_file() else t("cmp_motivo_sparito")
            raise CompressioneObsoleta([Obsoleto(ordine, formato.nome, motivo)])

    _crea_cartella_audio(progetto)
    relativo = f"{CARTELLA_AUDIO}/{nome_file_capitolo(ordine, tag.titolo, formato.estensione)}"
    r = comprimi_wav(ffmpeg, wav, progetto.percorso(relativo), Opzioni(formato.nome, bitrate), tag=tag, copertina=copertina,
                     normalizza=opzioni.normalizza, annulla=annulla)
    n = r.normalizzazione
    progetto.segna_compresso(ordine, formato.nome, relativo, bitrate_kbps=bitrate, byte=r.byte, durata_s=r.durata_s, impronta=impronta,
                             normalizzato=bool(n and n.normalizzato), lufs_dopo=n.dopo_lufs if n and n.normalizzato else None)
    if precedente is not None and precedente.file != relativo:
        progetto.percorso(precedente.file).unlink(missing_ok=True)  # il nuovo è pronto e registrato
    return EsitoCapitolo(ordine, r.percorso, False, r.byte, r.durata_s, r.secondi_lavoro, n)


def comprimi_libro(progetto: Progetto, ffmpeg: Ffmpeg, opzioni: OpzioniCompressione | None = None, *, rifai_obsoleti: bool = False,
                   annulla: Callable[[], bool] | None = None,
                   avanzamento: Callable[[int, int], None] | None = None) -> RiepilogoLibro:
    """Comprime tutti i capitoli letti e completati, in ordine. I file obsoleti NON si toccano (restano in `obsoleti`) a meno di
    `rifai_obsoleti=True`. Il primo errore vero ferma tutto; l'annullamento solleva CodificaAnnullata (i fatti restano).
    `avanzamento(fatti, totale)` si chiama prima di ogni capitolo e alla fine."""
    opzioni = opzioni or OpzioniCompressione()
    Opzioni(opzioni.formato, opzioni.bitrate_kbps).risolvi()  # opzioni sbagliate: errore subito, prima di toccare niente
    stati = {c.ordine: c.stato for c in progetto.capitoli()}
    letti = [o for o in stati if stati[o] != "escluso"]
    pronti = [o for o in letti if stati[o] == "completato"]
    copertina = prepara_copertina(progetto, ffmpeg)
    fatti: list[int] = []
    riusati: list[int] = []
    obsoleti: list[Obsoleto] = []
    for i, ordine in enumerate(pronti):
        _controlla_annullo(annulla)
        if avanzamento:
            avanzamento(i, len(pronti))
        try:
            esito = comprimi_capitolo(progetto, ffmpeg, ordine, opzioni, copertina=copertina, rifai=rifai_obsoleti, annulla=annulla)
        except CompressioneObsoleta as e:
            obsoleti += e.obsoleti
            continue
        (riusati if esito.riusato else fatti).append(ordine)
    if avanzamento:
        avanzamento(len(pronti), len(pronti))
    return RiepilogoLibro(fatti, riusati, obsoleti, [o for o in letti if stati[o] != "completato"],
                          _avviso_copertina(progetto, copertina))


# ---------------------------------------------------------------- M4B

def crea_m4b_libro(progetto: Progetto, ffmpeg: Ffmpeg, opzioni: OpzioniM4b | None = None, *, rifai: bool = False,
                   annulla: Callable[[], bool] | None = None,
                   avanzamento: Callable[[float], None] | None = None) -> EsitoM4b:
    """Crea `audio/<libro>.m4b` dai WAV dei capitoli letti, solo se TUTTI sono completati (altrimenti LibroIncompleto, prima di
    lanciare FFmpeg). Il titolo di ogni capitolo è il suo capitolo nel M4B. Un M4B già fatto e valido si riusa; uno obsoleto
    solleva CompressioneObsoleta, a meno di `rifai=True`."""
    opzioni = opzioni or OpzioniM4b()
    stati = {c.ordine: c.stato for c in progetto.capitoli()}
    letti = [o for o in stati if stati[o] != "escluso"]
    mancanti = [o for o in letti if stati[o] != "completato"]
    if not letti or mancanti:
        raise LibroIncompleto(mancanti, len(letti))
    elenco = [(o, progetto.capitolo(o).titolo, _wav_del_capitolo(progetto, o)) for o in letti]
    _, bitrate = Opzioni("m4a", opzioni.bitrate_kbps).risolvi()
    copertina = prepara_copertina(progetto, ffmpeg)
    impronta = _impronta_m4b(progetto, bitrate, opzioni.normalizza, copertina, elenco)

    precedente = progetto.m4b()
    if precedente is not None:
        if progetto.m4b_valido(impronta):
            return EsitoM4b(progetto.percorso(precedente.file), True, precedente.byte, precedente.durata_s, precedente.capitoli, 0.0)
        if not rifai:
            motivo = t("cmp_motivo_cambiato") if progetto.percorso(precedente.file).is_file() else t("cmp_motivo_sparito")
            raise CompressioneObsoleta([Obsoleto(None, "m4b", motivo)])

    libro = progetto.libro()
    _crea_cartella_audio(progetto)
    relativo = f"{CARTELLA_AUDIO}/{nome_file_m4b(libro.titolo)}"
    r = crea_m4b(ffmpeg, [CapitoloM4b(wav, titolo) for _, titolo, wav in elenco], progetto.percorso(relativo),
                 TagLibro(libro.titolo, libro.autore, libro.lingua), copertina, bitrate, normalizza=opzioni.normalizza,
                 annulla=annulla, avanzamento=avanzamento)
    n = r.normalizzazione
    progetto.segna_m4b(relativo, bitrate_kbps=bitrate, byte=r.byte, durata_s=r.durata_s, capitoli=r.capitoli, impronta=impronta,
                       normalizzato=bool(n and n.normalizzato), lufs_dopo=n.dopo_lufs if n and n.normalizzato else None)
    if precedente is not None and precedente.file != relativo:
        progetto.percorso(precedente.file).unlink(missing_ok=True)
    return EsitoM4b(r.percorso, False, r.byte, r.durata_s, r.capitoli, r.secondi_lavoro, n)


# ---------------------------------------------------------------- copertina cambiata (W3b)

@dataclass(frozen=True)
class RiepilogoCopertina:
    aggiornati: list[int | None] = field(default_factory=list)  # ordine dei capitoli riscritti; None = il M4B
    gia_a_posto: int = 0  # file che avevano già questa copertina
    da_rifare: list[Obsoleto] = field(default_factory=list)  # non toccati: opzioni, tag o audio diversi, o file sparito
    avvisi: list[str] = field(default_factory=list)


def _impronta_con_copertina_del_file(ffmpeg: Ffmpeg, file: Path, calcola: Callable[[Path | None], str]) -> tuple[str, bytes | None]:
    """L'impronta che il file avrebbe con la copertina che ha dentro adesso (la sua, estratta senza ricodificare), e quei byte.
    `calcola(copertina)` costruisce l'impronta con un file di copertina (None se il file non ne ha)."""
    appoggio = file.with_name(file.name + ".vecchia" + SUFFISSO_TEMPORANEO)
    try:
        dati = _estrai_copertina(ffmpeg, file, appoggio, 60)
        return calcola(appoggio if dati is not None else None), dati
    finally:
        appoggio.unlink(missing_ok=True)


def aggiorna_copertina_libro(progetto: Progetto, ffmpeg: Ffmpeg, opzioni: OpzioniCompressione | None = None,
                             opzioni_m4b: OpzioniM4b | None = None, *, annulla: Callable[[], bool] | None = None,
                             avanzamento: Callable[[int, int], None] | None = None) -> RiepilogoCopertina:
    """Dopo un cambio di copertina mette quella nuova dentro i file compressi già fatti (capitoli e M4B) SENZA ricodificare, e
    ne registra la nuova impronta così non risultano «da rifare». Un file si aggiorna solo se, a parte la copertina, era
    aggiornato con le opzioni date (si controlla ricalcolando l'impronta con la copertina che ha dentro); gli altri non si
    toccano e finiscono in `da_rifare`. Il primo errore vero ferma tutto (i file già fatti restano aggiornati); l'annullamento
    solleva CodificaAnnullata. `avanzamento(fatti, totale)` si chiama prima di ogni file e alla fine."""
    opzioni = opzioni or OpzioniCompressione()
    opzioni_m4b = opzioni_m4b or OpzioniM4b(None, opzioni.normalizza)
    formato, bitrate = Opzioni(opzioni.formato, opzioni.bitrate_kbps).risolvi()
    nuova = prepara_copertina(progetto, ffmpeg)
    if nuova is None:
        return RiepilogoCopertina(avvisi=_avviso_copertina(progetto, nuova))
    dati_nuova = nuova.read_bytes()
    righe = progetto.compressi()
    riga_m4b = progetto.m4b()
    totale = len(righe) + (1 if riga_m4b else 0)
    stati = {c.ordine: c.stato for c in progetto.capitoli()}
    letti = [o for o in stati if stati[o] != "escluso"]
    aggiornati: list[int | None] = []
    da_rifare: list[Obsoleto] = []
    a_posto = 0
    fatti = 0

    def passo() -> None:
        nonlocal fatti
        _controlla_annullo(annulla)
        if avanzamento:
            avanzamento(fatti, totale)
        fatti += 1

    for r in righe:
        passo()
        file = progetto.percorso(r.file)
        if not file.is_file():
            da_rifare.append(Obsoleto(r.capitolo, r.formato, t("cmp_motivo_sparito")))
            continue
        if r.formato != formato.nome or stati.get(r.capitolo) != "completato":
            da_rifare.append(Obsoleto(r.capitolo, r.formato, t("cmp_motivo_cambiato")))
            continue
        try:
            wav = _wav_del_capitolo(progetto, r.capitolo)
        except StatoNonValido:
            da_rifare.append(Obsoleto(r.capitolo, r.formato, t("cmp_motivo_cambiato")))
            continue
        tag = _tag_capitolo(progetto, r.capitolo, letti)
        attesa, vecchia = _impronta_con_copertina_del_file(
            ffmpeg, file, lambda c: _impronta_capitolo(tag, formato.nome, bitrate, opzioni.normalizza, c, wav))
        if attesa != r.impronta:
            da_rifare.append(Obsoleto(r.capitolo, r.formato, t("cmp_motivo_cambiato")))
            continue
        if vecchia == dati_nuova:
            a_posto += 1
            continue
        esito = riscrivi_copertina(ffmpeg, file, nuova, formato.nome, tag=tag, annulla=annulla)
        progetto.segna_compresso(r.capitolo, r.formato, r.file, bitrate_kbps=r.bitrate_kbps, byte=esito.byte, durata_s=r.durata_s,
                                 impronta=_impronta_capitolo(tag, formato.nome, bitrate, opzioni.normalizza, nuova, wav),
                                 normalizzato=r.normalizzato, lufs_dopo=r.lufs_dopo)
        aggiornati.append(r.capitolo)

    if riga_m4b is not None:
        passo()
        file = progetto.percorso(riga_m4b.file)
        elenco: list[tuple[int, str, Path]] = []
        if not file.is_file():
            da_rifare.append(Obsoleto(None, "m4b", t("cmp_motivo_sparito")))
        else:
            try:
                if letti and all(stati[o] == "completato" for o in letti):
                    elenco = [(o, progetto.capitolo(o).titolo, _wav_del_capitolo(progetto, o)) for o in letti]
            except StatoNonValido:
                elenco = []
            if not elenco:
                da_rifare.append(Obsoleto(None, "m4b", t("cmp_motivo_cambiato")))
        if elenco:
            _, bitrate_m4b = Opzioni("m4a", opzioni_m4b.bitrate_kbps).risolvi()
            attesa, vecchia = _impronta_con_copertina_del_file(
                ffmpeg, file, lambda c: _impronta_m4b(progetto, bitrate_m4b, opzioni_m4b.normalizza, c, elenco))
            if attesa != riga_m4b.impronta:
                da_rifare.append(Obsoleto(None, "m4b", t("cmp_motivo_cambiato")))
            elif vecchia == dati_nuova:
                a_posto += 1
            else:
                esito = riscrivi_copertina(ffmpeg, file, nuova, "m4b", annulla=annulla)
                progetto.segna_m4b(riga_m4b.file, bitrate_kbps=riga_m4b.bitrate_kbps, byte=esito.byte, durata_s=riga_m4b.durata_s,
                                   capitoli=riga_m4b.capitoli,
                                   impronta=_impronta_m4b(progetto, bitrate_m4b, opzioni_m4b.normalizza, nuova, elenco),
                                   normalizzato=riga_m4b.normalizzato, lufs_dopo=riga_m4b.lufs_dopo)
                aggiornati.append(None)
    if avanzamento:
        avanzamento(totale, totale)
    return RiepilogoCopertina(aggiornati, a_posto, da_rifare)


# ---------------------------------------------------------------- cosa va rifatto

def da_rifare(progetto: Progetto, ffmpeg: Ffmpeg, opzioni: OpzioniCompressione | None = None, *,
              m4b: OpzioniM4b | None = None) -> list[Obsoleto]:
    """I file compressi da rifare con le opzioni date, per segnalarli all'utente (non tocca niente, tranne la copertina ridotta
    se manca): quelli che segnala `Progetto.verifica_compressi` più quelli la cui impronta non corrisponde più. Il M4B si
    confronta solo se si danno le sue opzioni."""
    opzioni = opzioni or OpzioniCompressione()
    formato, bitrate = Opzioni(opzioni.formato, opzioni.bitrate_kbps).risolvi()
    copertina = prepara_copertina(progetto, ffmpeg)
    trovati = {(o.capitolo, o.formato): o for o in progetto.verifica_compressi()}
    stati = {c.ordine: c.stato for c in progetto.capitoli()}
    letti = [o for o in stati if stati[o] != "escluso"]
    for r in progetto.compressi(formato.nome):
        if (r.capitolo, r.formato) in trovati or stati.get(r.capitolo) != "completato":
            continue
        try:
            wav = _wav_del_capitolo(progetto, r.capitolo)
        except StatoNonValido:
            continue  # il WAV non c'è: lo dice il capitolo stesso, non il file compresso
        attesa = _impronta_capitolo(_tag_capitolo(progetto, r.capitolo, letti), formato.nome, bitrate, opzioni.normalizza, copertina, wav)
        if attesa != r.impronta:
            trovati[(r.capitolo, r.formato)] = Obsoleto(r.capitolo, r.formato, t("cmp_motivo_cambiato"))
    riga_m4b = progetto.m4b()
    if m4b is not None and riga_m4b is not None and (None, "m4b") not in trovati and all(stati[o] == "completato" for o in letti):
        try:
            elenco = [(o, progetto.capitolo(o).titolo, _wav_del_capitolo(progetto, o)) for o in letti]
        except StatoNonValido:
            elenco = []
        if elenco:
            _, bitrate_m4b = Opzioni("m4a", m4b.bitrate_kbps).risolvi()
            if _impronta_m4b(progetto, bitrate_m4b, m4b.normalizza, copertina, elenco) != riga_m4b.impronta:
                trovati[(None, "m4b")] = Obsoleto(None, "m4b", t("cmp_motivo_cambiato"))
    return sorted(trovati.values(), key=lambda o: (o.capitolo is None, o.capitolo or 0, o.formato))
