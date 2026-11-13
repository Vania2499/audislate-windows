# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 9c: motore Google Cloud TTS con HTTP finto (nessuna rete, nessuna chiave vera, nessun testo di libri)."""
import base64
import io
import json
import wave

import numpy as np
import pytest

from engines import GoogleEngine, Impostazioni
from engines.errori import CaricamentoFallito, ImpostazioneNonValida, ProviderNonDisponibile, SintesiFallita
from engines.google import ATTESE_S, TENTATIVI, URL, VOCI_GOOGLE
from project import quote

CHIAVE = "chiave-finta-per-prove-9c"
TESTO = "Questa è una frase di prova abbastanza lunga per il controllo."


@pytest.fixture(autouse=True)
def quote_isolate(tmp_path, monkeypatch):
    monkeypatch.setattr(quote, "percorso_quote", lambda: tmp_path / "quote.json")
    return tmp_path / "quote.json"


def wav_base64(secondi=2.0, frequenza=24000, canali=1, ampiezza=1000):
    n = int(secondi * frequenza)
    dati = np.full(n * canali, ampiezza, dtype="<i2").tobytes()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(canali)
        w.setsampwidth(2)
        w.setframerate(frequenza)
        w.writeframes(dati)
    return base64.b64encode(buf.getvalue()).decode()


def risposta_ok(**kw):
    return 200, json.dumps({"audioContent": wav_base64(**kw)}).encode()


class HttpFinto:
    def __init__(self, *risposte):
        self.risposte = list(risposte)
        self.chiamate = []

    def __call__(self, url, corpo, intestazioni, timeout):
        self.chiamate.append((url, json.loads(corpo), dict(intestazioni)))
        r = self.risposte.pop(0) if len(self.risposte) > 1 else self.risposte[0]
        if isinstance(r, Exception):
            raise r
        return r


def motore(http, attese=None, chiave=CHIAVE):
    return GoogleEngine(http=http, attendi=(attese.append if attese is not None else lambda s: None), chiave=chiave)


def sintetizza(m, testo=TESTO, voce="it-IT-Neural2-A"):
    with m:
        return m.sintetizza(testo, voce, 1, 1)


def test_sintesi_ok_audio_richiesta_e_quota(quote_isolate):
    http = HttpFinto(risposta_ok(secondi=2.0))
    audio = sintetizza(motore(http))
    assert audio.frequenza == 24000 and abs(audio.durata - 2.0) < 0.01
    assert audio.campioni.dtype == np.float32 and abs(float(audio.campioni[0]) - 1000 / 32768) < 1e-6
    url, corpo, intest = http.chiamate[0]
    assert url == URL and CHIAVE not in url
    assert corpo["voice"] == {"languageCode": "it-IT", "name": "it-IT-Neural2-A"}
    assert corpo["audioConfig"] == {"audioEncoding": "LINEAR16"} and corpo["input"] == {"text": TESTO}
    assert intest["x-goog-api-key"] == CHIAVE
    assert quote.leggi_uso().totale == len(TESTO)


def test_quota_per_famiglia_giusta(quote_isolate):
    sintetizza(motore(HttpFinto(risposta_ok())), voce="it-IT-Chirp3-HD-Aoede")
    sintetizza(motore(HttpFinto(risposta_ok())), voce="it-IT-Standard-A")
    uso = quote.leggi_uso()
    assert uso.totale == 2 * len(TESTO)
    dati = json.loads(quote_isolate.read_text(encoding="utf-8"))["mesi"][quote.mese_corrente()]
    assert dati == {quote.CHIRP: len(TESTO), quote.STANDARD: len(TESTO)}


def test_stereo_diventa_mono():
    audio = sintetizza(motore(HttpFinto(risposta_ok(canali=2))))
    assert audio.campioni.ndim == 1 and abs(audio.durata - 2.0) < 0.01


def test_quota_non_si_somma_se_fallisce(quote_isolate):
    for risposta in [(403, b""), (500, b""), (200, b"non json"), (200, b'{"audioContent": ""}')]:
        with pytest.raises(SintesiFallita):
            sintetizza(motore(HttpFinto(risposta)))
    assert not quote_isolate.exists()


@pytest.mark.parametrize("stato", [400, 401, 403, 404])
def test_errori_client_senza_nuovi_tentativi(stato):
    http = HttpFinto((stato, b'{"error": {"message": "dettaglio che non va riportato"}}'))
    attese = []
    with pytest.raises(SintesiFallita) as e:
        sintetizza(motore(http, attese))
    assert len(http.chiamate) == 1 and attese == []
    assert str(stato) in str(e.value) and "dettaglio" not in str(e.value)
    assert CHIAVE not in str(e.value) and TESTO not in str(e.value)


def test_429_poi_successo_con_attese():
    http = HttpFinto((429, b""), (503, b""), risposta_ok())
    attese = []
    audio = sintetizza(motore(http, attese))
    assert len(http.chiamate) == 3 and attese == list(ATTESE_S[:2]) and audio.durata > 1


def test_500_persistente_si_ferma_dopo_i_tentativi():
    http = HttpFinto((500, b""))
    attese = []
    with pytest.raises(SintesiFallita) as e:
        sintetizza(motore(http, attese))
    assert len(http.chiamate) == TENTATIVI and attese == list(ATTESE_S)
    assert "Mi fermo senza cambiare voce" in str(e.value) and TESTO not in str(e.value)


def test_rete_assente():
    http = HttpFinto(OSError(f"dettaglio con {TESTO} e {CHIAVE}"))
    with pytest.raises(SintesiFallita) as e:
        sintetizza(motore(http))
    assert len(http.chiamate) == TENTATIVI and "rete" in str(e.value)
    assert CHIAVE not in str(e.value) and TESTO not in str(e.value)


def test_risposta_non_valida_non_rivela_contenuto():
    segreto = "contenuto-segreto-di-google"
    with pytest.raises(SintesiFallita) as e:
        sintetizza(motore(HttpFinto((200, json.dumps({"audioContent": segreto}).encode()))))
    assert segreto not in str(e.value) and "non valida" in str(e.value)


def test_audio_troppo_breve_per_il_testo():
    with pytest.raises(SintesiFallita):
        sintetizza(motore(HttpFinto(risposta_ok(secondi=0.2))))


def test_senza_chiave_errore_chiaro(monkeypatch):
    monkeypatch.setattr("engines.google.leggi_chiave", lambda: None)
    m = GoogleEngine(http=HttpFinto(risposta_ok()))
    with pytest.raises(CaricamentoFallito, match="chiave"):
        m.carica()
    assert not m.caricato


def test_chiave_dal_deposito(monkeypatch):
    monkeypatch.setattr("engines.google.leggi_chiave", lambda: CHIAVE)
    http = HttpFinto(risposta_ok())
    with GoogleEngine(http=http, attendi=lambda s: None) as m:
        m.sintetizza(TESTO)
    assert http.chiamate[0][2]["x-goog-api-key"] == CHIAVE


def test_chiave_dimenticata_alla_chiusura():
    m = motore(HttpFinto(risposta_ok()))
    m.carica()
    m.chiudi()
    assert m._chiave is None and not m.caricato


def test_voce_sconosciuta_e_directml():
    m = motore(HttpFinto(risposta_ok()))
    with m, pytest.raises(ImpostazioneNonValida):
        m.sintetizza(TESTO, "it-IT-Voce-Inventata")
    with pytest.raises(ProviderNonDisponibile):
        GoogleEngine(Impostazioni(provider="directml"), chiave=CHIAVE).carica()


def test_voci_tutte_con_famiglia_riconosciuta():
    assert len(VOCI_GOOGLE) == len({v.id for v in VOCI_GOOGLE})
    for v in VOCI_GOOGLE:
        assert quote.famiglia_da_voce(v.id) in quote.FAMIGLIE
    assert {v.id for v in GoogleEngine(chiave=CHIAVE).voci()} == {v.id for v in VOCI_GOOGLE}


@pytest.mark.google
def test_google_vero():
    from project.chiave_google import ErroreChiave, leggi_chiave
    try:
        chiave = leggi_chiave()
    except ErroreChiave:
        chiave = None
    if not chiave:
        pytest.skip("Chiave Google non presente nel Credential Manager.")
    with GoogleEngine() as m:
        audio = m.sintetizza("Buongiorno.", "it-IT-Standard-A")
    assert audio.durata > 0.3
