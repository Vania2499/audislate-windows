"""Passo 2e, punteggiatura. Per ora la regola 1: virgolette e apostrofi.

Virgolette: tutte le forme (“ ” " ‘ ’ „ «) diventano « » al livello esterno e “ ” dentro un'altra citazione
(uso italiano). Si lavora paragrafo per paragrafo e si cambia solo la forma, mai il numero di caratteri.
- Il verso di “ ” « » è chiaro dal segno; per le " dritte e le ‘ ’ conta il contesto (apre dopo spazio, inizio o
  segno d'apertura e prima di un carattere non spazio; ‘ solo se più avanti c'è un ’ che non sia un apostrofo).
- Paragrafo con " dispari, o con virgolette non chiuse/non aperte: le " dispari non si toccano; tutti i casi
  finiscono in `da_rivedere` (una citazione può continuare nel paragrafo dopo: non si indovina).
Apostrofi: ’ ʼ diventano ' sempre, ´ e ` solo tra due lettere. Il carattere ’ che chiude una ‘ non è un apostrofo.
Ogni regola è disattivabile (`Opzioni.regole_disattive`) e conta nel rapporto come `pun_<nome>`.
"""
from __future__ import annotations

from .modelli import Nota, Rapporto

REGOLE = ("virgolette", "apostrofi")

_APERTURE = frozenset("([{«“‘„—–-/")
_APOSTROFI = "’ʼ"  # sempre apostrofi, tranne l'’ che chiude una ‘
_TRA_LETTERE = "´`"


def _apre(s: str, i: int) -> bool:
    prima = s[i - 1] if i else ""
    dopo = s[i + 1] if i + 1 < len(s) else ""
    return (not prima or prima.isspace() or prima in _APERTURE) and bool(dopo) and not dopo.isspace()


def _chiusura_singola_dopo(s: str, i: int) -> bool:
    """C'è più avanti un ’ che non sia un apostrofo (tra due lettere)?"""
    for j in range(i + 1, len(s)):
        if s[j] == "’" and not (s[j - 1].isalpha() and j + 1 < len(s) and s[j + 1].isalpha()):
            return True
    return False


def _virgolette(s: str) -> tuple[str, int, str]:
    """Restituisce (testo, caratteri cambiati, problema: '' o descrizione breve)."""
    dritte = s.count('"')
    out = list(s)
    pila: list[tuple[str, str]] = []  # (segno originale, forma scritta)
    cambiati = 0
    problema = ""
    for i, ch in enumerate(s):
        nuova = None
        if ch == "«":
            pila.append((ch, "«"))
        elif ch in "“„" and not (ch == "“" and pila and pila[-1][0] == "„"):
            nuova = "«" if not pila else "“"
            pila.append((ch, nuova))
        elif ch == '"' and dritte % 2 == 0:
            if _apre(s, i):
                nuova = "«" if not pila else "“"
                pila.append((ch, nuova))
            elif pila and pila[-1][0] == '"':
                nuova = "»" if pila.pop()[1] == "«" else "”"
            elif pila:
                nuova = "»" if pila.pop()[1] == "«" else "”"
                problema = "virgolette miste"
            else:
                problema = "virgolette chiusa senza apertura"
        elif ch == "‘" and _apre(s, i) and _chiusura_singola_dopo(s, i):
            nuova = "«" if not pila else "“"
            pila.append((ch, nuova))
        elif ch == "’" and pila and pila[-1][0] == "‘" and not (
                s[i - 1].isalpha() and i + 1 < len(s) and s[i + 1].isalpha()):
            nuova = "»" if pila.pop()[1] == "«" else "”"
        elif ch in "”»" or (ch == "“" and pila and pila[-1][0] == "„"):
            if pila:
                forma = pila.pop()[1]
                nuova = "»" if forma == "«" else "”"
            else:
                nuova = "»"
                problema = "chiusura senza apertura"
        if nuova and nuova != ch:
            out[i] = nuova
            cambiati += 1
    if pila:
        problema = problema or "virgolette non chiuse"
    if dritte % 2:
        problema = "virgolette dritte dispari"
    return "".join(out), cambiati, problema


def _apostrofi(s: str) -> tuple[str, int]:
    out = list(s)
    n = 0
    for i, ch in enumerate(s):
        if ch in _APOSTROFI or (ch in _TRA_LETTERE and 0 < i < len(s) - 1
                                and s[i - 1].isalpha() and s[i + 1].isalpha()):
            out[i] = "'"
            n += 1
    return "".join(out), n


def normalizza_punteggiatura(paragrafi: list[str], rapporto: Rapporto,
                             disattive: frozenset[str] = frozenset()) -> list[str]:
    out = []
    for i, p in enumerate(paragrafi):
        if "virgolette" not in disattive:
            p, n, problema = _virgolette(p)
            rapporto.conta("pun_virgolette", n)
            if problema:
                rapporto.conta("pun_virgolette_da_rivedere")
                rapporto.da_rivedere.append(Nota("pun_virgolette", i, p[:200]))
        if "apostrofi" not in disattive:
            p, n = _apostrofi(p)
            rapporto.conta("pun_apostrofi", n)
        out.append(p)
    return out
