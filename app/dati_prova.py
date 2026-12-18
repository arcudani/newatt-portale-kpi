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


# ------------------------------------------------------------ KPI CREDITO -----

NOMI_FASCE = ["30 gg", "30-60 gg", "60-90 gg", "90-120 gg", "120-365 gg", "oltre 365 gg"]
AGING_ATTIVI = (3_000, 500, 4_000, 3_000, 2_000, 3_000)          # = foglio Aging del workbook: 15.500
AGING_CESSATI = (1_000, 1_500, 0, 2_000, 5_000, 15_000)          # 24.500: totale 40.000


def senza_postit() -> None:
    """Per le prove delle pagine: nessun post-it e nessuno abilitato (mai il DB)."""
    import auth
    import postit_dati
    auth.puo_postit = lambda u: False
    postit_dati.carica = lambda modulo, societa: []


def aging_prova(anno: int = 2026, mese: int = 10, fasce: tuple = AGING_ATTIVI, data_rif="2026-11-03",
                cessati: Optional[tuple] = None) -> pd.DataFrame:
    """Come credito_dati.carica_aging: i totali FITTIZI dell'Aging di un mese
    (stessi importi del workbook_credito: 15.500 gli attivi). cessati = anche la
    tabella per clienti attivi e cessati (AGING MIGRATION RATE)."""
    righe = [*zip(NOMI_FASCE, fasce), ("Scaduto Attuale", sum(fasce)), ("Scaduto da più di 60 gg", sum(fasce[2:])),
             ("Clienti con scaduto", 2.0), ("Clienti con piano di rientro", 1.0)]
    righe = [("totali", c, v) for c, v in righe]
    for blocco, importi in (("attivi", fasce), ("cessati", cessati)) if cessati else ():
        righe += [(blocco, "Scaduto Attuale", sum(importi)), *((blocco, n, v) for n, v in zip(NOMI_FASCE, importi))]
    return pd.DataFrame([{"anno": anno, "mese": mese, "data_rif": pd.Timestamp(data_rif), "blocco": b,
                          "colonna": c, "valore": float(v)} for b, c, v in righe])


def valori_credito_prova() -> dict:
    """Valori FITTIZI per ogni voce del DASHBOARD «KPI CREDITO» (nessun dato
    reale): percentuali 10–40%, importi tondi, quadrature rispettate."""
    import credito_catalogo as cc
    v = {}
    for i, x in enumerate(cc.VOCI):
        v[x.codice] = {"%": round(0.10 + i / 150, 4), "€": 10_000.0 * (i + 1), "N.": 25.0}[x.unita]
        if x.importo:
            v[x.importo] = 1_000.0 * (i + 1)
        if x.base:
            v[x.base] = 5_000.0 * (i + 1)
    v["RR_M1_CASH"] = v["RR_M1_ATT_CASH"] + v["RR_M1_CES_CASH"]       # quadra
    v["SCADUTO_2025_PCT"], v["SCADUTO_2025_EUR"] = 0.08, 40_000.0
    v["SCADUTO_2026_PCT"], v["SCADUTO_2026_EUR"] = 0.06, 60_000.0
    v["SCADUTO_EUR"] = 100_000.0                                      # = somma per anno = agenzie
    v["SCADUTO_M1_SDD_EUR"], v["SCADUTO_M1_PAGOPA_EUR"] = 1_500.0, v["SCADUTO_M1_EUR"] - 1_500.0
    v["CASH_RISK_60"] = 12_000.0                                      # = Aging > 60 gg
    v["MESSA_MORA_M1_PCT"], v["MESSA_MORA_M2_PCT"] = 0.35, 0.33       # = Diffide e sospensioni
    v["SOSPENSIONE_PAG_PCT"] = 0.3
    v["PDR_ANNULLATI_N"], v["PDR_N"] = 3.0, 40.0                      # riga «Annullati 3 PDR su 40»
    return v


# seguito dell'etichetta nel file (voci a prefisso)
_SEGUITO = {"CASH_RISK_60": " (Attivi)", "SC_REC_TOT_EUR": " da luglio 2025 a novembre 2026",
            "SCADUTO_M1_PAGOPA_EUR": "/Bollettini"}
# voci con il valore a destra dell'etichetta (come nel file vero)
_A_DESTRA = {"SCADUTO_M1_SDD_EUR", "SCADUTO_M1_PAGOPA_EUR", "SDD_RICARICATO_EUR", "SC_REC_TOT_EUR",
             "SC_REC_M1_EUR"}
NOTA_FINTA = "Cliente Finto Srl ha chiesto la rateizzazione"     # colonna NOTE: non va mai letta


def workbook_credito(titolo: str = "KPI CREDITO GAZEL", valori: Optional[dict] = None,
                     togli: tuple = (), aging: str = "Aging 02.12", data_file=None, agenzie: bool = True,
                     diffide: str = "mesi", testa_agenzie: str = "AGENZIE",
                     colonna_60: str = "Scaduto da più di 60 gg",
                     migrazione: Optional[dict] = None) -> bytes:
    """Excel «KPI CREDITO» fittizio con la grammatica del file vero (formato
    dell'11/12/2026): DASHBOARD (etichetta, riga di descrizione, riga
    «Percentuale / Importo», poi valore e importo, sotto lo «originariamente
    scaduto» dei recovery rate; colonna NOTE con il nome di un cliente),
    DIFFIDE E SOSPENSIONI (diffide="mesi": blocchi per mese come Gazel;
    "periodo": blocco unico con il periodo come LifeGate), PERFORMANCE
    AGENZIE a blocchi affiancati, in fondo al DASHBOARD la tabella AGING
    MIGRATION RATE (migrazione = {"ATTIVI"|"CESSATI": [(data, fasce)]}, {} =
    senza tabella), Aging per cliente e il foglio INSOLUTO SU
    PORTAFOGLIO (che non va mai letto). togli = voci senza etichetta."""
    from datetime import date

    import openpyxl
    import credito_catalogo as cc

    v = valori if valori is not None else valori_credito_prova()
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "DASHBOARD"
    ws["A1"] = titolo
    ws["A2"] = data_file or date(2026, 12, 2)
    ws["C3"] = "NOTE"
    r = 4
    for x in cc.VOCI:
        if x.codice in togli:
            continue
        seguito = _SEGUITO.get(x.codice, (" (Periodo osservato 24/11-02/12)" if x.nota_resto else
                                          " (emesse a Nov)") if x.prefisso else "")
        ws.cell(r, 1, x.etichette[0][0] + seguito)
        if x.codice in _A_DESTRA:
            ws.cell(r, 2, v.get(x.codice))
            r += 2
            continue
        ws.cell(r + 1, 1, f"Annullati {v['PDR_ANNULLATI_N']:.0f} PDR su {v['PDR_N']:.0f} nel periodo di "
                          "novembre" if x.codice == "PDR_DEFAULT_PCT" else "Descrizione dell'indicatore")
        ws.cell(r + 2, 1, "Percentuale")
        ws.cell(r + 3, 1, v.get(x.codice))
        ws.cell(r + 3, 3, NOTA_FINTA)
        if x.importo:
            ws.cell(r + 2, 2, "Importo")
            ws.cell(r + 3, 2, v.get(x.importo))
        if x.base:
            ws.cell(r + 4, 1, cc._RR)
            ws.cell(r + 4, 2, v.get(x.base))
        r += 6
    for anno in (2025, 2026):
        ws.cell(r, 1, f"% Scaduto totali {anno}/ crediti commerciali totali {anno}")
        ws.cell(r + 1, 1, v[f"SCADUTO_{anno}_PCT"])
        ws.cell(r + 1, 2, v[f"SCADUTO_{anno}_EUR"])
        r += 4
    if migrazione is None:
        prima, ultima = date(2026, 12, 1), date(2026, 12, 2)
        migrazione = {"ATTIVI": [(prima, tuple(x * 2 for x in AGING_ATTIVI)), (ultima, AGING_ATTIVI)],
                      "CESSATI": [(prima, tuple(x * 2 for x in AGING_CESSATI)), (ultima, AGING_CESSATI)]}
    if migrazione:
        ws.cell(r, 1, "AGING MIGRATION RATE")
        r += 1
    for blocco, date_ in migrazione.items():
        ws.cell(r, 1, blocco)
        ws.cell(r, 2, "Totale")
        ws.cell(r, 5, "Fascia Scaduto")
        for c, t in enumerate(["Data", "Scaduto Attuale", *NOMI_FASCE], start=1):
            ws.cell(r + 1, c, t)
        r += 2
        for giorno, fasce_ in date_:
            for c, x in enumerate([giorno, sum(fasce_), *fasce_, 999_999], start=1):    # numero vagante a destra
                ws.cell(r, c, x)
            r += 1
        for c, x in enumerate(["Delta", *[-7] * 7], start=1):
            ws.cell(r, c, x)
        ws.cell(r + 1, 1, "TOTALE")
        ws.cell(r + 1, 2, -7)
        r += 4

    d = wb.create_sheet("DIFFIDE E SOSPENSIONI")
    if diffide == "mesi":
        righe = (["Recupero crediti – diffide e sospensioni"], [],
                 ["DIFFIDE OTTOBRE", "Ottobre – Valore"],
                 ["Diffide inviate (con data invio)", 250],
                 ["Totale diffidato (da pagare alla data invio)", 80_000],
                 ["Recuperato entro 15 giorni dall'invio", 20_000, v["MESSA_MORA_M2_PCT"]], [],
                 ["DIFFIDE NOVEMBRE"],
                 ["Diffide inviate (con data invio)", 300],
                 ["Totale diffidato (da pagare alla data invio)", 90_000],
                 ["Recuperato entro 15 giorni dall'invio", 21_000, v["MESSA_MORA_M1_PCT"]], [],
                 ["SOSPENSIONI Novembre", "Totale – Valore", None, "Totale – %"],
                 ["PDP distinti", 40],
                 ["Recuperato senza limiti di tempo", 6_000, v["SOSPENSIONE_PAG_PCT"]], [],
                 ["Piani di rientro Novembre", "Importo", "Numero"],
                 ["Rate del mese – totale importo", 9_000, 30],
                 ["Rate del mese – pagato", 6_000, None, 0.6667],
                 ["di cui rate pagate per intero", 5_000, 18],
                 ["Rate non pagate", 3_000, 10])
    else:
        righe = (["Periodo di riferimento 1-11 a 1-12"],
                 ["Diffide", "Valore", "Numero", "Percentuale"],
                 ["Diffide inviate (con data invio)", 300],
                 ["Recuperato entro 15 giorni dall'invio", 21_000, 90, v["MESSA_MORA_M1_PCT"]],
                 ["Sospensioni (SM1)"],
                 ["POD/PDR sospesi", 40],
                 ["Pagato dopo la sospensione", 6_000, 20, v["SOSPENSIONE_PAG_PCT"]],
                 ["Piani di rientro (annullati esclusi)"],
                 ["Piani di rientro attivi o chiusi", 50],
                 ["Rate 01/11–01/12: importo da pagare (tutti i piani)", 8_000, 25],
                 ["Rate 01/11–01/12: pagato (tutti i piani)", 2_000, 9, 0.25])
    for riga in righe:
        d.append(riga)

    if agenzie:
        a = wb.create_sheet("PERFORMANCE AGENZIE")
        intest = [testa_agenzie, "INSOLUTO PER AGENZIA", "% INSOLUTO", "FATTURATO PER AGENZIA",
                  "% INSOLUTO SU FATTURATO", "AGENTI", "INSOLUTO PER AGENTE", "% INSOLUTO",
                  "FATTURATO PER AGENTE", "% INSOLUTO SU FATTURATO"]
        a.cell(1, 12, "M-2")
        for c, t in enumerate(intest + [None] + intest, start=1):
            a.cell(2, c, t)
        righe = [("Agenzia Alfa", 70_000, 0.7, 700_000, 0.1, "Agente Uno", 50_000, 0.5, 400_000, 0.125),
                 ("Agenzia Alfa", 70_000, 0.7, 700_000, 0.1, "Agente Due", 20_000, 0.2, 300_000, 0.0667),
                 ("Agenzia Beta", 30_000, 0.3, 600_000, 0.05, "Agente Tre", 30_000, 0.3, 600_000, 0.05),
                 ("TOTALE", v["SCADUTO_EUR"], 1.0, 1_300_000, 0.0769, None, v["SCADUTO_EUR"], 1.0,
                  1_300_000, 0.0769)]
        for i, rr in enumerate(righe, start=3):
            for c, x in enumerate(list(rr) + [None] + list(rr), start=1):
                a.cell(i, c, x)

    g = wb.create_sheet(aging)
    fasce = NOMI_FASCE
    g.append(["TOTALI", None, None, *[None] * 6, None, v["CASH_RISK_60"]])
    g.append(["Codice cliente", "Ragione sociale", "Piano di rientro", *fasce, "Scaduto Attuale", colonna_60])
    clienti = [("C001", "Cliente Finto Uno", "SI", 1_000, 500, 4_000, 0, 0, 0),
               ("C002", "Cliente Finto Due", None, 2_000, 0, 0, 3_000, 2_000, 3_000)]
    for cod, nome, piano, *f in clienti:
        g.append([cod, nome, piano, *f, sum(f), sum(f[2:])])
    p = wb.create_sheet("INSOLUTO SU PORTAFOGLIO")
    p.append(["Codice fiscale", "Cliente", "Insoluto"])
    p.append(["XXXFNT00A00Z000X", "NON LEGGERE", 999])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
