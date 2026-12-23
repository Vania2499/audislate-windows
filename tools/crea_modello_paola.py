# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Crea l'archivio della voce Piper Paola per sherpa-onnx, da pubblicare in una release di audislate-windows.

Parte dai file di rhasspy/piper-voices (it/it_IT/paola/medium: .onnx, .onnx.json, MODEL_CARD), aggiunge al modello i
metadati richiesti da sherpa-onnx, scrive tokens.txt senza i dittonghi di due caratteri (sherpa non li accetta) e
copia `espeak-ng-data` da un modello Piper già scaricato.

Uso: python tools/crea_modello_paola.py <cartella scaricati> <cartella espeak-ng-data> <cartella di uscita>
"""
from __future__ import annotations

import hashlib
import io
import json
import sys
import tarfile
from pathlib import Path

CARTELLA = "vits-piper-it_IT-paola-medium-v2"
NOME = "it_IT-paola-medium.onnx"
SHA256_ORIGINALE = "f9b8658aa8c01f8280aa88488f6e7643a639b6225a81514c40440a01f6364a20"
ORIGINE = """Voce Piper Paola (italiano), adattata per sherpa-onnx da Audislate.

Originale: https://huggingface.co/rhasspy/piper-voices (it/it_IT/paola/medium), repository con licenza MIT.
Dati della voce: https://github.com/OHF-Voice/voice-datasets (CC0).
Modello di partenza: en_US hifi_tts_92, addestrato sul dataset Hi-Fi Multi-Speaker English TTS (NVIDIA; Bakhturina,
Lavrukhin, Ginsburg, Zhang), https://www.openslr.org/109/, CC BY 4.0 https://creativecommons.org/licenses/by/4.0/
espeak-ng-data: https://github.com/espeak-ng/espeak-ng (GPL v3 o successiva).

Modifiche: aggiunti i metadati di sherpa-onnx al file .onnx (i pesi non cambiano); tokens.txt ricavato dal .onnx.json
senza i cinque dittonghi inglesi di due caratteri.
"""


def _varint(n: int) -> bytes:
    out = bytearray()
    while True:
        b, n = n & 0x7F, n >> 7
        out.append(b | (0x80 if n else 0))
        if not n:
            return bytes(out)


def _campo(numero: int, dati: bytes) -> bytes:
    return _varint(numero << 3 | 2) + _varint(len(dati)) + dati


def contenuto(scaricati: Path, espeak: Path) -> dict[str, bytes]:
    modello = (scaricati / NOME).read_bytes()
    if hashlib.sha256(modello).hexdigest() != SHA256_ORIGINALE:
        raise SystemExit("Il modello scaricato non è quello provato: SHA-256 diverso.")
    cfg = json.loads((scaricati / f"{NOME}.json").read_text(encoding="utf-8"))
    meta = {"model_type": "vits", "comment": "piper", "language": "Italian", "voice": cfg["espeak"]["voice"],
            "has_espeak": 1, "n_speakers": cfg["num_speakers"], "sample_rate": cfg["audio"]["sample_rate"]}
    for chiave, valore in meta.items():  # ModelProto.metadata_props è il campo 14, ripetuto: si può accodare
        modello += _campo(14, _campo(1, chiave.encode()) + _campo(2, str(valore).encode()))
    token = "".join(f"{s} {ids[0]}\n" for s, ids in cfg["phoneme_id_map"].items() if len(s) == 1)
    file = {NOME: modello, f"{NOME}.json": (scaricati / f"{NOME}.json").read_bytes(),
            "MODEL_CARD": (scaricati / "MODEL_CARD").read_bytes(), "tokens.txt": token.encode("utf-8"),
            "ORIGINE.txt": ORIGINE.encode("utf-8")}
    for p in sorted(espeak.rglob("*")):
        if p.is_file():
            file[f"espeak-ng-data/{p.relative_to(espeak).as_posix()}"] = p.read_bytes()
    return file


def main(scaricati: Path, espeak: Path, uscita: Path) -> None:
    file = contenuto(scaricati, espeak)
    uscita.mkdir(parents=True, exist_ok=True)
    archivio = uscita / f"{CARTELLA}.tar.bz2"
    with tarfile.open(archivio, "w:bz2") as tar:
        for nome, dati in sorted(file.items()):
            voce = tarfile.TarInfo(f"{CARTELLA}/{nome}")
            voce.size, voce.mode = len(dati), 0o644
            tar.addfile(voce, io.BytesIO(dati))
    print("archivio:", archivio)
    print("sha256_archivio:", hashlib.sha256(archivio.read_bytes()).hexdigest())
    print("byte_archivio:", archivio.stat().st_size)
    print("byte_estratti:", sum(map(len, file.values())))


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    main(*map(Path, sys.argv[1:]))
