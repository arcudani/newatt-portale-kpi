"""
Interfaccia del modulo Credito: confronto tra società, Panoramica (KPI del
DASHBOARD in riquadri, come il modulo KPI), Recupero (recovery rate, diffide e
sospensioni, aging), Agenzie e agenti, caricamento e obiettivi.
Dati: credito_dati (cte-newatt).

Obiettivi (pagina «Obiettivi credito», tabella credito_obiettivi): dove un KPI
ha un obiettivo per la società e l'anno del report compare una freccia
colorata — ▲/▼ = valore sopra/sotto l'obiettivo; verde = in target, giallo =
tra soglia di attenzione e obiettivo, rosso = fuori obiettivo.

Ogni pagina rilegge profilo e società del modulo «credito» dal DB (auth, cache
1'), mai dalla sessione.
"""
from __future__ import annotations

import io
from html import escape
from typing import Optional

import altair as alt
import pandas as pd
import streamlit as st

import auth
import branding
import credito_catalogo as cc
import credito_dati as cd
import credito_import as ci
import file_condivisi as fc
import formato as fmt
import kpi_catalogo as kc
import kpi_dati
import kpi_obiettivi as ko
import registro_moduli
import ui_kpi
import ui_postit
from postit_dati import Chiave

MIME_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def profilo() -> tuple[str, list]:
    u = st.session_state.get("utente_autenticato", "")
    return auth.ruolo(u, "credito"), auth.perimetro(u, "credito")


def _t(v: Optional[float], unita: str) -> str:
    if v is None or pd.isna(v):
        return "—"
    numero, piccola = fmt.formatta(v, unita)
    return f"{numero} {piccola}".strip()


COLORE_ESITO = {"ok": "#1f7a4d", "warn": "#8a6a00", "crit": "#b23a32"}     # = --mg-ok / warn-ink / crit
PAROLA_ESITO = {"ok": "in target", "warn": "da attenzionare", "crit": "fuori obiettivo"}
LEGENDA_OBIETTIVI = ("Frecce: ▲ valore sopra l'obiettivo, ▼ sotto. Verde = in target, giallo = tra soglia di "
                     "attenzione e obiettivo, rosso = fuori obiettivo. Gli obiettivi si definiscono nella "
                     "pagina «Obiettivi credito»; i KPI senza obiettivo non hanno freccia.")


def _testo_obiettivo(obiettivo: tuple, unita: str) -> str:
    """«≥ 85,0%» / «≤ 8,0%» secondo il verso."""
    return f"{'≥' if obiettivo[0] == 1 else '≤'} {_t(obiettivo[1], unita)}"


def _segno(valore, obiettivi: dict, codice: str, anno: Optional[int] = None) -> Optional[tuple[str, str, str]]:
    """(stato, freccia, testo) di un KPI rispetto al suo obiettivo, o None."""
    ob = cc.obiettivo_di(obiettivi, codice)
    esito = cc.esito_obiettivo(valore, ob)
    if esito is None:
        return None
    testo = f"Obiettivo{f' {anno}' if anno else ''}: {_testo_obiettivo(ob, cc.voce(codice).unita)}"
    if ob[2] is not None:
        testo += f" · attenzione {'sotto' if ob[0] == 1 else 'sopra'} {_t(ob[2], cc.voce(codice).unita)}"
    return esito[0], esito[1], testo


def _pagina_dati(societa: str):
    """(df valori, df dettaglio) o st.stop() con un messaggio."""
    try:
        return cd.carica_valori(societa), cd.carica_dettaglio(societa)
    except Exception as e:  # noqa: BLE001 — rete/pooler giù: pagina informativa
        st.error(f"📡 Impossibile leggere i dati del credito: {e}")
        if st.button("🔄 Riprova"):
            cd.svuota_cache()
            st.rerun()
        st.stop()


def _vuoto(societa: str, titolo: str, tema: str) -> None:
    st.markdown(branding.testata(titolo, "Nessun report caricato", "", tema=tema), unsafe_allow_html=True)
    st.markdown(branding.stato_vuoto(
        "Ancora nessun report",
        f"Per {kc.SOCIETA[societa]} non è stato caricato nessun Excel «KPI CREDITO»: la pagina si "
        "riempie con il primo caricamento mensile."), unsafe_allow_html=True)
    if profilo()[0] in registro_moduli.CARICANO:
        st.page_link(registro_moduli.PER_CODICE["CU"].file, label="Vai a Carica credito",
                     icon=":material/upload_file:")


def _scegli_mese(df: pd.DataFrame, chiave: str) -> tuple[int, int]:
    mesi = cd.mesi(df)
    etichette = {cc.mese_lungo(a, m): (a, m) for a, m in reversed(mesi)}
    with st.container(key="mg_slicer"):
        c, _ = st.columns([1.3, 4.7], vertical_alignment="bottom")
        scelta = c.selectbox("Mese del report", list(etichette), key=chiave)
    return etichette[scelta]


def _aggiornato(df: pd.DataFrame, anno: int, mese: int) -> tuple[str, object]:
    righe = df[(df["anno"] == anno) & (df["mese"] == mese)]
    r = righe.iloc[0]
    quando = pd.Timestamp(r["caricato_il"])
    quando = quando.tz_convert("Europe/Rome") if quando.tzinfo else quando
    return f"Caricato il {quando:%d/%m/%Y · %H:%M} da {r['caricato_da']}", r["data_rif"]


def _chips(anno: int, mese: int, data_rif) -> str:
    chips = [f"<span class='mg-chip'>Report <b>{escape(cc.mese_lungo(anno, mese))}</b></span>"]
    if data_rif is not None and not pd.isna(data_rif):
        chips.append(f"<span class='mg-chip'>Dati al <b>{pd.Timestamp(data_rif):%d/%m/%Y}</b></span>")
    return "".join(chips)


def _testata(societa: str, pagina: str, df: pd.DataFrame, anno: int, mese: int, slot) -> object:
    aggiornato, data_rif = _aggiornato(df, anno, mese)
    slot.markdown(branding.testata(f"Credito · {kc.SOCIETA[societa]} · {pagina}", aggiornato,
                                   _chips(anno, mese, data_rif), tema=ui_kpi.TEMA[societa]),
                  unsafe_allow_html=True)
    return None if data_rif is None or pd.isna(data_rif) else pd.Timestamp(data_rif)


def _pannello(chiave: str, titolo: str, sotto: str = ""):
    box = st.container(key=f"panel_{chiave}")
    box.markdown(f"<div class='mg-panel-title'>{escape(titolo)}</div>"
                 + (f"<div style='font-size:12.5px;color:var(--mg-mut);margin:-4px 0 10px'>{escape(sotto)}</div>"
                    if sotto else ""), unsafe_allow_html=True)
    return box


# =============================================================================
# Panoramica
# =============================================================================

def modello(t: cc.Tessera, valori: dict, precedente: dict, serie: list, anno: int, mese: int,
            data_rif=None, periodo: str = "", verifiche: Optional[dict] = None,
            obiettivi: Optional[dict] = None, testi: Optional[dict] = None) -> dict:
    """Riquadro (vm per branding.riquadro_kpi) di una tessera del credito.
    obiettivi = {codice: (direzione, obiettivo, soglia)} della società per
    l'anno del report: stato del riquadro e frecce sulle righe di dettaglio.
    testi = note delle etichette del file (es. «Solo clienti attivi»,
    «Periodo osservato 24/11-02/12»), aggiunte alle note del riquadro."""
    v = cc.voce(t.codice)
    valore = valori.get(t.codice)
    testi = testi or {}
    vm = {"nome": t.nome, "definizione": v.etichette[0][0] if v.etichette else "", "owner": "",
          "note": [t.nota] if t.nota else [], "codice": f"Credito · {v.rif}", "split": {},
          "rif": cc.testo_rif(v.rif, anno, mese, data_rif, periodo), "valore": None, "unita": "",
          "split_segno": {}, "split_delta": {}}
    if testi.get(t.codice):
        vm["note"].append(testi[t.codice])
    mese_prima = cc.MESI_IT[cc.sposta(anno, mese, -1)[1] - 1]
    for etichetta, codice in t.righe:
        x = valori.get(codice)
        if x is not None and testi.get(codice) and testi[codice] != testi.get(t.codice):
            vm["note"].append(f"{etichetta}: {testi[codice]}")
        if x is not None:
            vm["split"][etichetta] = _t(x, cc.voce(codice).unita)
            segno = _segno(x, obiettivi, codice, anno)
            if segno:
                vm["split_segno"][etichetta] = segno
            p = precedente.get(codice)
            if p is not None:        # variazione rispetto al report del mese prima
                # verde/rosso solo dove il verso è definito (i KPI con obiettivo);
                # importi e conteggi di contorno restano neutri
                verso = cc.direzione(codice) if cc.codice_obiettivo(codice) in cc.CODICI_OBIETTIVO else 0
                testo, tono = ui_kpi.delta_breve(x - p, p, cc.voce(codice).unita, verso)
                vm["split_delta"][etichetta] = (testo, tono, f"rispetto al report di {mese_prima}")
    if t.anni:
        for a in sorted({k[8:12] for k in valori if k.startswith("SCADUTO_2")}, reverse=True):
            p, e = valori.get(f"SCADUTO_{a}_PCT"), valori.get(f"SCADUTO_{a}_EUR")
            if p is not None:
                vm["split"][f"Fatture {a}"] = _t(p, "%") + (f" · {_t(e, '€')}" if e is not None else "")
    esito = (verifiche or {}).get(t.verifica)
    if esito:
        vm["pill"] = (("✓ " if esito[0] == "ok" else "⚠ ") + esito[1],
                      "buono" if esito[0] == "ok" else "attenzione")
    if valore is None:
        vm["stato"] = "pend"
        vm["note"].append("Dato mancante nel foglio DASHBOARD di questo mese.")
        return vm
    numero, piccola = fmt.formatta_hero(valore, v.unita)
    vm.update(stato="bp", label_stato="Consuntivo", valore=numero, unita=piccola)
    segno = _segno(valore, obiettivi, t.codice, anno)
    if segno:
        vm["stato"] = segno[0]
        vm.pop("label_stato")
        vm["obiettivo"] = segno
    prima = precedente.get(t.codice)
    if prima is not None:
        diff = valore - prima
        if abs(diff) > 1e-12:
            tono = "buono" if diff * t.direzione > 0 else "cattivo"
            pa, pm = cc.sposta(anno, mese, -1)
            vm["delta"] = (f"{'▲' if diff > 0 else '▼'} "
                           f"{fmt.formatta_delta(diff, diff / abs(prima) if prima else None, v.unita)}"
                           f" vs report di {cc.MESI_IT[pm - 1]}", tono)
        else:
            vm["delta"] = (f"= invariato vs report di {mese_prima}", "neutro")
    # la serie = ultimi 12 report fino a questo, uno per mese di calendario
    mesi = [cc.sposta(anno, mese, i - len(serie) + 1) for i in range(len(serie))]
    vm["spark"] = ui_kpi.andamento(serie, mesi, v.unita, "andamento dei report mensili")
    return vm


def pagina_panoramica(societa: str) -> None:
    tema = ui_kpi.TEMA[societa]
    branding.applica_tema(tema)
    titolo = f"Credito · {kc.SOCIETA[societa]} · Panoramica"
    slot = st.empty()
    df, det = _pagina_dati(societa)
    if df.empty:
        slot.empty()
        _vuoto(societa, titolo, tema)
        return
    anno, mese = _scegli_mese(df, f"cr_mese_{societa}")
    data_rif = _testata(societa, "Panoramica", df, anno, mese, slot)
    valori, testi = cd.mappa(df, anno, mese)
    precedenti = [x for x in cd.mesi(df) if x < (anno, mese)]
    precedente = cd.mappa(df, *precedenti[-1])[0] if precedenti else {}
    dettaglio = cd.righe_dettaglio(det, anno, mese)
    verifiche = ci.verifiche(valori, dettaglio, testi)
    periodo = testi.get("PERIODO_DIFFIDE", "")
    # andamento: dal primo report caricato a questo (al massimo gli ultimi 36), uno per mese
    caricati = [x for x in cd.mesi(df) if x <= (anno, mese)]
    quanti = min(ui_kpi.MESI_ANDAMENTO, (anno - caricati[0][0]) * 12 + mese - caricati[0][1] + 1)
    mesi_fino = [cc.sposta(anno, mese, -i) for i in range(quanti - 1, -1, -1)]
    mappe = {x: cd.mappa(df, *x)[0] for x in caricati}
    # rate dei piani di rientro (da pagare, pagate, rapporto): dal foglio delle diffide
    valori.update(ci.piani_rientro(dettaglio))
    if precedenti:
        precedente.update(ci.piani_rientro(cd.righe_dettaglio(det, *precedenti[-1])))
    obiettivi = cd.obiettivi_anno(societa, anno)
    # «Clienti con SDD» si prende dal modulo KPI, non da questo file. I due moduli
    # si incontrano sul mese di cui parla il dato: il report del Credito di
    # novembre e la «Dashboard KPI» di dicembre (voce M -1) dicono entrambi
    # novembre. Se nel KPI quel mese manca resta il valore del file del Credito.
    sdd, avviso_sdd = _sdd_kpi(societa)
    sdd_da_kpi = (anno, mese) in sdd
    # la serie e il confronto col mese prima restano sull'incrocio esatto: un
    # valore vecchio ripetuto nei mesi falserebbe la linea e la variazione
    if precedenti:
        precedente["SDD_PCT"] = sdd.get(precedenti[-1], precedente.get("SDD_PCT"))
    for x, mappa_x in mappe.items():
        mappa_x["SDD_PCT"] = sdd.get(x, mappa_x.get("SDD_PCT"))
    valori["SDD_PCT"], sdd_vecchio = _sdd_valore(sdd, anno, mese, valori.get("SDD_PCT"))
    for i, famiglia in enumerate(cc.FAMIGLIE):
        voci = []
        for t in [t for t in cc.TESSERE if t.famiglia == famiglia]:
            serie = [mappe.get(x, {}).get(t.codice) for x in mesi_fino]
            vm = modello(t, valori, precedente, serie, anno, mese, data_rif, periodo, verifiche,
                         obiettivi, testi)
            if t.codice == "SDD_PCT":
                if sdd_da_kpi:
                    vm["note"].append("Dal modulo KPI, file «Dashboard KPI».")
                elif sdd_vecchio:
                    # e' il mese del dato, non quello del report: niente variazione
                    vm["rif"] = cc.mese_lungo(*sdd_vecchio)
                    vm.pop("delta", None)
                    vm["note"].append(f"Dal modulo KPI: {cc.mese_lungo(*sdd_vecchio)}, l'ultimo mese "
                                      "caricato. Per questo mese manca sia nel KPI sia nel file "
                                      "del Credito.")
                elif valori.get("SDD_PCT") is not None:
                    vm["note"].append("Nel modulo KPI manca per questo mese: "
                                      "valore dal file del Credito.")
                else:
                    vm["note"] = [n for n in vm["note"] if "foglio DASHBOARD" not in n]
                    vm["note"].append("Non caricato: manca sia nel modulo KPI "
                                      "sia nel file del Credito.")
            vm["chiave_postit"] = Chiave("credito", societa, t.codice, anno, mese, vm["nome"])
            voci.append((f"cr_{societa}_{t.codice}", vm, None))
        ui_kpi._fascia(f"cr_{societa}_{i}", famiglia, i, voci)
    if avviso_sdd:
        st.caption(avviso_sdd)
    _aging(det, anno, mese, societa, "pan")
    st.caption("KPI del foglio DASHBOARD dell'Excel «KPI CREDITO». Il report di un mese è l'ultimo mese "
               "chiuso (M-1 nel file). ✓ = valore del DASHBOARD verificato con il foglio da cui viene; "
               "⚠ = da controllare nel file. Il confronto è con il report del mese prima, anche "
               "nelle righe di dettaglio (piccola variazione accanto al valore). La linea in ogni riquadro è "
               "l'andamento di tutto lo storico caricato: ogni report mensile aggiunge un punto, con "
               "il valore scritto sopra e il mese sotto. «Clienti con SDD» arriva dal modulo KPI "
               "(file «Dashboard KPI» del mese dopo), non da questo file. "
               + LEGENDA_OBIETTIVI)


# =============================================================================
# Aging
# =============================================================================

def _fasce(det: pd.DataFrame, anno: int, mese: int) -> tuple[dict, dict]:
    """(parti dell'Aging: totale / attivi / cessati, conteggi di clienti) di un report."""
    sel = det[(det["anno"] == anno) & (det["mese"] == mese) & (det["foglio"] == ci.F_AGING)]
    conteggi = {cc.norm(r.colonna): r.valore for r in sel.itertuples() if cc.norm(r.colonna).startswith("CLIENTI")}
    return cd.parti_aging(sel), conteggi


def righe_aging(parti: dict, prima: Optional[dict] = None) -> list[dict]:
    """Righe per branding.tabella_aging: il totale e poi ogni fascia, con i
    clienti attivi e cessati come dettaglio. Le variazioni sul mese prima solo
    tra perimetri uguali; le quote solo se nessuna fascia è negativa."""
    tot, att, ces = parti["totale"], parti["attivi"], parti["cessati"]
    fasce = [(k, nome) for k, nome in cc.FASCE_AGING if k in tot]
    if not fasce:
        return []
    somma = tot.get("SCADUTOATTUALE", sum(tot[k] for k, _ in fasce))
    con_quote = somma > 0 and all(tot[k] >= 0 for k, _ in fasce)
    mx = max([max(att.get(k, 0.0), 0.0) + max(ces.get(k, 0.0), 0.0) for k, _ in fasce] + [1.0])
    vecchio = prima["totale"] if prima and prima["completo"] == parti["completo"] else {}

    def euro(v):           # per intero: con i k€ arrotondati attivi + cessati non darebbe il totale
        return "—" if v is None else f"{fmt.numero(v)} €"

    def riga(k, nome, v, forte):
        r = {"nome": nome, "forte": forte, "totale": euro(v), "attivi": euro(att.get(k)),
             "cessati": euro(ces.get(k)), "quota": fmt.pct(v / somma) if con_quote else ""}
        if not forte:
            r["barre"] = [max(x.get(k, 0.0), 0.0) / mx for x in (att, ces)]
        if vecchio.get(k) is not None:
            d = v - vecchio[k]
            if abs(d) < 0.5:
                r["delta"], r["tono"] = "=", "neutro"
            else:
                r["delta"] = f"{'▲' if d > 0 else '▼'} {_t(abs(d), '€')}"
                r["tono"] = "cattivo" if d > 0 else "buono"
        return r

    return [riga("SCADUTOATTUALE", "Totale", somma, True), *(riga(k, n, tot[k], False) for k, n in fasce)]


def _aging(det: pd.DataFrame, anno: int, mese: int, societa: str, pagina: str) -> None:
    parti, conteggi = _fasce(det, anno, mese)
    prec_mesi = [x for x in cd.mesi(det[det["foglio"] == ci.F_AGING]) if x < (anno, mese)]
    prima = _fasce(det, *prec_mesi[-1])[0] if prec_mesi else None
    righe = righe_aging(parti, prima)
    if not righe:
        return
    completo = parti["completo"]
    confronto = bool(prima) and prima["completo"] == completo
    sotto = "Totale = clienti attivi + clienti cessati" if completo else "Solo clienti attivi"
    clienti, piani = conteggi.get("CLIENTICONSCADUTO"), conteggi.get("CLIENTICONPIANODIRIENTRO")
    if clienti:
        sotto += f" · {fmt.numero(clienti)} clienti attivi con scaduto"
        sotto += f", {fmt.numero(piani)} con piano di rientro" if piani else ""
    if confronto:
        sotto += f" · variazione rispetto al report di {cc.MESI_IT[prec_mesi[-1][1] - 1]}"
    box = _pannello(f"aging_{pagina}_{societa}", "Aging dello scaduto", sotto)
    box.markdown(branding.tabella_aging(righe, completo), unsafe_allow_html=True)
    if not completo:
        box.caption("Questo report contiene solo lo scaduto dei clienti attivi: i cessati e il totale compaiono "
                    "ricaricando il file «KPI CREDITO» del mese (tabella «AGING MIGRATION RATE» del DASHBOARD).")
    if any(parti["totale"].get(k, 0) < 0 for k, _ in cc.FASCE_AGING):
        box.caption("Nel file una o più fasce sono negative: la quota sul totale non si calcola.")
    ui_postit.pannello(box, Chiave("credito", societa, "P_AGING", anno, mese, "Aging dello scaduto"))


# =============================================================================
# Recupero
# =============================================================================

def _unita_diffide(nome: str, colonna: str) -> str:
    """Colonne uniformate da credito_import._colonna_diffide: nella colonna
    Valore stanno sia importi (da pagare, recuperato…) sia conteggi."""
    c, n = cc.norm(colonna), cc.norm(nome)
    if c.startswith("PERCENTUALE"):
        return "%"
    if c.startswith("IMPORTO"):
        return "€"
    if c.startswith("VALORE") and any(p in n for p in ("PAGAR", "PAGATO", "RECUPER", "IMPORTO", "DIFFIDATO")):
        return "€"
    return "N."


def pagina_recupero(societa: str) -> None:
    tema = ui_kpi.TEMA[societa]
    branding.applica_tema(tema)
    slot = st.empty()
    df, det = _pagina_dati(societa)
    if df.empty:
        slot.empty()
        _vuoto(societa, f"Credito · {kc.SOCIETA[societa]} · Recupero", tema)
        return
    anno, mese = _scegli_mese(df, f"cr_mese_rec_{societa}")
    _testata(societa, "Recupero", df, anno, mese, slot)
    valori, testi = cd.mappa(df, anno, mese)
    dettaglio = cd.righe_dettaglio(det, anno, mese)
    verifiche = ci.verifiche(valori, dettaglio, testi)

    # ---- recovery rate
    box = _pannello(f"rr_{societa}", "Recovery rate",
                    "Cash recuperato / scaduto originariamente da più di 3 giorni")
    obiettivi = cd.obiettivi_anno(societa, anno)
    righe, stati = [], []
    for nome, pref in cc.RECOVERY:
        p = valori.get(f"{pref}_PCT")
        if p is None:
            continue
        rif = cc.voce(f"{pref}_PCT").rif
        riga = {"Perimetro": nome, "Rif.": cc.testo_rif(rif, anno, mese), "Recovery rate": p}
        ob = cc.obiettivo_di(obiettivi, f"{pref}_PCT")
        segno = _segno(p, obiettivi, f"{pref}_PCT")
        riga["Obiettivo"] = _testo_obiettivo(ob, "%") if ob else "—"
        riga["Rispetto all'obiettivo"] = (f"{segno[1]} {fmt.formatta_delta(p - ob[1], None, '%')} · "
                                          f"{PAROLA_ESITO[segno[0]]}" if segno else "—")
        stati.append(segno[0] if segno else "")
        riga.update({"Cash recuperato": _t(valori.get(f"{pref}_CASH"), "€"),
                     "Scaduto di partenza": _t(valori.get(f"{pref}_BASE"), "€")})
        righe.append(riga)
    if righe:
        tab = pd.DataFrame(righe)
        if not any(stati):                       # nessun obiettivo: niente colonne vuote
            tab = tab.drop(columns=["Obiettivo", "Rispetto all'obiettivo"])
            vista = tab
        else:
            colori = [f"color: {COLORE_ESITO[x]}; font-weight: 700" if x else "color: #9AA1B5" for x in stati]
            vista = tab.style.apply(lambda _: colori, subset=["Rispetto all'obiettivo"], axis=0)
        box.dataframe(vista, hide_index=True, width="stretch", column_config={
            "Recovery rate": st.column_config.ProgressColumn("Recovery rate", min_value=0, max_value=1,
                                                             format="percent")})
        if any(stati):
            box.caption(LEGENDA_OBIETTIVI)
    if verifiche.get("recovery_m1"):
        box.warning(f"Da controllare nel file: {verifiche['recovery_m1'][1]}.")
    ui_postit.pannello(box, Chiave("credito", societa, "P_RECOVERY", anno, mese, "Recovery rate"))

    # ---- diffide, sospensioni, piani di rientro
    d = det[(det["anno"] == anno) & (det["mese"] == mese) & (det["foglio"] == ci.F_DIFFIDE)]
    periodo = testi.get("PERIODO_DIFFIDE", "")
    box = _pannello(f"diff_{societa}", "Diffide, sospensioni e piani di rientro", periodo)
    blocchi = [b for b in dict.fromkeys(d["blocco"]) if b != "Periodo"]
    if not blocchi:
        box.caption("Il foglio DIFFIDE E SOSPENSIONI non c'era in questo caricamento.")
    for b in blocchi:
        sel = d[d["blocco"] == b]
        tab, barre = [], []
        for ordine, g in sel.groupby("ordine", sort=True):
            nome = g["nome"].iloc[0]
            riga = {"Voce": nome}
            for r in g.itertuples():
                riga[r.colonna] = _t(r.valore, _unita_diffide(nome, r.colonna))
                if _unita_diffide(nome, r.colonna) == "%" and r.valore is not None and not pd.isna(r.valore):
                    barre.append({"nome": nome, "valore": fmt.pct(r.valore), "quota": r.valore})
            tab.append(riga)
        with box:
            st.markdown(f"<div style='font-weight:600;margin:10px 0 4px'>{escape(b)}</div>",
                        unsafe_allow_html=True)
            c1, c2 = st.columns([3, 2], gap="medium")
            c1.dataframe(pd.DataFrame(tab).fillna(""), hide_index=True, width="stretch")
            if barre:
                c2.markdown(branding.barre(barre), unsafe_allow_html=True)
    ui_postit.pannello(box, Chiave("credito", societa, "P_DIFFIDE", anno, mese,
                                   "Diffide, sospensioni e piani di rientro"))
    _aging(det, anno, mese, societa, "rec")


# =============================================================================
# Agenzie e agenti
# =============================================================================

def tabelle_agenzie(sel: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """(agenzie, agenti, totale) di UN blocco di PERFORMANCE AGENZIE; numeri veri."""
    tot = sel[sel["nome"] == "TOTALE"]
    base = sel[sel["nome"] != "TOTALE"]
    ag = base[base["gruppo"] == ""]
    agt = base[base["gruppo"] != ""]
    pos_ag = sorted(ag["posizione"].unique())
    pos_agt = sorted(agt["posizione"].unique())

    def tab(df, posizioni, etichetta):
        if df.empty:
            return pd.DataFrame()
        nomi = ["Insoluto", "Quota dell'insoluto", "Fatturato", "Insoluto su fatturato"]
        out = []
        for _, g in df.groupby("ordine", sort=True):
            r = {"Agenzia": g["gruppo"].iloc[0] or g["nome"].iloc[0]}
            if etichetta == "Agente":
                r["Agente"] = g["nome"].iloc[0]
            for x in g.itertuples():
                if x.posizione in posizioni:
                    r[nomi[posizioni.index(x.posizione)]] = x.valore
            out.append(r)
        t = pd.DataFrame(out)
        return t.sort_values("Insoluto", ascending=False, na_position="last") if "Insoluto" in t else t

    totale = {}
    for x in tot.itertuples():
        if x.posizione in pos_ag:
            totale[["insoluto", "quota", "fatturato", "pct"][pos_ag.index(x.posizione)]] = x.valore
    return tab(ag, pos_ag, "Agenzia"), tab(agt, pos_agt, "Agente"), totale


def _config_agenzie(df: pd.DataFrame) -> dict:
    mx = float(df["Insoluto su fatturato"].max()) if "Insoluto su fatturato" in df and len(df) else 1.0
    return {"Insoluto": st.column_config.NumberColumn("Insoluto", format="euro"),
            "Fatturato": st.column_config.NumberColumn("Fatturato", format="euro"),
            "Quota dell'insoluto": st.column_config.NumberColumn("Quota dell'insoluto", format="percent"),
            "Insoluto su fatturato": st.column_config.ProgressColumn(
                "Insoluto su fatturato", min_value=0.0, max_value=max(mx, 1e-9), format="percent")}


def pagina_agenzie(societa: str) -> None:
    tema = ui_kpi.TEMA[societa]
    branding.applica_tema(tema)
    slot = st.empty()
    df, det = _pagina_dati(societa)
    if df.empty:
        slot.empty()
        _vuoto(societa, f"Credito · {kc.SOCIETA[societa]} · Agenzie e agenti", tema)
        return
    anno, mese = _scegli_mese(df, f"cr_mese_ag_{societa}")
    _testata(societa, "Agenzie e agenti", df, anno, mese, slot)
    d = det[(det["anno"] == anno) & (det["mese"] == mese) & (det["foglio"] == ci.F_AGENZIE)]
    if d.empty:
        st.markdown(branding.stato_vuoto("Nessun dato per agenzia",
                                         "In questo caricamento il foglio PERFORMANCE AGENZIE non c'era."),
                    unsafe_allow_html=True)
        return
    blocchi = sorted(d["blocco"].unique(), key=lambda b: d[d["blocco"] == b]["posizione"].min())
    scelto = st.segmented_control("Periodo", blocchi, default=blocchi[0], key=f"cr_blocco_{societa}") or blocchi[0]
    agenzie, agenti, totale = tabelle_agenzie(d[d["blocco"] == scelto])
    if totale:
        st.markdown(
            "<div class='mg-chips' style='margin:4px 0 10px'>"
            f"<span class='mg-chip'>Insoluto <b>{escape(_t(totale.get('insoluto'), '€'))}</b></span>"
            f"<span class='mg-chip'>Fatturato <b>{escape(_t(totale.get('fatturato'), '€'))}</b></span>"
            f"<span class='mg-chip'>Insoluto su fatturato <b>{escape(_t(totale.get('pct'), '%'))}</b></span>"
            f"<span class='mg-chip'>Agenzie <b>{len(agenzie)}</b> · agenti <b>{len(agenti)}</b></span></div>",
            unsafe_allow_html=True)
    box = _pannello(f"ag_{societa}", "Agenzie", "Ordinate per insoluto; clicca un'intestazione per riordinare")
    if not agenzie.empty:
        top = agenzie.head(12).copy()
        colore = branding.TEMI[tema]["v"]["blu"]
        graf = (alt.Chart(top).mark_bar(cornerRadiusEnd=4, color=colore, height=14)
                .encode(x=alt.X("Insoluto:Q", title="Insoluto (€)", axis=alt.Axis(format="~s")),
                        y=alt.Y("Agenzia:N", sort="-x", title=None, axis=alt.Axis(labelOverlap=False, labelLimit=260)),
                        tooltip=[alt.Tooltip("Agenzia:N"), alt.Tooltip("Insoluto:Q", format=",.0f"),
                                 alt.Tooltip("Insoluto su fatturato:Q", format=".1%")])
                .properties(height=28 * len(top) + 30))
        box.altair_chart(graf, width="stretch")
        box.dataframe(agenzie, hide_index=True, width="stretch", column_config=_config_agenzie(agenzie))
    ui_postit.pannello(box, Chiave("credito", societa, "P_AGENZIE", anno, mese, "Agenzie"))
    box = _pannello(f"agt_{societa}", "Agenti")
    scelte = ["Tutte le agenzie", *sorted(agenti["Agenzia"].unique())] if not agenti.empty else []
    filtro = box.selectbox("Agenzia", scelte, key=f"cr_filtro_ag_{societa}") if scelte else None
    vista = agenti if not filtro or filtro == scelte[0] else agenti[agenti["Agenzia"] == filtro]
    box.dataframe(vista, hide_index=True, width="stretch", column_config=_config_agenzie(vista), height=420)
    ui_postit.pannello(box, Chiave("credito", societa, "P_AGENTI", anno, mese, "Agenti"))
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        agenzie.to_excel(xw, sheet_name="Agenzie", index=False)
        agenti.to_excel(xw, sheet_name="Agenti", index=False)
    st.download_button("⬇️ Scarica Excel (agenzie e agenti)", buf.getvalue(),
                       file_name=f"credito_agenzie_{societa}_{anno}_{mese:02d}.xlsx", mime=MIME_XLSX,
                       key=f"dl_ag_{societa}")
    if scelto != blocchi[0] and scelto.startswith("Periodo"):
        st.caption("Questo blocco non ha un titolo nel file: aggiungetelo sopra la colonna AGENZIE e il "
                   "portale lo userà al prossimo caricamento.")


# =============================================================================
# Confronto tra società
# =============================================================================

def _sdd_kpi(societa: str) -> tuple[dict, str]:
    """«Clienti con SDD» si legge SEMPRE dal modulo KPI: ({(anno, mese) di
    competenza: valore}, avviso). La competenza del KPI e' il mese di cui parla
    il dato, quindi combacia col mese del report del Credito. Se il modulo KPI
    non risponde si torna al valore del file del Credito, dicendolo."""
    try:
        return kpi_dati.valori_per_competenza(societa, "SDD"), ""
    except Exception as e:  # noqa: BLE001 — il Credito non deve cadere per il KPI
        return {}, (f"📡 {kc.SOCIETA[societa]}: modulo KPI non raggiungibile ({e}). "
                    "«Clienti con SDD» resta quello del file del Credito.")


def _sdd_valore(kpi: dict, anno: int, mese: int, dal_credito):
    """Valore di «Clienti con SDD» per un report del Credito, nell'ordine:
    il mese chiesto nel modulo KPI, poi lo stesso mese nel file del Credito,
    poi l'ultimo mese KPI piu' vecchio disponibile (mai uno piu' recente del
    mese chiesto). Torna (valore, (anno, mese) del dato se e' un mese vecchio)."""
    if (anno, mese) in kpi:
        return kpi[(anno, mese)], None
    if dal_credito is not None:
        return dal_credito, None
    vecchi = [x for x in kpi if x <= (anno, mese)]
    return (kpi[max(vecchi)], max(vecchi)) if vecchi else (None, None)


CSS_CONFRONTO = """<style>
.cr-conf { width:100%; border-collapse:separate; border-spacing:0; background:#fff; border:1px solid var(--mg-line);
  border-radius:18px; overflow:hidden; box-shadow:var(--mg-sh); font-size:14px; }
.cr-conf th, .cr-conf td { padding:12px 16px; border-bottom:1px solid #EEF1F8; text-align:right; vertical-align:middle; }
.cr-conf th:first-child, .cr-conf td:first-child { text-align:left; }
.cr-conf thead th { background:#F7F8FC; font-weight:600; color:var(--mg-mut); font-size:12.5px; }
.cr-conf thead th img { display:block; margin-left:auto; margin-bottom:6px; }
.cr-conf tr:last-child td { border-bottom:0; }
.cr-conf td b, .cr-c b { font-size:18px; font-weight:700; color:var(--mg-ink); }
.cr-conf td small, .cr-c small { display:block; font-size:11.5px; color:var(--mg-mut); }
.cr-conf .nd, .cr-c.nd { color:#9AA1B5; }
.cr-conf .det, .cr-c .det { margin-top:6px; padding-top:6px; border-top:1px dashed var(--mg-line); display:flex;
  flex-direction:column; gap:2px; font-size:12.5px; color:var(--mg-mut); }
.cr-conf .mg-post, .cr-c .mg-post { margin-top:6px; justify-content:flex-end; padding-right:2px; }
.cr-conf .mg-post .mg-pn, .cr-c .mg-post .mg-pn { flex-basis:210px; min-width:130px; }
.cr-conf .det b, .cr-c .det b { font-size:12.5px; margin-left:6px; }
.cr-conf .top, .cr-c .top { display:inline-block; margin-left:8px; font-size:11px; font-weight:700; padding:2px 8px;
  border-radius:999px; background:var(--mg-ok-bg); color:var(--mg-ok); vertical-align:middle; }
/* modalità post-it: la stessa tabella a righe, con il pulsante sotto ogni valore */
.st-key-cr_confp { background:#fff; border:1px solid var(--mg-line); border-radius:18px; overflow:hidden;
  box-shadow:var(--mg-sh); gap:0 !important; font-size:14px; }
[class*="st-key-cr_confp_"] { padding:12px 16px; border-bottom:1px solid #EEF1F8; }
.st-key-cr_confp > div:last-child[class*="st-key-cr_confp_"], .st-key-cr_confp > div:last-child [class*="st-key-cr_confp_"]
  { border-bottom:0; }
.st-key-cr_confp_testa { background:#F7F8FC; font-weight:600; color:var(--mg-mut); font-size:12.5px; }
/* logo sopra, mese del report sotto, allineati a destra (tabella e righe) */
.cr-conf thead th > span:first-child, .st-key-cr_confp_testa .cr-c > span:first-child {
  display:flex !important; width:fit-content; margin-left:auto; }
.cr-c { text-align:right; }
.cr-c.n { text-align:left; color:var(--mg-ink); }
[class*="st-key-cr_confp_"] [data-testid="stElementContainer"]:has([data-testid="stButton"])
  { align-self:flex-end; margin-left:auto; width:auto !important; }
[class*="st-key-cr_confp_"] [data-testid="stVerticalBlock"] { gap:8px; }
</style>"""


def _rate_pdr(valori: dict) -> str:
    """Dettaglio dei piani di rientro nel confronto: da pagare, pagato, rapporto."""
    righe = [(nome, codice) for nome, codice in (("Da pagare", "PDR_DA_PAGARE_EUR"), ("Pagato", "PDR_PAGATO_EUR"),
                                                 ("Pagato su da pagare", "PDR_PAGATO_PCT"))
             if valori.get(codice) is not None]
    return ("<div class='det'>" + "".join(
        f"<span>{escape(nome)} <b>{escape(_t(valori[codice], cc.voce(codice).unita))}</b></span>"
        for nome, codice in righe) + "</div>") if righe else ""


def pagina_confronto(perimetro: list) -> None:
    st.markdown(branding.testata("Credito · Confronto società", "LifeGate Energy · Gazel · Migliora",
                                 "", tema="newatt"), unsafe_allow_html=True)
    if not perimetro:
        st.warning("Il tuo utente non ha società assegnate nel modulo Credito: chiedi all'amministratore.")
        return
    dati, avvisi_sdd, sdd_vecchi = {}, [], {}
    for s in perimetro:
        try:
            df = cd.carica_valori(s)
        except Exception as e:  # noqa: BLE001
            st.error(f"📡 {kc.SOCIETA[s]}: impossibile leggere i dati ({e}).")
            df = pd.DataFrame()
        if not df.empty:
            a, m = cd.mesi(df)[-1]
            valori_s = cd.mappa(df, a, m)[0]
            # «Clienti con SDD» dal modulo KPI, come nella Panoramica: se quel mese
            # li' manca resta il valore del file del Credito.
            sdd, avviso_sdd = _sdd_kpi(s)
            valori_s["SDD_PCT"], sdd_vecchi[s] = _sdd_valore(sdd, a, m, valori_s.get("SDD_PCT"))
            if avviso_sdd:
                avvisi_sdd.append(avviso_sdd)
            try:                # rate dei piani di rientro: dettaglio sotto la percentuale
                valori_s.update(ci.piani_rientro(cd.righe_dettaglio(cd.carica_dettaglio(s), a, m)))
            except Exception:  # noqa: BLE001 — senza dettaglio il confronto resta valido
                pass
            dati[s] = (a, m, valori_s, cd.obiettivi_anno(s, a))
    teste = ["Indicatore"] + [
        ui_kpi._logo_societa(s).replace('margin-bottom:12px', 'margin-bottom:6px')
        + (f"report {escape(cc.mese_lungo(*dati[s][:2]))}" if s in dati else "non caricato") for s in perimetro]
    righe, con_obiettivi = [], False        # (codice, nome, prima cella, [(classe, contenuto) per società])
    for codice, nome, direzione in cc.CONFRONTO:
        voce = cc.voce(codice)
        u = voce.unita
        # sotto il nome la stessa descrizione della Panoramica: l'etichetta del foglio
        descrizione = voce.etichette[0][0] if voce.etichette else ""
        vals = {s: dati[s][2].get(codice) for s in dati}
        presenti = {s: v for s, v in vals.items() if v is not None}
        if codice == "SDD_PCT":   # un valore di un mese piu' vecchio non entra in gara
            presenti = {s: v for s, v in presenti.items() if not sdd_vecchi.get(s)}
        migliore = (max(presenti, key=lambda s: presenti[s] * direzione)
                    if u == "%" and len(presenti) >= 2 else None)
        celle = []
        for s in perimetro:
            if s not in dati:
                celle.append(("nd", "—"))
                continue
            v = vals.get(s)
            rif = (cc.mese_lungo(*sdd_vecchi[s]) if codice == "SDD_PCT" and sdd_vecchi.get(s)
                   else cc.testo_rif(voce.rif, *dati[s][:2]))
            segno = _segno(v, dati[s][3], codice)
            con_obiettivi = con_obiettivi or segno is not None
            # gli stessi post-it della Panoramica della società
            note = branding.postit(ui_postit.voci(Chiave("credito", s, codice, *dati[s][:2])))
            celle.append(("nd", f"—{note}") if v is None else ("",
                         "<b>" + (branding.freccia_obiettivo(*segno) if segno else "")
                         + f"{escape(_t(v, u))}</b>"
                         + ("<span class='top'>migliore</span>" if s == migliore else "")
                         + f"<small>{escape(rif)}"
                         + (f" · obiettivo {escape(_testo_obiettivo(cc.obiettivo_di(dati[s][3], codice), u))}"
                            if segno else "") + "</small>"
                         + (_rate_pdr(dati[s][2]) if codice == "PDR_DEFAULT_PCT" else "") + note))
        verso = "più alto è meglio" if direzione > 0 else "più basso è meglio"
        righe.append((codice, nome, escape(nome) + (f"<small>{escape(descrizione)}</small>" if descrizione else "")
                      + f"<small>{verso}</small>", celle))
    if dati and ui_postit.attiva():
        # modalità post-it: righe di Streamlit, per avere il pulsante sotto ogni valore
        st.markdown(CSS_CONFRONTO, unsafe_allow_html=True)
        pesi = [1.7] + [1] * len(perimetro)
        with st.container(key="cr_confp"):
            with st.container(key="cr_confp_testa"):
                for col, html in zip(st.columns(pesi), teste):
                    col.markdown(f"<div class='cr-c{' n' if html == 'Indicatore' else ''}'>{html}</div>",
                                 unsafe_allow_html=True)
            for codice, nome, prima, celle in righe:
                with st.container(key=f"cr_confp_{codice}"):
                    cols = st.columns(pesi, vertical_alignment="center")
                    cols[0].markdown(f"<div class='cr-c n'>{prima}</div>", unsafe_allow_html=True)
                    for col, s, (classe, html) in zip(cols[1:], perimetro, celle):
                        col.markdown(f"<div class='cr-c {classe}'>{html}</div>", unsafe_allow_html=True)
                        if s in dati:
                            ui_postit.pulsante(Chiave("credito", s, codice, *dati[s][:2], nome), col)
    else:
        st.markdown(
            CSS_CONFRONTO + "<table class='cr-conf'><thead><tr>" + "".join(f"<th>{t}</th>" for t in teste)
            + "</tr></thead><tbody>" + "".join(
                f"<tr><td>{prima}</td>" + "".join(f"<td class='{classe}'>{html}</td>" if classe else f"<td>{html}</td>"
                                                  for classe, html in celle) + "</tr>"
                for _, _, prima, celle in righe) + "</tbody></table>", unsafe_allow_html=True)
    if len(dati) < len(perimetro):
        st.caption("Le società senza report mostrano «—»: il confronto è completo quando ci sono i file "
                   "di tutte, possibilmente dello stesso mese.")
    elif len({dati[s][:2] for s in dati}) > 1:
        st.caption("⚠ Le società hanno report di mesi diversi: guarda il mese sotto ogni logo.")
    st.caption("«migliore» si assegna solo alle percentuali: gli importi dipendono dalla dimensione della società. "
               "«Clienti con SDD» arriva dal modulo KPI; dove lì manca il mese, dal file del Credito; "
               "se manca in entrambi, dall'ultimo mese caricato nel KPI, scritto sotto il valore "
               "(e fuori dalla gara del «migliore»).")
    for avviso in avvisi_sdd:
        st.caption(avviso)
    st.caption(LEGENDA_OBIETTIVI if con_obiettivi else
               "Nessun obiettivo definito per questi KPI: con gli obiettivi (pagina «Obiettivi credito») "
               "accanto a ogni valore compare una freccia verde o rossa.")
    cols = st.columns(len(perimetro))
    for c, s in zip(cols, perimetro):
        dest = registro_moduli.PER_CREDITO.get(s)
        if dest is not None:
            c.page_link(dest.file, label=f"Apri {kc.SOCIETA[s]}", icon=":material/arrow_forward:")


# =============================================================================
# Caricamento
# =============================================================================

@st.cache_data(show_spinner=False, max_entries=4)
def _leggi(contenuto: bytes, nome: str):
    return ci.leggi(contenuto, nome)


def pagina_carica() -> None:
    utente = st.session_state.get("utente_autenticato", "")
    ruolo, perimetro = profilo()
    st.markdown(branding.testata("Carica credito", "Excel mensile «KPI CREDITO»", "", tema="newatt"),
                unsafe_allow_html=True)
    st.markdown(
        "<div class='mg-dom'>Carica l'Excel «KPI CREDITO» del mese di una società. Il portale legge il "
        "foglio <b>DASHBOARD</b> e, in forma aggregata, <b>DIFFIDE E SOSPENSIONI</b>, "
        "<b>PERFORMANCE AGENZIE</b> e i soli <b>totali</b> dell'<b>Aging</b> (clienti attivi e cessati). Nessun dato di cliente "
        "(codici, nomi, codici fiscali, POD) viene salvato; il foglio INSOLUTO SU PORTAFOGLIO non si apre. "
        "Il mese del report è l'ultimo mese chiuso: il file del 02/12 è il report di novembre. Se ricarichi "
        "un mese già presente, dopo una conferma i nuovi dati <b>sostituiscono</b> quelli mostrati; il "
        "caricamento precedente resta nello storico.</div>", unsafe_allow_html=True)
    with st.container(key="panel_file"):
        st.markdown("<div class='mg-panel-title'>Nuovo caricamento</div>", unsafe_allow_html=True)
        file = st.file_uploader("Excel «KPI CREDITO» (.xlsx)", key="cr_file")
    if file is not None:
        try:
            with st.spinner("Leggo il file…"):
                imp = _leggi(file.getvalue(), file.name)
        except ci.ImportCreditoError as e:
            st.error(f"**Il file non può essere caricato.** {e}")
            imp = None
        except Exception as e:  # noqa: BLE001
            st.error("**Errore imprevisto nella lettura del file.** Riprova; se si ripete, manda il file "
                     f"a Daniele. Dettaglio tecnico: {type(e).__name__}: {e}")
            imp = None
        if imp is not None:
            _anteprima(imp, file.name, utente, perimetro)
        if fc.attiva():
            _pannello_invio(file.getvalue(), file.name, utente)
    _storico(ruolo, perimetro, utente)


def _pannello_invio(contenuto: bytes, nome_file: str, utente: str) -> None:
    """Invio TEMPORANEO del file intero a chi sviluppa il portale (vedi
    file_condivisi): compare solo quando l'invio è acceso dal database."""
    peso = f"{len(contenuto) / 1024 / 1024:.1f}".replace(".", ",")
    with st.container(key="panel_invio"):
        st.markdown("<div class='mg-panel-title'>Invia il file a Daniele</div>", unsafe_allow_html=True)
        st.markdown(
            "<div class='mg-dom'>Se il file ha una <b>struttura nuova</b> e il portale non lo legge, puoi "
            "mandarlo così com'è a Daniele, che adatta la lettura. <b>Attenzione:</b> a differenza del "
            "caricamento normale, qui il file viene conservato <b>per intero</b>, compresi gli eventuali "
            "dati dei clienti, finché Daniele non lo scarica; poi viene cancellato. Questa funzione è "
            "temporanea.</div>", unsafe_allow_html=True)
        nota = st.text_input("Nota per Daniele (facoltativa)", key="cr_invio_nota", max_chars=500,
                             placeholder="Es. nuovo tracciato del credito, da dicembre in poi")
        capito = st.checkbox(f"Ho capito: invio «{nome_file}» ({peso} MB) per intero", key="cr_invio_ok")
        if st.button("Invia il file", key="cr_invio_btn", disabled=not capito):
            barra = st.progress(0.0, text="Invio in corso: non chiudere la pagina…")
            try:
                numero = fc.invia(contenuto, nome_file, "credito", utente, nota,
                                  avanzamento=lambda q: barra.progress(min(q, 1.0),
                                                                       text=f"Invio in corso: {q:.0%}"))
            except fc.InvioError as e:
                barra.empty()
                st.warning(str(e))
            except Exception as e:  # noqa: BLE001
                barra.empty()
                st.error("**Invio non riuscito.** Riprova tra poco; se si ripete avvisa Daniele. "
                         f"Dettaglio tecnico: {type(e).__name__}: {e}")
            else:
                barra.empty()
                st.success(f"File inviato (invio n. {numero}, {peso} MB). Daniele lo trova da subito: "
                           "non serve fare altro.")


def _anteprima(imp: ci.CreditoImportato, nome_file: str, utente: str, perimetro: list) -> None:
    with st.container(key="panel_carica"):
        st.markdown("<div class='mg-panel-title'>Controlla prima di salvare</div>", unsafe_allow_html=True)
        societa_ok = [s for s in kc.ORDINE_SOCIETA if s in perimetro]
        if not societa_ok:
            st.error("Il tuo utente non ha società assegnate nel modulo Credito: non puoi caricare dati.")
            return
        c1, c2, c3 = st.columns(3)
        i_soc = societa_ok.index(imp.societa) if imp.societa in societa_ok else 0
        societa = c1.selectbox("Società", societa_ok, index=i_soc, format_func=kc.SOCIETA.get, key="cr_up_soc")
        mese = c2.selectbox("Mese del report", list(range(1, 13)), index=(imp.mese or 1) - 1,
                            format_func=lambda m: cc.MESI_IT[m - 1], key="cr_up_mese")
        anno = int(c3.number_input("Anno", 2024, 2100, value=imp.anno or pd.Timestamp.now().year, step=1,
                                   key="cr_up_anno"))
        if imp.societa and imp.societa not in societa_ok:
            st.error(f"Il titolo dice «{kc.SOCIETA[imp.societa]}», che non è tra le tue società del modulo "
                     "Credito.")
            return
        if imp.societa and societa != imp.societa:
            st.warning(f"Il titolo del foglio dice «{kc.SOCIETA[imp.societa]}» ma hai scelto "
                       f"«{kc.SOCIETA[societa]}»: controlla di non aver preso il file sbagliato.")
        if imp.mese and (anno, mese) != (imp.anno, imp.mese):
            st.warning(f"I dati sono al {imp.data_rif:%d/%m/%Y}: di norma il report è "
                       f"«{cc.mese_lungo(imp.anno, imp.mese)}», hai scelto «{cc.mese_lungo(anno, mese)}».")
        for a in imp.avvisi:
            st.warning(a)
        try:
            gia = cd.in_uso(societa, anno, mese)
        except Exception as e:  # noqa: BLE001
            st.error(f"📡 Impossibile controllare i caricamenti esistenti: {e}")
            return
        righe = []
        for t in cc.TESSERE:
            for etichetta, codice in ((t.nome, t.codice), *t.righe):
                v = cc.voce(codice)
                righe.append({"Famiglia": t.famiglia, "Indicatore": v.etichetta if codice != t.codice else etichetta,
                              "Valore": _t(imp.valori.get(codice), v.unita),
                              "Rif.": cc.testo_rif(v.rif, anno, mese, imp.data_rif, imp.periodo_diffide),
                              "Nota del file": imp.testi.get(codice, "")})
        conta = {f: sum(1 for d in imp.dettaglio if d["foglio"] == f) for f in (ci.F_DIFFIDE, ci.F_AGENZIE, ci.F_AGING)}
        st.caption(f"{imp.n_valori} valori dal DASHBOARD · titolo «{imp.titolo or '—'}» · dati al "
                   f"{imp.data_rif:%d/%m/%Y} · dettaglio: {conta[ci.F_DIFFIDE]} dati di diffide, "
                   f"{conta[ci.F_AGENZIE]} di agenzie e agenti, {conta[ci.F_AGING]} totali dell'Aging"
                   if imp.data_rif else f"{imp.n_valori} valori dal DASHBOARD")
        st.dataframe(pd.DataFrame(righe), hide_index=True, width="stretch", height=420)
        note = st.text_input("Nota (facoltativa)", key="cr_up_note")
        confermato = ui_kpi.conferma_sostituzione(gia, f"{kc.SOCIETA[societa]} · {cc.mese_lungo(anno, mese)}",
                                                  imp.sha256, f"cr_up_sost_{societa}_{anno}_{mese}")
        if st.button("Sostituisci e salva" if gia else "Conferma e salva", type="primary", key="cr_up_salva",
                     disabled=not confermato):
            try:
                cid = cd.salva_caricamento(imp, societa, anno, mese, nome_file, utente, note)
            except Exception as e:  # noqa: BLE001
                st.error(f"**Salvataggio non riuscito**, nessun dato è stato scritto: {e}")
            else:
                st.success(f"Salvato: {kc.SOCIETA[societa]} · {cc.mese_lungo(anno, mese)} (caricamento n. {cid}).")
                dest = registro_moduli.PER_CREDITO.get(societa)
                if dest is not None:
                    st.page_link(dest.file, label=f"Apri la Panoramica di {kc.SOCIETA[societa]}",
                                 icon=":material/arrow_forward:")


def _storico(ruolo: str, perimetro: list, utente: str) -> None:
    with st.container(key="panel_storico_caricamenti"):
        st.markdown("<div class='mg-panel-title'>Caricamenti</div>", unsafe_allow_html=True)
        try:
            reg = cd.carica_caricamenti()
        except Exception as e:  # noqa: BLE001
            st.error(f"📡 Impossibile leggere lo storico dei caricamenti: {e}")
            return
        reg = reg[reg["societa"].isin(perimetro)]
        if reg.empty:
            st.caption("Ancora nessun caricamento.")
            return
        vista = pd.DataFrame({
            "N.": reg["id"], "Società": reg["societa"].map(kc.SOCIETA),
            "Report": [cc.mese_lungo(int(a), int(m)) for a, m in zip(reg["anno"], reg["mese"])],
            "Dati al": pd.to_datetime(reg["data_rif"]).dt.strftime("%d/%m/%Y").fillna(""),
            "File": reg["file_nome"], "Valori": reg["n_valori"], "Caricato da": reg["caricato_da"],
            "Caricato il": pd.to_datetime(reg["caricato_il"], utc=True).dt.tz_convert("Europe/Rome")
                              .dt.strftime("%d/%m/%Y %H:%M"),
            "Stato": ui_kpi.stati_caricamenti(reg), "Note": reg["note"]})
        st.dataframe(vista, hide_index=True, width="stretch")
        st.caption("«in uso» = i dati che il portale mostra per quel mese; «sostituito» = caricamento precedente "
                   "dello stesso mese, conservato.")
        if ruolo != "admin":
            return
        validi = reg[~reg["annullato"]].set_index("id")
        if validi.empty:
            return
        c1, c2, c3 = st.columns([2, 1.2, 1], vertical_alignment="bottom")
        scelto = c1.selectbox("Annulla un caricamento (resta nello storico, non conta più)", list(validi.index),
                              key="cr_annulla_id",
                              format_func=lambda i: f"n. {i} · {kc.SOCIETA[validi.loc[i, 'societa']]} · "
                                                    f"{cc.mese_lungo(int(validi.loc[i, 'anno']), int(validi.loc[i, 'mese']))}")
        conferma = c2.checkbox("Confermo l'annullamento", key="cr_annulla_ok")
        if c3.button("Annulla", key="cr_annulla_btn", disabled=not conferma):
            cd.annulla_caricamento(int(scelto), utente)
            st.success(f"Caricamento n. {scelto} annullato.")
            st.rerun()


# =============================================================================
# Obiettivi
# =============================================================================

def pagina_obiettivi() -> None:
    """Tabella degli obiettivi dei KPI del credito, per società e anno
    (admin e caricatori del modulo). Si scrivono solo le righe cambiate;
    svuotare l'obiettivo spegne la freccia di quel KPI."""
    utente = st.session_state.get("utente_autenticato", "")
    _, perimetro = profilo()
    st.markdown(branding.testata("Obiettivi credito", "Obiettivi dei KPI per società e anno", "",
                                 tema="newatt"), unsafe_allow_html=True)
    st.markdown(
        "<div class='mg-dom'>Per ogni KPI scrivi l'<b>obiettivo</b> e, se vuoi, la <b>soglia di "
        "attenzione</b>. Nelle pagine del Credito accanto al valore compare una freccia: "
        "<b style='color:var(--mg-ok)'>verde</b> se l'obiettivo è raggiunto, "
        "<b style='color:var(--mg-warn-ink)'>gialla</b> tra soglia e obiettivo, "
        "<b style='color:var(--mg-crit)'>rossa</b> fuori obiettivo (senza soglia: mancato obiettivo = "
        "rossa); ▲/▼ dice se il valore sta sopra o sotto l'obiettivo. Il <b>verso</b> dice se è meglio "
        "un valore più alto (recovery rate, puntualità) o più basso (scaduto, KO credito). I valori del "
        "«mese prima» usano lo stesso obiettivo del mese. Svuota l'obiettivo per togliere la freccia."
        "</div>", unsafe_allow_html=True)
    societa_ok = [s for s in kc.ORDINE_SOCIETA if s in perimetro]
    if not societa_ok:
        st.error("Il tuo utente non ha società assegnate nel modulo Credito.")
        return
    with st.container(key="mg_slicer"):
        c1, c2, _ = st.columns([1.4, 1, 3], vertical_alignment="bottom")
        societa = c1.selectbox("Società", societa_ok, format_func=kc.SOCIETA.get, key="cro_societa")
        anno = int(c2.number_input("Anno", 2024, 2100, value=pd.Timestamp.now().year, step=1,
                                   key="cro_anno"))
    try:
        tutti = cd.carica_obiettivi(societa)
    except Exception as e:  # noqa: BLE001
        st.error(f"📡 Impossibile leggere gli obiettivi dal database: {e}")
        if st.button("🔄 Riprova"):
            cd.svuota_cache()
            st.rerun()
        return
    esistenti = cd.obiettivi_anno(societa, anno)
    info = tutti[tutti["anno"] == anno].set_index("codice") if not tutti.empty else pd.DataFrame()
    # ultimo valore caricato, per avere un riferimento mentre si scrive l'obiettivo
    try:
        df = cd.carica_valori(societa)
        ultimo = cd.mappa(df, *cd.mesi(df)[-1])[0] if not df.empty else {}
    except Exception:  # noqa: BLE001
        ultimo = {}

    righe = []
    for famiglia, codice in cc.CON_OBIETTIVO:
        v = cc.voce(codice)
        unita, fattore = ko.unita_inserimento(v.unita)
        d, ob, so = esistenti.get(codice, (cc.direzione(codice), None, None))
        ultima = ""
        if codice in info.index:
            quando = pd.Timestamp(info.loc[codice, "aggiornato_il"])
            quando = quando.tz_convert("Europe/Rome") if quando.tzinfo else quando
            ultima = f"{quando:%d/%m/%Y} · {info.loc[codice, 'aggiornato_da']}"
        righe.append({"codice": codice, "Famiglia": famiglia, "KPI": v.etichetta, "Unità": unita,
                      "Ultimo valore": _t(ultimo.get(codice), v.unita),
                      "Verso": ko.VERSI[d],
                      "Obiettivo": None if ob is None else round(ob * fattore, 6),
                      "Soglia di attenzione": None if so is None else round(so * fattore, 6),
                      "Ultima modifica": ultima})
    tabella = pd.DataFrame(righe).set_index("codice")
    for c in ("Obiettivo", "Soglia di attenzione"):       # float: le celle vuote restano vuote
        tabella[c] = pd.to_numeric(tabella[c], errors="coerce").astype(float)

    with st.container(key="panel_obiettivi_credito"):
        st.markdown(f"<div class='mg-panel-title'>{kc.SOCIETA[societa]} · obiettivi {anno}</div>",
                    unsafe_allow_html=True)
        modificata = st.data_editor(
            tabella, key=f"cro_editor_{societa}_{anno}", num_rows="fixed", hide_index=True,
            width="stretch", height=35 * (len(tabella) + 1) + 3, placeholder="—",
            disabled=["Famiglia", "KPI", "Unità", "Ultimo valore", "Ultima modifica"],
            column_config={
                "Famiglia": st.column_config.TextColumn("Famiglia", width=122),
                "KPI": st.column_config.TextColumn("KPI", width=218),
                "Unità": st.column_config.TextColumn("Unità", width=48),
                "Ultimo valore": st.column_config.TextColumn(
                    "Ultimo valore", width=88, help="Valore dell'ultimo report caricato, come riferimento."),
                "Ultima modifica": st.column_config.TextColumn("Ultima modifica", width=108),
                "Verso": st.column_config.SelectboxColumn(
                    "Verso", options=list(ko.VERSI.values()), required=True, width=142,
                    help="Se per questo KPI è meglio un valore più alto o più basso."),
                "Obiettivo": st.column_config.NumberColumn(
                    "Obiettivo", format="localized", width=92,
                    help="Nell'unità della colonna Unità: % per le percentuali (8 = 8%), k€ per gli importi."),
                "Soglia di attenzione": st.column_config.NumberColumn(
                    "Soglia attenzione", format="localized", width=134,
                    help="Facoltativa. Tra soglia e obiettivo la freccia è gialla, oltre la soglia rossa."),
            })
        nuovi_tabella = []
        for codice, r in modificata.iterrows():
            nuovi_tabella.append({"codice": codice, "nome": r["KPI"], "direzione": ko.PER_VERSO.get(r["Verso"]),
                                  "obiettivo": None if pd.isna(r["Obiettivo"]) else float(r["Obiettivo"]),
                                  "soglia": (None if pd.isna(r["Soglia di attenzione"])
                                             else float(r["Soglia di attenzione"]))})
        errori = ko.valida(nuovi_tabella)
        for err in errori:
            st.error(err)
        nuovi = {}
        for r in nuovi_tabella:
            _, fattore = ko.unita_inserimento(cc.voce(r["codice"]).unita)
            nuovi[r["codice"]] = (r["direzione"],
                                  None if r["obiettivo"] is None else r["obiettivo"] / fattore,
                                  None if r["soglia"] is None else r["soglia"] / fattore)
        # righe salvate per KPI non più a catalogo: restano dove sono, non si toccano
        scrivere, cancellare = ko.calcola_modifiche(
            {k: v for k, v in esistenti.items() if k in cc.CODICI_OBIETTIVO}, nuovi)
        n = len(scrivere) + len(cancellare)
        c_info, c_btn = st.columns([3, 1], vertical_alignment="center")
        c_info.caption(f"{len(esistenti)} KPI con obiettivo per {anno} · "
                       + (f"{n} modifiche da salvare" if n else "nessuna modifica"))
        if c_btn.button("Salva obiettivi", type="primary", key="cro_salva",
                        disabled=bool(errori) or n == 0, width="stretch"):
            try:
                cd.salva_obiettivi(societa, anno, scrivere, cancellare, utente)
            except Exception as e:  # noqa: BLE001
                st.error(f"**Salvataggio non riuscito**, nessun obiettivo è stato modificato: {e}")
            else:
                st.session_state["cro_esito"] = (f"Salvato: {len(scrivere)} obiettivi aggiornati, "
                                                 f"{len(cancellare)} tolti ({kc.SOCIETA[societa]} · {anno}).")
                st.session_state.pop(f"cro_editor_{societa}_{anno}", None)
                st.rerun()
        if "cro_esito" in st.session_state:
            st.success(st.session_state.pop("cro_esito"))
