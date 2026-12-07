# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fase 7h-2: procedura guidata a 4 passi (Qt «offscreen»; FFmpeg e compressione finti, conversione con il motore di prova)."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

pytest.importorskip("PySide6")

from PySide6.QtCore import Qt  # noqa: E402

from audio.errori import FfmpegMancante  # noqa: E402
from engines.modelli import trova_voce  # noqa: E402
from gui import crea_applicazione  # noqa: E402
from project import procedura  # noqa: E402
from project.azioni import EsitoCompressione  # noqa: E402
from project.controllore import Conversione  # noqa: E402
from project.procedura import Procedura  # noqa: E402
from test_project_controllore import FABBRICA, aspetta, banco  # noqa: E402,F401
from ui import testi  # noqa: E402
from ui.procedura_guidata import ProceduraGuidata  # noqa: E402

VOCE = "kokoro_if_sara"
SEGRETO = "ZxQuasimodoSegreto"


@pytest.fixture(scope="module")
def app():
    return crea_applicazione(["prova"])


@pytest.fixture
def modelli(tmp_path):
    modello, _ = trova_voce(VOCE)
    c = tmp_path / "modelli" / modello.cartella
    for f in modello.file_attesi:
        (c / f).parent.mkdir(parents=True, exist_ok=True)
        (c / f).write_text("x")
    return tmp_path / "modelli"


@pytest.fixture
def documento(tmp_path):
    p = tmp_path / "libro.txt"
    p.write_text(f"Il mio libro\n\nCapitolo 1\n\nC'era una volta {SEGRETO}. Poi finì.\n", encoding="utf-8")
    return str(p)


def guidata(tmp_path, modelli, banco=None, ffmpeg=lambda: object(), attesa="0.05"):
    def fabbrica(cartella, modelli=None):
        return Conversione(cartella, fabbrica=FABBRICA, ambiente={**banco.ambiente, "AUDISLATE_PROVA_ATTESA_S": attesa})

    chiamate = {"apri": 0}
    pr = Procedura(radice=tmp_path / "lib", modelli=modelli, cerca_ffmpeg=ffmpeg, fabbrica=fabbrica,
                   ha_chiave=lambda: False)  # mai la chiave vera del Credential Manager
    originale = pr.apri_documento

    def conta(percorso):
        chiamate["apri"] += 1
        return originale(percorso)

    pr.apri_documento = conta
    g = ProceduraGuidata(lambda: pr, scegli_file=lambda: "")
    return g, pr, chiamate


def porta_al_passo_3(g, documento):
    g.avanti.click()
    g.imposta_documento(documento)
    g.avanti.click()
    assert g.passo == 2


def test_senza_modelli_nessuna_voce_e_non_si_va_avanti(app, tmp_path):
    g, _, _ = guidata(tmp_path, tmp_path / "vuota")
    assert g.errore.text() == testi.PASSO_VOCE_NESSUNA and g.voce_scelta() is None
    g.avanti.click()
    assert g.passo == 0 and g.errore.text() == testi.PASSO_VOCE_PRIMA


def test_voce_non_scaricata_e_disattivata(app, tmp_path, modelli):
    g, _, _ = guidata(tmp_path, modelli)
    assert g.voci[VOCE].isEnabled() and g.voce_scelta() == VOCE
    assert not g.voci["piper_paola"].isEnabled() and "non scaricata" in g.voci["piper_paola"].text()


def test_documento_mancante_resta_al_passo_2(app, tmp_path, modelli):
    g, _, _ = guidata(tmp_path, modelli)
    g.avanti.click()
    assert g.passo == 1
    g.avanti.click()
    assert g.passo == 1 and g.errore.text() == testi.PASSO_DOCUMENTO_PRIMA


def test_ffmpeg_mancante_resta_al_passo_2_senza_creare_il_progetto(app, tmp_path, modelli, documento):
    def manca():
        raise FfmpegMancante()
    g, pr, _ = guidata(tmp_path, modelli, ffmpeg=manca)
    g.avanti.click()
    g.imposta_documento(documento)
    g.avanti.click()
    assert g.passo == 1 and g.errore.text() == testi.CONVERTI_MANCA_FFMPEG and pr.cartella is None


def test_documento_illeggibile_da_errore_in_italiano_senza_testo(app, tmp_path, modelli):
    vuoto = tmp_path / "vuoto.txt"
    vuoto.write_text("   \n", encoding="utf-8")
    g, _, _ = guidata(tmp_path, modelli)
    g.avanti.click()
    g.imposta_documento(str(vuoto))
    g.avanti.click()
    assert g.passo == 1 and g.errore.isVisible() is False and g.errore.text() and SEGRETO not in g.errore.text()


def test_capitoli_e_indietro_non_ricrea_il_progetto(app, tmp_path, modelli, documento):
    g, pr, chiamate = guidata(tmp_path, modelli)
    porta_al_passo_3(g, documento)
    assert g.elenco.count() >= 1 and g.selezionati() and g.avanti.text() == testi.PASSO_AVVIA
    g.indietro.click()
    g.indietro.click()
    assert g.passo == 0 and g.indietro.isHidden()
    g.avanti.click()
    g.avanti.click()
    assert g.passo == 2 and chiamate["apri"] == 1  # stessa voce e stesso documento: stesso progetto


def test_nessun_capitolo_scelto_non_avvia(app, tmp_path, modelli, documento):
    g, _, _ = guidata(tmp_path, modelli)
    porta_al_passo_3(g, documento)
    g.nessuno.click()
    g.avanti.click()
    assert g.passo == 2 and "almeno un capitolo" in g.errore.text()


def test_flusso_completo_comprime_da_solo(app, tmp_path, modelli, documento, banco, monkeypatch):
    visti = {}

    def finta(cartella, **k):
        visti.update(k, cartella=cartella)
        k["avanzamento"](1, 1)
        return EsitoCompressione(fatti=1)

    monkeypatch.setattr(procedura, "comprimi_libro_azione", finta)
    g, pr, _ = guidata(tmp_path, modelli, banco)
    finali = []
    g.finita.connect(finali.append)
    g.avanti.click()
    g.imposta_documento(documento)
    g.m4b.setChecked(True)
    g.avanti.click()
    g.avanti.click()
    assert g.passo == 3 and g.indietro.isHidden() and g.avanti.isHidden()
    aspetta(lambda: (app.processEvents(), g.converti.aggiorna(), bool(finali))[2], 90)
    assert finali == ["completato"], g.converti.esito.text()
    aspetta(lambda: (app.processEvents(), not g.converti.compressione_in_corso())[1], 30)
    assert visti["cartella"] == pr.cartella and visti["m4b"] is True
    assert g.converti.esito.text() == testi.CONVERTI_COMPRESSO.format(n=1)
    assert g.avanti.text() == testi.PASSO_NUOVA and g.avanti.isEnabled() and not g.avanti.isHidden()
    g.avanti.click()
    assert g.passo == 0 and g.documento is None and g.elenco.count() == 0


def test_errore_di_compressione_in_italiano(app, tmp_path, modelli, documento, banco, monkeypatch):
    def rotta(*a, **k):
        raise OSError(28, "No space")

    monkeypatch.setattr(procedura, "comprimi_libro_azione", rotta)
    g, _, _ = guidata(tmp_path, modelli, banco)
    finali = []
    g.finita.connect(finali.append)
    porta_al_passo_3(g, documento)
    g.avanti.click()
    aspetta(lambda: (app.processEvents(), g.converti.aggiorna(), bool(finali))[2], 90)
    aspetta(lambda: (app.processEvents(), not g.converti.compressione_in_corso())[1], 30)
    assert "disco pieno" in g.converti.esito.text() and SEGRETO not in g.converti.esito.text()


def test_annullata_non_comprime(app, tmp_path, modelli, documento, banco, monkeypatch):
    monkeypatch.setattr(procedura, "comprimi_libro_azione", lambda *a, **k: pytest.fail("non doveva comprimere"))
    g, _, _ = guidata(tmp_path, modelli, banco, attesa="0.5")
    finali = []
    g.finita.connect(finali.append)
    porta_al_passo_3(g, documento)
    g.avanti.click()
    g.converti._conferma_annulla = lambda: True
    g.converti.annulla.click()
    assert finali == ["annullato"] and not g.converti.compressione_in_corso()
    assert g.avanti.text() == testi.PASSO_NUOVA


def test_apri_con_documento_riparte_dal_passo_voce(app, tmp_path, modelli, documento):
    g, _, chiamate = guidata(tmp_path, modelli)
    g.avanti.click()
    assert g.apri_con_documento(documento) is True
    assert g.passo == 0 and g.documento == documento and g.nome_documento.text() == "libro.txt"
    g.avanti.click()
    g.avanti.click()  # il documento è già scelto: si arriva ai capitoli senza sceglierlo di nuovo
    assert g.passo == 2 and chiamate["apri"] == 1


def test_riprendi_va_al_passo_conversione_e_comprime_da_solo(app, tmp_path, modelli, documento, banco, monkeypatch):
    visti = {}

    def finta(cartella, **k):
        visti["cartella"] = cartella
        return EsitoCompressione(fatti=1)

    monkeypatch.setattr(procedura, "comprimi_libro_azione", finta)
    g, pr, _ = guidata(tmp_path, modelli, banco)
    pr.scegli_voce(VOCE)
    cartella = pr.apri_documento(documento).cartella
    finali = []
    g.finita.connect(finali.append)
    assert g.riprendi(str(cartella), [0]) is True
    assert g.passo == 3 and g.converti.conversione is not None
    assert g.riprendi(str(cartella), [0]) is False  # già al lavoro: non parte una seconda
    assert g.apri_con_documento(documento) is False
    aspetta(lambda: (app.processEvents(), g.converti.aggiorna(), bool(finali))[2], 90)
    aspetta(lambda: (app.processEvents(), not g.converti.compressione_in_corso())[1], 30)
    assert finali == ["completato"] and visti["cartella"] == cartella


def test_riprendi_senza_ffmpeg_resta_dov_e_con_errore_in_italiano(app, tmp_path, modelli):
    def manca():
        raise FfmpegMancante()

    g, _, _ = guidata(tmp_path, modelli, ffmpeg=manca)
    assert g.riprendi(str(tmp_path / "libro"), [0]) is False
    assert g.passo == 0 and g.errore.text() == testi.CONVERTI_MANCA_FFMPEG


def test_pulsante_documento_diventa_cambia_quando_scelto(app, tmp_path, modelli, documento):
    g, _, _ = guidata(tmp_path, modelli)
    assert g.scegli.text() == testi.PASSO_DOCUMENTO_SCEGLI and g.scegli.objectName() == "principale"
    g.imposta_documento(documento)
    assert g.scegli.text() == testi.PASSO_DOCUMENTO_CAMBIA and g.scegli.objectName() == "secondario"
    assert g.scegli.isEnabled()
    g.nuova()
    assert g.scegli.text() == testi.PASSO_DOCUMENTO_SCEGLI and g.scegli.objectName() == "principale"


def test_etichette_dei_passi_senza_stile_di_sezione(app, tmp_path, modelli):
    g, _, _ = guidata(tmp_path, modelli)
    assert [e.objectName() for e in g.etichette] == ["passo_attivo", "passo", "passo", "passo"]
    g.vai_al_passo(2)
    assert [e.objectName() for e in g.etichette] == ["passo", "passo", "passo_attivo", "passo"]


def test_passi_in_riquadri_viola(app, tmp_path, modelli):
    from PySide6.QtWidgets import QFrame

    g, _, _ = guidata(tmp_path, modelli)
    nomi = [g.passi.widget(i).objectName() for i in range(3)]
    assert nomi == ["riquadro_viola"] * 3 and all(isinstance(g.passi.widget(i), QFrame) for i in range(3))
    assert all(r.objectName() == "voce" for r in g.voci.values())


# ---------------------------------------------------------------- voci Google (9e-2)
GOOGLE_VOCE = "it-IT-Neural2-A"


def con_google(tmp_path, modelli, chiave, usati=0):
    from project import quote
    uso = quote.UsoMese("2026-11", {quote.NEURAL: usati})
    pr = Procedura(radice=tmp_path / "lib", modelli=modelli, cerca_ffmpeg=lambda: object(),
                   ha_chiave=lambda: chiave, leggi_uso=lambda: uso)
    return ProceduraGuidata(lambda: pr, scegli_file=lambda: ""), pr


def test_voci_google_nascoste_senza_chiave(app, tmp_path, modelli):
    g, _ = con_google(tmp_path, modelli, chiave=False)
    assert all(r.isHidden() for r in g.voci_google) and g.avviso_google.isHidden()


def test_voci_google_con_chiave_e_avviso(app, tmp_path, modelli):
    g, _ = con_google(tmp_path, modelli, chiave=True)
    assert all(not r.isHidden() and r.isEnabled() for r in g.voci_google)
    assert not g.avviso_google.isHidden() and "Google" in g.avviso_google.text()


def test_senza_modelli_ma_con_chiave_google_c_e_una_voce(app, tmp_path):
    g, _ = con_google(tmp_path, tmp_path / "vuota", chiave=True)
    assert g.voce_scelta() is not None and not g.errore.isVisible()


def test_quota_nel_passo_capitoli_con_voce_google(app, tmp_path, modelli, documento):
    g, pr = con_google(tmp_path, modelli, chiave=True, usati=999_990)
    g.voci[GOOGLE_VOCE].setChecked(True)
    porta_al_passo_3(g, documento)
    assert not g.quota.isHidden() and "Google" in g.quota.text()
    assert testi.PASSO_QUOTA_ECCEDE.split("{")[0] in g.quota.text()
    assert SEGRETO not in g.quota.text()
    g.nessuno.click()
    assert "0 caratteri" in g.quota.text() and testi.PASSO_QUOTA_ECCEDE.split("{")[0] not in g.quota.text()


def test_quota_nascosta_con_voce_locale(app, tmp_path, modelli, documento):
    g, _ = con_google(tmp_path, modelli, chiave=True)
    g.voci[VOCE].setChecked(True)
    porta_al_passo_3(g, documento)
    assert g.quota.isHidden()


def test_voci_google_si_aggiornano_tornando_alla_pagina(app, tmp_path, modelli):
    stato = {"chiave": False}
    pr = Procedura(radice=tmp_path / "lib", modelli=modelli, cerca_ffmpeg=lambda: object(),
                   ha_chiave=lambda: stato["chiave"])
    g = ProceduraGuidata(lambda: pr, scegli_file=lambda: "")
    g.show()
    assert all(r.isHidden() for r in g.voci_google)
    g.hide()
    stato["chiave"] = True  # la chiave viene salvata nelle Impostazioni
    g.show()
    assert all(not r.isHidden() for r in g.voci_google)


def test_voci_in_area_scorrevole(app, tmp_path, modelli):
    g, _ = con_google(tmp_path, modelli, chiave=True)
    assert g.area_voci.widget().isAncestorOf(g.voci[GOOGLE_VOCE])


def test_voci_altre_lingue_e_avviso_sperimentale(app, tmp_path, modelli):
    g, _, _ = guidata(tmp_path, modelli)
    # con il modello Kokoro presente le voci en/fr/es sono scelte possibili; il tedesco (modello assente) no
    assert g.voci["kokoro_af_heart"].isEnabled() and "inglese" in g.voci["kokoro_af_heart"].text()
    assert not g.voci["piper_thorsten"].isEnabled() and "non scaricata" in g.voci["piper_thorsten"].text()
    assert g.avviso_lingua.isHidden()
    g.voci["kokoro_ff_siwis"].click()
    assert not g.avviso_lingua.isHidden() and "sperimentale" in g.avviso_lingua.text()
    g.voci["kokoro_af_heart"].click()
    assert g.avviso_lingua.isHidden()
    assert g.voce_scelta() == "kokoro_af_heart"


def _svuota_primo_capitolo(g, pr):
    """Rende «escluso» e senza testo il primo capitolo e ricostruisce l'elenco (Indietro, Avanti)."""
    from project import Progetto
    o = g.selezionati()[0]
    with Progetto.apri(pr.cartella) as p:
        p._con.execute("DELETE FROM spezzone WHERE capitolo = ?", (o,))
        p._con.execute("UPDATE capitolo SET stato = 'escluso', motivo = 'Capitolo senza testo', spezzoni_totali = 0, "
                       "caratteri_totali = 0 WHERE ordine = ?", (o,))
    g.vai_al_passo(1)
    g.avanti.click()
    return o


def test_elenco_mostra_i_caratteri_e_il_clic_carica_il_testo(app, tmp_path, modelli, documento):
    g, pr, _ = guidata(tmp_path, modelli)
    porta_al_passo_3(g, documento)
    riga = pr.capitoli()[0]
    assert riga.caratteri_totali > 0 and "car." in g.elenco.item(0).text()
    assert g.pannello.ordine is None and g.pannello.editor.isReadOnly()
    g.elenco.setCurrentRow(0)
    assert g.pannello.ordine == riga.ordine and not g.pannello.editor.isReadOnly() and g.pannello.editor.toPlainText()


def test_capitolo_a_zero_caratteri_accetta_testo_e_si_spunta(app, tmp_path, modelli, documento):
    g, pr, _ = guidata(tmp_path, modelli)
    porta_al_passo_3(g, documento)
    o = _svuota_primo_capitolo(g, pr)
    assert g.elenco.item(0).text().endswith("· 0 car.")
    assert g.elenco.item(0).checkState() == Qt.Unchecked and o not in g.selezionati()  # escluso: non spuntato
    g.elenco.setCurrentRow(0)
    assert not g.pannello.editor.isReadOnly() and g.pannello.editor.toPlainText() == ""
    g.pannello.editor.setPlainText("Testo inserito a mano.")
    assert g.pannello.salva_testo()
    assert g.elenco.item(0).text().endswith("· 37 car.") and g.elenco.item(0).checkState() == Qt.Checked
    assert pr.capitoli()[0].stato == "da_fare"


def test_modifiche_non_salvate_si_chiedono_cambiando_capitolo_o_passo(app, tmp_path, modelli, documento, banco, monkeypatch):
    monkeypatch.setattr(procedura, "comprimi_libro_azione", lambda cartella, **k: EsitoCompressione(fatti=1))
    g, pr, _ = guidata(tmp_path, modelli, banco)
    finali = []
    g.finita.connect(finali.append)
    porta_al_passo_3(g, documento)
    g.elenco.setCurrentRow(0)
    g.pannello.editor.setPlainText("Modificato.")
    risposte = iter(["resta", "scarta", "salva"])
    monkeypatch.setattr(g, "_chiedi_modifiche", lambda: next(risposte))
    g.indietro.click()  # resta: si rimane al passo 3 con il testo modificato
    assert g.passo == 2 and g.pannello.modificato()
    g.indietro.click()  # scarta: si torna indietro
    assert g.passo == 1
    g.avanti.click()
    g.elenco.setCurrentRow(0)
    g.pannello.editor.setPlainText("Testo salvato dalla domanda.")
    g.avanti.click()  # salva: poi parte la conversione
    assert g.passo == 3, g.errore.text()
    from project.condivisione import leggi_testo_capitolo
    from project import Progetto
    with Progetto.apri(pr.cartella) as p:
        assert leggi_testo_capitolo(p, g.selezionati()[0]) == "Testo salvato dalla domanda."
    aspetta(lambda: (app.processEvents(), g.converti.aggiorna(), bool(finali))[2], 90)
    aspetta(lambda: (app.processEvents(), not g.converti.compressione_in_corso())[1], 30)


def test_titolo_modificabile_nel_pannello_e_nell_elenco(app, tmp_path, modelli, documento):
    g, pr, _ = guidata(tmp_path, modelli)
    porta_al_passo_3(g, documento)
    g.elenco.setCurrentRow(0)
    assert not g.pannello.titolo.isReadOnly() and g.pannello.titolo.text() == pr.capitoli()[0].titolo
    g.pannello.titolo.setText("Un altro titolo")
    assert g.pannello.modificato()
    assert g.pannello.salva_testo() and not g.pannello.modificato()
    assert g.elenco.item(0).text().startswith("Un altro titolo · ") and pr.capitoli()[0].titolo == "Un altro titolo"
    g.pannello.titolo.setText("  ")
    assert not g.pannello.salva_testo() and not g.pannello.errore.isHidden()


def test_capitolo_senza_testo_spuntato_legge_solo_il_titolo(app, tmp_path, modelli, documento, banco, monkeypatch):
    from project import Progetto
    monkeypatch.setattr(procedura, "comprimi_libro_azione", lambda cartella, **k: EsitoCompressione(fatti=1))
    g, pr, _ = guidata(tmp_path, modelli, banco)
    finali = []
    g.finita.connect(finali.append)
    porta_al_passo_3(g, documento)
    o = _svuota_primo_capitolo(g, pr)
    g.elenco.item(0).setCheckState(Qt.Checked)  # solo il titolo
    g.avanti.click()
    assert g.passo == 3, g.errore.text()
    aspetta(lambda: (app.processEvents(), g.converti.aggiorna(), bool(finali))[2], 90)
    aspetta(lambda: (app.processEvents(), not g.converti.compressione_in_corso())[1], 30)
    assert finali == ["completato"]
    with Progetto.apri(pr.cartella) as p:
        assert p.capitolo(o).stato == "completato" and [x.ruolo for x in p.spezzoni(o)] == ["titolo"]
