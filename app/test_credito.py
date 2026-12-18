"""
Test del modulo Credito (nessun DB, nessun dato reale): lettura dell'Excel
«KPI CREDITO» inventato da dati_prova.workbook_credito, controlli di
quadratura, riservatezza (nessun dato di cliente), salvataggio in una
transazione e pagine renderizzate con AppTest.

Esecuzione (da dentro app\\):  .venv\\Scripts\\python.exe test_credito.py
"""
from __future__ import annotations

import io
from contextlib import contextmanager
from datetime import date

import pandas as pd
import streamlit as st
from streamlit.testing.v1 import AppTest

import auth
import branding
import credito_catalogo as cc
import credito_dati as cd
import credito_import as ci
import dati_prova as dp
import file_condivisi as fc
import kpi_import as ki
import db
import kpi_dati
import kpi_obiettivi as ko
import ui_credito

dp.senza_postit()


def _imp(**k) -> ci.CreditoImportato:
    return ci.leggi(dp.workbook_credito(**k), "KPI CREDITO prova.xlsx")


def test_lettura():
    imp, attesi = _imp(), dp.valori_credito_prova()
    assert (imp.societa, imp.data_rif, imp.anno, imp.mese) == ("gazel", date(2026, 12, 2), 2026, 11), \
        "file del 02/12 = report di novembre"
    assert not imp.mancanti and not imp.avvisi, imp.avvisi
    for k, v in attesi.items():
        assert imp.valori.get(k) == v, (k, imp.valori.get(k), v)
    assert imp.periodo_diffide == ""                        # formato per mese: nessuna riga «Periodo…»
    v = ci.verifiche(imp.valori, imp.dettaglio, imp.testi)
    assert v == {"cash_risk": ("ok", "quadra con l'Aging"), "scaduto": ("ok", "quadra con le agenzie"),
                 "diffide": ("ok", "quadra con Diffide e sospensioni")}, v
    blocchi = {d["blocco"] for d in imp.dettaglio if d["foglio"] == ci.F_AGENZIE}
    assert blocchi == {"Storico", "Periodo 2"}, blocchi
    # note delle etichette: il seguito nel file, «(Attivi)» -> «Solo clienti attivi»
    assert imp.testi == {"CASH_RISK_60": cc.SOLO_ATTIVI, "SC_REC_TOT_EUR": "da luglio 2025 a novembre 2026",
                         "STRONG_KO_PCT": "Periodo osservato 24/11-02/12",
                         "STRONG_PAG_EUR": "Periodo osservato 24/11-02/12",
                         "STRONG_PAG_PCT": "Periodo osservato 24/11-02/12"}, imp.testi
    # una riga per codice (chiave primaria): valore e nota insieme
    righe = ci.righe_valori(imp)
    assert len({k for k, _, _ in righe}) == len(righe)
    assert dict((k, (val, t)) for k, val, t in righe)["CASH_RISK_60"] == (12_000.0, cc.SOLO_ATTIVI)
    print("OK - lettura: KPI per etichetta (valore, importo, scaduto di partenza) anche sotto righe di "
          "descrizione, note delle etichette, mese del report = M-1, dettaglio a blocchi, controlli che quadrano")


def test_diffide_formati():
    """Due formati del foglio DIFFIDE E SOSPENSIONI (file dell'11/12/2026):
    Gazel a blocchi per mese senza intestazione delle percentuali, LifeGate
    con un blocco unico e il periodo. Le colonne escono con nomi uniformi."""
    att = dp.valori_credito_prova()
    mesi = _imp()
    d = [x for x in mesi.dettaglio if x["foglio"] == ci.F_DIFFIDE]
    assert ci._blocchi(d, ci.F_DIFFIDE, "DIFFIDE") == ["DIFFIDE OTTOBRE", "DIFFIDE NOVEMBRE"]
    assert {x["colonna"] for x in d} == {"Valore", "Importo", "Numero", "Percentuale"}, {x["colonna"] for x in d}
    entro = {x["blocco"]: x["valore"] for x in d if x["nome"].startswith("Recuperato entro")
             and x["colonna"] == "Percentuale"}
    assert entro == {"DIFFIDE OTTOBRE": att["MESSA_MORA_M2_PCT"], "DIFFIDE NOVEMBRE": att["MESSA_MORA_M1_PCT"]}
    assert ui_credito._unita_diffide("Totale diffidato (da pagare alla data invio)", "Valore") == "€"
    assert ui_credito._unita_diffide("Diffide inviate (con data invio)", "Valore") == "N."
    assert ui_credito._unita_diffide("Rate del mese – totale importo", "Importo") == "€"
    periodo = _imp(diffide="periodo")
    assert periodo.periodo_diffide == "Periodo di riferimento 1-11 a 1-12"
    assert ci.verifiche(periodo.valori, periodo.dettaglio, periodo.testi)["diffide"][0] == "ok"
    # messa in mora del mese prima che non quadra con il blocco di ottobre
    ver = ci.verifiche(dict(mesi.valori, MESSA_MORA_M2_PCT=0.5), mesi.dettaglio)
    assert ver["diffide"][0] == "ko" and "50,0%" in ver["diffide"][1], ver["diffide"]
    print("OK - diffide: blocchi per mese (M-1 e M-2) e blocco unico con periodo, colonne uniformi, "
          "messa in mora verificata su entrambi i mesi")


def test_varianti_lifegate():
    """LifeGate: scaduto dei soli attivi (niente confronto con le agenzie, che
    sono di tutti i clienti), intestazione AGENZIA, colonna «cash at risk»."""
    import openpyxl
    att = dp.valori_credito_prova()
    wb = openpyxl.load_workbook(io.BytesIO(dp.workbook_credito(testa_agenzie="AGENZIA",
                                                               colonna_60="cash at risk")))
    ws = wb["DASHBOARD"]
    for riga in ws.iter_rows():
        for c in riga:
            if c.value == "% Scaduto totali / crediti commerciali totali":
                c.value = "% Scaduto Attivi/ crediti commerciali Attivi"
    buf = io.BytesIO()
    wb.save(buf)
    imp = ci.leggi(buf.getvalue(), "11.12.2026_KPI CREDITO_Lifegate.xlsx")
    assert imp.valori["SCADUTO_PCT"] == att["SCADUTO_PCT"] and imp.testi["SCADUTO_PCT"] == cc.SOLO_ATTIVI
    assert not imp.mancanti and not imp.avvisi, imp.avvisi
    ver = ci.verifiche(imp.valori, imp.dettaglio, imp.testi)
    assert "scaduto" not in ver or "somma per anno" in ver["scaduto"][1]
    assert ver["cash_risk"] == ("ok", "quadra con l'Aging")
    assert {x["blocco"] for x in imp.dettaglio if x["foglio"] == ci.F_AGENZIE} == {"Storico", "Periodo 2"}
    t = cc.PER_TESSERA["SCADUTO_PCT"]
    assert cc.SOLO_ATTIVI in ui_credito.modello(t, imp.valori, {}, [], 2026, 11, testi=imp.testi)["note"]
    # insoluto del mese: SDD + PagoPA deve fare il totale
    v = dict(att, SCADUTO_M1_SDD_EUR=1.0)
    assert ci.verifiche(_imp(valori=v).valori, [])["scaduto_mese"][0] == "ko"
    print("OK - varianti LifeGate: scaduto dei soli attivi con nota, AGENZIA, cash at risk; "
          "insoluto del mese = SDD + PagoPA")


def test_riservatezza():
    imp = _imp()
    # fuori il digest: l'xlsx di prova si porta dentro l'ora di creazione, quindi
    # cambia a ogni run, e un "999" capitato nell'hash faceva cadere il test
    tutto = repr({k: v for k, v in imp.__dict__.items() if k != "sha256"})
    for vietato in ("Cliente Finto", "C001", "C002", "XXXFNT", "NON LEGGERE", "999", "rateizzazione"):
        assert vietato not in tutto, vietato
    assert "rateizzazione" in dp.NOTA_FINTA, "la colonna NOTE del DASHBOARD non si legge"
    assert "Annullati" not in tutto, "della riga «Annullati N PDR su M» solo i due conteggi"
    assert (imp.valori["PDR_ANNULLATI_N"], imp.valori["PDR_N"]) == (3.0, 40.0)
    aging = [d for d in imp.dettaglio if d["foglio"] == ci.F_AGING]
    assert {d["nome"] for d in aging} == {"Totale", "Clienti attivi", "Clienti cessati"}, "dall'Aging solo totali"
    tot = {d["colonna"]: d["valore"] for d in aging if d["blocco"] == "totali"}
    assert tot["Clienti con scaduto"] == 2 and tot["Clienti con piano di rientro"] == 1
    assert tot["Scaduto Attuale"] == 15_500 and tot["30 gg"] == 3_000
    assert {d["foglio"] for d in imp.dettaglio} == {ci.F_DIFFIDE, ci.F_AGENZIE, ci.F_AGING}
    print("OK - riservatezza: dall'Aging solo somme e conteggi, INSOLUTO SU PORTAFOGLIO mai letto")


def test_file_anomali():
    for titolo, segno in (("KPI MONITORING GAZEL OTTOBRE 2026", "Carica KPI"),):
        try:
            _imp(titolo=titolo)
            raise AssertionError("il file dei KPI direzionali va rifiutato")
        except ci.ImportCreditoError as e:
            assert segno in str(e)
    try:
        _imp(togli=tuple(v.codice for v in cc.VOCI[:30]))
        raise AssertionError("troppe voci mancanti: non è il file giusto")
    except ci.ImportCreditoError as e:
        assert "mancano 30 indicatori" in str(e)
    try:
        ci.leggi(b"non sono un excel", "x.xlsx")
        raise AssertionError("file illeggibile")
    except ci.ImportCreditoError:
        pass
    imp = _imp(togli=("PEC_PCT",))
    assert imp.mancanti == ["PEC_PCT"] and imp.valori["PEC_PCT"] is None
    assert any("PERCENTUALE CLIENTI CON INDIRIZZO PEC" in a for a in imp.avvisi)
    # etichetta presente ma cella vuota (LifeGate 11/12/2026): non è «mancante», ma va detto
    imp = _imp(valori=dict(dp.valori_credito_prova(), SDD_PCT=None))
    assert not imp.mancanti and imp.valori["SDD_PCT"] is None
    assert any("1 indicatori hanno l'etichetta ma nessun numero" in a and "SDD M -1" in a for a in imp.avvisi)
    # un'etichetta più lunga di un'altra voce non va presa dalla voce a prefisso
    assert ci._etichette_lunghe(cc.norm("RECOVERY RATE (Attivi)")) == \
        [cc.norm("RECOVERY RATE (Attivi) esclusi gli ultimi 2 mesi")]
    imp = _imp(agenzie=False)
    assert "Manca il foglio PERFORMANCE AGENZIE." in imp.avvisi
    # società fuori dal titolo: la sceglie chi carica
    assert _imp(titolo="KPI CREDITO").societa is None
    print("OK - file anomali: KPI direzionali e file sbagliati rifiutati, voci mancanti segnalate, "
          "società da scegliere se manca nel titolo")


def test_file_grandi():
    """Il file si apre in streaming: un file grande o con un foglio enorme non
    deve più far cadere il portale (successo l'11/12/2026 con un file da 40 MB)."""
    import openpyxl

    contenuto = dp.workbook_credito()
    wb = ki._apri(contenuto, "x.xlsx")
    assert wb.read_only, "sola lettura: dei fogli non richiesti non si legge una cella"
    wb.close()
    # un foglio enorme in più non cambia né il risultato né gli avvisi
    base = openpyxl.load_workbook(io.BytesIO(contenuto))
    extra = base.create_sheet("ESTRAZIONE CLIENTI")
    for i in range(3000):
        extra.append([f"C{i}", "Cliente di prova", i * 1.5])
    buf = io.BytesIO()
    base.save(buf)
    a, b = ci.leggi(contenuto, "x.xlsx"), ci.leggi(buf.getvalue(), "x.xlsx")
    assert (a.valori, a.dettaglio, a.avvisi) == (b.valori, b.dettaglio, b.avvisi)
    # oltre il peso massimo: messaggio chiaro, il file non viene nemmeno aperto
    vecchio = ki.MAX_FILE_MB
    ki.MAX_FILE_MB = 0.001
    try:
        try:
            ci.leggi(contenuto, "x.xlsx")
            raise AssertionError("un file oltre il limite deve essere rifiutato")
        except ci.ImportCreditoError as e:
            assert "troppo grande" in str(e)
    finally:
        ki.MAX_FILE_MB = vecchio
    # Aging più lungo del limite: totali incompleti, e si dice
    wb = ki._apri(contenuto, "x.xlsx")
    righe = list(wb[ci._foglio(wb, "AGING")].iter_rows(values_only=True))
    wb.close()
    vecchio = ci.MAX_RIGHE
    ci.MAX_RIGHE = len(righe) - 2          # il limite cade prima dell'ultima riga di clienti
    try:
        _, avvisi = ci.leggi_aging(righe)
        assert any("totali per fascia sono incompleti" in x for x in avvisi)
    finally:
        ci.MAX_RIGHE = vecchio
    assert not any("incompleti" in x for x in a.avvisi)
    # griglia: oltre il limite si taglia e lo si dice; le righe vuote in coda non contano
    ws = openpyxl.Workbook().active
    for i in range(12):
        ws.append([f"riga {i}", i])
    vecchio = ci.MAX_RIGHE_GRIGLIA
    ci.MAX_RIGHE_GRIGLIA = 10
    try:
        g, tagliato = ci._griglia(ws)
        assert len(g) == 10 and tagliato and "più di 10 righe" in ci._avviso_taglio("DASHBOARD")
        ci.MAX_RIGHE_GRIGLIA = 12
        assert ci._griglia(ws) == ([[f"riga {i}", i] for i in range(12)], False)
    finally:
        ci.MAX_RIGHE_GRIGLIA = vecchio
    # senza DASHBOARD: l'errore elenca i fogli trovati (serve a capire che file è)
    altro = openpyxl.Workbook()
    altro.active.title = "Estrazione"
    buf = io.BytesIO()
    altro.save(buf)
    try:
        ci.leggi(buf.getvalue(), "x.xlsx")
        raise AssertionError("senza DASHBOARD il file va rifiutato")
    except ci.ImportCreditoError as e:
        assert "Fogli trovati: Estrazione" in str(e)
    print("OK - file grandi: lettura in streaming, peso massimo, Aging e griglie oltre il limite segnalati, "
          "fogli elencati se manca il DASHBOARD")


def test_invio_file_temporaneo():
    """Invio temporaneo del file intero (file_condivisi): pezzi, impronta,
    limiti, e il riquadro che compare solo quando l'invio è acceso."""
    import hashlib

    dati = bytes(range(256)) * 10_000                         # 2,56 MB finti
    parti = fc.pezzi(dati)
    assert len(parti) == 3 and all(len(p) <= fc.PEZZO for p in parti) and fc.pezzi(b"") == []
    assert fc.ricomponi(parti, hashlib.sha256(dati).hexdigest()) == dati
    try:
        fc.ricomponi(parti[:-1], hashlib.sha256(dati).hexdigest())
        raise AssertionError("un file incompleto non deve passare il controllo dell'impronta")
    except ValueError:
        pass

    class _Cur:
        def __init__(self, log):
            self.log = log

        def execute(self, sql, params=()):
            self.log.append((sql.split()[2], params))

        def fetchone(self):
            return {"id": 7}

    class _Conn:
        def __init__(self, log):
            self.log = log

        def cursor(self):
            return _Cur(self.log)

        @contextmanager
        def transaction(self):
            yield

    log, risposte = [], {"sha": [], "somma": [(0,)]}

    @contextmanager
    def _connect(**_):
        yield _Conn(log)

    def _query(sql, params=None, base=""):
        return risposte["sha"] if "sha256 =" in sql else risposte["somma"]

    orig = db.connect, db.query
    db.connect, db.query = _connect, _query
    try:
        passi = []
        assert fc.invia(dati, "nuovo tracciato.xlsx", "credito", "Tester", " nota ", passi.append) == 7
        assert [x[0] for x in log] == [fc.T_FILE] + [fc.T_PEZZI] * 3 and passi[-1] == 1.0
        assert log[0][1][:3] == ("credito", "nuovo tracciato.xlsx", len(dati)) and log[0][1][5] == "nota"
        assert b"".join(x[1][2] for x in log[1:]) == dati and [x[1][1] for x in log[1:]] == [0, 1, 2]
        for caso, atteso in ((lambda: fc.invia(b"", "x", "credito", "T"), "vuoto"),):
            try:
                caso()
                raise AssertionError(atteso)
            except fc.InvioError as e:
                assert atteso in str(e)
        risposte["sha"] = [(3,)]
        try:
            fc.invia(dati, "x.xlsx", "credito", "T")
            raise AssertionError("un doppione va rifiutato")
        except fc.InvioError as e:
            assert "già arrivato (invio n. 3)" in str(e)
        risposte["sha"], risposte["somma"] = [], [(fc.MAX_TOTALE_MB * 1024 * 1024,)]
        try:
            fc.invia(dati, "x.xlsx", "credito", "T")
            raise AssertionError("senza spazio l'invio va rifiutato")
        except fc.InvioError as e:
            assert "spazio" in str(e)
        vecchio, fc.MAX_FILE_MB = fc.MAX_FILE_MB, 1
        try:
            fc.invia(dati, "x.xlsx", "credito", "T")
            raise AssertionError("oltre il peso massimo l'invio va rifiutato")
        except fc.InvioError as e:
            assert "massimo è 1 MB" in str(e)
        finally:
            fc.MAX_FILE_MB = vecchio
        # spento se il database non risponde o il permesso non c'è
        db.query = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("giù"))
        assert fc.attiva.__wrapped__() is False
        db.query = lambda *a, **k: [(False,)]
        assert fc.attiva.__wrapped__() is False
        db.query = lambda *a, **k: [(True,)]
        assert fc.attiva.__wrapped__() is True
    finally:
        db.connect, db.query = orig

    # il riquadro: avviso sui dati interi, conferma obbligatoria, esito
    def _script():
        import ui_credito as u
        u._pannello_invio(b"x" * 2048, "nuovo tracciato.xlsx", "Tester")

    inviati = []
    orig_invia = fc.invia
    fc.invia = lambda contenuto, nome, modulo, utente, nota="", avanzamento=None: (
        inviati.append((len(contenuto), nome, modulo, utente, nota)) or 12)
    try:
        at = AppTest.from_function(_script, default_timeout=60)
        at.run()
        assert not at.exception, [str(e.value)[:300] for e in at.exception]
        assert "per intero" in _testo(at) and "temporanea" in _testo(at)
        assert at.button(key="cr_invio_btn").disabled, "senza la conferma non si invia"
        at.checkbox(key="cr_invio_ok").check().run()
        at.text_input(key="cr_invio_nota").set_value("tracciato di dicembre").run()
        at.button(key="cr_invio_btn").click().run()
        assert not at.exception and inviati == [(2048, "nuovo tracciato.xlsx", "credito", "Tester",
                                                 "tracciato di dicembre")]
        assert any("invio n. 12" in str(x.value) for x in at.success)

        def _rifiuta(*a, **k):
            raise fc.InvioError("Questo stesso file è già arrivato (invio n. 12)")
        fc.invia = _rifiuta
        at.button(key="cr_invio_btn").click().run()
        assert not at.exception and any("già arrivato" in str(x.value) for x in at.warning)
    finally:
        fc.invia = orig_invia
    print("OK - invio temporaneo del file: pezzi e impronta, una transazione, doppioni, spazio e peso massimo, "
          "spento senza permesso, riquadro con conferma")


def test_controlli_che_non_quadrano():
    v = dp.valori_credito_prova()
    v.update(CASH_RISK_60=13_000.0, RIMBORSI_PCT=0.02, CESSAZIONI_PCT=0.02, RR_M1_CASH=1.0)
    imp = _imp(valori=v)
    ver = ci.verifiche(imp.valori, imp.dettaglio, imp.testi)
    assert ver["cash_risk"][0] == "ko" and "13.000 €" in ver["cash_risk"][1], ver["cash_risk"]
    assert ver["eventi"][0] == "ko" and ver["recovery_m1"][0] == "ko"
    assert sum(a.startswith("Controllo:") for a in imp.avvisi) == 3, imp.avvisi
    v = dp.valori_credito_prova()
    v["SCADUTO_EUR"] = 90_000.0               # né le agenzie né la somma per anno
    ver = ci.verifiche(_imp(valori=v).valori, _imp(valori=v).dettaglio)
    assert ver["scaduto"][0] == "ko"
    print("OK - controlli: Aging, eventi uguali, recovery del mese e scaduto per anno segnalati")


def test_catalogo():
    assert cc.sposta(2026, 1, -1) == (2025, 12) and cc.sposta(2026, 12, 1) == (2027, 1)
    assert cc.testo_rif("M-1", 2026, 11) == "novembre 2026"
    assert cc.testo_rif("M-2", 2026, 1) == "dicembre 2025"
    assert cc.testo_rif("M", 2026, 11).startswith("dicembre 2026")
    assert len({v.codice for v in cc.VOCI}) == len(cc.VOCI), "codici unici"
    for t in cc.TESSERE:
        assert t.famiglia in cc.FAMIGLIE
        assert t.codice in cc.PER_CODICE, t.codice
        for _, codice in t.righe:
            assert codice in cc.PER_CODICE or codice.endswith(("_EUR", "_CASH", "_BASE")), codice
    for codice, _, direzione in cc.CONFRONTO:
        assert codice in cc.PER_CODICE and direzione in (1, -1), codice
    print("OK - catalogo: mesi del report, codici unici, riquadri e confronto su voci esistenti")


def test_obiettivi_logica():
    alto, basso = (1, 0.85, 0.80), (-1, 0.08, None)
    assert cc.esito_obiettivo(0.90, alto) == ("ok", "▲") and cc.esito_obiettivo(0.85, alto) == ("ok", "●")
    assert cc.esito_obiettivo(0.82, alto) == ("warn", "▼"), "tra soglia e obiettivo"
    assert cc.esito_obiettivo(0.70, alto) == ("crit", "▼")
    # più basso è meglio: sotto l'obiettivo è verde, sopra è rosso (senza soglia)
    assert cc.esito_obiettivo(0.05, basso) == ("ok", "▼") and cc.esito_obiettivo(0.10, basso) == ("crit", "▲")
    assert cc.esito_obiettivo(None, alto) is None and cc.esito_obiettivo(0.5, None) is None
    codici = [c for _, c in cc.CON_OBIETTIVO]
    assert len(codici) == len(set(codici)) and all(c in cc.PER_CODICE for c in codici)
    assert all(f in cc.FAMIGLIE for f, _ in cc.CON_OBIETTIVO)
    assert {t.codice for t in cc.TESSERE} <= set(codici), "ogni riquadro può avere un obiettivo"
    assert {c for c, _, _ in cc.CONFRONTO} <= set(codici) and not any("_M2" in c for c in codici)
    for t in cc.TESSERE:
        assert cc.direzione(t.codice) == t.direzione, t.codice
    for c, _, d in cc.CONFRONTO:
        assert cc.direzione(c) == d, c
    # il «mese prima» usa l'obiettivo del mese
    ob = {"RR_M1_PCT": alto}
    assert cc.obiettivo_di(ob, "RR_M2_PCT") == alto and cc.obiettivo_di(ob, "RR_TOT_PCT") is None
    assert cc.obiettivo_di({}, "RR_M1_PCT") is None and cc.obiettivo_di(None, "RR_M1_PCT") is None
    # riquadro: stato dal semaforo, freccia sull'obiettivo e sulle righe di dettaglio
    imp = _imp()
    t = cc.PER_TESSERA["RR_TOT_PCT"]
    v = imp.valori["RR_TOT_PCT"]
    obiettivi = {"RR_TOT_PCT": (1, v + 0.05, v - 0.01), "RR_M1_PCT": (1, 0.0, None)}
    vm = ui_credito.modello(t, imp.valori, {}, [], 2026, 11, obiettivi=obiettivi)
    assert vm["stato"] == "warn" and vm["obiettivo"][:2] == ("warn", "▼") and "label_stato" not in vm
    assert vm["obiettivo"][2].startswith("Obiettivo 2026: ≥ ") and "attenzione sotto" in vm["obiettivo"][2]
    assert vm["split_segno"]["Nel mese"][:2] == ("ok", "▲") and vm["split_segno"]["Nel mese prima"][0] == "ok"
    assert "Cash recuperato" not in vm["split_segno"], "gli importi di dettaglio non hanno obiettivo"
    html = branding.riquadro_kpi(vm)
    assert html.count("class='mg-ob ok'") == 2 and "class='mg-ob warn'" in html and "mg-st warn" in html
    senza = ui_credito.modello(t, imp.valori, {}, [], 2026, 11)
    assert senza["stato"] == "bp" and "obiettivo" not in senza and not senza["split_segno"]
    assert "mg-ob" not in branding.riquadro_kpi(senza)
    print("OK - obiettivi: verde/giallo/rosso secondo il verso, freccia sopra/sotto, M-2 con l'obiettivo "
          "di M-1, riquadri e righe di dettaglio")


class _Cur:
    def __init__(self, log):
        self.log = log

    def execute(self, sql, p=None):
        self.log.append(("execute", " ".join(sql.split()), p))

    def executemany(self, sql, righe):
        self.log.append(("executemany", " ".join(sql.split()), list(righe)))

    def fetchone(self):
        return {"id": 7}


class _Conn:
    def __init__(self):
        self.log, self.transazioni = [], 0

    @contextmanager
    def transaction(self):
        self.transazioni += 1
        yield

    def cursor(self):
        return _Cur(self.log)

    def execute(self, sql, p=None):
        self.log.append(("execute", " ".join(sql.split()), p))


def test_salvataggio():
    imp, conn = _imp(), _Conn()
    orig = db.connect

    @contextmanager
    def finta(**k):
        assert k.get("base") == "newatt"
        yield conn
    db.connect = finta
    try:
        assert cd.salva_caricamento(imp, "gazel", 2026, 11, "f.xlsx", "Tester", "") == 7
        cd.annulla_caricamento(7, "Tester")
    finally:
        db.connect = orig
    assert conn.transazioni == 2, "una transazione per salvataggio e una per l'annullo"
    car, val, det, ann = conn.log
    assert "INTO public.credito_caricamenti" in car[1] and car[2][:4] == ("gazel", 2026, 11, date(2026, 12, 2))
    assert len(val[2]) == len(ci.righe_valori(imp)) and all(r[0] == 7 for r in val[2])
    assert len(det[2]) == len(imp.dettaglio) and "INTO public.credito_dettaglio" in det[1]
    assert ann[1].startswith("UPDATE public.credito_caricamenti SET annullato = true") and ann[2][1] == 7
    # obiettivi: solo le righe cambiate, in una transazione
    conn = _Conn()
    db.connect = finta
    try:
        scrivere, cancellare = ko.calcola_modifiche(
            {"SDD_PCT": (1, 0.7, None), "PEC_PCT": (1, 0.1, None), "KO_CREDITO_PCT": (-1, 0.05, None)},
            {"SDD_PCT": (1, 0.75, 0.7), "PEC_PCT": (1, None, None), "KO_CREDITO_PCT": (-1, 0.05, None)})
        cd.salva_obiettivi("gazel", 2026, scrivere, cancellare, "Tester")
    finally:
        db.connect = orig
    assert conn.transazioni == 1 and len(conn.log) == 2
    assert conn.log[0][2] == [("gazel", 2026, "SDD_PCT", 1, 0.75, 0.7, "Tester")], conn.log[0][2]
    assert "ON CONFLICT (societa, anno, codice) DO UPDATE" in conn.log[0][1]
    assert conn.log[1][1].startswith("DELETE FROM public.credito_obiettivi") and \
        conn.log[1][2] == ("gazel", 2026, ["PEC_PCT"])
    print("OK - salvataggio: caricamento, KPI e dettaglio in una transazione; annullo = versione esclusa; "
          "obiettivi: solo le righe cambiate")


def _anteprima_finta():
    import dati_prova
    import credito_import
    import ui_credito
    imp = credito_import.leggi(dati_prova.workbook_credito(), "KPI CREDITO prova.xlsx")
    ui_credito._anteprima(imp, "KPI CREDITO prova.xlsx", "Tester", ["gazel"])


def test_sostituzione_di_un_mese():
    """Mese già caricato: avviso, spunta obbligatoria, poi il nuovo caricamento prende il posto del vecchio."""
    import ui_kpi
    # quale caricamento è «in uso»: l'ultimo non annullato, come le viste *_correnti
    viste, orig_q = [], db.query
    db.query = lambda sql, params=None, base="newatt": viste.append((sql, params)) or [
        (3, "vecchio.xlsx", "abc", date(2026, 12, 2), "Mario", pd.Timestamp("2026-12-11 09:30", tz="UTC"))]
    try:
        prec = cd.in_uso("gazel", 2026, 11)
        assert prec["id"] == 3 and prec["file_nome"] == "vecchio.xlsx"
        assert "NOT annullato ORDER BY id DESC LIMIT 1" in viste[0][0] and viste[0][1] == ("gazel", 2026, 11)
        db.query = lambda *a, **k: []
        assert cd.in_uso("gazel", 2026, 10) is None
    finally:
        db.query = orig_q
    reg = pd.DataFrame({"id": [5, 4, 3, 2, 1], "societa": ["gazel", "gazel", "gazel", "lifegate", "gazel"],
                        "anno": [2026] * 5, "mese": [11, 11, 11, 11, 10], "annullato": [True, False, False, False, False]})
    assert ui_kpi.stati_caricamenti(reg) == ["annullato", "in uso", "sostituito", "in uso", "in uso"]
    assert ui_kpi.stati_caricamenti(reg.iloc[:0]) == []
    # pagina: senza precedenti si salva subito; con un precedente serve la spunta
    import registro_moduli
    salvati, orig = [], (cd.in_uso, cd.salva_caricamento, registro_moduli.PER_CREDITO)
    registro_moduli.PER_CREDITO = {}        # fuori dall'app non c'è la pagina a cui collegarsi dopo il salvataggio
    cd.salva_caricamento = lambda imp, s, a, m, nome, u, note="": salvati.append((s, a, m, nome)) or 9
    try:
        cd.in_uso = lambda s, a, m: None
        at = AppTest.from_function(_anteprima_finta, default_timeout=120).run()
        assert not at.exception, [str(e.value)[:300] for e in at.exception]
        b = at.button(key="cr_up_salva")
        assert b.label == "Conferma e salva" and not b.disabled and not at.checkbox
        cd.in_uso = lambda s, a, m: prec
        at = AppTest.from_function(_anteprima_finta, default_timeout=120).run()
        assert not at.exception, [str(e.value)[:300] for e in at.exception]
        avviso = " ".join(w.value for w in at.warning)
        assert all(x in avviso for x in ("Gazel · novembre 2026 è già stato caricato", "n. 3", "vecchio.xlsx",
                                         "dati al 02/12/2026", "Mario", "11/12/2026 alle 10:30",
                                         "sostituiscono quelli esistenti")), avviso
        assert "identico" not in avviso
        b = at.button(key="cr_up_salva")
        assert b.label == "Sostituisci e salva" and b.disabled, "senza spunta non si salva"
        at.checkbox(key="cr_up_sost_gazel_2026_11").check().run()
        assert not at.button(key="cr_up_salva").disabled and not salvati
        at.button(key="cr_up_salva").click().run()
        assert salvati == [("gazel", 2026, 11, "KPI CREDITO prova.xlsx")] and not at.exception, salvati
        # stesso identico file: lo dice
        sha = _imp().sha256
        cd.in_uso = lambda s, a, m: {**prec, "file_sha256": sha}
        at = AppTest.from_function(_anteprima_finta, default_timeout=120).run()
        assert "identico" in " ".join(w.value for w in at.warning)
    finally:
        cd.in_uso, cd.salva_caricamento, registro_moduli.PER_CREDITO = orig
    print("OK - mese già caricato: avviso con il caricamento in uso, spunta obbligatoria, storico «in uso»/«sostituito»")


def test_ripartizione_scaduto():
    """Insoluto per anzianità (riquadro «% Insoluto» del modulo KPI): 4 fasce
    che coprono tutto l'Aging e sommano ESATTAMENTE a 100,0%."""
    aging = [d for d in _imp().dettaglio if d["foglio"] == ci.F_AGING]
    fasce = {cc.norm(d["colonna"]): d["valore"] for d in aging if d["blocco"] == "totali"}
    quote = cc.quote_scaduto(fasce)
    # 3.000 · 500 · 4.000 · 8.000 su 15.500: il decimo che manca va al resto più grande
    assert quote == [("Entro 30 gg", 0.194), ("30–60 gg", 0.032), ("60–90 gg", 0.258), ("Oltre 90 gg", 0.516)]
    assert sum(round(q * 1000) for _, q in quote) == 1000, "somma 100,0%"
    for importi in ((1, 1, 1, 0, 0, 0), (1, 2, 3, 4, 5, 6), (7, 0, 0, 0, 0, 0), (333.33, 333.33, 333.34, 0, 0, 0)):
        q = cc.quote_scaduto(dict(zip([k for k, _ in cc.FASCE_AGING], importi)))
        assert sum(round(x * 1000) for _, x in q) == 1000 and all(x >= 0 for _, x in q), (importi, q)
    assert cc.quote_scaduto({"30GG": 10.0})[0] == ("Entro 30 gg", 1.0), "fasce assenti = zero"
    for senza_senso in ({}, {"SCADUTOATTUALE": 100.0}, {"30GG": 0.0}, {"30GG": 50.0, "6090GG": -80.0},
                        {"30GG": float("nan")}):
        assert cc.quote_scaduto(senza_senso) is None, senza_senso
    # quale Aging per un report KPI: stesso mese, altrimenti il mese prima, mai più vecchio
    df = pd.concat([dp.aging_prova(2026, 9, (1, 1, 1, 1, 0, 0), "2026-10-02"), dp.aging_prova(2026, 10)])
    r = cd.scegli_ripartizione(df, 2026, 10)
    assert (r["anno"], r["mese"]) == (2026, 10) and r["quote"] == quote and f"{r['data_rif']:%d/%m/%Y}" == "03/11/2026"
    assert cd.scegli_ripartizione(df, 2026, 11)["mese"] == 10, "manca novembre: vale ottobre"
    # l'Aging del mese prima di quello scelto, per la variazione di ogni fascia
    assert (r["prima"]["anno"], r["prima"]["mese"]) == (2026, 9) and r["prima"]["quote"][0] == ("Entro 30 gg", 0.25)
    assert cd.scegli_ripartizione(df[df["mese"] == 10], 2026, 10)["prima"] is None
    assert cd.scegli_ripartizione(df, 2026, 12) is None and cd.scegli_ripartizione(df, 2026, 8) is None
    assert cd.scegli_ripartizione(df[df["mese"] == 9], 2027, 1) is None, "a cavallo d'anno conta il mese prima"
    assert cd.scegli_ripartizione(dp.aging_prova(2026, 12), 2027, 1)["mese"] == 12
    assert cd.scegli_ripartizione(df.iloc[0:0], 2026, 10) is None
    # il database non risponde: nessuna ripartizione, nessun errore
    orig = cd.carica_aging
    try:
        cd.carica_aging = lambda s: (_ for _ in ()).throw(RuntimeError("giù"))
        assert cd.ripartizione_scaduto("gazel", 2026, 10) is None
        cd.carica_aging = lambda s: df
        assert cd.ripartizione_scaduto("gazel", 2026, 10)["quote"] == quote
    finally:
        cd.carica_aging = orig
    html = branding.ripartizione({"titolo": "Insoluto per anzianità", "sotto": "Aging al 03/11/2026",
                                  "voci": [(n, f"{q * 100:.1f}%", q) for n, q in quote]})
    assert html.count("flex:") == 4 and "Oltre 90 gg<b>51.6%</b>" in html and "Aging al 03/11/2026" in html
    assert branding.ripartizione({"titolo": "x", "voci": []}) == ""
    print("OK - insoluto per anzianità: 4 fasce che sommano a 100,0%, Aging del mese o del mese prima, "
          "database giù = niente ripartizione")


def test_confronto_con_il_mese_prima():
    """Riquadri del Credito: variazione sul report prima anche nelle righe di
    dettaglio; valore identico = «invariato»."""
    att = dp.valori_credito_prova()
    prima = {k: v * 0.9 for k, v in att.items()}
    con_righe = [t for t in cc.TESSERE if t.righe]
    assert con_righe, "almeno un riquadro con righe di dettaglio"
    for t in con_righe:
        vm = ui_credito.modello(t, att, prima, [], 2026, 11)
        attese = {e for e, c in t.righe if att.get(c) is not None}
        assert set(vm["split_delta"]) == attese, (t.codice, vm["split_delta"])
        for (testo, tono, suggerimento), (_, codice) in zip(vm["split_delta"].values(),
                                                           [r for r in t.righe if r[0] in attese]):
            assert testo.startswith("▲ ") and suggerimento == "rispetto al report di ottobre"
            atteso = ("neutro" if cc.codice_obiettivo(codice) not in cc.CODICI_OBIETTIVO
                      else "buono" if cc.direzione(codice) == 1 else "cattivo")
            assert tono == atteso, (codice, tono)
        assert "class='mg-dr " in branding.riquadro_kpi(vm)
        assert ui_credito.modello(t, att, {}, [], 2026, 11)["split_delta"] == {}
    toni = {x[1] for t in con_righe for x in ui_credito.modello(t, att, prima, [], 2026, 11)["split_delta"].values()}
    assert toni == {"buono", "cattivo", "neutro"}, f"verso solo dove è definito: {toni}"
    t = cc.TESSERE[0]
    assert ui_credito.modello(t, att, dict(att), [], 2026, 11)["delta"] == \
        ("= invariato vs report di ottobre", "neutro")
    print("OK - confronto con il mese prima: righe di dettaglio del Credito con variazione e verso, invariato")


def test_aging_attivi_e_cessati():
    """Tabella «AGING MIGRATION RATE»: ultima data comune di attivi e cessati;
    il totale è la somma, attivi e cessati sono il suo dettaglio."""
    def parti(imp):
        return cc.parti_aging([(d["blocco"], d["colonna"], d["valore"]) for d in imp.dettaglio
                               if d["foglio"] == ci.F_AGING])

    imp = _imp()
    p = parti(imp)
    chiavi = [k for k, _ in cc.FASCE_AGING]
    assert p["completo"] and [p["attivi"][k] for k in chiavi] == list(dp.AGING_ATTIVI)
    assert [p["cessati"][k] for k in chiavi] == list(dp.AGING_CESSATI), "l'ultima data, né Delta né TOTALE"
    assert p["totale"]["SCADUTOATTUALE"] == 40_000 and p["totale"]["OLTRE365GG"] == 18_000
    assert {d["testo"] for d in imp.dettaglio if d["blocco"] in ("attivi", "cessati")} == {"2026-12-02"}
    assert "999999" not in repr(imp.dettaglio), "i numeri vaganti a destra della tabella non si leggono"
    # senza tabella: avviso e solo i clienti attivi (anche per i report già caricati)
    imp = _imp(migrazione={})
    p = parti(imp)
    assert not p["completo"] and p["totale"] == p["attivi"] and not p["cessati"]
    assert len(imp.avvisi) == 1 and "AGING MIGRATION RATE" in imp.avvisi[0], imp.avvisi
    g1, g2, g3 = date(2026, 12, 1), date(2026, 12, 2), date(2026, 11, 27)
    # i cessati fermi a una data prima: vale quella comune, e lo si dice
    imp = _imp(migrazione={"ATTIVI": [(g1, dp.AGING_ATTIVI), (g2, (9, 9, 9, 9, 9, 9))],
                           "CESSATI": [(g3, (1, 1, 1, 1, 1, 1)), (g1, dp.AGING_CESSATI)]})
    assert parti(imp)["totale"]["SCADUTOATTUALE"] == 40_000 and "01/12/2026" in imp.avvisi[0], imp.avvisi
    # nessuna data comune, o solo gli attivi: non si somma
    for m in ({"ATTIVI": [(g2, dp.AGING_ATTIVI)], "CESSATI": [(g1, dp.AGING_CESSATI)]},
              {"ATTIVI": [(g2, dp.AGING_ATTIVI)]}):
        imp = _imp(migrazione=m)
        assert not parti(imp)["completo"] and len(imp.avvisi) == 1, imp.avvisi
    # attivi diversi dal foglio Aging: da controllare
    imp = _imp(migrazione={"ATTIVI": [(g2, (1_000, 0, 0, 0, 0, 0))], "CESSATI": [(g2, dp.AGING_CESSATI)]})
    assert any("foglio Aging dice 15.500 €" in a for a in imp.avvisi), imp.avvisi
    # righe del pannello: totale, quote, variazioni solo tra perimetri uguali
    pieno, solo = parti(_imp()), parti(_imp(migrazione={}))
    righe = ui_credito.righe_aging(pieno)
    assert [r["nome"] for r in righe] == ["Totale", *(n for _, n in cc.FASCE_AGING)]
    assert (righe[0]["totale"], righe[0]["attivi"], righe[0]["cessati"]) == ("40.000 €", "15.500 €", "24.500 €")
    assert righe[6]["quota"] == "45,0%" and righe[6]["barre"] == [3_000 / 18_000, 15_000 / 18_000]
    assert "delta" not in ui_credito.righe_aging(pieno, solo)[0], "totale contro soli attivi: nessuna variazione"
    assert ui_credito.righe_aging(pieno, pieno)[0]["delta"] == "="
    negativo = cc.parti_aging([("attivi", "30 gg", -50.0), ("attivi", "oltre 365 gg", 100.0),
                               ("cessati", "30 gg", 10.0)])
    assert all(r["quota"] == "" for r in ui_credito.righe_aging(negativo)), "fascia negativa: niente quote"
    assert ui_credito.righe_aging(negativo)[1]["barre"][0] == 0.0 and cc.parti_aging([])["totale"] == {}
    html = branding.tabella_aging(righe)
    assert html.count("<tr") == 8 and "di cui clienti cessati" in html
    assert "cessati" not in branding.tabella_aging(ui_credito.righe_aging(solo), False)
    # nelle pagine: Panoramica e Recupero
    for pagina in ("moduli/credito_gazel.py", "moduli/credito_gazel_recupero.py"):
        t = _testo(_pagina(pagina))
        assert "Totale = clienti attivi + clienti cessati" in t and "24.500 €" in t and "40.000 €" in t, pagina
    print("OK - aging: totale = attivi + cessati (tabella del DASHBOARD, ultima data comune), soli attivi se manca")


def test_piani_di_rientro():
    """Rate da pagare, pagate e rapporto: dal foglio delle diffide, nei due formati."""
    assert ci.piani_rientro(_imp().dettaglio) == {"PDR_DA_PAGARE_EUR": 9_000.0, "PDR_PAGATO_EUR": 6_000.0,
                                                  "PDR_PAGATO_PCT": 6_000 / 9_000}, "Gazel, senza «di cui» e «non pagate»"
    assert ci.piani_rientro(_imp(diffide="periodo").dettaglio) == {
        "PDR_DA_PAGARE_EUR": 8_000.0, "PDR_PAGATO_EUR": 2_000.0, "PDR_PAGATO_PCT": 0.25}, "LifeGate"
    assert ci.piani_rientro([]) == {}
    solo = [d for d in _imp().dettaglio if "pagato" not in d["nome"]]
    assert ci.piani_rientro(solo) == {"PDR_DA_PAGARE_EUR": 9_000.0}
    for pagina in ("moduli/credito_gazel.py", "moduli/credito_gruppo.py"):
        t = _testo(_pagina(pagina))
        assert all(ui_credito._t(x, "€") in t for x in (9_000, 6_000)) and "66,7%" in t and "agato su da pagare" in t, pagina
    print("OK - piani di rientro: importo da pagare, pagato e rapporto, nella Panoramica e nel Confronto")


def _df_credito(imp, societa="gazel"):
    comuni = {"societa": societa, "anno": imp.anno, "mese": imp.mese, "data_rif": pd.Timestamp(imp.data_rif),
              "caricamento_id": 1}
    val = pd.DataFrame([{**comuni, "caricato_il": pd.Timestamp("2026-12-04 09:00", tz="UTC"),
                         "caricato_da": "Tester", "codice": k, "valore": v, "testo": t}
                        for k, v, t in ci.righe_valori(imp)])
    val["valore"] = pd.to_numeric(val["valore"], errors="coerce").astype(float)
    det = pd.DataFrame([{**comuni, **r} for r in imp.dettaglio])
    det["valore"] = pd.to_numeric(det["valore"], errors="coerce").astype(float)
    car = pd.DataFrame([{"id": 1, "societa": societa, "anno": imp.anno, "mese": imp.mese,
                         "data_rif": pd.Timestamp(imp.data_rif), "titolo_excel": imp.titolo,
                         "file_nome": "f.xlsx", "n_valori": imp.n_valori, "caricato_da": "Tester",
                         "caricato_il": pd.Timestamp("2026-12-04 09:00", tz="UTC"), "annullato": False,
                         "note": ""}])
    return val, det, car


def _df_obiettivi(obiettivi: dict, societa="gazel", anno=2026) -> pd.DataFrame:
    return pd.DataFrame([{"societa": societa, "anno": anno, "codice": c, "direzione": d, "obiettivo": ob,
                          "soglia": so, "aggiornato_da": "Tester",
                          "aggiornato_il": pd.Timestamp("2026-12-01 10:00", tz="UTC")}
                         for c, (d, ob, so) in obiettivi.items()], columns=cd.COLONNE_OBIETTIVI)


def _pagina(pagina: str, ruolo: str = "admin", perimetro=("lifegate", "gazel", "migliora"),
            obiettivi=None, kpi_valori=None) -> AppTest:
    st.cache_data.clear()
    val, det, car = _df_credito(_imp())
    ob = _df_obiettivi(obiettivi or {})
    vuoto = lambda cols: pd.DataFrame(columns=cols)  # noqa: E731
    orig = (auth.require_login, auth.ruolo, auth.perimetro, auth.moduli, auth.admin_gruppo,
            cd.carica_valori, cd.carica_dettaglio, cd.carica_caricamenti, kpi_dati.carica_valori,
            cd.carica_obiettivi)
    cd.carica_obiettivi = lambda s: ob[ob["societa"] == s]
    auth.require_login = lambda: "Tester"
    auth.ruolo = lambda u, modulo="kpi": ruolo if modulo == "credito" else ""
    auth.perimetro = lambda u, modulo="kpi": list(perimetro) if modulo == "credito" else []
    auth.moduli = lambda u: ["credito"]
    auth.admin_gruppo = lambda u: False
    cd.carica_valori = lambda s: val if s == "gazel" else vuoto(cd.COLONNE_VALORI)
    cd.carica_dettaglio = lambda s: det if s == "gazel" else vuoto(cd.COLONNE_DETTAGLIO)
    cd.carica_caricamenti = lambda s=None: car
    kpi_dati.carica_valori = (lambda s: vuoto(kpi_dati.COLONNE_VALORI)) if kpi_valori is None else \
        (lambda s: kpi_valori[kpi_valori["societa"] == s])
    try:
        at = AppTest.from_file("app.py", default_timeout=120)
        at.session_state["authentication_status"] = True
        at.session_state["utente_autenticato"] = "Tester"
        at.run()
        at.switch_page(pagina)
        at.run()
        return at
    finally:
        (auth.require_login, auth.ruolo, auth.perimetro, auth.moduli, auth.admin_gruppo,
         cd.carica_valori, cd.carica_dettaglio, cd.carica_caricamenti, kpi_dati.carica_valori,
         cd.carica_obiettivi) = orig


def _testo(at) -> str:
    return " ".join(str(x.value) for x in [*at.markdown, *at.error, *at.info, *at.warning, *at.caption])


def test_pagine():
    for pagina, segni in (
            ("moduli/credito_gruppo.py", ("Credito · Confronto società", "report novembre 2026", "non caricato",
                                          "% Scaduto totali / crediti commerciali totali")),
            ("moduli/credito_gazel.py", ("Credito · Gazel · Panoramica", "Cash at risk", "quadra con l&#x27;Aging",
                                         "Aging dello scaduto")),
            ("moduli/credito_gazel_recupero.py", ("Recovery rate", "Diffide, sospensioni")),
            ("moduli/credito_gazel_agenzie.py", ("Agenzie e agenti",)),
            ("moduli/credito_lifegate.py", ("Credito · LifeGate Energy",)),
            ("moduli/carica_credito.py", ("Nuovo caricamento",)),
            ("moduli/obiettivi_credito.py", ("Obiettivi credito", "LifeGate Energy · obiettivi"))):
        at = _pagina(pagina)
        assert not at.exception, (pagina, [str(e.value)[:400] for e in at.exception])
        t = _testo(at).replace("'", "&#x27;")
        for s in segni:
            assert s in t or s.replace("&#x27;", "'") in _testo(at), (pagina, s)
    # nel menu solo le pagine del Credito (modulo attivo)
    at = _pagina("moduli/credito_gazel.py")
    assert at.session_state["_modulo_attivo"] == "credito"
    # lettore: niente caricamento
    at = _pagina("moduli/credito_gazel.py", ruolo="lettore", perimetro=("gazel",))
    assert not at.exception and "Credito · Gazel · Panoramica" in _testo(at)
    print("OK - pagine: confronto, panoramica con controlli, recupero, agenzie, società vuota, caricamento "
          "e obiettivi")


def test_frecce_nelle_pagine():
    att = dp.valori_credito_prova()
    obiettivi = {"SCADUTO_PCT": (-1, att["SCADUTO_PCT"] - 0.01, None),          # sopra: rosso
                 "RR_TOT_PCT": (1, att["RR_TOT_PCT"] - 0.01, None),           # sopra: verde
                 "RR_M1_PCT": (1, att["RR_M1_PCT"] + 0.02, att["RR_M1_PCT"] - 0.01)}    # giallo
    # senza obiettivi: nessuna freccia, la tabella recovery senza colonne vuote
    at = _pagina("moduli/credito_gruppo.py")
    assert "mg-ob" not in _testo(at).replace(".mg-ob", "") and "Nessun obiettivo definito" in _testo(at)
    at = _pagina("moduli/credito_gazel_recupero.py")
    assert "Obiettivo" not in list(at.dataframe[0].value.columns)
    # con gli obiettivi
    at = _pagina("moduli/credito_gruppo.py", obiettivi=obiettivi)
    t = _testo(at)
    assert not at.exception and "class='mg-ob crit'" in t and "class='mg-ob ok'" in t and "· obiettivo ≤ " in t
    at = _pagina("moduli/credito_gazel.py", obiettivi=obiettivi)
    t = _testo(at)
    assert not at.exception and "mg-st crit" in t and "mg-st ok" in t and "Obiettivo 2026: ≥ " in t
    at = _pagina("moduli/credito_gazel_recupero.py", obiettivi=obiettivi)
    assert not at.exception, [str(e.value)[:300] for e in at.exception]
    tab = at.dataframe[0].value
    tab = tab.data if hasattr(tab, "data") else tab
    esiti = dict(zip(tab["Perimetro"], tab["Rispetto all'obiettivo"]))
    assert esiti["Attivi"].startswith("▲ +1,0 pp") and esiti["Attivi"].endswith("in target")
    assert esiti["Mese"].startswith("▼ -2,0 pp") and esiti["Mese"].endswith("da attenzionare")
    assert esiti["Mese prima"] != "—", "il mese prima usa l'obiettivo del mese"
    assert esiti["Attivi, esclusi ultimi 2 mesi"] == "—"
    # pagina Obiettivi: valori nelle unità di inserimento (%), verso proposto dal catalogo
    at = _pagina("moduli/obiettivi_credito.py", perimetro=("gazel",), obiettivi=obiettivi)
    assert not at.exception, [str(e.value)[:300] for e in at.exception]
    assert "3 KPI con obiettivo per 2026" in _testo(at)
    print("OK - frecce: assenti senza obiettivi; con gli obiettivi nel confronto, nei riquadri e nella "
          "tabella recovery; pagina Obiettivi")


def test_sdd_dal_modulo_kpi():
    """«Clienti con SDD» nella Panoramica viene dal modulo KPI: il report del
    Credito di novembre mostra la voce M -1 della «Dashboard KPI» di dicembre,
    che ha competenza novembre."""
    riga = dict.fromkeys(kpi_dati.COLONNE_VALORI)
    riga.update(societa="gazel", anno=2026, mese=12, caricamento_id=1,
                caricato_il=pd.Timestamp("2026-12-02 09:00", tz="UTC"), caricato_da="Tester",
                codice="SDD", anno_comp=2026, mese_comp=11, valore=0.831, testo="")
    kpi = pd.DataFrame([riga], columns=kpi_dati.COLONNE_VALORI)
    at = _pagina("moduli/credito_gazel.py", kpi_valori=kpi)
    assert not at.exception, [str(e.value)[:300] for e in at.exception]
    t = _testo(at)
    assert "83,1" in t, "il valore del modulo KPI, non lo 0,2133 del file del Credito"
    assert "Dal modulo KPI" in t, "la tessera dice da dove arriva il numero"
    # nel KPI non c'e' quel mese: resta il valore del file del Credito, con la nota
    t2 = _testo(_pagina("moduli/credito_gazel.py"))
    assert "21,3" in t2 and "Nel modulo KPI manca per questo mese" in t2
    # stessa fonte nel Confronto societa'
    tc = _testo(_pagina("moduli/credito_gruppo.py", kpi_valori=kpi))
    assert "83,1" in tc, "anche il confronto legge il modulo KPI"
    tc2 = _testo(_pagina("moduli/credito_gruppo.py"))
    assert "21,3" in tc2, "senza il mese nel KPI il confronto ripiega sul file del Credito"
    print("OK - Clienti con SDD dal modulo KPI in Panoramica e Confronto (competenza = mese del "
          "report del Credito), ripiego sul file del Credito")


def test_sdd_ordine_fonti():
    """«Clienti con SDD»: prima il KPI del mese, poi il file del Credito, poi
    l'ultimo mese KPI disponibile; mai un mese piu' recente del report."""
    kpi = {(2026, 9): 0.86, (2026, 10): 0.82, (2027, 1): 0.90}
    assert ui_credito._sdd_valore(kpi, 2026, 10, 0.50) == (0.82, None)
    assert ui_credito._sdd_valore(kpi, 2026, 11, 0.71) == (0.71, None)
    assert ui_credito._sdd_valore(kpi, 2026, 11, None) == (0.82, (2026, 10))
    assert ui_credito._sdd_valore(kpi, 2026, 8, None) == (None, None)
    assert ui_credito._sdd_valore({}, 2026, 11, None) == (None, None)
    print("OK - Clienti con SDD: ordine delle fonti (KPI del mese, file del Credito, ultimo mese "
          "caricato nel KPI) e mai un mese piu' recente del report")


if __name__ == "__main__":
    test_lettura()
    test_diffide_formati()
    test_varianti_lifegate()
    test_riservatezza()
    test_file_anomali()
    test_file_grandi()
    test_invio_file_temporaneo()
    test_controlli_che_non_quadrano()
    test_catalogo()
    test_obiettivi_logica()
    test_ripartizione_scaduto()
    test_aging_attivi_e_cessati()
    test_piani_di_rientro()
    test_confronto_con_il_mese_prima()
    test_salvataggio()
    test_sostituzione_di_un_mese()
    test_pagine()
    test_sdd_dal_modulo_kpi()
    test_sdd_ordine_fonti()
    test_frecce_nelle_pagine()
    print("\nTutti i test del Credito OK")
