"""
Post-it sui KPI, in tutte le pagine dei moduli (dati e permessi: postit_dati).

Chi vede un KPI vede i suoi post-it, sotto i valori. Chi è abilitato ha nel
menu laterale l'interruttore «Modalità post-it»: acceso, sotto ogni KPI compare
il pulsante che apre la finestra per aggiungerne o toglierne.

Una pagina nuova: `vm["chiave_postit"] = Chiave(…)` per i riquadri disegnati da
ui_kpi._riquadro; `pannello(box, Chiave(…))` per i pannelli.
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

import auth
import branding
import kpi_catalogo as kc
import postit_dati as pdt
from postit_dati import Chiave

MODO = "postit_modo"
MESI_IT = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto",
           "settembre", "ottobre", "novembre", "dicembre"]


def _utente() -> str:
    return st.session_state.get("utente_autenticato", "")


def interruttore() -> None:
    """Interruttore nel menu laterale, solo per chi è abilitato."""
    if not auth.puo_postit(_utente()):
        return
    with st.sidebar:
        st.toggle("Modalità post-it", key=MODO,
                  help="Accesa: sotto ogni KPI compare il pulsante per aggiungere o togliere un post-it.")


def attiva() -> bool:
    """Pulsanti visibili? Il permesso si rilegge ogni volta, non dalla sessione."""
    return bool(st.session_state.get(MODO)) and auth.puo_postit(_utente())


def firma(p: dict) -> str:
    quando = pd.Timestamp(p["creato_il"])
    quando = quando.tz_convert("Europe/Rome") if quando.tzinfo else quando
    return f"{p['nome_autore']} · {quando:%d/%m/%Y}"


def voci(ch: Chiave) -> list[tuple[str, str]]:
    """[(testo, firma)] per branding.postit."""
    return [(p["testo"], firma(p)) for p in pdt.di(ch)]


def contenuto(ch: Chiave) -> None:
    """Corpo della finestra: post-it presenti, con «Togli», e quello nuovo."""
    utente = _utente()
    st.caption(f"{ch.nome or ch.codice} · {kc.SOCIETA[ch.societa]} · report {MESI_IT[ch.mese - 1]} {ch.anno}")
    admin = auth.ruolo(utente, ch.modulo) == "admin"
    for p in pdt.di(ch):
        c1, c2 = st.columns([4, 1], vertical_alignment="center")
        c1.markdown(branding.postit([(p["testo"], firma(p))]), unsafe_allow_html=True)
        if (admin or p["autore"].lower() == utente.lower()) and c2.button("Togli", key=f"postit_togli_{p['id']}"):
            try:
                pdt.rimuovi(p["id"], utente)
            except Exception as e:  # noqa: BLE001
                st.error(str(e) if isinstance(e, pdt.PostitNonPermesso) else f"Post-it non tolto: {e}")
            else:
                st.rerun()
    testo = st.text_area("Nuovo post-it", max_chars=pdt.MAX_TESTO, key=f"postit_testo_{ch.modulo}_{ch.societa}_{ch.codice}", height=110,
                         placeholder="Scrivi il commento su questo KPI")
    st.caption("Lo legge chiunque veda questo KPI. Non scrivere nomi o dati di clienti.")
    if st.button("Aggiungi post-it", type="primary", key="postit_aggiungi"):
        try:
            pdt.aggiungi(ch, testo, utente)
        except (ValueError, pdt.PostitNonPermesso) as e:
            st.error(str(e))
        except Exception as e:  # noqa: BLE001
            st.error(f"Post-it non salvato: {e}")
        else:
            st.rerun()


@st.dialog("Post-it")
def _finestra(ch: Chiave) -> None:
    contenuto(ch)


def pulsante(ch: Chiave, dove=None, etichetta: str = "Post-it") -> None:
    """Pulsante che apre la finestra, solo in modalità post-it."""
    if attiva() and (st if dove is None else dove).button(etichetta, key=f"postit_{ch.modulo}_{ch.societa}_{ch.codice}",
                                        icon=":material/sticky_note_2:", type="tertiary"):
        _finestra(ch)


def pannello(box, ch: Chiave) -> None:
    """Post-it e pulsante in fondo a un pannello."""
    v = voci(ch)
    if v:
        box.markdown(branding.postit(v), unsafe_allow_html=True)
    pulsante(ch, box)
