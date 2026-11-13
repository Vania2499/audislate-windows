# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Test del passo 4e (parte A): il criterio della Fase 4 con i motori veri, nel processo di conversione separato.

Chiudendo l'app a metà capitolo, la conversione riparte senza rifare i capitoli completati né gli spezzoni già salvati.
Due modi di chiudere: normale (stdin chiuso: il processo finisce lo spezzone in corso e salva) e crollo brusco (il processo
viene terminato). Si controlla ciò che il database e i file dicono; mai l'uguaglianza dell'audio, perché i motori non sono
ripetibili. Si saltano se i modelli non ci sono.
"""
import hashlib
import time
import wave

import numpy as np
import pytest

from conftest import CARTELLE_FASE0
from engines import KOKORO_MULTILINGUA, PIPER_PAOLA
from engines.scarico import modello_presente
from extractors.modelli import Book, Chapter
from project import Configurazione, Conversione, Progetto, lavoratore_vivo, prepara_ripresa
from project.sintesi import SUFFISSO_TEMPORANEO
from test_project_sintesi import paragrafo
from textprep import prepara_libro

pytestmark = pytest.mark.modelli


def radice_modelli(definizione):
    """None = cartella dati dell'utente; altrimenti la cartella di Fase 0; se manca, la prova si salta."""
    if modello_presente(definizione):
        return None
    radice = CARTELLE_FASE0[definizione.id]
    if modello_presente(definizione, radice):
        return radice
    pytest.skip(f"Modello «{definizione.nome}» non trovato: prova saltata")


def libro(n1, n2, n3):
    def capitolo(ordine, titolo, n, inizio):
        testo = "\n\n".join(paragrafo(inizio + i) for i in range(n))
        return Chapter(titolo, f"{titolo}\n\n{testo}", ordine, f"epub:{ordine}.xhtml")
    return prepara_libro(Book("Libro di prova", "Autrice", "it", capitoli=[
        capitolo(1, "Il vecchio", n1, 0), capitolo(2, "Il fiume", n2, 20), capitolo(3, "La fine", n3, 40)]))


def aspetta(condizione, timeout):
    fine = time.time() + timeout
    while time.time() < fine:
        if condizione():
            return True
        time.sleep(0.02)
    raise AssertionError("condizione non raggiunta in tempo")


def righe_spezzoni(p, ordine):
    """Tutto ciò che il database sa degli spezzoni di un capitolo, tempi compresi."""
    return p._con.execute("SELECT indice, impronta, durata_s, lavoro_s, fatto_il FROM spezzone WHERE capitolo = ? "
                          "ORDER BY indice", (ordine,)).fetchall()


def sha256(percorso):
    return hashlib.sha256(percorso.read_bytes()).hexdigest()


def audio_vero(percorso):
    """Il WAV si apre, ha dei campioni e non è silenzio: (durata, ampiezza massima, ampiezza efficace)."""
    with wave.open(str(percorso), "rb") as w:
        frequenza, n = w.getframerate(), w.getnframes()
        campioni = np.frombuffer(w.readframes(n), dtype="<i2").astype(np.float64)
    assert len(campioni) == n and n > 0 and np.isfinite(campioni).all()
    return n / frequenza, float(np.abs(campioni).max()), float(np.sqrt((campioni ** 2).mean()))


CASI = [
    pytest.param("piper_paola", PIPER_PAOLA, (3, 8, 3), "chiudi", id="piper-chiusura-normale"),
    pytest.param("piper_paola", PIPER_PAOLA, (3, 8, 3), "crollo", id="piper-crollo"),
    pytest.param("kokoro_if_sara", KOKORO_MULTILINGUA, (1, 4, 1), "chiudi", id="kokoro-chiusura-normale"),
    pytest.param("kokoro_if_sara", KOKORO_MULTILINGUA, (1, 4, 1), "crollo", id="kokoro-crollo"),
]


@pytest.mark.parametrize("voce, definizione, forma, chiusura", CASI)
def test_chiudo_a_meta_capitolo_e_riprendo_senza_rifare(tmp_path, voce, definizione, forma, chiusura):
    radice = radice_modelli(definizione)
    cartella = tmp_path / "p"
    Progetto.crea(cartella, libro(*forma), Configurazione(voce)).chiudi()

    c = Conversione(cartella, modelli=radice)
    c.avvia_prossimi(None)
    with Progetto.apri(cartella) as p:
        aspetta(lambda: p.avanzamento_capitolo(2)[0] >= 2, 300)             # il capitolo 1 è finito e il 2 è a metà
        if chiusura == "chiudi":
            assert c.chiudi(120) and c.controlla().stato == "interrotto" and c.processo.returncode == 0
        else:
            c.processo.kill()                                               # come un crollo del computer o dell'app
            c.processo.wait(timeout=30)
            assert c.controlla().stato == "errore"
        assert not lavoratore_vivo(cartella)

        ch1 = p.capitolo(1)
        assert ch1.stato == "completato"
        file1 = p.percorso(ch1.file)
        hash1, righe1, righe2_prima = sha256(file1), righe_spezzoni(p, 1), righe_spezzoni(p, 2)
        fatti_2 = [r for r in righe2_prima if r[1] is not None]
        assert 2 <= len(fatti_2) < len(righe2_prima) and p.capitolo(2).stato == "in_corso"
        assert p.capitolo(3).stato == "da_fare"

        d = Conversione(cartella, modelli=radice)
        assert prepara_ripresa(cartella) == [2, 3]                          # il capitolo 1 non è da rifare
        d.avvia_prossimi(None)
        assert d.attendi(400) and d.controlla().stato == "completato"

        # il capitolo 1 è intatto: stesso file, stesse righe, stessi tempi
        assert p.capitolo(1) == ch1 and sha256(file1) == hash1 and righe_spezzoni(p, 1) == righe1
        # gli spezzoni del capitolo 2 già salvati non sono stati rifatti: stessa impronta, stessi tempi, stesso istante
        dopo = {r[0]: r for r in righe_spezzoni(p, 2)}
        assert all(dopo[r[0]] == r for r in fatti_2)
        # ora è tutto finito e coerente
        assert [p.capitolo(o).stato for o in (1, 2, 3)] == ["completato"] * 3
        for ordine in (2, 3):
            cap = p.capitolo(ordine)
            durata, massimo, efficace = audio_vero(p.percorso(cap.file))
            spezzoni = p.spezzoni(ordine)
            attesa = sum(s.durata_s for s in spezzoni) + sum(s.pausa_dopo_s for s in spezzoni)
            assert durata == pytest.approx(attesa, abs=0.05) and cap.durata_s == pytest.approx(durata, abs=0.05)
            assert massimo > 1000 and efficace > 100                        # è parlato, non silenzio
        assert not list(cartella.rglob("*" + SUFFISSO_TEMPORANEO))
        assert not list((cartella / "spezzoni").rglob("*.wav"))             # i file degli spezzoni sono stati liberati
        assert not lavoratore_vivo(cartella)
