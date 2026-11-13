# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Test del passo 5f-2, parte senza FFmpeg: nomi dei file come l'app Android (NN_titolo.ext)."""
import pytest

from project.compressione import MAX_TITOLO_FILE, nome_file_capitolo, nome_file_m4b, nome_sicuro


def test_caratteri_fuori_da_az_09_trattino_diventano_sottolineatura():
    assert nome_sicuro("Il vecchio") == "Il_vecchio"
    assert nome_sicuro("Perché è così?") == "Perch____cos__"  # ogni carattere fuori dall'elenco, accentate comprese
    assert nome_sicuro("a-b_c9") == "a-b_c9"
    assert nome_sicuro("../../evil\\x:y") == "______evil_x_y"  # nessun separatore di percorso possibile


def test_taglio_a_35_caratteri_e_titolo_vuoto():
    assert nome_sicuro("x" * 100) == "x" * MAX_TITOLO_FILE and len(nome_sicuro("x" * 100)) == 35
    assert nome_sicuro("") == "capitolo"
    assert nome_sicuro("   ") == "___"  # come Android: prima si sostituisce, poi si guarda se è vuoto


def test_numero_da_ordine_piu_uno_con_almeno_due_cifre():
    assert nome_file_capitolo(0, "Inizio", ".m4a") == "01_Inizio.m4a"
    assert nome_file_capitolo(8, "Nove", ".opus") == "09_Nove.opus"
    assert nome_file_capitolo(99, "Cento", ".m4a") == "100_Cento.m4a"  # come %02d: oltre 99 cresce


def test_nome_del_m4b_dal_libro():
    assert nome_file_m4b("I promessi sposi") == "I_promessi_sposi.m4b"
    assert nome_file_m4b("") == "capitolo.m4b"
    assert len(nome_file_m4b("y" * 200)) == 60 + len(".m4b")


@pytest.mark.parametrize("titolo", ["a/b", "a\\b", "..", "con:due", "nul", "tab\tqui", "emoji 😀"])
def test_il_nome_non_contiene_mai_separatori_o_caratteri_strani(titolo):
    nome = nome_file_capitolo(1, titolo, ".m4a")
    assert all(c.isalnum() or c in "_-." for c in nome) and "/" not in nome and "\\" not in nome and ".." not in nome
