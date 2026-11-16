# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Genera i vettori di prova condivisi tra Python e Kotlin: tests/vettori/<lingua>.json (Fase A2 dell'Android).

Ogni file contiene gli ingressi e le uscite del motore Python per un pacchetto lingua: funzioni dei numeri su
intervalli e casi di bordo, e frasi per abbreviazioni, romani e numeri. Il motore Kotlin deve dare le stesse uscite.
ATTENZIONE: sono le uscite di Python, non un giudizio di correttezza: servono a garantire che le due app si comportino
allo stesso modo (per la correttezza ci sono l'oracolo num2words e i test dei pacchetti).

Uso:  .venv\\Scripts\\python.exe tools/genera_vettori_lingue.py [--controlla]
Con --controlla non scrive: dice se i file sono aggiornati (esce con 1 se no).
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
if str(RADICE) not in sys.path:
    sys.path.insert(0, str(RADICE))

from textprep.lingue import carica_incorporato  # noqa: E402
from textprep.lingue.abbreviazioni import espandi_abbreviazioni_lingua  # noqa: E402
from textprep.lingue.caricatore import CARTELLA_INCORPORATI  # noqa: E402
from textprep.lingue.numeri import (anno, cardinale_di_pacchetto, decimale, espandi_numeri_lingua, importo,  # noqa: E402
                                    orario, ordinale, percento)
from textprep.modelli import Rapporto  # noqa: E402

DESTINAZIONE = RADICE / "tests" / "vettori"
LINGUE = ("en", "fr", "es", "de")

# Frasi per lingua: (testo, categorie disattivate). Abbreviazioni e numeri usano le stesse frasi.
FRASI_COMUNI = [
    "", "Nessun numero qui.", "Call 555-1234 or 2020-05-17.", "Version 2.0 of 3 items.", "Room 007.", "A 1234567890123456789012 B.",
]
FRASI = {
    "en": [
        "Mr. Darcy met Dr. Smith, etc. Then they left.", "apples, pears, etc., and plums", "and so on, etc.",
        "See p. 12 and pp. 14, fig. 3, vol. IV, ch. IV and ch. of the book.", "e.g. this and i.e. that", "J. Austen wrote it.",
        "Mr Darcy and Mrs. Bennet and Ms. Lucas", "Prof. Higgins and Capt. Hook and Gen. Lee", "St. Paul's and no. 5",
        "Chapter XIV began in 1861.", "In 1998 she paid $5.50 at 3:15 and again at 12:00 and 0:05.",
        "She was 21st in line, 50% sure, 3.14 times, 1st, 2nd, 3rd, 4th, 11th, 12th.", "12,345 people paid €1,000,000 or £0.99.",
        "It cost $1.5 million; about 2.5 billion.", "Since 2001 and until 1066, before 1999, in May 2020.", "Part III, Book II, Act V.",
    ],
    "fr": [
        "M. Dupont et Mme Martin, etc. Puis ils partirent.", "Dr Bernard, Mlle Claire et Mme. Roux", "voir p. 12, pp. 14 et fig. 3",
        "cf. page 5, c.-à-d. ceci", "Le 1er mai 1998, il a payé 5,50 € à 14h30 et à 14:05.", "Chapitre XIV, Partie II, Livre III, XIXe siècle.",
        "Le 21e siècle, la 2e fois, le 3e, 50 %, 3,14 fois.", "12 345 personnes ont payé 1 000 000 € ou 2.000.000 €.",
        "En 1998, depuis 1066, avant 2001, en mai 2020.", "Il est minuit, midi et une heure, 1:00, 21:21, 0:00, 12:00.",
        "80 et 81 et 91 et 71 et 200 et 201 et 1000.",
    ],
    "es": [
        "El Sr. García y la Sra. López, etc. Luego se fueron.", "Dr. Pérez y Dña. Ana", "véase p. 12, pp. 14 y fig. 3",
        "Capítulo XIV, Parte II, Libro III, siglo XX.", "El 1º de mayo de 1998 pagó 5,50 € a las 14:30 y a las 1:00.",
        "El 2º piso, la 3ª vez, el 21º, 50 %, 3,14 veces.", "12.345 personas pagaron 1.000.000 € o 2.000.000 €.",
        "En 1998, desde 1066, antes de 2001, en mayo de 2020.", "21 y 31 y 100 y 101 y 1000 y 1001 y 21000.",
        "Es medianoche, mediodía y la una, 13:01, 21:21, 0:00, 12:00.",
    ],
    "de": [
        "Hr. Müller und Dr. Schmidt, usw. Dann gingen sie.", "vgl. S. 12, ca. 5, bzw. Nr. 7 und Abb. 3", "Kap. IV, Bd. II, Art. 5",
        "Am 3. Mai 1998 zahlte er 5,50 € um 14:30 Uhr und um 1:00 und 12:00 und 0:00.", "Kapitel XIV, Teil II, Buch III.",
        "1.234 Menschen zahlten 1.000.000 € oder 2.000.000 €.", "21 und 100 und 101 und 1000 und 1001 und 21000 und 1000000.",
        "Im Jahr 1998, seit 1066, vor 2001, im Mai 2020.", "50 %, 3,14 Mal, 1,5 Millionen.",
    ],
}
DISATTIVATE = {"en": ["valuta"], "fr": ["orario"], "es": ["romano"], "de": ["percento"]}


def _prova(f, *args):
    """Uscita della funzione, o None se solleva ValueError/TypeError (il motore Kotlin deve sollevare lo stesso errore)."""
    try:
        return f(*args)
    except (ValueError, TypeError):
        return None


def _cardinali_ingresso() -> list[int]:
    n = set(range(0, 1201)) | set(range(1200, 20001, 101))
    n |= {999, 1000, 1001, 1999, 2000, 9999, 10000, 99999, 100000, 100001, 999999, 1000000, 1000001, 1999999, 2000000,
          10 ** 9, 10 ** 9 + 1, 10 ** 12, 10 ** 15, 10 ** 15 + 7, 10 ** 18, 10 ** 21, 10 ** 30, -1, -21, -1000}
    return sorted(n)


def _vettori_pacchetto(lingua: str) -> dict:
    pacchetto = carica_incorporato(lingua)
    num = pacchetto.numeri
    f: dict[str, list] = {}
    f["cardinale"] = [[n, _prova(cardinale_di_pacchetto, n, pacchetto)] for n in _cardinali_ingresso()]
    if "ordinali" in num:
        ordini = sorted(set(range(0, 201)) | {1000, 1001, 2000, 10 ** 6, 10 ** 6 + 1, 10 ** 9, -1})
        f["ordinale"] = [[n, fem, _prova(ordinale, n, pacchetto, fem)] for n in ordini for fem in (False, True)]
    if "anni" in num:
        anni = sorted(set(range(1000, 2100, 3)) | {0, 1, 99, 100, 999, 1000, 1066, 1100, 1900, 1999, 2000, 2001, 2009, 2010, 2025, 2099, 2100})
        f["anno"] = [[n, _prova(anno, n, pacchetto)] for n in anni]
    testi_dec = ["0", "3.14", "-2.5", "100", "0.05", "12.345", "-0", "007", "abc", "1.", ".5", "1,5", "", "9" * 30]
    if "decimali" in num:
        f["decimale"] = [[t, _prova(decimale, t, pacchetto)] for t in testi_dec]
    if "percento" in num:
        f["percento"] = [[t, _prova(percento, t, pacchetto)] for t in testi_dec]
    if "valute" in num:
        importi = ["0", "1", "1.5", "12.99", "0.99", "0.01", "21", "21.21", "1000000", "2000000", "2000000.50", "5.555", "x", "", "1.", "100"]
        f["importo"] = [[t, s, _prova(importo, t, s, pacchetto)] for s in list(num["valute"]["simboli"]) + ["#"] for t in importi]
    if "orari" in num:
        minuti = (0, 1, 5, 9, 10, 15, 21, 30, 45, 59)
        casi = [(h, m) for h in range(24) for m in minuti] + [(24, 0), (0, 60), (-1, 0), (12, -1)]
        f["orario"] = [[h, m, _prova(orario, h, m, pacchetto)] for h, m in casi]

    frasi = FRASI_COMUNI + FRASI[lingua]
    testi: dict[str, list] = {"abbreviazioni": [], "numeri": []}
    for frase in frasi:
        for chiave, funzione in (("abbreviazioni", espandi_abbreviazioni_lingua), ("numeri", espandi_numeri_lingua)):
            r = Rapporto()
            out = funzione([frase], pacchetto, r)[0]
            testi[chiave].append({"in": frase, "out": out, "conti": dict(sorted(r.contatori.items()))})
    for chiave, funzione in (("abbreviazioni", espandi_abbreviazioni_lingua), ("numeri", espandi_numeri_lingua)):
        disattive = frozenset(DISATTIVATE[lingua] + (["titolo"] if chiave == "abbreviazioni" else []))
        for frase in FRASI[lingua]:
            r = Rapporto()
            out = funzione([frase], pacchetto, r, disattive)[0]
            testi[chiave].append({"in": frase, "out": out, "conti": dict(sorted(r.contatori.items())), "disattive": sorted(disattive)})

    sorgente = (CARTELLA_INCORPORATI / f"{lingua}.json").read_bytes().replace(b"\r\n", b"\n")
    return {"lingua": lingua, "pacchetto": {"versione": pacchetto.versione, "sha256_lf": hashlib.sha256(sorgente).hexdigest()},
            "funzioni": f, "testi": testi}


def _serializza(v: dict) -> str:
    """Un elemento per riga, così le differenze in git si leggono."""
    righe = ["{", f'"lingua": {json.dumps(v["lingua"])},', f'"pacchetto": {json.dumps(v["pacchetto"])},', '"funzioni": {']
    blocchi = []
    for nome, voci in v["funzioni"].items():
        corpo = ",\n".join(json.dumps(x, ensure_ascii=False, separators=(",", ":")) for x in voci)
        blocchi.append(f'{json.dumps(nome)}: [\n{corpo}\n]')
    righe.append(",\n".join(blocchi))
    righe.append("},")
    righe.append('"testi": {')
    blocchi = []
    for nome, voci in v["testi"].items():
        corpo = ",\n".join(json.dumps(x, ensure_ascii=False, separators=(",", ":")) for x in voci)
        blocchi.append(f'{json.dumps(nome)}: [\n{corpo}\n]')
    righe.append(",\n".join(blocchi))
    righe.append("}")
    righe.append("}")
    return "\n".join(righe) + "\n"


def main(argv: list[str]) -> int:
    controlla = "--controlla" in argv
    DESTINAZIONE.mkdir(parents=True, exist_ok=True)
    vecchi = 0
    for lingua in LINGUE:
        testo = _serializza(_vettori_pacchetto(lingua))
        json.loads(testo)  # deve restare JSON valido
        percorso = DESTINAZIONE / f"{lingua}.json"
        attuale = percorso.read_bytes().decode("utf-8").replace("\r\n", "\n") if percorso.is_file() else None
        if attuale == testo:
            print(f"{lingua}: aggiornato ({len(testo.encode('utf-8')) // 1024} KB)")
            continue
        vecchi += 1
        if controlla:
            print(f"{lingua}: DA RIGENERARE")
        else:
            percorso.write_bytes(testo.encode("utf-8"))
            print(f"{lingua}: scritto ({len(testo.encode('utf-8')) // 1024} KB)")
    return 1 if (controlla and vecchi) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
