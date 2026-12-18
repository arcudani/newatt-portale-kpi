"""
Test dei dati commerciali (nessun DB, dati e nomi INVENTATI): lettura dei
due fogli, tutti gli altri mai letti, Excel per foglio e storico,
salvataggio nella stessa transazione, pagina e permessi.

Esecuzione (da dentro app\\):  .venv\\Scripts\\python.exe test_commerciali.py
"""
from __future__ import annotations

import io
from contextlib import contextmanager

import openpyxl
import pandas as pd
from streamlit.testing.v1 import AppTest

import auth
import dati_prova as dp
import db
import kpi_catalogo as kc
import kpi_commerciali as kx
import kpi_dati
import kpi_import as ki
import registro_moduli

dp.senza_postit()

VENDITE = [["PRODUZIONE MENSILE"], [], ["POD ENTRATI IN FORNITURA NEL MESE", 5], ["PDP CARICATI", 12], [],
           ["AGENTI", "EE", "GAS", "KO"], ["Agente Uno", 4, 3, 0], ["=2+3", 2, 3, 1],
           ["TOTALE", 6, 6, 1]]
SWITCH = [["SWITCH OUT&CHURN"], [], ["Tot pdp usciti del mese/portafoglio totale", 0.04], ["N PDP CESSATI", 7], [],
          ["AGENZIA", "AGENTI", "SWITCH-OUT EE", "LTV", "RESIDUO", "%INSOLUTO"],
          ["Agenzia A", "Agente Uno", 3, 10.5, 100.0, 0.1], ["Agenzia A", "Agente Due", 4, "#DIV/0!", 50.0, 0.2],
          [None, None, 9, 9, 9, 9],
          ["TOTALE", None, 7, 8.0, 150.0, 0.15], [], [None, "GENNAIO", "FEBBRAIO"],
          ["CHURN PROGRESSIVO", 0.02, 0.06]]
SEGRETO = "DA NON LEGGERE"


def _workbook(**sostituzioni) -> bytes:
    wb = openpyxl.load_workbook(io.BytesIO(dp.workbook_kpi(valori=dp.valori_kpi_prova())))
    fogli = {"VENDITE": VENDITE, "SWITCH OUT": SWITCH, **sostituzioni}
    for nome, righe in fogli.items():
        if righe is None:
            continue
        ws = wb.create_sheet(nome)
        for i, r in enumerate(righe, start=1):
            for j, v in enumerate(r, start=1):
                if v is not None:
                    ws.cell(i, j).value = v
                    if isinstance(v, str):
                        ws.cell(i, j).data_type = "s"
    for altro in ("SWITCH OUT CON CAUS", "STORICO PDP CARICATI", "STORICO PDP IN FORNITURA", "PRECONTRATTI"):
        ws = wb.create_sheet(altro)
        ws.append(["AGENTI", "VALORE"])
        ws.append([SEGRETO, 1])
        ws.append(["TOTALE", 1])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _imp(**kw):
    return ki.leggi_dashboard(_workbook(**kw), "prova.xlsx")


def _df(righe, mese=10, societa="gazel", cid=2) -> pd.DataFrame:
    df = pd.DataFrame(righe, columns=kx.COLONNE)
    return df.assign(societa=societa, anno=2026, mese=mese, caricamento_id=cid, caricato_da="Tester",
                     caricato_il=pd.Timestamp("2026-12-01 09:00", tz="UTC"))


def test_lettura():
    imp = _imp()
    assert not imp.avvisi and not imp.avvisi_commerciali, imp.avvisi_commerciali
    df = pd.DataFrame(imp.commerciali)
    assert set(df["foglio"]) == set(kx.FOGLI) == {"VENDITE", "SWITCH OUT"}, "solo questi due fogli"
    assert SEGRETO not in df.to_string(), "gli altri fogli non si leggono"
    v = kx.tabella(df, "VENDITE", "dettaglio")
    assert v["Agente / agenzia"].tolist() == ["Agente Uno", "=2+3", "TOTALE"] and v["GAS"].tolist() == [3, 3, 6]
    assert kx.tabella(df, "VENDITE", "riepilogo")["Valore"].tolist() == [5, 12]
    s = kx.tabella(df, "SWITCH OUT", "dettaglio")      # agenzia + agente; riga senza nome scartata
    assert list(s.columns[:2]) == ["Agenzia", "Agente / agenzia"] and len(s) == 3
    assert s["LTV"].tolist() == [10.5, "#DIV/0!", 8.0], "errore di formula = testo, mai un numero"
    m = kx.tabella(df, "SWITCH OUT", "mensile")
    assert m.iloc[0].tolist() == ["CHURN PROGRESSIVO", 0.02, 0.06]
    # a video: colonne tutte numeri o tutte testo (altrimenti la tabella non si disegna)
    import pyarrow as pa
    for foglio in kx.FOGLI:
        for blocco in kx.TITOLO_BLOCCO:
            t = kx.tabella(df, foglio, blocco)
            if not t.empty:
                pa.Table.from_pandas(kx.per_schermo(t, blocco))
    assert kx.per_schermo(s, "dettaglio")["LTV"].tolist() == ["10,5", "#DIV/0!", "8,0"]
    r = kx.per_schermo(kx.tabella(df, "SWITCH OUT", "riepilogo"), "riepilogo")
    assert r["Valore"].tolist() == ["4,0%", "7"]
    # il TOTALE è separato: sommando il dettaglio non si conta due volte
    assert df[(df.foglio == "VENDITE") & (df.blocco == "dettaglio") & (df.colonna == "EE")]["valore"].sum() == 6
    print("OK - letti solo VENDITE e SWITCH OUT, TOTALE separato, errori di formula come testo")


def test_avvisi_non_bloccano():
    imp = _imp(VENDITE=None)
    assert imp.n_valori == len(kc.MISURE) and any("manca il foglio «VENDITE»" in a for a in imp.avvisi_commerciali)
    sbagliato = [r if r[:1] != ["TOTALE"] else ["TOTALE", 60, 6, 1] for r in VENDITE]
    assert any("la somma delle righe è 6 ma il TOTALE dice 60" in a
               for a in _imp(VENDITE=sbagliato).avvisi_commerciali)
    senza = _imp(VENDITE=VENDITE[:-1])
    assert any("manca la riga TOTALE" in a for a in senza.avvisi_commerciali)
    strano = _imp(VENDITE=[["altro foglio"]])
    assert any("non trovo l'intestazione" in a for a in strano.avvisi_commerciali)
    print("OK - fogli mancanti, TOTALE che non quadra o intestazione diversa: avviso, i KPI si salvano")


def test_excel():
    df = _df(_imp().commerciali)
    for foglio in kx.FOGLI:
        wb = openpyxl.load_workbook(io.BytesIO(kx.excel_foglio(df, foglio, "Gazel · prova")))
        assert wb.sheetnames == [foglio], "un Excel = un foglio"
        numeri = sorted(float(c.value) for r in wb.active.iter_rows() for c in r
                        if isinstance(c.value, (int, float)))
        assert numeri == sorted(df[df.foglio == foglio]["valore"].dropna()), foglio
        assert not any(c.data_type == "f" for r in wb.active.iter_rows() for c in r), "nessuna formula"
    due = pd.concat([_df(_imp().commerciali, mese=9, cid=1), df])
    ws = openpyxl.load_workbook(io.BytesIO(kx.excel_storico(due, "VENDITE"))).active
    righe = list(ws.iter_rows(values_only=True))
    assert righe[0][:3] == ("Anno", "Mese", "Blocco") and {r[1] for r in righe[1:]} == {9, 10}
    assert len(righe) - 1 == len(due[due.foglio == "VENDITE"])
    assert any(r[4] == "=2+3" for r in righe) and not any(c.data_type == "f" for r in ws.iter_rows() for c in r)
    assert ws["G2"].value is not None
    print("OK - un Excel per foglio e storico di tutti i mesi: numeri completi, nessuna formula dai nomi")


class _Finto:
    """Connessione finta: registra le query; opzionale guasto sui commerciali."""

    def __init__(self, guasto=False):
        self.log, self.guasto, self.annullata = [], guasto, False

    @contextmanager
    def transaction(self):
        try:
            yield
        except Exception:
            self.annullata = True
            raise

    def cursor(self):
        return self

    def execute(self, sql, p=None):
        self.log.append((sql, [p]))

    def executemany(self, sql, righe):
        if self.guasto and "kpi_commerciali" in sql:
            raise RuntimeError("guasto")
        self.log.append((sql, list(righe)))

    def fetchone(self):
        return {"id": 7}


def test_salvataggio():
    orig = db.connect
    imp = _imp()
    try:
        for guasto in (False, True):
            c = _Finto(guasto)

            @contextmanager
            def finta(**kw):
                yield c
            db.connect = finta
            try:
                assert kpi_dati.salva_caricamento(imp, "gazel", 2026, 10, "x.xlsx", "Tester") == 7
            except RuntimeError:
                assert guasto
            assert c.annullata is guasto, "dati commerciali e KPI: o tutto o niente"
            if not guasto:
                sql, righe = next(x for x in c.log if "kpi_commerciali" in x[0])
                assert len(righe) == len(imp.commerciali) and all(r[0] == 7 for r in righe)
                assert sql.count("%s") == len(righe[0])
    finally:
        db.connect = orig
    print("OK - salvataggio nella stessa transazione dei KPI: se uno fallisce non si scrive nulla")


def _pagina(df, perimetro=None, ruolo="admin"):
    import streamlit as st
    st.cache_data.clear()
    orig = (auth.require_login, auth.ruolo, auth.perimetro, kpi_dati.carica_commerciali)
    viste = []
    auth.require_login = lambda: "Tester"
    auth.ruolo = lambda u, modulo="kpi": (ruolo) if modulo == "kpi" else ""
    auth.moduli = lambda u: ["kpi"]
    auth.admin_gruppo = lambda u: True
    auth.perimetro = lambda u, modulo="kpi": (perimetro or kc.ORDINE_SOCIETA) if modulo == "kpi" else []
    kpi_dati.carica_commerciali = lambda s: (viste.append(s), df[df["societa"] == s])[1]
    # la panoramica di atterraggio non deve toccare il DB
    o2 = (kpi_dati.carica_valori, kpi_dati.carica_obiettivi)
    kpi_dati.carica_valori = lambda s: dp.valori_kpi_df().iloc[0:0]
    kpi_dati.carica_obiettivi = lambda s: pd.DataFrame(columns=kpi_dati.COLONNE_OBIETTIVI)
    try:
        at = AppTest.from_file("app.py", default_timeout=120)
        at.session_state["authentication_status"] = True
        at.session_state["utente_autenticato"] = "Tester"
        at.run()
        at.switch_page("moduli/dati_commerciali.py")
        at.run()
        return at, viste
    finally:
        auth.require_login, auth.ruolo, auth.perimetro, kpi_dati.carica_commerciali = orig
        kpi_dati.carica_valori, kpi_dati.carica_obiettivi = o2


def test_pagina():
    df = pd.concat([_df(_imp().commerciali, mese=9, cid=1), _df(_imp().commerciali)])
    at, viste = _pagina(df, perimetro=["gazel"])
    assert not at.exception, [str(e.value)[:300] for e in at.exception]
    assert set(viste) == {"gazel"}, "solo le società del perimetro"
    assert [t.label for t in at.tabs] == list(kx.FOGLI.values())
    assert at.selectbox(key="dc_mese_gazel").value == (2026, 10), "parte dall'ultimo mese"
    assert len(at.get("download_button")) == 4, "per ogni foglio: Excel del mese e storico"
    assert len(at.dataframe) == 5, "riepilogo e dettaglio per foglio, più il churn mensile"
    vuota, _ = _pagina(df, perimetro=["lifegate"])
    assert not vuota.exception and "Ancora nessun dato commerciale" in " ".join(str(m.value) for m in vuota.markdown)
    m = registro_moduli.PER_CODICE["DC"]
    assert m.sezione == registro_moduli.SEZ_ADMIN and m.area == "kpi"
    for r in ("admin", "caricatore", "lettore"):
        assert ("DC" in {x.codice for x in registro_moduli.moduli_visibili(r, ["gazel"])}) is (r == "admin")
    print("OK - pagina: due schede, quattro Excel, perimetro rispettato, solo amministratori")


if __name__ == "__main__":
    test_lettura()
    test_avvisi_non_bloccano()
    test_excel()
    test_salvataggio()
    test_pagina()
    print("\nTutti i test dei dati commerciali OK")
