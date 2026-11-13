# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Prova di mutazione di project/importazione.py (6c-1): ogni mutazione deve far fallire almeno un test. Ripristina sempre il file."""
import subprocess
import sys
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
FILE = RADICE / "project" / "importazione.py"
MUTAZIONI = [
    ('if mancanti:\n        raise', 'if False:\n        raise'),
    ('if ext in ESTENSIONI_RIFIUTATE:\n        raise ImportazioneNonValida(_messaggio_rifiutato(ext))\n    if ext not in ESTENSIONI_AUDIO:',
     'if ext in ESTENSIONI_RIFIUTATE:\n        return ext\n    if ext not in ESTENSIONI_AUDIO:'),
    ('if rifiutati:', 'if False:'),
    ('return ".." not in nome.split("/")', 'return True'),
    ('nome.startswith("/") or', ''),
    ('or ":" in nome', ''),
    ('if k in visti:', 'if False:'),
    ('if len(nomi) > MAX_VOCI:', 'if False:'),
    ('if byte_dichiarati > MAX_BYTE_TOTALI:', 'if False:'),
    ('if v.flag_bits & 0x1:', 'if False:'),
    ('if v.compress_type not in _COMPRESSIONI:', 'if False:'),
    ('if len(dati) > massimo:', 'if False:'),
    ('if audio.lower() in usati:', 'if False:'),
    ('key=lambda n: (_indice(n.rsplit("/", 1)[-1]), n.rsplit("/", 1)[-1]))', 'key=lambda n: n)'),
    ('return int(m.group(1)) if m else 9999', 'return int(m.group(1)) if m else 0'),
    ('return len(testo.encode("utf-16-le", errors="surrogatepass")) // 2', 'return len(testo)'),
    ('avvisi.append("Il file metadata.json non è leggibile o non ha capitoli: uso i nomi dei file.")', 'pass'),
    ('avvisi.append(f"{senza_testo} capitoli', 'None; (f"{senza_testo} capitoli'),
    ('NOMI_COPERTINA = ("cover.jpg", "cover.png", "cover.jpeg")', 'NOMI_COPERTINA = ("cover.jpeg", "cover.png", "cover.jpg")'),
    ('return dati, valida_copertina(dati).tipo', 'return dati, "jpeg"'),
    ('cartelle[:] = [c for c in cartelle if not (Path(radice) / c).is_symlink()]', 'pass'),
    ('if p.is_symlink():\n                    continue', 'pass'),
    ('raise ImportazioneNonValida("Due file hanno lo stesso nome.")', 'pass'),
    ('sorgente.chiudi()\n        raise', 'raise'),
    ('titolo=campi.get("titolo") or _pulito(nome_base) or TITOLO_PREDEFINITO', 'titolo=campi.get("titolo") or TITOLO_PREDEFINITO'),
    ('lambda n: z.open(voci[n]), z.close)', 'lambda n: z.open(voci[n]))'),
]


def main():
    originale = FILE.read_text(encoding="utf-8")
    presi = 0
    try:
        for i, (a, b) in enumerate(MUTAZIONI, 1):
            if originale.count(a) != 1:
                print(f"{i:2d}: PUNTO NON TROVATO O NON UNICO ({originale.count(a)}): {a[:50]!r}")
                continue
            FILE.write_text(originale.replace(a, b), encoding="utf-8")
            r = subprocess.run([sys.executable, "-m", "pytest", "tests/test_project_importazione.py", "-q", "-x", "-p", "no:cacheprovider"],
                               cwd=RADICE, capture_output=True, text=True)
            preso = r.returncode != 0
            presi += preso
            print(f"{i:2d}: {'preso' if preso else 'SOPRAVVISSUTA'}  {a[:60]!r}")
    finally:
        FILE.write_text(originale, encoding="utf-8")
    print(f"{presi}/{len(MUTAZIONI)} prese")


main()
