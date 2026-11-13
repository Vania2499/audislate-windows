# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Catalogo dei modelli vocali: cosa scaricare, come verificarlo, quali voci contiene.

I dati vengono dall'app Android (LocalTtsModel.kt: URL, cartelle, id delle voci) e da Fase 0 (SHA-256). Android non
controlla lo SHA-256: qui sì. Il tag `tts-models` della release di sherpa-onnx è modificabile: se un file cambia, lo
SHA fissato qui lo segnala (ModelloCorrotto).
"""
from __future__ import annotations

from dataclasses import dataclass

from .errori import ImpostazioneNonValida

URL_RELEASE = "https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models"
PIPER = "piper"
KOKORO = "kokoro"


@dataclass(frozen=True)
class DefinizioneVoce:
    id: str  # come nell'app Android (LocalTtsVoice.id)
    nome: str
    genere: str  # "femminile" o "maschile"
    speaker_id: int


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

    @property
    def url(self) -> str:
        return f"{URL_RELEASE}/{self.cartella}.tar.bz2"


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
    cartella="vits-piper-it_IT-paola-medium",
    file_modello="it_IT-paola-medium.onnx",
    file_attesi=("it_IT-paola-medium.onnx", "tokens.txt", "espeak-ng-data"),
    # Float32, scelto in Fase 0 (Android usa l'int8). SHA-256 e dimensione calcolati sul file locale di Fase 0
    # (fase0/modelli/archivi_paola). Confermati il 2026-11-07 con un download vero dall'URL qui sotto: stesso SHA-256
    # e stessa dimensione, estrazione riuscita (passo 3b). Non esiste una fonte ufficiale dello SHA da confrontare.
    sha256_archivio="7541f75778afa164e44e34baaef63befad7698595df26a95ca944b63ef1a16b4",
    byte_archivio=67_221_173,
    byte_estratti=81_153_749,  # somma dei file dell'archivio locale di Fase 0
    voci=(DefinizioneVoce("piper_paola", "Paola", "femminile", 0),),
    note="Float32 con frammenti corti. Licenza della voce non verificata (dataset CC0).",
)

CATALOGO: tuple[DefinizioneModello, ...] = (KOKORO_MULTILINGUA, PIPER_PAOLA)

# Google Cloud TTS (Fase 9c/9e): voci fisse dall'app Android (generi dalla memoria della documentazione: NON verificati).
# Non è in CATALOGO (niente da scaricare né da elencare nei modelli); `trova_voce` però lo conosce, perché un progetto
# può usare una voce Google.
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
    for m in CATALOGO:
        if m.id == id_modello:
            return m
    raise ImpostazioneNonValida(f"Modello sconosciuto: «{id_modello}».")


def trova_voce(id_voce: str) -> tuple[DefinizioneModello, DefinizioneVoce]:
    for m in (*CATALOGO, GOOGLE_CLOUD):
        for v in m.voci:
            if v.id == id_voce:
                return m, v
    raise ImpostazioneNonValida(f"Voce sconosciuta: «{id_voce}».")
