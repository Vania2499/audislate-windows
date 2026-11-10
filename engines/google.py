"""Motore Google Cloud Text-to-Speech (Fase 9c): voci in italiano, sintesi via REST con chiave API.

ATTENZIONE: questo motore MANDA IL TESTO DEL LIBRO A GOOGLE (a differenza di Piper e Kokoro, che lavorano sul PC).
L'interfaccia deve dirlo (Fase 9d).

- Nessuna dipendenza nuova: `urllib`. La chiave sta nel Credential Manager (`project/chiave_google.py`) e viaggia
  nell'intestazione `x-goog-api-key`, mai nell'URL; non compare in nessun messaggio.
- Si chiede LINEAR16: la risposta è un WAV (base64) che si legge con `wave`, senza decodificatori. NON verificato con
  una chiamata vera (serve una chiave).
- Voci: elenco fisso preso dall'app Android (generi dalla memoria della documentazione di Google: NON verificati).
- Tentativi: 4 con attesa crescente su 429, 5xx e rete; gli altri errori HTTP non si ripetono. Mai un'altra voce.
- La quota (`project/quote.py`) si somma solo dopo una sintesi riuscita; superare la soglia gratuita NON blocca (Google
  potrebbe addebitare): l'avviso spetta all'interfaccia.
- Errori in italiano, senza testo del libro e senza il corpo della risposta di Google.
"""
from __future__ import annotations

import base64
import io
import json
import time
import urllib.error
import urllib.request
import wave

import numpy as np

from project import quote
from project.chiave_google import ErroreChiave, leggi_chiave

from .base import Audio, Impostazioni, TtsEngine, Voce
from .errori import CaricamentoFallito, ProviderNonDisponibile, SintesiFallita
from .modelli import DefinizioneModello, DefinizioneVoce

URL = "https://texttospeech.googleapis.com/v1/text:synthesize"
GOOGLE = "google"
TENTATIVI = 4
ATTESE_S = (2.0, 4.0, 8.0)  # tra un tentativo e il successivo
TIMEOUT_S = 60

VOCI_GOOGLE = (
    DefinizioneVoce("it-IT-Chirp3-HD-Aoede", "Chirp 3 HD Aoede", "femminile", 0),
    DefinizioneVoce("it-IT-Chirp3-HD-Fenrir", "Chirp 3 HD Fenrir", "maschile", 0),
    DefinizioneVoce("it-IT-Journey-D", "Journey D", "maschile", 0),
    DefinizioneVoce("it-IT-Neural2-A", "Neural2 A", "femminile", 0),
    DefinizioneVoce("it-IT-Neural2-C", "Neural2 C", "maschile", 0),
    DefinizioneVoce("it-IT-Wavenet-A", "WaveNet A", "femminile", 0),
    DefinizioneVoce("it-IT-Wavenet-C", "WaveNet C", "maschile", 0),
    DefinizioneVoce("it-IT-Standard-A", "Standard A", "femminile", 0),
    DefinizioneVoce("it-IT-Studio-B", "Studio B", "maschile", 0),
)

# Non è in CATALOGO: niente da scaricare.
GOOGLE_CLOUD = DefinizioneModello(
    id="google_cloud_tts", nome="Google Cloud TTS", motore=GOOGLE, cartella="", file_modello="", file_attesi=(),
    sha256_archivio="", byte_archivio=0, byte_estratti=0, voci=VOCI_GOOGLE,
    note="Il testo viene inviato a Google.")


def _http_vero(url: str, corpo: bytes, intestazioni: dict, timeout: float) -> tuple[int, bytes]:
    """Ritorna (stato, corpo). Gli errori HTTP tornano come stato; gli errori di rete come eccezione OSError."""
    richiesta = urllib.request.Request(url, data=corpo, headers=intestazioni, method="POST")
    try:
        with urllib.request.urlopen(richiesta, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, b""  # il corpo di Google non serve e non si riporta


class GoogleEngine(TtsEngine):
    MODELLO = GOOGLE_CLOUD
    RICHIEDE_MODELLO = False
    PARAMETRI_AUDIO = {"codifica": "LINEAR16", "lingua": "it-IT"}
    THREAD_PREDEFINITI = 1  # il lavoro è in rete

    def __init__(self, impostazioni: Impostazioni | None = None, *, chiave: str | None = None, http=None,
                 attendi=None):
        super().__init__(".", impostazioni)
        self._chiave_data = chiave
        self._http = http or _http_vero
        self._attendi = attendi or time.sleep
        self._chiave: str | None = None

    def _provider_disponibile(self, provider: str) -> None:
        if provider != "cpu":
            raise ProviderNonDisponibile(provider, "Il motore Google lavora in rete e non usa la GPU.")

    def _carica(self) -> None:
        chiave = self._chiave_data
        if chiave is None:
            try:
                chiave = leggi_chiave()
            except ErroreChiave as e:
                raise CaricamentoFallito(self.MODELLO.nome, str(e).rstrip(".")) from None
        if not chiave:
            raise CaricamentoFallito(self.MODELLO.nome, "manca la chiave API (inseriscila nelle impostazioni)")
        self._chiave = chiave

    def _chiudi(self) -> None:
        self._chiave = None

    # ---- sintesi ----

    def _richiesta(self, testo: str, voce: Voce) -> bytes:
        corpo = json.dumps({"input": {"text": testo}, "voice": {"languageCode": "it-IT", "name": voce.id},
                            "audioConfig": {"audioEncoding": "LINEAR16"}}).encode("utf-8")
        intestazioni = {"Content-Type": "application/json; charset=utf-8", "x-goog-api-key": self._chiave}
        ultimo = "errore di rete"
        for tentativo in range(TENTATIVI):
            try:
                stato, risposta = self._http(URL, corpo, intestazioni, TIMEOUT_S)
            except (OSError, TimeoutError):
                ultimo = "rete non raggiungibile"
            else:
                if stato == 200:
                    return risposta
                if stato == 429:
                    ultimo = "Google ha rifiutato per troppe richieste (429)"
                elif stato >= 500:
                    ultimo = f"errore del servizio Google ({stato})"
                else:
                    raise SintesiFallita(self._motivo_http(stato), None, None, len(testo))
            if tentativo < TENTATIVI - 1:
                self._attendi(ATTESE_S[tentativo])
        raise SintesiFallita(f"{ultimo}, dopo {TENTATIVI} tentativi", None, None, len(testo))

    @staticmethod
    def _motivo_http(stato: int) -> str:
        if stato in (401, 403):
            return (f"Google non autorizza la chiave ({stato}): controlla che sia valida e che l'API "
                    "Text-to-Speech sia abilitata")
        if stato == 400:
            return "Google ha rifiutato la richiesta (400): la chiave potrebbe non essere valida o la voce non è disponibile"
        return f"Google ha risposto con l'errore {stato}"

    def _sintetizza(self, testo: str, voce: Voce) -> Audio:
        risposta = self._richiesta(testo, voce)
        try:
            contenuto = base64.b64decode(json.loads(risposta)["audioContent"], validate=True)
            with wave.open(io.BytesIO(contenuto)) as w:
                if w.getsampwidth() != 2:
                    raise ValueError("campioni non a 16 bit")
                canali, frequenza = w.getnchannels(), w.getframerate()
                dati = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2")
        except Exception as e:  # risposta senza audio o in formato inatteso: si dice il tipo, mai il contenuto
            raise SintesiFallita(f"risposta di Google non valida ({type(e).__name__})", None, None, len(testo)) from None
        if canali > 1:
            dati = dati.reshape(-1, canali).mean(axis=1)
        audio = Audio((dati / 32768.0).astype(np.float32), int(frequenza))
        quote.aggiungi_caratteri(quote.famiglia_da_voce(voce.id), len(testo))  # solo dopo il successo
        return audio
