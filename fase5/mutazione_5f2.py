# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Prova di mutazione del passo 5f-2: toglie un controllo alla volta da project/compressione.py e lancia i test.
Uso: .venv\\Scripts\\python.exe fase5\\mutazione_5f2.py [da] [a]   (indici dei mutanti, per spezzare la prova)
Ripristina sempre il file originale. Stampa solo il nome del mutante e se i test lo hanno preso."""
import shutil
import subprocess
import sys
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
FILE = RADICE / "project" / "compressione.py"

MUTANTI = [
    ("comprimi_capitolo rifa in silenzio un obsoleto",
     "        if not rifai:\n            motivo = MOTIVO_CAMBIATO if progetto.percorso(precedente.file).is_file() else MOTIVO_FILE_SPARITO\n            raise CompressioneObsoleta([Obsoleto(ordine,",
     "        if False:\n            motivo = MOTIVO_CAMBIATO if progetto.percorso(precedente.file).is_file() else MOTIVO_FILE_SPARITO\n            raise CompressioneObsoleta([Obsoleto(ordine,"),
    ("impronta capitolo senza bitrate", 'formato, bitrate, _testo_normalizzazione(normalizza), tag.titolo', 'formato, _testo_normalizzazione(normalizza), tag.titolo'),
    ("impronta capitolo senza firma del WAV", "tag.traccia, tag.totale, _hash_copertina(copertina), _firma_wav(wav)])", "tag.traccia, tag.totale, _hash_copertina(copertina)])"),
    ("impronta capitolo senza copertina", "tag.traccia, tag.totale, _hash_copertina(copertina), _firma_wav(wav)])", "tag.traccia, tag.totale, _firma_wav(wav)])"),
    ("impronta capitolo senza normalizzazione", "formato, bitrate, _testo_normalizzazione(normalizza), tag.titolo", "formato, bitrate, tag.titolo"),
    ("impronta capitolo senza titolo", "_testo_normalizzazione(normalizza), tag.titolo, tag.album,", "_testo_normalizzazione(normalizza), tag.album,"),
    ("traccia = ordine invece del posto tra i letti", "traccia=letti.index(ordine) + 1", "traccia=ordine"),
    ("nome file con l'ordine senza +1", 'f"{ordine + 1:02d}_{nome_sicuro(titolo)}{estensione}"', 'f"{ordine:02d}_{nome_sicuro(titolo)}{estensione}"'),
    ("il vecchio file non si toglie dopo la rifacitura",
     "    if precedente is not None and precedente.file != relativo:\n        progetto.percorso(precedente.file).unlink(missing_ok=True)  # il nuovo è pronto e registrato",
     "    if False:\n        progetto.percorso(precedente.file).unlink(missing_ok=True)  # il nuovo è pronto e registrato"),
    ("normalizzazione non passata al codificatore capitolo", "normalizza=opzioni.normalizza, annulla=annulla)\n    n = r.normalizzazione\n    progetto.segna_compresso",
     "annulla=annulla)\n    n = r.normalizzazione\n    progetto.segna_compresso"),
    ("copertina non passata al codificatore capitolo", "Opzioni(formato.nome, bitrate), tag=tag, copertina=copertina,", "Opzioni(formato.nome, bitrate), tag=tag, copertina=None,"),
    ("M4B senza regola del libro completo", "    if not letti or mancanti:\n        raise LibroIncompleto", "    if False:\n        raise LibroIncompleto"),
    ("M4B rifatto in silenzio se obsoleto",
     "        if not rifai:\n            motivo = MOTIVO_CAMBIATO if progetto.percorso(precedente.file).is_file() else MOTIVO_FILE_SPARITO\n            raise CompressioneObsoleta([Obsoleto(None,",
     "        if False:\n            motivo = MOTIVO_CAMBIATO if progetto.percorso(precedente.file).is_file() else MOTIVO_FILE_SPARITO\n            raise CompressioneObsoleta([Obsoleto(None,"),
    ("impronta M4B senza i WAV", "        parti += [ordine, titolo, _firma_wav(wav)]", "        parti += [ordine, titolo]"),
    ("impronta M4B senza bitrate", 'libro = progetto.libro()\n    parti = [VERSIONE_IMPRONTA, "m4b", bitrate, ', 'libro = progetto.libro()\n    parti = [VERSIONE_IMPRONTA, "m4b", '),
    ("M4B senza normalizzazione", "bitrate, normalizza=opzioni.normalizza,\n                 annulla=annulla, avanzamento=avanzamento)", "bitrate,\n                 annulla=annulla, avanzamento=avanzamento)"),
    ("comprimi_libro non passa rifai_obsoleti", "copertina=copertina, rifai=rifai_obsoleti, annulla=annulla)", "copertina=copertina, rifai=False, annulla=annulla)"),
    ("comprimi_libro non controlla l'annullo", "        _controlla_annullo(annulla)\n        if avanzamento:\n            avanzamento(i, len(pronti))", "        if avanzamento:\n            avanzamento(i, len(pronti))"),
    ("comprimi_libro si ferma al primo obsoleto invece di continuare", "            obsoleti += e.obsoleti\n            continue", "            obsoleti += e.obsoleti\n            break"),
    ("da_rifare non confronta le impronte dei capitoli", "        if attesa != r.impronta:", "        if False:"),
    ("da_rifare non confronta l'impronta del M4B", "!= riga_m4b.impronta:", "== riga_m4b.impronta and False:"),
    ("copertina ridotta sempre rifatta", "        if uscita.is_file() and uscita.stat().st_mtime >= originale.stat().st_mtime:", "        if False:"),
]


def main() -> None:
    da = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    a = int(sys.argv[2]) if len(sys.argv) > 2 else len(MUTANTI)
    originale = FILE.read_text(encoding="utf-8")
    copia = FILE.with_suffix(".py.orig")
    shutil.copy(FILE, copia)
    try:
        for i, (nome, vecchio, nuovo) in enumerate(MUTANTI):
            if not da <= i < a:
                continue
            if originale.count(vecchio) != 1:
                print(f"[{i}] {nome}: PUNTO NON TROVATO O NON UNICO ({originale.count(vecchio)})")
                continue
            FILE.write_text(originale.replace(vecchio, nuovo), encoding="utf-8")
            r = subprocess.run([sys.executable, "-m", "pytest", "tests/test_project_compressione.py", "-q", "-x", "-p", "no:cacheprovider"],
                               cwd=RADICE, capture_output=True, text=True, encoding="utf-8", errors="replace")
            ultima = (r.stdout.strip().splitlines() or ["?"])[-1]
            print(f"[{i}] {nome}: {'PRESO' if r.returncode != 0 else 'SOPRAVVISSUTO'} ({ultima})", flush=True)
    finally:
        FILE.write_text(originale, encoding="utf-8")
        copia.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
