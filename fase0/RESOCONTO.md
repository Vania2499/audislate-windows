# Fase 0: fattibilità dei motori in italiano su PC

## Come è stato fatto
- sherpa-onnx 1.13.8 (la stessa versione dell'app Android) in un venv con Python 3.11. Con Python 3.15 non esiste la wheel e la compilazione fallisce.
- Modelli dalla release `tts-models` di sherpa-onnx. Le dimensioni coincidono con quelle del codice Android.
  - `kokoro-multi-lang-v1_0`: SHA-256 `60703707BC05CCD48D60E1EB723F38B07D6E474795A0B6A588D7220400E0F7A4`
  - `vits-piper-it_IT-paola-medium-int8`: SHA-256 `2B975ED305391C056944A4DDE67EE754DD824099503A860295BB4C1D724662D8`
- Testo di prova: `testo_prova.txt`, 3.041 caratteri (numeri, anni, abbreviazioni, dialoghi, una frase lunga), diviso in 17 frammenti da al massimo 300 caratteri, come l'app Android.
- Una misura per combinazione. Ogni combinazione gira in un processo separato. Il PC ha 8 core logici.
- Parametri come l'app Android: Kokoro con `lang="it"` e dati eSpeak; Piper con `dataDir` eSpeak.

## Risultati (CPU, senza debug)

| Motore / voce | Thread | Caricamento | Sintesi | Audio | RTF | Memoria max |
|---|---|---|---|---|---|---|
| Piper Paola | 4 | 1,6 s | 137,3 s | 170,7 s | 0,80 | 511 MB |
| Piper Paola | 2 | 1,5 s | 67,5 s | 170,8 s | 0,40 | 509 MB |
| Piper Paola | 1 | 2,2 s | 59,3 s | 170,6 s | 0,35 | 509 MB |
| Kokoro Sara | 4 | 3,9 s | 111,9 s | 186,4 s | 0,60 | 1.269 MB |
| Kokoro Nicola | 4 | (id.) | 133,2 s | 198,9 s | 0,67 | 1.269 MB |
| Kokoro Sara | 2 | 1,8 s | 155,4 s | 186,4 s | 0,83 | 1.269 MB |
| Kokoro Nicola | 2 | (id.) | 171,1 s | 198,9 s | 0,86 | 1.269 MB |
| Kokoro Sara | 1 | 1,7 s | 181,0 s | 186,4 s | 0,97 | 1.269 MB |
| Kokoro Nicola | 1 | (id.) | 194,9 s | 198,9 s | 0,98 | 1.269 MB |

RTF = tempo di elaborazione / durata dell'audio. Un valore sotto 1 significa più veloce del tempo reale.

Con `debug=True` (4 thread) i valori sono più alti: Piper 0,80 e Kokoro circa 1,1. Per Kokoro il debug costa molto, per Piper no. Il caricamento è di pochi secondi.

Per confronto, il CLAUDE.md riporta 1,8-2,2 per Kokoro sul telefono. Qui i valori sono circa 0,6-1,0.

## Problemi
1. **DirectML non è disponibile.** Il log dice `DirectML is for Windows only. Fallback to cpu!`. La wheel pip di sherpa-onnx è compilata senza DirectML e ricade sulla CPU. Le righe "directml" in `risultati/` sono quindi run su CPU. Per provarlo servirebbe una build diversa, che non ho tentato.
2. **La pronuncia non è verificata.**
   - Nei log di debug non compaiono parole sconosciute, scartate o con lessico inglese, e nessun frammento è stato rifiutato.
   - Il log però non stampa i fonemi, quindi questo non prova che le parole siano lette correttamente.
   - Per verificare servono l'ascolto dei WAV (numeri, anni, "dott.", "ecc.", "Capitolo XIV") o un riconoscimento vocale su un modello da scaricare.
   - I testi non sono normalizzati in fase 0: l'app Android li normalizza prima.
3. **Licenza di Piper Paola non chiarita.** La scheda del modello dice «See URL» (dataset `paolapersico1/Voice-Dataset-Italian` su Hugging Face). Non l'ho verificata.
4. **eSpeak-ng.** Serve per l'italiano in entrambi i motori. Per quanto ricordo è GPL v3, da verificare prima di distribuire.
5. **Kokoro:** solo due voci italiane (`if_sara`, `im_nicola`). Licenza: Apache 2.0 (file `LICENSE` nella cartella del modello).
6. **Misure poco ripetibili.** Una sola misura per combinazione, e una ha oscillato da 215 s a 312 s a parità di condizioni. Le differenze piccole non sono affidabili.
7. **Il numero di thread conta, ma in modo opposto per i due motori.** Piper è più veloce con 1-2 thread, Kokoro con 4. Non ne ho verificato la causa.
8. Il codice Android non controlla lo SHA-256 dei download. Qui l'ho solo calcolato.

## Raccomandazione
- **Kokoro (Sara, Nicola):** includerlo. Funziona in italiano con sherpa-onnx 1.13.8, è più veloce del tempo reale su CPU con 4 thread, ha licenza Apache 2.0 e usa circa 1,3 GB di RAM. Resta valido il vincolo di fermarsi a 1.13.x per via di eSpeak.
- **Piper (Paola):** tecnicamente adatto (veloce, 0,5 GB), ma includerlo solo dopo aver chiarito la licenza della voce. Se non è chiara, va escluso.
- Prima di decidere in modo definitivo restano da fare: l'ascolto dei WAV per la pronuncia (punto 2) e la verifica delle licenze (punti 3 e 4). Senza questi la raccomandazione è provvisoria.

## File
`bench_tts.py`, `run_all.ps1`, `run_varianti.ps1`, `analizza_log.py`, `testo_prova.txt`. Risultati in `risultati/` (con debug) e `risultati_varianti/` (senza debug). I WAV sono nelle sottocartelle `wav`.
