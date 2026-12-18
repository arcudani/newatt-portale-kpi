"""
IO del modulo Credito sul database `cte-newatt` (tabelle credito_*, migrazione
kpi007). Ogni Excel caricato è un record in credito_caricamenti con i suoi KPI
(credito_valori) e il dettaglio aggregato (credito_dettaglio); nulla si
sovrascrive, vale l'ultima versione non annullata di ogni società e mese.
Gli obiettivi dei KPI stanno in credito_obiettivi (migrazione kpi008).
I soli totali dell'Aging servono anche al modulo KPI (riquadro «% Insoluto»:
ripartizione dello scaduto per anzianità, ripartizione_scaduto).
Letture con cache di 5 minuti; ogni scrittura la svuota.
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

import credito_catalogo as cc
import credito_import as ci
import db

BASE = "newatt"
COLONNE_VALORI = ["societa", "anno", "mese", "data_rif", "caricamento_id", "caricato_il", "caricato_da",
                  "codice", "valore", "testo"]
COLONNE_DETTAGLIO = ["societa", "anno", "mese", "data_rif", "caricamento_id", *ci.COLONNE]
COLONNE_CARICAMENTI = ["id", "societa", "anno", "mese", "data_rif", "titolo_excel", "file_nome",
                       "n_valori", "caricato_da", "caricato_il", "annullato", "note"]


@st.cache_data(ttl=300, show_spinner=False)
def carica_valori(societa: str) -> pd.DataFrame:
    """KPI correnti (ultima versione di ogni mese) di una società."""
    righe = db.query(
        f"SELECT {', '.join(COLONNE_VALORI)} FROM public.credito_valori_correnti "
        "WHERE societa = %s ORDER BY anno, mese, codice", (societa,), base=BASE)
    df = pd.DataFrame(righe, columns=COLONNE_VALORI)
    df["valore"] = pd.to_numeric(df["valore"], errors="coerce").astype(float)
    for c in ("anno", "mese"):
        df[c] = df[c].astype(int)
    return df


@st.cache_data(ttl=300, show_spinner=False)
def carica_dettaglio(societa: str) -> pd.DataFrame:
    """Dettaglio corrente (diffide, agenzie, totali Aging), tutti i mesi."""
    righe = db.query(
        f"SELECT {', '.join(COLONNE_DETTAGLIO)} FROM public.credito_dettaglio_correnti "
        "WHERE societa = %s ORDER BY anno, mese, foglio, ordine, posizione", (societa,), base=BASE)
    df = pd.DataFrame(righe, columns=COLONNE_DETTAGLIO)
    df["valore"] = pd.to_numeric(df["valore"], errors="coerce").astype(float)
    for c in ("anno", "mese"):
        df[c] = df[c].astype(int)
    return df


@st.cache_data(ttl=300, show_spinner=False)
def carica_caricamenti(societa: str | None = None) -> pd.DataFrame:
    """Registro dei caricamenti (tutte le versioni, anche annullate)."""
    filtro, params = ("WHERE societa = %s", (societa,)) if societa else ("", ())
    righe = db.query(
        f"SELECT {', '.join(COLONNE_CARICAMENTI)} FROM public.credito_caricamenti {filtro} "
        "ORDER BY id DESC", params, base=BASE)
    return pd.DataFrame(righe, columns=COLONNE_CARICAMENTI)


COLONNE_AGING = ["anno", "mese", "data_rif", "blocco", "colonna", "valore"]


@st.cache_data(ttl=300, show_spinner=False)
def carica_aging(societa: str) -> pd.DataFrame:
    """Solo i totali dell'Aging (una riga per blocco, fascia e mese): è quel che
    serve al riquadro «% Insoluto» del modulo KPI, senza agenzie né agenti."""
    righe = db.query(
        f"SELECT {', '.join(COLONNE_AGING)} FROM public.credito_dettaglio_correnti "
        "WHERE societa = %s AND foglio = %s ORDER BY anno, mese, blocco, posizione",
        (societa, ci.F_AGING), base=BASE)
    df = pd.DataFrame(righe, columns=COLONNE_AGING)
    df["valore"] = pd.to_numeric(df["valore"], errors="coerce").astype(float)
    for c in ("anno", "mese"):
        df[c] = df[c].astype(int)
    return df


def scegli_ripartizione(aging: pd.DataFrame, anno: int, mese: int) -> dict | None:
    """Ripartizione dello scaduto TOTALE (clienti attivi + cessati) per anzianità
    per il report KPI (anno, mese): l'Aging del report Credito dello stesso mese
    o, se manca, del mese prima (mai più vecchio: sarebbe un'altra fotografia). Pura.
    -> {"quote": [(fascia, quota)] o None se una fascia è negativa (le quote non
    avrebbero senso), "importi": [(fascia, euro)], "totale": euro, "completo":
    False se ci sono solo i clienti attivi, "anno", "mese", "data_rif", "prima"}
    o None; "prima" = le quote dell'Aging del mese precedente a quello scelto
    ({"quote", "anno", "mese"}) o None, per la variazione di ogni fascia: solo
    tra perimetri uguali (totale con totale, soli attivi con soli attivi)."""
    def _leggi(a, m):
        sel = aging[(aging["anno"] == a) & (aging["mese"] == m)]
        parti = parti_aging(sel)
        importi = cc.importi_scaduto(parti["totale"])
        if importi is None or not any(x for _, x in importi):
            return None
        data = sel.iloc[0]["data_rif"]
        return {"quote": cc.quote_scaduto(parti["totale"]), "importi": importi,
                "totale": sum(x for _, x in importi), "completo": parti["completo"], "anno": a, "mese": m,
                "data_rif": None if pd.isna(data) else pd.Timestamp(data)}

    for a, m in ((anno, mese), cc.sposta(anno, mese, -1)):
        rip = _leggi(a, m)
        if rip:
            prima = _leggi(*cc.sposta(a, m, -1))
            confrontabile = (prima and prima["quote"] and rip["quote"]
                             and prima["completo"] == rip["completo"])
            rip["prima"] = {k: prima[k] for k in ("quote", "anno", "mese")} if confrontabile else None
            return rip
    return None


def ripartizione_scaduto(societa: str, anno: int, mese: int) -> dict | None:
    """scegli_ripartizione sui dati della società; None anche se il database
    non risponde (il riquadro KPI resta com'è, niente errore)."""
    try:
        return scegli_ripartizione(carica_aging(societa), anno, mese)
    except Exception:  # noqa: BLE001
        return None


COLONNE_OBIETTIVI = ["societa", "anno", "codice", "direzione", "obiettivo", "soglia",
                     "aggiornato_da", "aggiornato_il"]


@st.cache_data(ttl=300, show_spinner=False)
def carica_obiettivi(societa: str) -> pd.DataFrame:
    """Obiettivi dei KPI del credito di una società, tutti gli anni."""
    righe = db.query(
        f"SELECT {', '.join(COLONNE_OBIETTIVI)} FROM public.credito_obiettivi WHERE societa = %s "
        "ORDER BY anno, codice", (societa,), base=BASE)
    df = pd.DataFrame(righe, columns=COLONNE_OBIETTIVI)
    for c in ("obiettivo", "soglia"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df


def obiettivi_anno(societa: str, anno: int) -> dict:
    """{codice: (direzione, obiettivo, soglia)} per un anno; {} se la tabella
    non è leggibile (le frecce restano spente, niente errore)."""
    try:
        df = carica_obiettivi(societa)
    except Exception:  # noqa: BLE001
        return {}
    df = df[df["anno"] == anno]
    return {r.codice: (int(r.direzione), float(r.obiettivo),
                       None if pd.isna(r.soglia) else float(r.soglia))
            for r in df.itertuples()}


def salva_obiettivi(societa: str, anno: int, scrivere: list, cancellare: list, utente: str) -> None:
    """Upsert delle righe cambiate e cancellazione di quelle svuotate, in UNA
    transazione (kpi_obiettivi.calcola_modifiche)."""
    with db.connect(base=BASE) as conn:
        with conn.transaction():
            cur = conn.cursor()
            if scrivere:
                cur.executemany(
                    "INSERT INTO public.credito_obiettivi (societa, anno, codice, direzione, obiettivo, "
                    "soglia, aggiornato_da) VALUES (%s, %s, %s, %s, %s, %s, %s) "
                    "ON CONFLICT (societa, anno, codice) DO UPDATE SET direzione = excluded.direzione, "
                    "obiettivo = excluded.obiettivo, soglia = excluded.soglia, "
                    "aggiornato_da = excluded.aggiornato_da, aggiornato_il = now()",
                    [(societa, anno, c, d, ob, so, utente) for c, d, ob, so in scrivere])
            if cancellare:
                cur.execute("DELETE FROM public.credito_obiettivi WHERE societa = %s AND anno = %s "
                            "AND codice = ANY(%s)", (societa, anno, list(cancellare)))
    carica_obiettivi.clear()


def svuota_cache() -> None:
    for f in (carica_valori, carica_dettaglio, carica_caricamenti, carica_obiettivi, carica_aging):
        f.clear()


IN_USO = ["id", "file_nome", "file_sha256", "data_rif", "caricato_da", "caricato_il"]


def in_uso(societa: str, anno: int, mese: int) -> dict | None:
    """Il caricamento che il portale mostra oggi per quel mese (l'ultimo non
    annullato, come le viste *_correnti), None se il mese non è mai stato
    caricato. Letto senza cache: decide la conferma di sostituzione."""
    righe = db.query(
        f"SELECT {', '.join(IN_USO)} FROM public.credito_caricamenti WHERE societa = %s AND anno = %s "
        "AND mese = %s AND NOT annullato ORDER BY id DESC LIMIT 1", (societa, anno, mese), base=BASE)
    return dict(zip(IN_USO, righe[0])) if righe else None


def salva_caricamento(imp: ci.CreditoImportato, societa: str, anno: int, mese: int,
                      file_nome: str, utente: str, note: str = "") -> int:
    """Caricamento + KPI + dettaglio in UNA transazione. Ritorna l'id."""
    with db.connect(base=BASE) as conn:
        with conn.transaction():
            cur = conn.cursor()
            cur.execute(
                "INSERT INTO public.credito_caricamenti (societa, anno, mese, data_rif, titolo_excel, "
                "file_nome, file_sha256, n_valori, caricato_da, note) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
                (societa, anno, mese, imp.data_rif, imp.titolo, file_nome, imp.sha256, imp.n_valori,
                 utente, note))
            cid = cur.fetchone()["id"]
            cur.executemany(
                "INSERT INTO public.credito_valori (caricamento_id, codice, valore, testo) "
                "VALUES (%s, %s, %s, %s)", [(cid, k, v, t) for k, v, t in ci.righe_valori(imp)])
            if imp.dettaglio:
                cur.executemany(
                    f"INSERT INTO public.credito_dettaglio (caricamento_id, {', '.join(ci.COLONNE)}) "
                    f"VALUES (%s, {', '.join(['%s'] * len(ci.COLONNE))})",
                    [(cid, *(r[c] for c in ci.COLONNE)) for r in imp.dettaglio])
    svuota_cache()
    return int(cid)


def annulla_caricamento(caricamento_id: int, utente: str) -> None:
    """Annulla una versione (resta nello storico, non conta più)."""
    with db.connect(base=BASE) as conn:
        with conn.transaction():
            conn.execute(
                "UPDATE public.credito_caricamenti SET annullato = true, "
                "note = trim(note || ' · annullato da ' || %s || ' il ' || to_char(now(), 'DD/MM/YYYY')) "
                "WHERE id = %s", (utente, caricamento_id))
    svuota_cache()


# =============================================================================
# Viste pure sui DataFrame
# =============================================================================

def mesi(df: pd.DataFrame) -> list[tuple[int, int]]:
    return sorted({(int(a), int(m)) for a, m in zip(df["anno"], df["mese"])})


def parti_aging(sel: pd.DataFrame) -> dict:
    """credito_catalogo.parti_aging sulle righe Aging di UN report."""
    return cc.parti_aging([(r.blocco, r.colonna, None if pd.isna(r.valore) else float(r.valore))
                           for r in sel.itertuples()])


def mappa(df: pd.DataFrame, anno: int, mese: int) -> tuple[dict, dict]:
    """(valori {codice: float|None}, testi {codice: str}) di un report."""
    sel = df[(df["anno"] == anno) & (df["mese"] == mese)]
    valori = {r.codice: (None if pd.isna(r.valore) else float(r.valore)) for r in sel.itertuples()}
    testi = {r.codice: r.testo for r in sel.itertuples() if r.testo}
    return valori, testi


def righe_dettaglio(det: pd.DataFrame, anno: int, mese: int) -> list[dict]:
    sel = det[(det["anno"] == anno) & (det["mese"] == mese)]
    out = []
    for r in sel.to_dict("records"):
        r["valore"] = None if pd.isna(r["valore"]) else float(r["valore"])
        out.append(r)
    return out
