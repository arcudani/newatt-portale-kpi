"""Pagina iniziale del portale: i moduli come satelliti del logo NeWatt."""
import streamlit as st

import ui_home

ui_home.pagina(st.session_state.get("name") or st.session_state.get("utente_autenticato", ""),
               st.session_state.get("moduli") or [], bool(st.session_state.get("admin_gruppo")))
