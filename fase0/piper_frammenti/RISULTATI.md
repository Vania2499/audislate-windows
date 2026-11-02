# Piper Paola: frammenti lunghi e corti

Misurato su CPU Intel i7-1165G7, sherpa-onnx 1.13.8, 2 thread, senza debug, testo `fase0/testo_prova.txt` (3.041 caratteri).
Un processo per WAV, una sola esecuzione ciascuno. Ogni sintesi usa `sid=0`, `speed=1.0`.
Tabelle dei frammenti (indice, caratteri, inizio, fine, testo): `tabelle/<nome>.md`. Dati grezzi: `json/<nome>.json`. Script: `frammenti.py`, `sintetizza.py`.

- **Lunghi:** divisione attuale, fino a 300 caratteri (17 frammenti, massimo 295).
- **Corti:** una frase per frammento; se supera 120 caratteri, divisa alla virgola più vicina alla metà (poi `;` `:`, poi spazio). 44 frammenti, massimo 119 caratteri, minimo 6.

## Misure

| WAV | frammenti | ns / nsw / ls | sintesi | audio | RTF | memoria max | SHA-256 campioni |
|---|---|---|---|---|---|---|---|
| `int8_lunghi` | 17 | 0,667 / 0,8 / 1,0 | 66,1 s | 171,1 s | 0,386 | 480 MB | `86b7e909…` |
| `float32_lunghi` | 17 | 0,667 / 0,8 / 1,0 | 16,7 s | 168,3 s | 0,099 | 544 MB | `7408596c…` |
| `int8_corti_prova1` | 44 | 0,667 / 0,8 / 1,0 | 62,5 s | 168,8 s | 0,370 | 283 MB | `6948753b…` |
| `float32_corti` | 44 | 0,667 / 0,8 / 1,0 | 15,9 s | 168,6 s | 0,094 | 314 MB | `dbee0a04…` |
| `int8_corti_prova2` | 44 | 0,667 / 0,8 / 1,0 | 63,2 s | 169,5 s | 0,373 | 321 MB | `f7d6e05b…` |
| `float32_corti_ns0.5_nsw0.6` | 44 | 0,5 / 0,6 / 1,0 | 15,6 s | 164,0 s | 0,095 | 314 MB | `59bdfd32…` |
| `float32_corti_ls1.05` | 44 | 0,667 / 0,8 / 1,05 | 15,9 s | 170,2 s | 0,093 | 317 MB | `5f89195c…` |

Il caricamento del modello dura 0,8-1,8 s (non incluso nel tempo di sintesi). I WAV sono in `wav/`.

## Risultati misurati
- **Velocità:** float32 è circa 4 volte più veloce di int8 (RTF 0,09-0,10 contro 0,37-0,39), con frammenti sia lunghi sia corti.
- **Memoria:** int8 480 MB / float32 544 MB con frammenti lunghi; 283-321 MB / 314 MB con frammenti corti. I frammenti corti usano meno memoria. La differenza tra le due prove int8 corte (283 e 321 MB) mostra che la memoria massima varia da una prova all'altra di circa 40 MB.
- **Frammenti corti o lunghi:** la velocità non cambia in modo apprezzabile (int8 0,370 contro 0,386; float32 0,094 contro 0,099, una sola prova ciascuno).
- **Non ripetibilità anche con processo nuovo:** le due prove int8 corte danno audio diverso (SHA-256 diverso, durata 168,8 s e 169,5 s). 16 frammenti su 44 differiscono di più di 0,1 s (massimo 0,43 s). Questo contraddice la nota di `fase0` ("con un'istanza nuova sì", basata su una sola ripetizione).
- **Ritmo del parlato (s/car):** nei frammenti corti è più alto per quelli brevi (0,073-0,075 s/car sotto 40 caratteri contro 0,055 sopra 80), com'è normale con pause e intonazione. int8 e float32 sono praticamente identici (media 0,0596-0,0600; float32 lunghi 0,0569, int8 lunghi 0,0579). Non c'è una deriva evidente da questo indicatore.
- `noise_scale` 0,5 / `noise_scale_w` 0,6 accorcia l'audio del 2,7% (164,0 s contro 168,6 s). `length_scale` 1,05 lo allunga dell'1,0% (170,2 s contro 168,6 s). Quest'ultimo valore è meno del 5% atteso: l'effetto sulla durata non è proporzionale.

## Cosa NON è misurato
- **La qualità della pronuncia verso la fine dei frammenti.** Nessun indicatore qui la misura: il s/car è solo un indizio sul ritmo. Serve l'ascolto, o un riconoscimento vocale (che non ho).
- La scelta di float32 con frammenti corti per i due WAV extra si basa solo su RTF e memoria. **È un'ipotesi di lavoro, non un giudizio sulla qualità.**
- Non ho verificato se float32 sia ripetibile da una prova all'altra (una sola prova float32 corta con parametri predefiniti).
- Una sola esecuzione per WAV: le differenze di tempo piccole (per esempio 0,370 contro 0,373) non sono significative e non ho stime di errore.
- **Ipotesi (non provate):** la non ripetibilità potrebbe dipendere da un seme casuale del rumore del modello VITS; non l'ho verificato.

## SHA-256 del modello float32
- Archivio `vits-piper-it_IT-paola-medium.tar.bz2` (67.221.173 byte): `7541F75778AFA164E44E34BAAEF63BEFAD7698595DF26A95CA944B63EF1A16B4`, calcolato in locale con `Get-FileHash`.
- **Valore di riferimento:** il campo `digest` dell'asset nella release `tts-models` di k2-fsa/sherpa-onnx, letto dall'API pubblica `https://api.github.com/repos/k2-fsa/sherpa-onnx/releases/tags/tts-models` il 2026-11-02: `sha256:7541f75778afa164e44e34baaef63befad7698595df26a95ca944b63ef1a16b4`. **Coincide** (anche la dimensione).
- Limite: è l'hash che GitHub calcola sul file caricato nella release, non un hash firmato dagli autori del modello. Verifica che il file sia identico a quello pubblicato, non che l'abbiano approvato gli autori.
- Per int8 il riferimento nella release (`2b975ed3…62d8`) coincide con quello già in `RESOCONTO.md`. Per fp16 il riferimento nella release è `f419aa1d…1bde`; non l'ho confrontato con il file locale.
