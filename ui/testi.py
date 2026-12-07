# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tutti i testi dell'interfaccia, in italiano, in un solo file. Etichette brevi, nessun pulsante doppio.
Nessun nome si ripete (lo controlla tests/test_ui_base.py)."""

APP_NOME = "Audislate"

# Navigazione
NAV_LIBRERIA = "Libreria"
NAV_CONVERTI = "Converti"
NAV_IMPOSTAZIONI = "Impostazioni"

# Titoli delle schermate
TITOLO_LIBRERIA = "Libreria"
TITOLO_CONVERTI = "Converti"
TITOLO_IMPOSTAZIONI = "Impostazioni"

# Testi provvisori delle schermate vuote (7a)

# Impostazioni (7e)
IMPOSTAZIONI_VOCE = "Voce"
IMPOSTAZIONI_VOCE_NOTA = "Vale per i libri nuovi. Un libro già creato tiene la sua voce."
IMPOSTAZIONI_VOCE_ETICHETTA = "{nome} · {motore}"
IMPOSTAZIONI_MODELLI = "Modelli"
IMPOSTAZIONI_MODELLO_PRESENTE = "Presente"
IMPOSTAZIONI_MODELLO_MANCA = "Da scaricare · {dimensione}"
IMPOSTAZIONI_SCARICA = "Scarica"
IMPOSTAZIONI_STRUMENTI = "Strumenti"
IMPOSTAZIONI_FFMPEG = "FFmpeg"
IMPOSTAZIONI_FFMPEG_NOTA = "Serve per comprimere l'audio."
IMPOSTAZIONI_LICENZE = "Licenze"
IMPOSTAZIONI_LICENZE_APRI = "Licenze di terze parti"
IMPOSTAZIONI_LICENZE_MANCA = "Il file delle licenze non è stato trovato."
IMPOSTAZIONI_ANNULLA = "Annulla"
IMPOSTAZIONI_FASI = {"scarico": "Scarico…", "verifica": "Verifica…", "estrazione": "Estrazione…"}
IMPOSTAZIONI_SCARICO_ANNULLATO = "Scarico annullato. Puoi riprenderlo."
IMPOSTAZIONI_SCARICO_ERRORE = "Lo scarico non è riuscito."
IMPOSTAZIONI_GOOGLE = "Google TTS"
IMPOSTAZIONI_GOOGLE_AVVISO = "Con Google, il testo del libro viene inviato a Google per essere letto."
IMPOSTAZIONI_GOOGLE_CHIAVE_SALVATA = "Chiave salvata"
IMPOSTAZIONI_GOOGLE_CHIAVE_ASSENTE = "Nessuna chiave"
IMPOSTAZIONI_GOOGLE_CHIAVE_SEGNAPOSTO = "Incolla la chiave API"
IMPOSTAZIONI_GOOGLE_CHIAVE_SEGNAPOSTO_SALVATA = "•••••••••• (per cambiarla, incollane un'altra)"
IMPOSTAZIONI_GOOGLE_CHIAVE_CONFERMA = "Chiave salvata in Windows. Ora le voci Google sono disponibili."
IMPOSTAZIONI_GOOGLE_CHIAVE_ELIMINATA = "Chiave eliminata."
IMPOSTAZIONI_GOOGLE_SALVA = "Salva chiave"
IMPOSTAZIONI_GOOGLE_ELIMINA = "Elimina chiave"
IMPOSTAZIONI_GOOGLE_ELIMINA_TITOLO = "Elimina la chiave"
IMPOSTAZIONI_GOOGLE_ELIMINA_CONFERMA = "Eliminare la chiave Google da questo PC?"
IMPOSTAZIONI_GOOGLE_QUOTE = "Quote del mese ({mese})"
IMPOSTAZIONI_GOOGLE_FAMIGLIE = {"neural": "Neural2, WaveNet, Journey, Polyglot", "chirp": "Chirp",
                                "standard": "Standard", "studio": "Studio"}
IMPOSTAZIONI_GOOGLE_USO = "{usati} / {limite} · restano {residuo}"
IMPOSTAZIONI_GOOGLE_QUOTE_NOTA = ("Il conteggio è solo di questo PC: il limite gratuito di Google vale per tutto "
                                  "il tuo progetto.")
IMPOSTAZIONI_AUDIO = "Audio"
IMPOSTAZIONI_FORMATI = {"m4a": "M4A (AAC, compatibile con l'app Android)", "opus": "Opus (file più piccoli)"}
IMPOSTAZIONI_NORMALIZZA = "Uniforma il volume"
IMPOSTAZIONI_CARTELLE = "Cartelle"
IMPOSTAZIONI_CARTELLA_PROGETTI = "Progetti"
IMPOSTAZIONI_CARTELLA_MODELLI = "Modelli"
IMPOSTAZIONI_CARTELLA_PREDEFINITA = "(predefinita)"
IMPOSTAZIONI_CAMBIA = "Cambia…"
IMPOSTAZIONI_RIPRISTINA = "Predefinita"
IMPOSTAZIONI_MOSTRA = "Mostra"
IMPOSTAZIONI_SCEGLI_CARTELLA = "Scegli la cartella"
IMPOSTAZIONI_CARTELLE_NOTA = "Le cartelle nuove valgono dal prossimo avvio."
IMPOSTAZIONI_ERRORE_SALVATAGGIO = "Non riesco a salvare le impostazioni."


def dimensione_testo(byte: int) -> str:
    return f"{byte / 1_048_576:.0f} MB"


# Converti (7d)
CONVERTI_NIENTE = "Nessuna conversione in corso. Scegli i capitoli da un libro."
CONVERTI_CAPITOLO = "Capitolo {n} di {tot}: {titolo}"
CONVERTI_CAPITOLI_FATTI = "{fatti} di {tot} capitoli completati"
CONVERTI_RESTANTE = "Tempo restante: {tempo}"
CONVERTI_STANDBY = "Tieni il computer collegato alla corrente e senza standby: se si sospende, la conversione si ferma."
CONVERTI_PAUSA = "Pausa"
CONVERTI_RIPRENDI = "Riprendi"
CONVERTI_ANNULLA = "Annulla"
CONVERTI_CONFERMA = "Annullare la conversione? Il capitolo in corso si azzera, quelli completati restano."
CONVERTI_IN_PAUSA = "In pausa"
CONVERTI_IN_ATTESA = "Avvio del motore…"
CONVERTI_FINITO = "Conversione completata."
CONVERTI_ANNULLATO = "Conversione annullata."
CONVERTI_INTERROTTO = "Conversione interrotta: il lavoro fatto è salvato."
CONVERTI_ERRORE = "Conversione non riuscita. {motivo}"
CONVERTI_NON_AVVIATA = "Non riesco ad avviare la conversione."
CONVERTI_GIA_ATTIVA = "C'è già una conversione in corso per questo libro."
CONVERTI_NIENTE_DA_FARE = "Scegli almeno un capitolo."
CONVERTI_COMPRIMI = "Comprimi"
CONVERTI_COMPRIMI_ANNULLA = "Annulla compressione"
CONVERTI_APRI_LIBRO = "Apri il libro"
CONVERTI_COMPRESSO = "Compressione completata: {n} capitoli."
CONVERTI_COMPRESSO_NIENTE = "Nessun capitolo da comprimere."
CONVERTI_COMPRESSIONE_ANNULLATA = "Compressione annullata."
CONVERTI_COMPRESSIONE_ERRORE = "Compressione non riuscita."
CONVERTI_MANCA_FFMPEG = "Manca FFmpeg: scaricalo da Impostazioni."
PASSI = ("1 · Voce", "2 · Documento", "3 · Testo e capitoli", "4 · Conversione")
PASSO_INDIETRO = "Indietro"
PASSO_AVANTI = "Avanti"
PASSO_AVVIA = "Avvia la conversione"
PASSO_NUOVA = "Nuova conversione"
PASSO_VOCE_NOTA = "Scegli la voce per questo libro."
PASSO_VOCE_NON_SCARICATA = "{voce} (non scaricata: scaricala da Impostazioni)"
PASSO_VOCE_NESSUNA = "Nessuna voce disponibile. Scarica un modello da Impostazioni."
PASSO_VOCE_PRIMA = "Scegli una voce."
PASSO_VOCE_ETICHETTA_LINGUA = "{nome} · {motore} · {lingua}"
NOMI_LINGUA = {"en": "inglese", "fr": "francese", "es": "spagnolo", "de": "tedesco"}
PASSO_VOCE_GOOGLE_AVVISO = "Con le voci Google il testo del libro viene inviato a Google."
PASSO_QUOTA = "Da inviare a Google: {caratteri} caratteri · quota gratuita residua del mese: {residuo}"
PASSO_QUOTA_ECCEDE = "Oltre la quota gratuita di {eccedenza} caratteri: Google potrebbe addebitarli."
PASSO_QUOTA_ILLEGGIBILE = "Non riesco a leggere il contatore delle quote."
PASSO_DOCUMENTO_NOTA = "Scegli un libro o un documento (EPUB, DOCX, PDF, MD, TXT), o trascinalo qui."
PASSO_DOCUMENTO_SCEGLI = "Scegli il documento"
PASSO_DOCUMENTO_CAMBIA = "Cambia documento"
PASSO_DOCUMENTO_TITOLO = "Scegli il documento"
PASSO_DOCUMENTO_FILTRO = "Documenti (*.epub *.docx *.pdf *.md *.markdown *.txt);;Tutti i file (*)"
PASSO_DOCUMENTO_NESSUNO = "Nessun documento scelto."
PASSO_DOCUMENTO_PRIMA = "Scegli un documento."
PASSO_DOCUMENTO_NON_LETTO = "Non riesco a leggere il documento."
PASSO_M4B = "Crea anche il M4B a fine lavoro"
PASSO_CAPITOLI_NOTA = ("Scegli i capitoli da convertire. Seleziona un capitolo per leggerne o correggerne il testo, anche se è vuoto. "
                       "I capitoli senza testo, se li spunti, leggono solo il titolo. A fine lavoro i file vengono compressi in automatico.")
PASSO_CAPITOLO_RIGA = "{titolo} · {caratteri} car."
PASSO_MODIFICHE_DOMANDA = "Il testo del capitolo è stato modificato. Vuoi salvarlo?"
PASSO_MODIFICHE_SALVA = "Salva"
PASSO_MODIFICHE_SCARTA = "Non salvare"
PASSO_MODIFICHE_RESTA = "Annulla"

# Dettaglio: avvio
DETTAGLIO_RIPRENDI = "Riprendi"
TESTO_CAPITOLO_SUGGERIMENTO = "Doppio clic su un capitolo per leggerne o correggerne il testo."
TESTO_CAPITOLO_SALVA = "Salva"
TESTO_CAPITOLO_ANNULLA = "Annulla"
TESTO_CAPITOLO_CHIUDI = "Chiudi"
TESTO_CAPITOLO_CARATTERI = "{caratteri} caratteri"
TESTO_CAPITOLO_NOTA = "Il titolo si legge prima del testo. Una riga vuota separa i paragrafi."
TESTO_CAPITOLO_TITOLO = "Titolo del capitolo"
TESTO_CAPITOLO_ILLEGGIBILE = "Non riesco a leggere il testo di questo capitolo."
TESTO_CAPITOLO_NESSUNO = "Scegli un capitolo per vederne il testo."
TESTO_CAPITOLO_NON_SALVATO = "Il testo non è stato salvato."

# Libreria (7b)
LIBRERIA_VUOTA = "Trascina qui libri o audio."
LIBRERIA_IMPORTA = "Importa…"
LIBRERIA_SCEGLI_TITOLO = "Scegli i libri o l'audio"
LIBRERIA_FILTRO_FILE = "Libri e audio (*.epub *.docx *.pdf *.md *.markdown *.txt *.zip *.mp3 *.wav *.m4a *.aac *.ogg *.opus);;Tutti i file (*)"
LIBRERIA_MOSTRA = "Mostra in Esplora file"
LIBRERIA_ELIMINA = "Elimina…"
LIBRERIA_ELIMINA_TITOLO = "Elimina il libro"
LIBRERIA_ELIMINA_CONFERMA = ("Eliminare «{titolo}»? Si cancellano il testo, i WAV e i file compressi del progetto. "
                             "Gli zip già esportati restano dove sono.")
LIBRERIA_ELIMINA_SI = "Elimina"
LIBRERIA_ELIMINA_NO = "Annulla"
LIBRERIA_SOLO_AUDIO = "Solo audio"
LIBRERIA_IMPORTO_IN_CORSO = "Importazione in corso…"
LIBRERIA_ILLEGGIBILI = "Alcuni libri non si possono leggere: {n}."
LIBRERIA_ESITO_IMPORTATI = "Importati: {n}."
LIBRERIA_ESITO_FALLITI = "Non importato: {nome}. {motivo}"
LIBRERIA_ESITO_AVVISO = "{titolo}: {avviso}"
LIBRERIA_ESITO_ANNULLATO = "Importazione annullata."
LIBRERIA_UN_DOCUMENTO = "I documenti di testo si convertono uno alla volta: ho aperto il primo."
LIBRERIA_ERRORE_IMPORTAZIONE = "L'importazione non è riuscita."

# Dettaglio libro (7c)
DETTAGLIO_INDIETRO = "← Libreria"
DETTAGLIO_RIEPILOGO = "{capitoli} · {completati} completati"
DETTAGLIO_SELEZIONA_TUTTI = "Seleziona tutti"
DETTAGLIO_NESSUNO = "Nessuno"
DETTAGLIO_SOLO_DA_FARE = "Solo da fare"
DETTAGLIO_ILLEGGIBILE = "Questo libro non si può leggere."
DETTAGLIO_SOLO_AUDIO_NOTA = "Libro importato: solo ascolto, non si converte."
DETTAGLIO_ESPORTA = "Esporta zip"
DETTAGLIO_ESPORTA_ANNULLA = "Annulla esportazione"
DETTAGLIO_MOSTRA = "Mostra in Esplora file"
DETTAGLIO_SCEGLI_ZIP = "Esporta il libro"
DETTAGLIO_FILTRO_ZIP = "File zip (*.zip)"
DETTAGLIO_ESPORTATO = "Esportazione completata: {n} capitoli."
DETTAGLIO_ESPORTATO_SALTATI = "Esportazione completata: {n} capitoli ({saltati} non pronti, lasciati fuori)."
DETTAGLIO_ESPORTAZIONE_ANNULLATA = "Esportazione annullata."
DETTAGLIO_ESPORTAZIONE_ERRORE = "Esportazione non riuscita."
DETTAGLIO_COPERTINA = "Scegli copertina"
DETTAGLIO_COPERTINA_SCEGLI = "Scegli la copertina"
DETTAGLIO_COPERTINA_FILTRO = "Immagini (*.jpg *.jpeg *.png)"
DETTAGLIO_COPERTINA_ANNULLA = "Annulla"
DETTAGLIO_COPERTINA_FATTA = "Copertina impostata."
DETTAGLIO_COPERTINA_FATTA_FILE = "Copertina impostata e messa in {n} file."
DETTAGLIO_COPERTINA_DA_RIFARE = "Copertina impostata, ma {n} file vanno rifatti per averla."
DETTAGLIO_COPERTINA_INTERROTTA = "Copertina impostata. Aggiornamento dei file interrotto: quelli non aggiornati vanno rifatti."
DETTAGLIO_COPERTINA_ERRORE = "Non riesco a impostare la copertina."
STATI_CAPITOLO = {
    "da_fare": "Da fare",
    "in_corso": "In corso",
    "completato": "Completato",
    "errore": "Errore",
    "escluso": "Escluso",
}


def durata_testo(secondi: float | None) -> str:
    if secondi is None:
        return ""
    s = int(round(secondi))
    h, resto = divmod(s, 3600)
    m, s = divmod(resto, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def capitoli_testo(n: int) -> str:
    return "1 capitolo" if n == 1 else f"{n} capitoli"
