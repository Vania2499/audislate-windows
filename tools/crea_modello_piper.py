# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Crea gli archivi delle voci Piper (Paola, Thorsten) per sherpa-onnx, da pubblicare nella release «modelli-v1».

Parte dai file di rhasspy/piper-voices (.onnx, .onnx.json, MODEL_CARD), aggiunge al modello i metadati richiesti da
sherpa-onnx, scrive tokens.txt senza i dittonghi di due caratteri (sherpa non li accetta) e copia `espeak-ng-data` da
un modello Piper già scaricato. A parità di ingressi l'archivio è identico byte per byte.

Uso: python tools/crea_modello_piper.py <paola|thorsten> <cartella scaricati> <espeak-ng-data> <cartella di uscita>
"""
from __future__ import annotations

import hashlib
import io
import json
import sys
import tarfile
from dataclasses import dataclass
from pathlib import Path

_COMUNE = """espeak-ng-data: https://github.com/espeak-ng/espeak-ng (GPL v3 o successiva).

Modifiche: aggiunti i metadati di sherpa-onnx al file .onnx (i pesi non cambiano); tokens.txt ricavato dal .onnx.json
senza i cinque dittonghi inglesi di due caratteri.
"""


@dataclass(frozen=True)
class Voce:
    cartella: str
    nome: str
    lingua: str
    sha256: str  # del .onnx originale
    origine: str


VOCI = {
    "paola": Voce(
        "vits-piper-it_IT-paola-medium-v2", "it_IT-paola-medium.onnx", "Italian",
        "f9b8658aa8c01f8280aa88488f6e7643a639b6225a81514c40440a01f6364a20",
        """Voce Piper Paola (italiano), adattata per sherpa-onnx da Audislate.

Originale: https://huggingface.co/rhasspy/piper-voices (it/it_IT/paola/medium), repository con licenza MIT.
Dati della voce: https://github.com/OHF-Voice/voice-datasets (CC0).
Modello di partenza: en_US hifi_tts_92, addestrato sul dataset Hi-Fi Multi-Speaker English TTS (NVIDIA; Bakhturina,
Lavrukhin, Ginsburg, Zhang), https://www.openslr.org/109/, CC BY 4.0 https://creativecommons.org/licenses/by/4.0/
""" + _COMUNE),
    "thorsten": Voce(
        "vits-piper-de_DE-thorsten-medium-v2", "de_DE-thorsten-medium.onnx", "German",
        "fd270eb3d1ebf91d763f8a0f949b1b1bebdfefaea18c3aaf8577dd34536e064f",
        """Voce Piper Thorsten (tedesco), adattata per sherpa-onnx da Audislate.

Originale: https://huggingface.co/rhasspy/piper-voices (de/de_DE/thorsten/medium), repository con licenza MIT.
Dati della voce: https://github.com/thorstenMueller/Thorsten-Voice (CC0).
Modello di partenza: nl_BE rdh, addestrato da zero su https://github.com/r-dh/dutch-vl-tts (CC0).
""" + _COMUNE),
}


def _varint(n: int) -> bytes:
    out = bytearray()
    while True:
        b, n = n & 0x7F, n >> 7
        out.append(b | (0x80 if n else 0))
        if not n:
            return bytes(out)


def _campo(numero: int, dati: bytes) -> bytes:
    return _varint(numero << 3 | 2) + _varint(len(dati)) + dati


def contenuto(voce: Voce, scaricati: Path, espeak: Path) -> dict[str, bytes]:
    modello = (scaricati / voce.nome).read_bytes()
    if hashlib.sha256(modello).hexdigest() != voce.sha256:
        raise SystemExit("Il modello scaricato non è quello provato: SHA-256 diverso.")
    cfg = json.loads((scaricati / f"{voce.nome}.json").read_text(encoding="utf-8"))
    meta = {"model_type": "vits", "comment": "piper", "language": voce.lingua, "voice": cfg["espeak"]["voice"],
            "has_espeak": 1, "n_speakers": cfg["num_speakers"], "sample_rate": cfg["audio"]["sample_rate"]}
    for chiave, valore in meta.items():  # ModelProto.metadata_props è il campo 14, ripetuto: si può accodare
        modello += _campo(14, _campo(1, chiave.encode()) + _campo(2, str(valore).encode()))
    token = "".join(f"{s} {ids[0]}\n" for s, ids in cfg["phoneme_id_map"].items() if len(s) == 1)
    file = {voce.nome: modello, f"{voce.nome}.json": (scaricati / f"{voce.nome}.json").read_bytes(),
            "MODEL_CARD": (scaricati / "MODEL_CARD").read_bytes(), "tokens.txt": token.encode("utf-8"),
            "ORIGINE.txt": voce.origine.encode("utf-8")}
    for p in sorted(espeak.rglob("*")):
        if p.is_file():
            file[f"espeak-ng-data/{p.relative_to(espeak).as_posix()}"] = p.read_bytes()
    return file


def main(voce: Voce, scaricati: Path, espeak: Path, uscita: Path) -> None:
    file = contenuto(voce, scaricati, espeak)
    uscita.mkdir(parents=True, exist_ok=True)
    archivio = uscita / f"{voce.cartella}.tar.bz2"
    with tarfile.open(archivio, "w:bz2") as tar:
        for nome, dati in sorted(file.items()):
            info = tarfile.TarInfo(f"{voce.cartella}/{nome}")
            info.size, info.mode = len(dati), 0o644
            tar.addfile(info, io.BytesIO(dati))
    print("archivio:", archivio)
    print("sha256_archivio:", hashlib.sha256(archivio.read_bytes()).hexdigest())
    print("byte_archivio:", archivio.stat().st_size)
    print("byte_estratti:", sum(map(len, file.values())))


if __name__ == "__main__":
    if len(sys.argv) != 5 or sys.argv[1] not in VOCI:
        raise SystemExit(__doc__)
    main(VOCI[sys.argv[1]], *map(Path, sys.argv[2:]))
