"""
Post-it sui KPI: lettura e scrittura (tabella kpi_postit, migrazione kpi009).

Un post-it sta su un KPI di una società, in un modulo, per il report di un
mese (Chiave). Lo legge chi vede quel KPI; lo scrive solo chi è abilitato
(kpi_utenti.postit, pagina «Utenti e accessi») e solo per i moduli e le società
che vede. Il permesso si verifica nel database, nella stessa istruzione che
scrive: un'abilitazione tolta vale subito, anche a pagina aperta.

Chi lo ha scritto può toglierlo; gli altri solo se amministratori del modulo.
Togliere non cancella: la riga resta con rimosso_il e rimosso_da.
"""
from __future__ import annotations

from dataclasses import dataclass

import streamlit as st

import db

BASE = "newatt"
MAX_TESTO = 400


class PostitNonPermesso(Exception):
    """L'utente non è (più) abilitato per quel modulo e quella società."""


@dataclass(frozen=True)
class Chiave:
    modulo: str          # "kpi" | "credito"
    societa: str
    codice: str          # codice del catalogo, o P_… per un riquadro senza codice
    anno: int            # mese del report
    mese: int
    nome: str = ""       # come si chiama il KPI nella pagina (non si salva)


# utente attivo, abilitato, con il modulo e la società nel suo profilo
_PERMESSO = ("SELECT 1 FROM public.kpi_utenti u JOIN public.kpi_utenti_moduli m ON m.username = u.username "
             "WHERE lower(u.username) = lower(%s) AND u.attivo AND u.postit AND m.modulo = {modulo} "
             "AND (cardinality(m.societa) = 0 OR {societa} = ANY (m.societa))")


@st.cache_data(ttl=60, show_spinner=False)
def carica(modulo: str, societa: str) -> list[dict]:
    """Post-it presenti (non tolti) di una società in un modulo, dal più vecchio."""
    return db.query_dict(
        "SELECT p.id, p.codice, p.anno, p.mese, p.testo, p.autore, p.creato_il, "
        "coalesce(nullif(u.nome, ''), p.autore) AS nome_autore "
        "FROM public.kpi_postit p LEFT JOIN public.kpi_utenti u ON lower(u.username) = lower(p.autore) "
        "WHERE p.modulo = %s AND p.societa = %s AND p.rimosso_il IS NULL ORDER BY p.creato_il, p.id",
        (modulo, societa), base=BASE)


def di(ch: Chiave) -> list[dict]:
    """Post-it di un KPI. [] se il database non risponde: i KPI si vedono lo stesso."""
    try:
        righe = carica(ch.modulo, ch.societa)
    except Exception:  # noqa: BLE001
        return []
    return [r for r in righe if (r["codice"], r["anno"], r["mese"]) == (ch.codice, ch.anno, ch.mese)]


def pulisci(testo: str) -> str:
    """Testo da salvare; ValueError (in italiano) se vuoto o troppo lungo."""
    t = "\n".join(r.rstrip() for r in (testo or "").strip().splitlines())
    if not t:
        raise ValueError("Scrivi il testo del post-it.")
    if len(t) > MAX_TESTO:
        raise ValueError(f"Il post-it può avere al massimo {MAX_TESTO} caratteri (ora {len(t)}).")
    return t


def aggiungi(ch: Chiave, testo: str, utente: str) -> None:
    testo = pulisci(testo)
    with db.connect(base=BASE) as conn:
        with conn.transaction():
            r = conn.execute(
                "INSERT INTO public.kpi_postit (modulo, societa, codice, anno, mese, testo, autore) "
                "SELECT %s, %s, %s, %s, %s, %s, %s WHERE EXISTS ("
                + _PERMESSO.format(modulo="%s", societa="%s") + ") RETURNING id",
                (ch.modulo, ch.societa, ch.codice, ch.anno, ch.mese, testo, utente,
                 utente, ch.modulo, ch.societa)).fetchone()
    if r is None:
        raise PostitNonPermesso("Non sei abilitato a scrivere post-it qui: chiedi all'amministratore del portale.")
    carica.clear()


def rimuovi(id_: int, utente: str) -> None:
    with db.connect(base=BASE) as conn:
        with conn.transaction():
            r = conn.execute(
                "UPDATE public.kpi_postit p SET rimosso_da = %s, rimosso_il = now() "
                "WHERE p.id = %s AND p.rimosso_il IS NULL AND EXISTS ("
                + _PERMESSO.format(modulo="p.modulo", societa="p.societa")
                + " AND (lower(p.autore) = lower(u.username) OR m.ruolo = 'admin')) RETURNING p.id",
                (utente, id_, utente)).fetchone()
    carica.clear()
    if r is None:
        raise PostitNonPermesso("Post-it non tolto: lo può togliere chi l'ha scritto o un amministratore "
                                "del modulo, se abilitato ai post-it.")
