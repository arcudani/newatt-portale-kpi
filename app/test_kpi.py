"""
Test del Portale KPI NeWatt su dati FITTIZI (nessun DB, nessun dato reale):
lettura del foglio DASHBOARD, errori per chi carica il file, mese di
competenza, valore del singolo mese dai dati YTD, slicer Commodity, pagine e
permessi (ruolo e perimetro di società).

Esecuzione (da dentro app\\):  .venv\\Scripts\\python.exe test_kpi.py
"""
from __future__ import annotations

import re

import pandas as pd

from streamlit.testing.v1 import AppTest

import auth
import branding
import credito_dati
import formato as fmt
import dati_prova as dp
import kpi_catalogo as kc
import kpi_dati
import kpi_import as ki
import kpi_obiettivi as ko
import registro_moduli
import ui_kpi

dp.senza_postit()


def _errore(contenuto: bytes, nome: str = "prova.xlsx") -> str:
    try:
        ki.leggi_dashboard(contenuto, nome)
    except ki.ImportKPIError as e:
        return str(e)
    raise AssertionError("ImportKPIError atteso")


def test_lettura_dashboard():
    valori = dp.valori_kpi_prova()
    imp = ki.leggi_dashboard(dp.workbook_kpi(valori=valori), "17.11.2026.Dashboard KPI.xlsx")
    assert (imp.societa, imp.anno, imp.mese) == ("gazel", 2026, 10)
    assert imp.n_valori == len(kc.MISURE) and not imp.mancanti and not imp.avvisi
    assert all(abs(imp.valori[c] - v) < 1e-9 for c, v in valori.items()), "valori letti per etichetta"
    assert imp.testi == {"CHURN_MAX": "febbraio 2026", "CHURN_MIN": "gennaio 2026"}
    assert len(imp.sha256) == 64
    assert ki.leggi_titolo("kpi monitoring LifeGate  marzo 2027") == ("lifegate", 2027, 3)
    assert ki.leggi_titolo("KPI MONITORING MIGLIORA DICEMBRE 2026") == ("migliora", 2026, 12)
    assert ki.leggi_titolo("Report qualsiasi") == (None, None, None)
    print("OK - foglio DASHBOARD: 37/37 misure per etichetta, titolo -> società e mese, "
          "testo del churn max/min")


def test_competenza_e_righe():
    assert kc.competenza(2026, 10, "M-1") == (2026, 9)
    assert kc.competenza(2027, 1, "M-1") == (2026, 12), "gennaio: M-1 è dicembre dell'anno prima"
    assert kc.competenza(2026, 10, "M") == (2026, 10)
    imp = ki.leggi_dashboard(dp.workbook_kpi(), "x.xlsx")
    righe = {r["codice"]: r for r in ki.righe_da_salvare(imp, 2026, 10)}
    assert (righe["EBITDA"]["anno_comp"], righe["EBITDA"]["mese_comp"]) == (2026, 9)
    assert (righe["SALES_BP"]["anno_comp"], righe["SALES_BP"]["mese_comp"]) == (2026, 10)
    assert righe["CHURN_MAX"]["testo"] == "febbraio 2026" and len(righe) == len(kc.MISURE)
    print("OK - mese di competenza (M / M-1, anche a cavallo d'anno) su ogni riga da salvare")


def test_errori_per_chi_carica():
    assert ".xlsx" in _errore(b"x", "vecchio.xls")
    assert "non è un Excel" in _errore(b"a;b", "export.csv")
    assert "vuoto" in _errore(b"", "vuoto.xlsx")
    assert "password" in _errore(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 100)
    assert "danneggiato" in _errore(b"questo non e' un excel")
    msg = _errore(dp.workbook_kpi(foglio="Foglio1", altri_fogli=("CRM FORNITURE",)))
    assert "DASHBOARD" in msg and "Foglio1" in msg, "dice quali fogli ha trovato"
    msg = _errore(dp.workbook_kpi(togli=tuple(m.codice for m in kc.MISURE[:25])))
    assert "non sembra la Dashboard KPI" in msg
    # avvisi (non bloccanti): misure mancanti, formule in errore, celle vuote, titolo
    imp = ki.leggi_dashboard(dp.workbook_kpi(togli=("PFN",), errori={"CTS": "#DIV/0!"},
                                             vuoti=("SDD",), titolo="Report ottobre"), "x.xlsx")
    testo = " ".join(imp.avvisi)
    assert imp.valori["PFN"] is None and "PFN M" in testo
    assert imp.valori["CTS"] is None and "#DIV/0!" in testo
    assert imp.valori["SDD"] is None and "senza valore numerico" in testo
    assert imp.societa is None and "scegli tu società e mese" in testo
    print("OK - errori comprensibili: .xls/.csv/vuoto/protetto/danneggiato/senza DASHBOARD/"
          "foglio sbagliato; avvisi su mancanti, #DIV/0!, celle vuote, titolo")


def _con_etichette(nomi: dict, in_piu: tuple = ()) -> bytes:
    """Excel fittizio con alcune etichette riscritte (e celle aggiunte)."""
    import io

    import openpyxl
    contenuto = dp.workbook_kpi(valori=dp.valori_kpi_prova())
    wb = openpyxl.load_workbook(io.BytesIO(contenuto))
    ws = wb["DASHBOARD"]
    fatte = set()
    for riga in ws.iter_rows():
        for c in riga:
            if c.value in nomi:
                fatte.add(c.value)
                c.value = nomi[c.value]
    assert fatte == set(nomi), fatte
    for i, v in enumerate(in_piu):
        ws.cell(ws.max_row + 2 - bool(i), 1, v)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def test_perdite_su_crediti_stima_annua():
    """Il foglio riporta la stima dell'anno (LE): mai «da inizio anno», mai il
    solo mese, obiettivo annuo intero."""
    t = kc.PER_TESSERA["PERDITE_CREDITI"]
    att = {"PERDITE_CREDITI": (-300_000.0, "", 2026, 9)}
    prec = {"PERDITE_CREDITI": (-250_000.0, "", 2026, 8)}
    vm = ui_kpi.modello(t, att, prec, [-250_000.0, -300_000.0])
    tutto = " ".join([vm["rif"], vm["label_stato"], *vm["note"]])
    assert vm["rif"] == "stima dell'intero anno 2026" and vm["label_stato"] == "Stima", tutto
    assert "da inizio anno" not in tutto and "Nel solo mese" not in tutto and "YTD" not in tutto
    assert "▼" in vm["delta"][0] and vm["delta"][1] == "cattivo" and "-20,0%" in vm["delta"][0], vm["delta"]
    # obiettivo annuo intero: -300 contro -280 è mancato; in proporzione (-210) lo sarebbe comunque,
    # quindi si prova anche -320, che riproporzionato (-240) risulterebbe mancato
    for ob, stato in ((-280_000.0, "crit"), (-320_000.0, "ok")):
        vm = ui_kpi.modello(t, att, {}, [], obiettivo=(1, ob, None))
        assert vm["stato"] == stato and "(a settembre" not in " ".join(vm["note"]), (ob, vm["stato"])
    # gli altri flussi restano da inizio anno
    vm = ui_kpi.modello(kc.PER_TESSERA["EBITDA"], {"EBITDA": (9.0, "", 2026, 9)}, {"EBITDA": (8.0, "", 2026, 8)}, [])
    assert "da inizio anno" in vm["rif"] and "Nel solo mese di settembre" in vm["note"][0]
    assert ui_kpi._serie(dp.valori_kpi_df(), t, 2026, 10)[-2:] == [
        dp.valori_kpi_prova(0.9)["PERDITE_CREDITI"], dp.valori_kpi_prova()["PERDITE_CREDITI"]], "valori non sottratti"
    tab = ui_kpi.tabella_storico(dp.valori_kpi_df(), 1).set_index("KPI")
    assert tab.loc["PERDITE SU CREDITI M-1", "Rif."] == "stima anno"
    print("OK - perdite su crediti: stima dell'intero anno, obiettivo annuo intero, nessun valore mensile")


def test_insoluto_con_e_senza_adj():
    atteso = ki.leggi_dashboard(_con_etichette({}), "x.xlsx").valori
    adj = {"% INSOLUTO M-1": "% INSOLUTO adj M-1", "% INSOLUTO 12 MESI": "% INSOLUTO 12 MESI adj"}
    miste = [dict([x]) for x in adj.items()]           # come LifeGate: uno con adj, uno senza
    for nomi in ({}, adj, *miste):
        imp = ki.leggi_dashboard(_con_etichette(nomi), "x.xlsx")
        assert not imp.mancanti, (nomi, imp.mancanti)
        for c in ("INSOLUTO", "INSOLUTO_12M"):
            assert imp.valori[c] is not None and imp.valori[c] == atteso[c], (nomi, c)
    doppio = ki.leggi_dashboard(_con_etichette({}, ("% INSOLUTO adj M-1", 0.5)), "x.xlsx")
    assert doppio.valori["INSOLUTO"] == atteso["INSOLUTO"]
    assert any("due nomi dello stesso indicatore" in a for a in doppio.avvisi)
    print("OK - % insoluto letto con e senza «adj» (anche misti); doppio nome segnalato")


def test_etichetta_vuota_non_ruba():
    """Una misura senza valore non prende il numero della misura sotto."""
    imp = ki.leggi_dashboard(dp.workbook_kpi(vuoti=("EBITDA",)), "x.xlsx")
    assert imp.valori["EBITDA"] is None and imp.valori["PFN"] is not None
    print("OK - etichetta senza valore: resta vuota, non ruba il numero della successiva")


def test_modello_riquadri():
    df = dp.valori_kpi_df()
    ott, sett = ui_kpi._mappa(df, 2026, 10), ui_kpi._mappa(df, 2026, 9)
    t = {x.codice: x for x in kc.TESSERE}
    ebitda = ui_kpi.modello(t["EBITDA"], ott, sett, [])
    v_ott, v_set = ott["EBITDA"][0], sett["EBITDA"][0]
    atteso = ui_kpi._testo_valore(v_ott - v_set, "€")
    assert any(f"Nel solo mese di settembre: {atteso}" == n for n in ebitda["note"]), ebitda["note"]
    assert ebitda["rif"].startswith("settembre 2026") and ebitda["stato"] == "bp"
    pfn = ui_kpi.modello(t["PFN"], ott, sett, [])
    assert pfn["delta"][0].startswith("▲") and "vs agosto" in pfn["delta"][0], pfn.get("delta")
    churn = ui_kpi.modello(t["CHURN"], ott, sett, [])
    assert set(churn["split"]) == {"Power", "Gas"} and churn["delta"][1] == "cattivo", \
        "churn in aumento: peggioramento"
    # slicer Commodity: la cifra diventa quella della commodity, una sola riga di dettaglio
    gas = ui_kpi.modello(t["PDP_ATTIVI"], ott, sett, [], commodity="Gas")
    assert list(gas["split"]) == ["Gas"] and "Solo gas naturale" in gas["note"]
    totale = ui_kpi.modello(t["PDP_ATTIVI"], ott, sett, [])
    assert totale["valore"] != gas["valore"], "punti attivi totali = POD + PDR"
    assert totale["affianco"][0] == "Churn progressivo" and "affianco" not in gas, \
        "churn progressivo (totale) accanto ai punti attivi, non sulla singola commodity"
    # gas: sotto i MWh l'equivalente in Smc (PCS convenzionale 0,03852 GJ/Smc)
    energia = ui_kpi.modello(t["ENERGIA"], ott, sett, [])
    smc = fmt.numero(ott["MWH_GAS"][0] * 3.6 / 0.03852)
    assert energia["split_sotto"] == {"Gas": f"≈ {smc} Smc"}, energia["split_sotto"]
    assert f"≈ {smc} Smc" in branding.riquadro_kpi(energia)
    assert "Power" not in energia["split_sotto"], "gli Smc solo per il gas"
    vuoto = ui_kpi.modello(t["EBITDA"], {}, {}, [])
    assert vuoto["stato"] == "pend" and vuoto["valore"] is None
    print("OK - riquadri: valore del solo mese dai YTD, delta vs report precedente con direzione, "
          "dettaglio luce/gas, Smc del gas, slicer Commodity, dato mancante")


def test_registro_portale():
    assert registro_moduli.url_di(registro_moduli.PER_CODICE["G0"]) == "/panoramica"
    lettore = {m.codice for m in registro_moduli.moduli_visibili("lettore", ["gazel"])}
    assert lettore == {"HM", "G0", "GZ", "GZ2"}, "il lettore Gazel vede panoramica e i 2 livelli di Gazel"
    caric = {m.codice for m in registro_moduli.moduli_visibili("caricatore", kc.ORDINE_SOCIETA)}
    assert {"UP", "OB", "LG", "LG2", "GZ", "GZ2", "MG", "MG2"} <= caric and "DC" not in caric
    admin = {m.codice for m in registro_moduli.moduli_visibili("admin", kc.ORDINE_SOCIETA)}
    assert {"UP", "OB", "DC"} <= admin and "US" not in admin, "utenti e accessi al gruppo"
    assert all(m.url_path for m in registro_moduli.MODULI if not m.default)
    print("OK - registro: panoramica di atterraggio, società per perimetro, carica per "
          "admin/caricatori")


def _portale(pagina: str, ruolo: str = "admin", perimetro=None, valori=None, stato=None,
             obiettivi=None, aging=None) -> AppTest:
    import streamlit as st
    st.cache_data.clear()
    perimetro = perimetro if perimetro is not None else kc.ORDINE_SOCIETA
    df = valori if valori is not None else dp.valori_kpi_df()
    ob = obiettivi if obiettivi is not None else pd.DataFrame(columns=kpi_dati.COLONNE_OBIETTIVI)
    orig = (auth.require_login, auth.ruolo, auth.perimetro,
            kpi_dati.carica_valori, kpi_dati.carica_caricamenti, kpi_dati.carica_obiettivi,
            credito_dati.carica_aging)
    kpi_dati.carica_obiettivi = lambda s: ob[ob["societa"] == s]
    # l'Aging del modulo Credito (riquadro «% Insoluto»): mai il database vero
    credito_dati.carica_aging = lambda s: (aging if aging is not None and s == "gazel"
                                           else pd.DataFrame(columns=credito_dati.COLONNE_AGING))
    auth.require_login = lambda: "Tester"
    auth.ruolo = lambda u, modulo="kpi": (ruolo) if modulo == "kpi" else ""
    auth.moduli = lambda u: ["kpi"]
    auth.admin_gruppo = lambda u: True
    auth.perimetro = lambda u, modulo="kpi": (perimetro) if modulo == "kpi" else []
    kpi_dati.carica_valori = lambda s: df[df["societa"] == s] if not df.empty else df
    kpi_dati.carica_caricamenti = lambda s=None: dp.caricamenti_prova()
    try:
        at = AppTest.from_file("app.py", default_timeout=120)
        at.session_state["authentication_status"] = True
        at.session_state["utente_autenticato"] = "Tester"
        for k, v in (stato or {}).items():
            at.session_state[k] = v
        at.run()
        at.switch_page(pagina)
        at.run()
        return at
    finally:
        (auth.require_login, auth.ruolo, auth.perimetro,
         kpi_dati.carica_valori, kpi_dati.carica_caricamenti, kpi_dati.carica_obiettivi,
         credito_dati.carica_aging) = orig


def _testo(at: AppTest) -> str:
    return " ".join(str(m.value) for m in at.markdown) + " " + " ".join(
        str(x.value) for x in [*at.caption, *at.info, *at.warning, *at.error])


def test_pagine_portale():
    at = _portale("moduli/kpi_gazel.py")
    assert not at.exception, [str(e.value)[:300] for e in at.exception]
    t = _testo(at)
    l1 = [x for x in kc.TESSERE if x.livello == 1]
    assert len(re.findall(r"class='mg-k[ ']", t)) == len(l1), "solo i riquadri di Livello I"
    assert "Cruscotto KPI · Gazel · Livello I" in t and "Logo_Gazel" not in t and "alt='Gazel'" in t, "logo Gazel"
    assert "--mg-top-bg:#FFFFFF" in t and "#FFAE00" in t, "tema Gazel applicato"
    assert t.count("class='mg-split'") >= 4
    assert "Nel solo mese di settembre" in t and f"Senza obiettivo · {len(l1)}" in t
    # Livello II: pagina separata con i soli riquadri del secondo livello
    at2 = _portale("moduli/kpi_gazel_l2.py")
    assert not at2.exception, [str(e.value)[:300] for e in at2.exception]
    t2 = _testo(at2)
    l2 = [x for x in kc.TESSERE if x.livello == 2]
    assert "Cruscotto KPI · Gazel · Livello II" in t2
    assert len(re.findall(r"class='mg-k[ ']", t2)) == len(l2) and f"Senza obiettivo · {len(l2)}" in t2
    # slicer Commodity sul gas
    tg = _testo(_portale("moduli/kpi_gazel.py", stato={"kpi_com_gazel": "Gas naturale"}))
    assert "Solo gas naturale" in tg and "non ripartito" not in tg
    # società senza dati: invito a caricare
    tl = _testo(_portale("moduli/kpi_lifegate.py"))
    assert "non è stato caricato nessun Excel" in tl and "--mg-top-accento:6px solid #006454" in tl,         "tema LifeGate (design NeWatt + accento verde)"
    # panoramica: una fascia per società del perimetro
    at = _portale("moduli/gruppo.py", perimetro=["gazel", "migliora"])
    tp = _testo(at)
    assert not at.exception and "Portale KPI · Gruppo NeWatt" in tp
    assert "report ottobre 2026" in tp and "nessun report caricato" in tp
    assert "COSTO PER CLIENTE" in tp.upper() and "Cost to serve" in tp and "Churn PdP" not in tp, \
        "panoramica: costo per cliente con il CtS accanto, al posto del churn"
    assert len(re.findall(r"class='mg-k[ ']", tp)) == 4 + 1, "4 KPI di Gazel + Migliora vuota"
    assert "LIFEGATE ENERGY" not in tp.upper().replace("LIFEGATE ENERGY · GAZEL", ""),         "LifeGate fuori perimetro: nessuna fascia"
    # carica KPI: pagina pronta, senza file
    at = _portale("moduli/carica_kpi.py", ruolo="caricatore")
    assert not at.exception and "Carica KPI" in _testo(at)
    print("OK - pagine: cruscotto Gazel (tema, logo, Livello I e Livello II separati), slicer gas, "
          "LifeGate senza dati, panoramica per perimetro, Carica KPI")


def test_obiettivi():
    # semaforo: direzione, soglia facoltativa, pro-rata dei flussi YTD
    assert ko.stato(0.80, 1, 0.75, 0.70) == "ok" and ko.stato(0.72, 1, 0.75, 0.70) == "warn"
    assert ko.stato(0.60, 1, 0.75, 0.70) == "crit" and ko.stato(0.60, 1, 0.75, None) == "crit"
    assert ko.stato(0.03, -1, 0.04, 0.05) == "ok" and ko.stato(0.045, -1, 0.04, 0.05) == "warn"
    assert ko.obiettivo_al_mese(1_200_000, "flusso", 10) == 1_000_000
    assert ko.obiettivo_al_mese(0.04, "rapporto", 10) == 0.04
    # validazione per chi compila la tabella
    err = ko.valida([{"codice": "CHURN", "nome": "Churn PdP", "direzione": -1, "obiettivo": 4.0, "soglia": 3.0},
                     {"codice": "SDD", "nome": "Clienti con SDD", "direzione": 1, "obiettivo": None, "soglia": 50.0},
                     {"codice": "EBITDA", "nome": "EBITDA", "direzione": 1, "obiettivo": 900.0, "soglia": 800.0}])
    assert len(err) == 2 and "sopra l'obiettivo" in err[0] and "manca l'obiettivo" in err[1]
    # solo le righe cambiate; obiettivo svuotato = riga da cancellare
    prima = {"EBITDA": (1, 900_000.0, 800_000.0), "CHURN": (-1, 0.04, None), "SDD": (1, 0.6, None)}
    dopo = {"EBITDA": (1, 900_000.0, 800_000.0), "CHURN": (-1, 0.035, 0.05), "SDD": (1, None, None),
            "LTV": (1, 15.0, None), "CTS": (-1, None, None)}
    scrivere, cancellare = ko.calcola_modifiche(prima, dopo)
    assert scrivere == [("CHURN", -1, 0.035, 0.05), ("LTV", 1, 15.0, None)] and cancellare == ["SDD"]
    # riquadro: semaforo e nota con l'obiettivo (pro-rata sul mese di competenza)
    t = {x.codice: x for x in kc.TESSERE}
    att = {"EBITDA": (300_000.0, "", 2026, 9), "CHURN": (0.036, "", 2026, 10)}
    vm = ui_kpi.modello(t["EBITDA"], att, {}, [], obiettivo=(1, 480_000.0, 300_000.0))
    assert vm["stato"] == "warn" and "a settembre: 360 k€" in " ".join(vm["note"]), vm["note"]
    vm = ui_kpi.modello(t["CHURN"], att, {}, [], obiettivo=(-1, 0.04, None))
    assert vm["stato"] == "ok" and "label_stato" not in vm
    assert ui_kpi.modello(t["CHURN"], att, {}, [], commodity="Gas", obiettivo=(-1, 0.04, None))["stato"] != "ok"
    # pagine: cruscotto con semaforo e tabella di configurazione
    ob = pd.DataFrame([{"societa": "gazel", "anno": 2026, "codice": "SALES_BP", "direzione": 1,
                        "obiettivo": 99.0, "soglia": None, "aggiornato_da": "Daniele",
                        "aggiornato_il": pd.Timestamp("2026-11-24 10:00", tz="UTC")}])
    tg = _testo(_portale("moduli/kpi_gazel.py", obiettivi=ob))
    assert "Critico · 1" in tg and "Obiettivo 2026: ≥" in tg
    at = _portale("moduli/obiettivi_kpi.py", ruolo="caricatore", obiettivi=ob,
                  stato={"ob_societa": "gazel"})
    assert not at.exception, [str(e.value)[:300] for e in at.exception]
    assert "Obiettivi KPI" in _testo(at) and "1 KPI con obiettivo per 2026" in _testo(at)
    print("OK - obiettivi: semaforo con direzione e soglia, pro-rata dei flussi YTD, validazione, "
          "solo righe cambiate, riquadri e pagina di configurazione")


def test_insoluto_per_anzianita():
    """Riquadro «% Insoluto»: sotto il dettaglio la barra al 100% con le 4
    fasce di anzianità prese dall'Aging del modulo Credito."""
    df = dp.valori_kpi_df()
    ott = ui_kpi._mappa(df, 2026, 10)
    t = {x.codice: x for x in kc.TESSERE}
    rip = credito_dati.scegli_ripartizione(dp.aging_prova(2026, 10), 2026, 10)
    vm = ui_kpi.modello(t["INSOLUTO"], ott, {}, [])
    ui_kpi.anzianita_insoluto(vm, rip, 2026, 10)
    voci = vm["ripartizione"]["voci"]
    assert [(n, x) for n, x, *_ in voci] == [("Entro 30 gg", "19,4%"), ("30–60 gg", "3,2%"),
                                            ("60–90 gg", "25,8%"), ("Oltre 90 gg", "51,6%")], voci
    assert round(sum(v[2] for v in voci), 9) == 1.0, "le quote sommano a 100%"
    assert all(v[3] is None for v in voci), "un solo Aging: nessuna variazione"
    assert vm["ripartizione"]["sotto"] == "Solo clienti attivi 16 k€ · Aging al 03/11/2026", vm["ripartizione"]["sotto"]
    assert any("soli clienti attivi" in n for n in vm["note"]), "senza i cessati lo si dice"
    html = branding.riquadro_kpi(vm)
    assert "class='mg-rip'" in html and "Insoluto per anzianità" in html and "Oltre 90 gg<b>51,6%</b>" in html
    # senza report Credito: il riquadro dice da dove arriverà il dettaglio
    senza = ui_kpi.modello(t["INSOLUTO"], ott, {}, [])
    ui_kpi.anzianita_insoluto(senza, None, 2026, 10)
    assert "ripartizione" not in senza and any("report Credito di ottobre 2026" in n for n in senza["note"])
    assert "mg-rip'" not in branding.riquadro_kpi(senza)
    # con i clienti cessati: le quote sono sul TOTALE (attivi + cessati)
    tot = ui_kpi.modello(t["INSOLUTO"], ott, {}, [])
    rip_tot = credito_dati.scegli_ripartizione(dp.aging_prova(2026, 10, cessati=dp.AGING_CESSATI), 2026, 10)
    ui_kpi.anzianita_insoluto(tot, rip_tot, 2026, 10)
    assert [(n, x) for n, x, *_ in tot["ripartizione"]["voci"]] == [
        ("Entro 30 gg", "10,0%"), ("30–60 gg", "5,0%"), ("60–90 gg", "10,0%"), ("Oltre 90 gg", "75,0%")]
    assert tot["ripartizione"]["sotto"] == "Scaduto totale 40 k€ · Aging al 03/11/2026"
    assert not any("clienti attivi" in n for n in tot["note"])
    # una fascia negativa: importi al posto delle percentuali, senza barra, e il perché
    neg = ui_kpi.modello(t["INSOLUTO"], ott, {}, [])
    rip_neg = credito_dati.scegli_ripartizione(
        dp.aging_prova(2026, 10, (3_000, -5_000, 4_000, 0, 0, 9_000), cessati=dp.AGING_CESSATI), 2026, 10)
    ui_kpi.anzianita_insoluto(neg, rip_neg, 2026, 10)
    html = branding.riquadro_kpi(neg)
    assert "mg-rip-bar'" not in html and "30–60 gg<b>-3.500 €</b>" in html.replace("−", "-"), html
    assert any("negativo nella fascia 30–60 gg" in n for n in neg["note"]) and "%</b>" not in html.split("mg-rip")[1]
    # dato dell'insoluto mancante: niente ripartizione né nota
    vuoto = ui_kpi.modello(t["INSOLUTO"], {}, {}, [])
    ui_kpi.anzianita_insoluto(vuoto, rip, 2026, 10)
    assert "ripartizione" not in vuoto and len(vuoto["note"]) == 1
    # pagine: Livello I con e senza Aging, mai negli altri riquadri né nel Livello II
    con = _testo(_portale("moduli/kpi_gazel.py", aging=dp.aging_prova(2026, 10)))
    assert con.count("class='mg-rip'") == 1 and "Aging al 03/11/2026" in con and "51,6%" in con
    con = _testo(_portale("moduli/kpi_gazel.py", aging=dp.aging_prova(2026, 10, cessati=dp.AGING_CESSATI)))
    assert "Scaduto totale 40 k€" in con and "75,0%" in con, "nei KPI il totale, non i soli attivi"
    prima = _testo(_portale("moduli/kpi_gazel.py", aging=dp.aging_prova(2026, 9, data_rif="2026-10-02")))
    assert prima.count("class='mg-rip'") == 1 and "Aging al 02/10/2026" in prima, "vale il mese prima"
    senza = _testo(_portale("moduli/kpi_gazel.py"))
    assert "class='mg-rip'" not in senza and "report Credito di ottobre 2026" in senza
    vecchio = _testo(_portale("moduli/kpi_gazel.py", aging=dp.aging_prova(2026, 7)))
    assert "class='mg-rip'" not in vecchio, "un Aging di tre mesi prima non si mostra"
    assert "class='mg-rip'" not in _testo(_portale("moduli/kpi_gazel_l2.py", aging=dp.aging_prova(2026, 10)))
    print("OK - insoluto per anzianità: barra al 100% con 4 fasce dall'Aging del Credito, nota se manca, "
          "solo nel riquadro % Insoluto")


def test_confronto_con_il_mese_prima():
    """Ogni KPI ha il confronto con il mese prima: stock e rapporti sul valore,
    flussi da inizio anno sul valore del SOLO mese, righe di dettaglio con la
    piccola variazione accanto, fasce di anzianità in punti."""
    t = {x.codice: x for x in kc.TESSERE}
    df = dp.valori_kpi_df(mesi=((2026, 7, 0.5), (2026, 8, 0.75), (2026, 9, 0.9), (2026, 10, 1.0)))
    lug, ago, sett, ott = (ui_kpi._mappa(df, 2026, m) for m in (7, 8, 9, 10))
    # flusso: settembre da solo (ott - sett) contro agosto da solo (sett - ago)
    v = {m: x["EBITDA"][0] for m, x in ((8, ago), (9, sett), (10, ott))}
    solo_set, solo_ago = v[10] - v[9], v[9] - v[8]
    vm = ui_kpi.modello(t["EBITDA"], ott, sett, [], prima_ancora=ago)
    assert vm["delta_pre"] == f"Nel solo mese di settembre: {ui_kpi._testo_valore(solo_set, '€')}"
    atteso = fmt.formatta_delta(solo_set - solo_ago, (solo_set - solo_ago) / abs(solo_ago), "€")
    assert vm["delta"] == (f"▼ {atteso} vs agosto", "cattivo"), vm["delta"]
    assert not any(n.startswith("Nel solo mese") for n in vm["note"]), "il valore del mese sta nella riga del confronto"
    html = branding.riquadro_kpi(vm)
    assert "Nel solo mese di settembre" in html and "class='mg-delta cattivo'" in html
    # senza il terzo report, o con un buco tra i mesi: resta la nota, nessun confronto inventato
    for prima_ancora in (None, {}, lug):
        senza = ui_kpi.modello(t["EBITDA"], ott, sett, [], prima_ancora=prima_ancora)
        assert "delta" not in senza and any(n.startswith("Nel solo mese di settembre") for n in senza["note"])
    assert ui_kpi._solo_mese(ott, ago, ("EBITDA",)) is None, "report non consecutivi: mese non ricavabile"
    # a cavallo d'anno: gennaio (dato YTD) contro dicembre da solo (dic - nov)
    dfa = dp.valori_kpi_df(mesi=((2026, 12, 0.9), (2027, 1, 1.0), (2027, 2, 0.1)))
    dic, gen, feb = ui_kpi._mappa(dfa, 2026, 12), ui_kpi._mappa(dfa, 2027, 1), ui_kpi._mappa(dfa, 2027, 2)
    vm = ui_kpi.modello(t["EBITDA"], feb, gen, [], prima_ancora=dic)
    assert vm["delta_pre"].startswith("Nel solo mese di gennaio: ") and vm["delta"][0].endswith("vs dicembre")
    assert not any("Primo mese" in n for n in vm["note"])
    # stock e rapporti: come prima; valore identico = «invariato», non una riga che sparisce
    assert ui_kpi.modello(t["PFN"], ott, sett, [])["delta"][0].endswith("vs agosto")
    assert ui_kpi.modello(t["PFN"], ott, ott, [])["delta"] == ("= invariato vs settembre", "neutro")
    # righe di dettaglio: variazione accanto al valore, col verso del KPI
    assert ui_kpi.delta_breve(0.003, 0.05, "%", -1) == ("▲ +0,3 pp", "cattivo")
    assert ui_kpi.delta_breve(-2.0, 100.0, "N.", 1) == ("▼ -2,0%", "cattivo")
    assert ui_kpi.delta_breve(1.5, 10.0, "mesi", 1) == ("▲ +15,0%", "buono")
    assert ui_kpi.delta_breve(0.00001, 0.05, "%", 1) == ("=", "neutro")
    assert ui_kpi.delta_breve(5.0, 100.0, "N.", 0)[1] == "neutro"
    churn = ui_kpi.modello(t["CHURN"], ott, sett, [])
    assert set(churn["split_delta"]) == {"Power", "Gas"}
    testo, tono, suggerimento = churn["split_delta"]["Power"]
    assert testo.startswith("▲ +0,") and testo.endswith(" pp") and tono == "cattivo", churn["split_delta"]
    assert suggerimento == "rispetto a settembre 2026"
    assert "class='mg-dr cattivo'" in branding.riquadro_kpi(churn)
    progr = ui_kpi.modello(t["CHURN_PROGR"], ott, sett, [])
    assert set(progr["split_delta"]) == {"Medio"}, "massimo e minimo hanno già il mese accanto"
    assert ui_kpi.modello(t["ENERGIA"], ott, sett, [], prima_ancora=ago)["split_delta"] == {}, \
        "righe di un flusso da inizio anno: il confronto è sul riquadro"
    assert ui_kpi.modello(t["CHURN"], ott, {}, [])["split_delta"] == {}, "primo report: niente confronto"
    # fasce di anzianità: variazione in punti rispetto all'Aging del mese prima
    aging = pd.concat([dp.aging_prova(2026, 9, (1, 1, 1, 1, 0, 0), "2026-10-02"), dp.aging_prova(2026, 10)])
    rip = credito_dati.scegli_ripartizione(aging, 2026, 10)
    vm = ui_kpi.modello(t["INSOLUTO"], ott, sett, [])
    ui_kpi.anzianita_insoluto(vm, rip, 2026, 10)
    variazioni = [v[3] for v in vm["ripartizione"]["voci"]]
    assert [d[0] for d in variazioni] == ["▼ -5,6 pp", "▼ -21,8 pp", "▲ +0,8 pp", "▲ +26,6 pp"], variazioni
    assert {d[1] for d in variazioni} == {"neutro"} and variazioni[0][2].endswith("report di settembre 2026")
    html = branding.riquadro_kpi(vm)
    assert "mg-rip-leg una" in html and "▲ +26,6 pp" in html and "class='mg-dr cattivo'" in html, \
        "anche «Ultimi 12 mesi» ha la sua variazione"
    # pagina: tre report di fila, il confronto compare su tutti i riquadri di Livello I
    at = _portale("moduli/kpi_gazel.py", valori=dp.valori_kpi_df(mesi=((2026, 8, 0.75), (2026, 9, 0.9),
                                                                      (2026, 10, 1.0))), aging=aging)
    assert not at.exception, [str(e.value)[:300] for e in at.exception]
    testo = _testo(at)
    l1 = [x for x in kc.TESSERE if x.livello == 1]
    assert testo.count("class='mg-delta ") == len(l1), "un confronto per ogni riquadro"
    assert "Nel solo mese di settembre" in testo and "class='mg-dr " in testo
    print("OK - confronto con il mese prima: flussi sul solo mese (anche a gennaio), invariato, righe di "
          "dettaglio, fasce di anzianità, un confronto per ogni riquadro")


def test_andamento_nei_riquadri():
    """La linea del riquadro è l'andamento mese per mese degli ultimi 12 mesi:
    lo dicono il primo e l'ultimo mese scritti sotto, un punto per mese e i
    valori al passaggio del mouse."""
    t = {x.codice: x for x in kc.TESSERE}
    df = dp.valori_kpi_df(mesi=((2026, 8, 0.75), (2026, 9, 0.9), (2026, 10, 1.0)))
    sett, ott = ui_kpi._mappa(df, 2026, 9), ui_kpi._mappa(df, 2026, 10)
    # stock (M-1): tre report = luglio, agosto, settembre
    serie = ui_kpi._serie(df, t["PFN"], 2026, 10)
    assert len(serie) == 3 and None not in serie, "dal primo report caricato, un valore per mese"
    html = ui_kpi.modello(t["PFN"], ott, sett, serie)["spark"]
    assert ">lug 26</span>" in html and ">ago</span>" in html and ">set 26</span>" in html and \
        "andamento mensile" in html, "sotto ogni punto il suo mese"
    numeri = [ui_kpi._valore_breve(x, "€") for x in serie]
    assert numeri[-1] == "255 k€" and all(f">{x}</span>" in html for x in numeri), "sopra ogni punto il valore"
    assert html.index("mg-and-v") < html.index("<svg") < html.index("mg-and-m"), "valori sopra, mesi sotto"
    assert html.count("vector-effect='non-scaling-stroke'") == 3, "un punto per mese"
    assert "lug 26: " in html and " · set 26: 255 k€" in html, "valori mese per mese al passaggio del mouse"
    # flusso da inizio anno: la linea è il valore dei SINGOLI mesi (il primo report non è ricavabile)
    v = {m: ui_kpi._mappa(df, 2026, m)["EBITDA"][0] for m in (8, 9, 10)}
    serie = ui_kpi._serie(df, t["EBITDA"], 2026, 10)
    assert serie[0] is None and [round(x) for x in serie[1:]] == [round(v[9] - v[8]), round(v[10] - v[9])]
    html = ui_kpi.modello(t["EBITDA"], ott, sett, serie)["spark"]
    assert ">ago 26</span>" in html and ">set 26</span>" in html and "valore di ogni singolo mese" in html
    assert f">{ui_kpi._valore_breve(v[10] - v[9], '€')}</span>" in html, "il numero è quello del solo mese"
    # a cavallo d'anno: dicembre = dic - nov, gennaio = il dato stesso (mai «gennaio meno l'anno prima»)
    dfa = dp.valori_kpi_df(mesi=((2026, 12, 0.9), (2027, 1, 1.0), (2027, 2, 0.1)))
    serie = ui_kpi._serie(dfa, t["EBITDA"], 2027, 2)
    base = dp.valori_kpi_prova()["EBITDA"]
    assert serie[-3] is None and [round(x) for x in serie[-2:]] == [round(base * 0.1), round(base * 0.1)], serie[-3:]
    html = ui_kpi.modello(t["EBITDA"], ui_kpi._mappa(dfa, 2027, 2), ui_kpi._mappa(dfa, 2027, 1), serie)["spark"]
    assert ">dic 26</span>" in html and ">gen 27</span>" in html
    # un mese che manca in mezzo: nessun valore inventato, i mesi restano al loro posto
    buco = ui_kpi._serie(dp.valori_kpi_df(mesi=((2026, 7, 0.5), (2026, 8, 0.75), (2026, 10, 1.0))), t["EBITDA"], 2026, 10)
    assert buco[-2:] == [None, None] and buco[-3] is not None, buco[-4:]
    # meno di due mesi: niente linea
    assert ui_kpi.modello(t["PFN"], ott, {}, ui_kpi._serie(dp.valori_kpi_df(mesi=((2026, 10, 1.0),)),
                                                         t["PFN"], 2026, 10))["spark"] == ""
    assert ui_kpi.andamento([None, 1.0], [(2026, 9), (2026, 10)], "€") == ""
    # filtro per commodity: la linea è quella della sola commodity
    gas = ui_kpi._serie(df, t["PDP_ATTIVI"], 2026, 10, "Gas")
    assert gas == [ui_kpi._mappa(df, 2026, m)["PDR_ATTIVI"][0] for m in (8, 9, 10)] and \
        gas != ui_kpi._serie(df, t["PDP_ATTIVI"], 2026, 10)
    assert "class='mg-and'" in ui_kpi.modello(t["PDP_ATTIVI"], ott, sett, gas, commodity="Gas")["spark"]
    # storico lungo: ogni report aggiunge un punto, fino agli ultimi 36 mesi
    lungo = dp.valori_kpi_df(mesi=tuple((2024 + k // 12, k % 12 + 1, 0.5 + k / 100) for k in range(40)))
    assert len(ui_kpi._serie(lungo, t["PFN"], 2027, 4)) == 36 and len(ui_kpi._serie(lungo, t["PFN"], 2024, 5)) == 5
    # tanti mesi: al massimo 6 numeri, uno ogni due o più contando dall'ultimo; gennaio porta l'anno
    mesi12 = [(2026 + (k + 2) // 12, (k + 2) % 12 + 1) for k in range(12)]         # mar 26 … feb 27
    html = ui_kpi.andamento([float(k) for k in range(100, 112)], mesi12, "N.")
    assert html.count("vector-effect='non-scaling-stroke'") == 12 and html.count("</span>") == 2 * 6
    assert ">111</span>" in html and ">109</span>" in html and ">110</span>" not in html
    assert ">feb 27</span>" in html and ">dic</span>" in html and ">apr 26</span>" in html
    assert html.count(" alt'") == 2 * 3, "nei riquadri stretti resta un'etichetta sì e una no"
    assert "mar 26: 100 · " in html, "tutti i valori restano al passaggio del mouse"
    assert ui_kpi._valore_breve(14_580.04, "MWh") == "14.580" and ui_kpi._valore_breve(16.63, "mesi") == "16,6"
    assert ui_kpi._valore_breve(0.054, "%") == "5,4%" and ui_kpi._valore_breve(1_230_000.0, "€") == "1,23 M€"
    # pagina: ogni riquadro con almeno due mesi ha la sua linea etichettata
    at = _portale("moduli/kpi_gazel.py", valori=df)
    testo = _testo(at)
    assert not at.exception and testo.count("class='mg-and'") == len([x for x in kc.TESSERE if x.livello == 1])
    assert "andamento mese per " in testo and "ogni report mensile aggiunge un punto" in testo, \
        "spiegato anche nella nota in fondo"
    print("OK - andamento: tutto lo storico caricato (max 36 mesi) per competenza, sopra ogni punto il valore e sotto "
          "il mese, flussi sul singolo mese anche a cavallo d'anno, buchi rispettati")


def test_perimetro_e_ruoli_nella_shell():
    at = _portale("moduli/gruppo.py", ruolo="lettore", perimetro=["gazel"])
    assert not at.exception, [str(e.value)[:300] for e in at.exception]
    titoli = {m.titolo for m in registro_moduli.moduli_visibili("lettore", ["gazel"])}
    assert titoli == {"Tutti i moduli", "Panoramica gruppo", "Livello I", "Livello II"}, titoli
    assert len(re.findall(r"class='mg-k[ ']", _testo(at))) == 4, "solo la fascia Gazel"
    print("OK - shell: il lettore Gazel ha in menu solo panoramica e Gazel")


if __name__ == "__main__":
    test_lettura_dashboard()
    test_competenza_e_righe()
    test_errori_per_chi_carica()
    test_perdite_su_crediti_stima_annua()
    test_insoluto_con_e_senza_adj()
    test_etichetta_vuota_non_ruba()
    test_modello_riquadri()
    test_registro_portale()
    test_pagine_portale()
    test_obiettivi()
    test_insoluto_per_anzianita()
    test_confronto_con_il_mese_prima()
    test_andamento_nei_riquadri()
    test_perimetro_e_ruoli_nella_shell()
    print("\nTutti i test del portale KPI OK.")
