# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Punto 5: cerca nei log segnali di parole scartate o pronunciate male, e riassume i JSON."""
import json
import re
import sys
from pathlib import Path

root = Path(sys.argv[1])
PATTERNS = re.compile(r"unknown|unk\b|skip|ignor|not found|oov|out of vocab|missing|fail|error|warn|discard|drop|"
                      r"en-us|english|\ben\b", re.I)


def read(p):
    b = p.read_bytes()
    enc = "utf-16" if b[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8"
    return b.decode(enc, errors="replace")


print("== Log ==")
for log in sorted((root / "log").glob("*.log")):
    text = read(log)
    lines = text.splitlines()
    hits = [l for l in lines if PATTERNS.search(l)]
    # i nomi di file/voci come "lexicon-us-en.txt" e "en-us" nei percorsi non contano
    hits = [l for l in hits if not re.search(r"lexicon-us-en|lexicon-gb-en|espeak-ng-data|voice=|language=|\.cc:Init", l)]
    print(f"{log.name}: {len(lines)} righe, {len(hits)} righe sospette")
    for h in hits[:15]:
        print("   ", h.strip()[:200])

print("\n== Risultati ==")
for j in sorted((root / "json").glob("*.json")):
    r = json.loads(j.read_text(encoding="utf-8"))
    print(f"{r['engine']}/{r['provider']}: caricamento {r['load_s']:.1f}s, memoria max {r['peak_mem_mb']:.0f} MB")
    for v in r["voices"]:
        print(f"   {v['voice']}: sintesi {v['synth_s']:.1f}s, audio {v['audio_s']:.1f}s, RTF {v['rtf']:.2f}")
