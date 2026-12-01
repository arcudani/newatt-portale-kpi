"""
Dati FITTIZI per i test del portale (nessun numero reale nel repo): valori del
foglio DASHBOARD, Excel «Dashboard KPI» inventato, registro dei caricamenti.
"""
from __future__ import annotations

import io
from typing import Optional

import pandas as pd

# ------------------------------------------------------- DASHBOARD KPI -----

def valori_kpi_prova(fattore: float = 1.0) -> dict:
    """Valori FITTIZI (ordini di grandezza plausibili, nessun dato reale)
    per ogni misura del foglio DASHBOARD."""
    import kpi_catalogo as kc
    base = {"€": 250_000.0, "%": 0.05, "N.": 4_000.0, "MWh": 9_000.0, "mesi": 12.0,
            "€/cliente": 80.0}
    return {m.codice: round(base[m.unita] * (1 + i / 50) * fattore, 6)
            for i, m in enumerate(kc.MISURE)}


def workbook_kpi(titolo: str = "KPI MONITORING GAZEL OTTOBRE 2026",
                 valori: Optional[dict] = None, togli: tuple = (), errori: Optional[dict] = None,
                 vuoti: tuple = (), foglio: str = "DASHBOARD", altri_fogli: tuple = ("CRM FORNITURE",)) -> bytes:
    """Excel «Dashboard KPI» fittizio con la stessa grammatica del foglio
    vero: titolo in A1, tre colonne (A, D, G), etichetta e valore sotto,
    qualche riga di descrizione in mezzo. togli = misure senza etichetta,
    errori = {codice: "#DIV/0!"}, vuoti = etichetta senza valore."""
    import openpyxl
    import kpi_catalogo as kc

    valori = valori if valori is not None else valori_kpi_prova()
    errori = errori or {}
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = foglio
    ws["A1"] = titolo
    colonne = {"Finanziario": 1, "Vendite": 4, "Cliente": 7}
    riga = {c: 6 for c in colonne.values()}
    per_misura = {}
    for t in kc.TESSERE:
        for c in (*t.misure, *t.commodity.values(), *(x for _, x in t.dettaglio), *t.quota.values()):
            per_misura.setdefault(c, colonne[t.ambito])
    for m in kc.MISURE:
        if m.codice in togli:
            continue
        col = per_misura[m.codice]
        r = riga[col]
        etichetta = m.etichetta + (" (febbraio 2026)" if m.codice == "CHURN_MAX" else
                                   " (gennaio 2026)" if m.codice == "CHURN_MIN" else "")
        ws.cell(r, col, etichetta)
        if m.codice in ("SALES_BP", "CHURN", "LTV"):          # riga di descrizione come nel vero
            r += 1
            ws.cell(r, col, "Totale energia elettrica e gas naturale")
        if m.codice in errori:
            ws.cell(r + 1, col, errori[m.codice])
        elif m.codice not in vuoti:
            ws.cell(r + 1, col, valori[m.codice])
        riga[col] = r + 3
    for nome in altri_fogli:
        wb.create_sheet(nome)["A1"] = "dati di clienti (non letti)"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def valori_kpi_df(societa: str = "gazel", mesi=((2026, 9, 0.9), (2026, 10, 1.0))) -> pd.DataFrame:
    """Come kpi_dati.carica_valori: valori correnti di più report fittizi."""
    import kpi_import as ki
    righe = []
    for cid, (anno, mese, fattore) in enumerate(mesi, start=1):
        imp = ki.leggi_dashboard(workbook_kpi(valori=valori_kpi_prova(fattore)), "prova.xlsx")
        for r in ki.righe_da_salvare(imp, anno, mese):
            righe.append({"societa": societa, "anno": anno, "mese": mese, "caricamento_id": cid,
                          "caricato_il": pd.Timestamp("2026-11-24 09:00", tz="UTC"),
                          "caricato_da": "test", **r})
    return pd.DataFrame(righe)


def caricamenti_prova(societa: str = "gazel") -> pd.DataFrame:
    return pd.DataFrame([{"id": i, "societa": societa, "anno": 2026, "mese": m, "titolo_excel": "",
                          "file_nome": "prova.xlsx", "n_valori": 37, "caricato_da": "test",
                          "caricato_il": pd.Timestamp("2026-11-24", tz="UTC"), "annullato": False,
                          "note": ""} for i, m in ((1, 9), (2, 10))])
