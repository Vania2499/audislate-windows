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
VUOTO_CONVERTI = "Qui sceglierai voce, capitoli e avvio."
VUOTO_IMPOSTAZIONI = "Qui sceglierai motore, voce, formato e cartelle."

# Libreria (7b)
LIBRERIA_VUOTA = "Trascina qui i libri da importare."
LIBRERIA_IMPORTA = "Importa…"
LIBRERIA_SCEGLI_TITOLO = "Scegli i libri da importare"
LIBRERIA_FILTRO_FILE = "Libri e audio (*.zip *.mp3 *.wav *.m4a *.aac *.ogg *.opus);;Tutti i file (*)"
LIBRERIA_MOSTRA = "Mostra in Esplora file"
LIBRERIA_SOLO_AUDIO = "Solo audio"
LIBRERIA_IMPORTO_IN_CORSO = "Importazione in corso…"
LIBRERIA_ILLEGGIBILI = "Alcuni libri non si possono leggere: {n}."
LIBRERIA_ESITO_IMPORTATI = "Importati: {n}."
LIBRERIA_ESITO_FALLITI = "Non importato: {nome}. {motivo}"
LIBRERIA_ESITO_AVVISO = "{titolo}: {avviso}"
LIBRERIA_ESITO_ANNULLATO = "Importazione annullata."
LIBRERIA_ERRORE_IMPORTAZIONE = "L'importazione non è riuscita."


def capitoli_testo(n: int) -> str:
    return "1 capitolo" if n == 1 else f"{n} capitoli"
