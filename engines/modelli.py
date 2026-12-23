# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Catalogo dei modelli vocali: cosa scaricare, come verificarlo, quali voci contiene.

I dati vengono dall'app Android (LocalTtsModel.kt: URL, cartelle, id delle voci) e da Fase 0 (SHA-256). Android non
controlla lo SHA-256: qui sì. Il tag `tts-models` della release di sherpa-onnx è modificabile: se un file cambia, lo
SHA fissato qui lo segnala (ModelloCorrotto).
"""
from __future__ import annotations

from dataclasses import dataclass

from messaggi import t
from .errori import ImpostazioneNonValida

URL_RELEASE = "https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models"
# Archivi preparati da noi (tools/crea_modello_piper.py): release «modelli-v1» di audislate-windows.
URL_MODELLI_AUDISLATE = "https://github.com/Vania2499/audislate-windows/releases/download/modelli-v1"
PIPER = "piper"
KOKORO = "kokoro"


@dataclass(frozen=True)
class DefinizioneVoce:
    id: str  # come nell'app Android (LocalTtsVoice.id)
    nome: str
    genere: str  # "femminile" o "maschile"
    speaker_id: int
    lingua: str = "it"  # codice del pacchetto lingua (textprep/lingue): it, en, fr, es, de
    lang_espeak: str = "it"  # `lang` di eSpeak-ng per Kokoro (it, en-us, fr, es)


@dataclass(frozen=True)
class DefinizioneModello:
    id: str
    nome: str
    motore: str  # PIPER o KOKORO
    cartella: str  # cartella di primo livello dentro l'archivio
    file_modello: str  # file che deve esistere dopo l'estrazione
    file_attesi: tuple[str, ...]  # tutti i file/cartelle da controllare dopo l'estrazione
    sha256_archivio: str  # minuscolo
    byte_archivio: int
    byte_estratti: int  # somma dei file dopo l'estrazione: tetto contro le bombe di decompressione
    voci: tuple[DefinizioneVoce, ...]
    note: str = ""
    url_release: str = URL_RELEASE

    @property
    def url(self) -> str:
        return f"{self.url_release}/{self.cartella}.tar.bz2"


KOKORO_MULTILINGUA = DefinizioneModello(
    id="kokoro_multi_lang_v1_0",
    nome="Kokoro (Sara, Nicola)",
    motore=KOKORO,
    cartella="kokoro-multi-lang-v1_0",
    file_modello="model.onnx",
    file_attesi=("model.onnx", "voices.bin", "tokens.txt", "espeak-ng-data", "dict", "lexicon-us-en.txt",
                 "lexicon-zh.txt"),
    # SHA-256 di Fase 0 (fase0/RESOCONTO.md), confermato sul file locale; dimensione = Android (archiveBytes).
    sha256_archivio="60703707bc05ccd48d60e1eb723f38b07d6e474795a0b6a588d7220400e0f7a4",
    byte_archivio=349_886_476,
    byte_estratti=401_239_297,  # Android (extractedBytes), confermato sull'archivio locale
    voci=(
        DefinizioneVoce("kokoro_if_sara", "Sara", "femminile", 35),
        DefinizioneVoce("kokoro_im_nicola", "Nicola", "maschile", 36),
    ),
    note="Kokoro fp32 (l'opzione «300M» dell'app Android è questo modello da 82M).",
)

PIPER_PAOLA = DefinizioneModello(
    id="piper_paola_medium",
    nome="Piper (Paola)",
    motore=PIPER,
    cartella="vits-piper-it_IT-paola-medium-v2",
    file_modello="it_IT-paola-medium.onnx",
    file_attesi=("it_IT-paola-medium.onnx", "tokens.txt", "espeak-ng-data"),
    # Float32. Versione riaddestrata di rhasspy/piper-voices (base hifi_tts_92, CC BY 4.0; la precedente partiva da
    # «lessac», solo ricerca). Archivio creato il 2026-12-23 con tools/crea_modello_piper.py.
    sha256_archivio="0b29bb3325c82a0e23474eab207e65db7ff3046bb70cb1cabda355b876878513",
    byte_archivio=67_086_002,
    byte_estratti=81_222_020,
    url_release=URL_MODELLI_AUDISLATE,
    voci=(DefinizioneVoce("piper_paola", "Paola", "femminile", 0),),
    note="Float32 con frammenti corti. Dati CC0, modello di partenza su dati CC BY 4.0 (Hi-Fi TTS).",
)

# Tedesco (L6b-3): solo Piper, voce Thorsten (dataset CC0 secondo la MODEL_CARD dell'archivio; nessuna voce Kokoro tedesca).
# Versione riaddestrata (base «rdh», CC0; la precedente partiva da «lessac», solo ricerca). Archivio creato il
# 2026-12-23 con tools/crea_modello_piper.py.
PIPER_THORSTEN = DefinizioneModello(
    id="piper_thorsten_medium",
    nome="Piper (Thorsten, tedesco)",
    motore=PIPER,
    cartella="vits-piper-de_DE-thorsten-medium-v2",
    file_modello="de_DE-thorsten-medium.onnx",
    file_attesi=("de_DE-thorsten-medium.onnx", "tokens.txt", "espeak-ng-data"),
    sha256_archivio="1f730478529f22a3236ca3b6a7da0862412c622438c0595abaec766a320ba101",
    byte_archivio=67_054_826,
    byte_estratti=81_222_214,
    url_release=URL_MODELLI_AUDISLATE,
    voci=(DefinizioneVoce("piper_thorsten", "Thorsten", "maschile", 0, "de", "de"),),
    note="Preparazione del testo tedesco sperimentale. Il genere della voce non è verificato qui.",
)

# Voci Kokoro di altre lingue (L6b): stesso modello multilingua di Sara e Nicola, `speaker_id` verificati nel voices.bin.
# Non stanno in KOKORO_MULTILINGUA.voci né in CATALOGO: l'interfaccia (L6c) non le mostra ancora.
VOCI_KOKORO_ALTRE_LINGUE = (
    DefinizioneVoce("kokoro_af_heart", "Heart", "femminile", 3, "en", "en-us"),
    DefinizioneVoce("kokoro_ff_siwis", "Siwis", "femminile", 30, "fr", "fr"),
    DefinizioneVoce("kokoro_ef_dora", "Dora", "femminile", 28, "es", "es"),
)

# Quello che l'interfaccia mostra oggi (italiano).
CATALOGO: tuple[DefinizioneModello, ...] = (KOKORO_MULTILINGUA, PIPER_PAOLA)
# Modelli di altre lingue, scaricabili ma non ancora nell'interfaccia (L6c).
CATALOGO_ALTRE_LINGUE: tuple[DefinizioneModello, ...] = (PIPER_THORSTEN,)

# Google Cloud TTS (Fase 9c/9e): voci fisse dall'app Android (generi dalla memoria della documentazione: NON verificati).
# Non è in CATALOGO (niente da scaricare né da elencare nei modelli); `trova_voce` però lo conosce, perché un progetto
# può usare una voce Google.
# Voci di altre lingue con il loro modello (L6c): Kokoro en/fr/es e Piper tedesco. L'interfaccia le offre solo nella procedura.
VOCI_ALTRE_LINGUE: tuple[tuple[DefinizioneModello, DefinizioneVoce], ...] = (
    *((KOKORO_MULTILINGUA, v) for v in VOCI_KOKORO_ALTRE_LINGUE),
    *((PIPER_THORSTEN, v) for v in PIPER_THORSTEN.voci),
)

GOOGLE = "google"
VOCI_GOOGLE = (
    DefinizioneVoce("it-IT-Chirp3-HD-Aoede", "Chirp 3 HD Aoede", "femminile", 0),
    DefinizioneVoce("it-IT-Chirp3-HD-Fenrir", "Chirp 3 HD Fenrir", "maschile", 0),
    DefinizioneVoce("it-IT-Journey-D", "Journey D", "maschile", 0),
    DefinizioneVoce("it-IT-Neural2-A", "Neural2 A", "femminile", 0),
    DefinizioneVoce("it-IT-Neural2-C", "Neural2 C", "maschile", 0),
    DefinizioneVoce("it-IT-Wavenet-A", "WaveNet A", "femminile", 0),
    DefinizioneVoce("it-IT-Wavenet-C", "WaveNet C", "maschile", 0),
    DefinizioneVoce("it-IT-Standard-A", "Standard A", "femminile", 0),
    DefinizioneVoce("it-IT-Studio-B", "Studio B", "maschile", 0),
)
GOOGLE_CLOUD = DefinizioneModello(
    id="google_cloud_tts", nome="Google Cloud TTS", motore=GOOGLE, cartella="", file_modello="", file_attesi=(),
    sha256_archivio="", byte_archivio=0, byte_estratti=0, voci=VOCI_GOOGLE,
    note="Il testo viene inviato a Google.")


def trova_modello(id_modello: str) -> DefinizioneModello:
    for m in (*CATALOGO, *CATALOGO_ALTRE_LINGUE):
        if m.id == id_modello:
            return m
    raise ImpostazioneNonValida(t("modello_sconosciuto", id=id_modello))


def trova_voce(id_voce: str) -> tuple[DefinizioneModello, DefinizioneVoce]:
    for m in (*CATALOGO, *CATALOGO_ALTRE_LINGUE, GOOGLE_CLOUD):
        for v in (*m.voci, *(VOCI_KOKORO_ALTRE_LINGUE if m is KOKORO_MULTILINGUA else ())):
            if v.id == id_voce:
                return m, v
    raise ImpostazioneNonValida(t("voce_sconosciuta", id=id_voce))


def lingua_della_voce(id_voce: str) -> str:
    """Codice del pacchetto lingua della voce (it, en, fr, es, de). Le voci Google sono italiane."""
    return trova_voce(id_voce)[1].lingua
