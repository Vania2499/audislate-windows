# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Test di project.energia: alimentazione e sistema tenuto sveglio."""
import sys
import types

import pytest

from project import energia
from project.energia import BATTERIA, RETE, SCONOSCIUTA, TieniSveglio


def finto_ctypes(ac=None, ritorno=1, errore=None):
    """Un ctypes finto in cui GetSystemPowerStatus riempie la struttura come vogliamo."""
    def prendi(stato):
        if errore:
            raise errore
        if ac is not None:
            stato.ACLineStatus = ac
        return ritorno
    kernel = types.SimpleNamespace(GetSystemPowerStatus=prendi)
    return types.SimpleNamespace(windll=types.SimpleNamespace(kernel32=kernel), byref=lambda x: x)


@pytest.mark.parametrize("ac, atteso", [(0, BATTERIA), (1, RETE), (255, SCONOSCIUTA), (7, SCONOSCIUTA)])
def test_alimentazione_dai_valori_di_windows(monkeypatch, ac, atteso):
    monkeypatch.setattr(energia, "ctypes", finto_ctypes(ac=ac))
    monkeypatch.setattr(sys, "platform", "win32")
    assert energia.alimentazione() == atteso


def test_alimentazione_lettura_fallita_o_altro_sistema(monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(energia, "ctypes", finto_ctypes(ritorno=0))
    assert energia.alimentazione() == SCONOSCIUTA
    monkeypatch.setattr(energia, "ctypes", finto_ctypes(errore=OSError("no")))
    assert energia.alimentazione() == SCONOSCIUTA
    monkeypatch.setattr(sys, "platform", "linux")
    assert energia.alimentazione() == SCONOSCIUTA


@pytest.mark.skipif(sys.platform != "win32", reason="lettura vera solo su Windows")
def test_alimentazione_vera_su_questo_computer():
    assert energia.alimentazione() in (RETE, BATTERIA)


def test_tieni_sveglio_attiva_e_rilascia_una_volta_sola():
    chiamate = []
    s = TieniSveglio(lambda flag: chiamate.append(flag) or 0)
    s.rilascia()
    assert chiamate == []                                                   # niente da rilasciare
    s.attiva()
    s.attiva()
    assert chiamate == [0x80000001] and s.attivo                            # ES_CONTINUOUS | ES_SYSTEM_REQUIRED
    s.rilascia()
    s.rilascia()
    assert chiamate == [0x80000001, 0x80000000] and not s.attivo            # ES_CONTINUOUS da solo: torna normale
    s.attiva()
    assert chiamate[-1] == 0x80000001


@pytest.mark.skipif(sys.platform != "win32", reason="chiamata vera solo su Windows")
def test_tieni_sveglio_con_la_chiamata_vera_non_da_errori():
    s = TieniSveglio()
    s.attiva()
    s.rilascia()
