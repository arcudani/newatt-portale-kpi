"""
Dati commerciali — solo amministratori, società del proprio perimetro.

I fogli VENDITE e SWITCH OUT dell'Excel mensile (una scheda per foglio),
salvati nel DB con lo stesso caricamento dei KPI. Per ogni foglio: Excel del mese scelto ed Excel con lo
storico di tutti i mesi, in formato lungo per le analisi.
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

import branding
import kpi_catalogo as kc
import kpi_commerciali as kx
import kpi_dati
import registro_moduli
import ui_kpi
import ui_postit
from postit_dati import Chiave

perimetro = st.session_state.get("perimetro") or []

st.markdown(branding.testata("Dati commerciali", "Vendite e switch out per agente", "",
                             tema="newatt"), unsafe_allow_html=True)
st.markdown(
    "<div class='mg-dom'>I fogli <b>Vendite</b> e <b>Switch out</b> della «Dashboard KPI». Si salvano da soli quando carichi "
    "l'Excel del mese da Carica KPI e restano nello storico. Ogni foglio si scarica in Excel.</div>",
    unsafe_allow_html=True)

societa_ok = [s for s in kc.ORDINE_SOCIETA if s in perimetro]
if not societa_ok:
    st.error("Il tuo utente non ha società assegnate.")
    st.stop()

with st.container(key="mg_slicer"):
    c1, c2, _ = st.columns([1.4, 1.4, 2.6], vertical_alignment="bottom")
    societa = c1.selectbox("Società", societa_ok, format_func=kc.SOCIETA.get, key="dc_societa")
    posto_mese = c2.empty()

try:
    tutti = kpi_dati.carica_commerciali(societa)
except Exception as e:  # noqa: BLE001
    st.error(f"📡 Impossibile leggere i dati commerciali dal database: {e}")
    if st.button("🔄 Riprova"):
        kpi_dati.svuota_cache()
        st.rerun()
    st.stop()

if tutti.empty:
    st.markdown(branding.stato_vuoto(
        "Ancora nessun dato commerciale",
        f"Per {kc.SOCIETA[societa]} carica (o ricarica) l'Excel del mese da Carica KPI: i file "
        "caricati prima di questa sezione contengono solo i KPI."), unsafe_allow_html=True)
    st.page_link(registro_moduli.PER_CODICE["UP"].file, label="Vai a Carica KPI",
                 icon=":material/upload_file:")
    st.stop()

mesi = sorted({(int(a), int(m)) for a, m in zip(tutti["anno"], tutti["mese"])}, reverse=True)
anno, mese = posto_mese.selectbox("Mese del report", mesi, key=f"dc_mese_{societa}",
                                  format_func=lambda x: ui_kpi.mese_lungo(*x))
df = tutti[(tutti["anno"] == anno) & (tutti["mese"] == mese)]
quando = pd.Timestamp(df.iloc[0]["caricato_il"])
quando = quando.tz_convert("Europe/Rome") if quando.tzinfo else quando
st.caption(f"Caricamento n. {int(df.iloc[0]['caricamento_id'])} · {quando:%d/%m/%Y %H:%M} · "
           f"{df.iloc[0]['caricato_da']} · mesi nello storico: {len(mesi)}")


def _config(t: pd.DataFrame, blocco: str) -> dict:
    """Formato delle colonne numeriche (quelle di testo sono già formattate)."""
    conf = {}
    for c in t.columns:
        if t[c].dtype != float:
            continue
        u = kx.unita(blocco, "", c)
        conf[c] = st.column_config.NumberColumn(
            c, format={"%": "percent", "€": "euro", "mesi": "%.1f", "n": "localized"}[u])
    return conf


def _mostra(foglio: str, blocco: str) -> None:
    t = kx.tabella(df, foglio, blocco)
    if t.empty:
        return
    st.markdown(f"<div class='mg-panel-title'>{kx.TITOLO_BLOCCO[blocco]}</div>", unsafe_allow_html=True)
    t = kx.per_schermo(t, blocco)
    st.dataframe(t, hide_index=True, width="stretch", column_config=_config(t, blocco),
                 height="content" if len(t) <= 14 else 520)


nome_base = f"{societa}_{anno}-{mese:02d}"
schede = st.tabs(list(kx.FOGLI.values()))
for scheda, (foglio, etichetta) in zip(schede, kx.FOGLI.items()):
    codice = foglio.lower().replace(" ", "_")
    with scheda, st.container(key=f"panel_dc_{codice}"):
        if df[df["foglio"] == foglio].empty:
            st.info(f"Il foglio «{foglio}» non c'è nell'Excel di {ui_kpi.mese_lungo(anno, mese)}.")
        else:
            titolo = f"{kc.SOCIETA[societa]} · {etichetta} · {ui_kpi.mese_lungo(anno, mese)}"
            st.download_button(f"Scarica Excel · {etichetta}", kx.excel_foglio(df, foglio, titolo),
                               file_name=f"{codice}_{nome_base}.xlsx", mime=kx.MIME,
                               icon=":material/download:", key=f"dc_dl_{codice}")
            for blocco in kx.TITOLO_BLOCCO:
                _mostra(foglio, blocco)
            ui_postit.pannello(st, Chiave("kpi", societa, f"P_{codice.upper()}", anno, mese,
                                          f"Dati commerciali · {etichetta}"))
        if not tutti[tutti["foglio"] == foglio].empty:
            st.download_button(f"Scarica lo storico · tutti i mesi ({len(mesi)})",
                               kx.excel_storico(tutti, foglio),
                               file_name=f"storico_{codice}_{societa}.xlsx", mime=kx.MIME,
                               icon=":material/history:", key=f"dc_st_{codice}",
                               help="Una riga per dato, con anno e mese: pronto per pivot e analisi.")
