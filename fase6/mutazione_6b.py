# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Prova di mutazione del passo 6b: toglie un controllo alla volta da project/condivisione.py e lancia i test.
Uso: .venv\\Scripts\\python.exe fase6\\mutazione_6b.py [da] [a]   (indici dei mutanti, per spezzare la prova)
Ripristina sempre il file originale. Stampa solo il nome del mutante e se i test lo hanno preso."""
import subprocess
import sys
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
FILE = RADICE / "project" / "condivisione.py"

MUTANTI = [
    ("esporta anche se mancano capitoli", "    if not pronti or (mancanti and not solo_pronti):", "    if not pronti:"),
    ("numerazione con l'ordine del progetto", 'base = f"{posizione:02d}_{nome_sicuro(titolo)}"', 'base = f"{c.ordine + 1:02d}_{nome_sicuro(titolo)}"'),
    ("chapterIndex da 1 invece che da 0", '"chapterIndex": v.posizione - 1,', '"chapterIndex": v.posizione,'),
    ("caratteri in punti di codice invece di UTF-16", '    return len(testo.encode("utf-16-le")) // 2', "    return len(testo)"),
    ("id di condivisione non scritto", '"id": libro.id_condivisione,', '"id": "",'),
    ("la copertina ridotta non ha la precedenza", "    candidati = [ridotta] if ridotta.is_file() else []", "    candidati = []"),
    ("un PNG chiamato cover.jpg", '("cover.jpg" if tipo == "jpeg" else "cover.png")', '"cover.jpg"'),
    ("avanzi .parziale non ripuliti nello zip",
     "    finally:\n        parziale.unlink(missing_ok=True)\n    return EsitoEsportazione(destinazione, len(voci), saltati, destinazione.stat()",
     "    finally:\n        pass\n    return EsitoEsportazione(destinazione, len(voci), saltati, destinazione.stat()"),
    ("file compresso sparito non riconosciuto", "        elif not progetto.percorso(r.file).is_file():\n            sparito.append", "        elif False:\n            sparito.append"),
    ("libro importato esportato lo stesso", '    if progetto.libro().origine != "creato":', "    if False:"),
    ("spazio non controllato nello zip",
     "    destinazione = Path(destinazione)\n    _controlla_spazio(destinazione, _byte(progetto, voci, copertina, testi))\n    parziale",
     "    destinazione = Path(destinazione)\n    parziale"),
    ("cartella esistente sovrascritta", "    if destinazione.exists():\n        raise EsportazioneNonValida(\"La cartella", "    if False:\n        raise EsportazioneNonValida(\"La cartella"),
    ("M4B obsoleto esportato lo stesso", "    if segnalati:\n        raise CompressioneObsoleta(segnalati)", "    if False:\n        raise CompressioneObsoleta(segnalati)"),
    ("annullamento ignorato nello zip", "            for i, v in enumerate(voci):\n                _controlla_annullo(annulla)\n                z.write",
     "            for i, v in enumerate(voci):\n                z.write"),
    ("paragrafi separati da un solo a capo", '    return "\\n\\n".join(" ".join(parti)', '    return "\\n".join(" ".join(parti)'),
    ("titolo non ripulito nei metadati", '"title": pulisci(libro.titolo, MAX_TITOLO),', '"title": libro.titolo,'),
    ("nessun avviso per Opus", '    if formato == "opus":\n        avvisi.append(AVVISO_OPUS)', "    if formato == \"opus\":\n        pass"),
    ("capitoli saltati non segnalati", '    if saltati:\n        avvisi.append(', "    if False:\n        avvisi.append("),
]


def main() -> None:
    da = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    a = int(sys.argv[2]) if len(sys.argv) > 2 else len(MUTANTI)
    originale = open(FILE, encoding="utf-8", newline="").read()
    crlf = "\r\n" in originale
    try:
        for i, (nome, vecchio, nuovo) in enumerate(MUTANTI):
            if not da <= i < a:
                continue
            if crlf:
                vecchio, nuovo = vecchio.replace("\n", "\r\n"), nuovo.replace("\n", "\r\n")
            if originale.count(vecchio) != 1:
                print(f"[{i}] {nome}: PUNTO NON TROVATO O NON UNICO ({originale.count(vecchio)})", flush=True)
                continue
            open(FILE, "w", encoding="utf-8", newline="").write(originale.replace(vecchio, nuovo))
            r = subprocess.run([sys.executable, "-m", "pytest", "tests/test_project_condivisione.py", "-q", "-x", "-p", "no:cacheprovider"],
                               cwd=RADICE, capture_output=True, text=True, encoding="utf-8", errors="replace")
            ultima = (r.stdout.strip().splitlines() or ["?"])[-1]
            print(f"[{i}] {nome}: {'PRESO' if r.returncode != 0 else 'SOPRAVVISSUTO'} ({ultima})", flush=True)
    finally:
        open(FILE, "w", encoding="utf-8", newline="").write(originale)


if __name__ == "__main__":
    main()
