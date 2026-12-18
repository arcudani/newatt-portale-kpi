"""
Portale del gruppo NeWatt — shell modulare.

Avvio locale (da dentro app\\):  python -m streamlit run app.py --server.port 8540

La shell fa, una volta sola e nell'ordine: bridge dei segreti,
set_page_config, CSS di base + tema NeWatt, registrazione pagine
(st.navigation) filtrate per modulo, profilo e società dell'utente, gate di login,
run della vista corrente. Le viste sono script-pagina in moduli\\ e NON chiamano
set_page_config / login; le dashboard di società applicano il proprio tema.

⚠️ La danza navigation/login è load-bearing (stessa di Bros_ERP e
Gas_Monitor): st.navigation va chiamata SEMPRE, SUBITO e UNA SOLA volta per
run, così un URL profondo sopravvive al giro di login; dopo l'autenticazione
in-run un singolo st.rerun() ricostruisce la sidebar visibile. Lo username
va risolto PRIMA di costruire la nav (riautenticazione da cookie in una
sessione nuova: authentication_status è True ma utente/ruolo non ancora).
"""
from __future__ import annotations

import streamlit as st

import config
config.bridge_streamlit_secrets()  # st.secrets -> os.environ (PRIMA di db/auth)
import auth
import branding
import registro_moduli
import ui_postit

st.set_page_config(
    page_title="Portale NeWatt",
    page_icon="⚡",
    layout="wide",
)

branding.apply_base(logo=False)
branding.applica_tema("newatt")
branding.enable_altair_theme()

TUTTI_I_MODULI = {"credito": ("admin", None)}       # prima del login: ogni pagina registrata
NOME_MODULO = {"kpi": "Portale KPI", "credito": "Credito"}

if st.query_params.get("invito"):
    # Link personale dell'email di invito: pagina pubblica per scegliere la
    # password, prima (e al posto) del login. La nav resta chiamata una volta.
    import accesso  # noqa: E402
    st.navigation(registro_moduli.build_navigation("admin", gruppo=True, altri=TUTTI_I_MODULI),
                  position="hidden")
    branding.barra_portale("Portale di gruppo")
    accesso.pagina_invito(st.query_params["invito"])
    st.stop()

_gia_autenticato = bool(st.session_state.get("authentication_status"))
if _gia_autenticato:
    _utente = st.session_state.get("utente_autenticato", "")
    if not _utente:
        _raw = (st.session_state.get("username") or st.session_state.get("name") or "").strip()
        _utente = auth._canonical_username(_raw) or _raw
    # sempre dal DB (cache 1'), mai dalla sessione: un accesso tolto vale subito.
    # Nessun profilo = nessuna pagina del modulo, non «lettore».
    _ruolo, _perimetro = auth.ruolo(_utente), auth.perimetro(_utente)
    _gruppo = auth.admin_gruppo(_utente)
    _altri = {"credito": (auth.ruolo(_utente, "credito"), auth.perimetro(_utente, "credito"))}
    # nel menu laterale solo le pagine del modulo in cui si è entrati
    _attivo = st.session_state.get("_modulo_attivo", "kpi")
    pg = st.navigation(registro_moduli.build_navigation(_ruolo, _perimetro, _gruppo, altri=_altri,
                                                        attivo=_attivo), expanded=True)
    _area = registro_moduli.area_di(pg.url_path)
    if _area in NOME_MODULO and _area != _attivo:
        # si è passati a un altro modulo: un solo rerun ricostruisce il menu sulla stessa pagina
        st.session_state["_modulo_attivo"] = _area
        st.rerun()
    _piena = pg.url_path in registro_moduli.URL_PIENE
    branding.barra_portale("Portale di gruppo" if _piena else NOME_MODULO.get(_attivo, "Portale KPI"),
                           menu=not _piena)
    st.session_state["_pagina_piena"] = _piena
else:
    # nav nascosta con TUTTE le pagine: un link profondo sopravvive al login
    pg = st.navigation(registro_moduli.build_navigation("admin", gruppo=True, altri=TUTTI_I_MODULI),
                       position="hidden")
    branding.barra_portale("Portale di gruppo")
    branding.render_login_hero(tema="newatt")

# Gate di login: blocca qui (st.stop) finché non autenticato.
utente_autenticato = auth.require_login()
st.session_state["utente_autenticato"] = utente_autenticato
st.session_state["ruolo"] = auth.ruolo(utente_autenticato)
st.session_state["perimetro"] = auth.perimetro(utente_autenticato)
st.session_state["moduli"] = auth.moduli(utente_autenticato)
st.session_state["admin_gruppo"] = auth.admin_gruppo(utente_autenticato)

if not _gia_autenticato:
    st.rerun()

if not st.session_state.get("_pagina_piena"):
    ui_postit.interruttore()        # «Modalità post-it», solo per chi è abilitato

pg.run()
