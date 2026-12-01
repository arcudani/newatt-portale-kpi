"""
Dati commerciali: i due fogli per agente/agenzia dell'Excel «Dashboard KPI»,
VENDITE e SWITCH OUT.

Funzioni pure. Ogni cella con un dato diventa UNA riga (formato lungo, adatto
alle analisi nel tempo), divisa per blocco:
  riepilogo  etichetta a sinistra, numero accanto (sopra la tabella)
  dettaglio  una riga per agente/agenzia
  totale     la riga TOTALE del foglio, separata: sommando il dettaglio non
             si conta due volte
  mensile    la riga del churn mese per mese (SWITCH OUT)

SOLO questi due fogli: gli altri, compresi quelli con i dati dei clienti
(SWITCH OUT CON CAUS, CRM FORNITURE, PRECONTRATTI…), non si leggono.
"""
from __future__ import annotations

import io
import re
import unicodedata
from typing import Optional

import pandas as pd

FOGLI = {"VENDITE": "Vendite", "SWITCH OUT": "Switch out"}
TITOLO_BLOCCO = {"riepilogo": "Riepilogo", "dettaglio": "Dettaglio",
                 "mensile": "Churn mese per mese"}
COLONNE = ["foglio", "blocco", "ordine", "gruppo", "nome", "posizione", "colonna", "valore", "testo"]
MAX_RIGHE, MAX_COLONNE = 2000, 40
MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _norm(v) -> str:
    s = unicodedata.normalize("NFKD", str(v or "")).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Z0-9%]", "", s.upper())


def _testo(v) -> str:
    return " ".join(str(v).split()) if v is not None else ""


def _num(v) -> Optional[float]:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v else None


def _cella(riga: list, c: int):
    return riga[c] if c < len(riga) else None


def _migliaia(x: float) -> str:
    return f"{x:,.0f}".replace(",", ".")


def unita(blocco: str, nome: str, colonna: str) -> str:
    """"%", "€", "mesi" o "n": come si mostra e si esporta un valore."""
    c, n = _norm(colonna), _norm(nome)
    if blocco == "mensile" or "%" in c or (
            blocco == "riepilogo" and n.startswith("TOTPDPUSCITI")):
        return "%"
    if c in ("FATTURATO", "RESIDUO"):
        return "€"
    return "mesi" if c == "LTV" else "n"


def leggi_foglio(righe: list, foglio: str) -> tuple[list[dict], list[str]]:
    """(righe lunghe, avvisi) di un foglio dato come lista di liste di celle."""
    out: list[dict] = []
    righe = [list(r)[:MAX_COLONNE] for r in righe[:MAX_RIGHE]]
    i_testa = next((i for i, r in enumerate(righe)
                    if _norm(_cella(r, 0)) in ("AGENTI", "AGENZIA")), None)
    if i_testa is None:
        return [], [f"Foglio «{foglio}»: non trovo l'intestazione AGENTI/AGENZIA, non lo salvo."]

    def metti(blocco, ordine, gruppo, nome, pos, colonna, v) -> None:
        numero = _num(v)
        testo = "" if numero is not None else _testo(v)
        if numero is None and not testo:
            return
        out.append({"foglio": foglio, "blocco": blocco, "ordine": ordine, "gruppo": gruppo,
                    "nome": nome, "posizione": pos, "colonna": colonna, "valore": numero,
                    "testo": testo})

    # --- sopra la tabella: etichetta + numero accanto
    for i, r in enumerate(righe[:i_testa]):
        nome, b = _testo(_cella(r, 0)), _cella(r, 1)
        if nome and (_num(b) is not None or str(b or "").startswith("#")):
            metti("riepilogo", i, "", nome, 1, "Valore", b)

    # --- tabella per agente: fino alla riga TOTALE
    testa = righe[i_testa]
    due_nomi = _norm(_cella(testa, 1)) in ("AGENTI", "AGENTE")      # AGENZIA + AGENTI
    prima = 2 if due_nomi else 1
    colonne = {c: _testo(v) for c, v in enumerate(testa) if c >= prima and _testo(v)}
    i_tot = None
    for i in range(i_testa + 1, len(righe)):
        r = righe[i]
        a = _testo(_cella(r, 0))
        b = _testo(_cella(r, 1)) if due_nomi else ""
        if _norm(a) == "TOTALE":
            i_tot = i
            for c, t in colonne.items():
                metti("totale", i, "", "TOTALE", c, t, _cella(r, c))
            break
        nome = b or a
        if not nome:                                   # riga di formule senza agente
            continue
        for c, t in colonne.items():
            metti("dettaglio", i, a if due_nomi else "", nome, c, t, _cella(r, c))

    avvisi = []
    if i_tot is None:
        # senza TOTALE resta da leggere solo la riga dei mesi, se c'è
        avvisi.append(f"Foglio «{foglio}»: manca la riga TOTALE.")
    inizio = i_tot if i_tot is not None else i_testa
    for i in range(inizio + 1, len(righe) - 1):        # riga con i mesi, sotto i valori
        mesi = {c: _testo(v) for c, v in enumerate(righe[i])
                if c >= 1 and isinstance(v, str) and v.strip() and not v.startswith("#")}
        if _testo(_cella(righe[i], 0)) or len(mesi) < 2:
            continue
        for c, t in mesi.items():
            metti("mensile", i + 1, "", _testo(_cella(righe[i + 1], 0)) or "Valore", c, t,
                  _cella(righe[i + 1], c))
        break
    if i_tot is not None:
        for c, t in colonne.items():                   # quadratura dettaglio / TOTALE
            if unita("dettaglio", "", t) in ("%", "mesi"):
                continue
            tot = next((x["valore"] for x in out
                        if x["blocco"] == "totale" and x["posizione"] == c), None)
            somma = sum(x["valore"] for x in out if x["blocco"] == "dettaglio"
                        and x["posizione"] == c and x["valore"] is not None)
            if tot is not None and abs(somma - tot) > 1:
                avvisi.append(f"Foglio «{foglio}», colonna {t}: la somma delle righe è "
                              f"{_migliaia(somma)} ma il TOTALE dice {_migliaia(tot)}.")
    return out, avvisi


def leggi(wb) -> tuple[list[dict], list[str]]:
    """Righe e avvisi dei due fogli di un workbook openpyxl già aperto.
    Non solleva mai: un foglio illeggibile non blocca i KPI."""
    nomi = {_norm(n): n for n in wb.sheetnames}
    tutte, avvisi = [], []
    for foglio in FOGLI:
        vero = nomi.get(_norm(foglio))
        if vero is None:
            avvisi.append(f"Dati commerciali: manca il foglio «{foglio}».")
            continue
        try:
            righe, av = leggi_foglio([list(r) for r in wb[vero].iter_rows(values_only=True)], foglio)
        except Exception as e:  # noqa: BLE001
            righe, av = [], [f"Foglio «{foglio}» non leggibile ({type(e).__name__}): non lo salvo."]
        tutte += righe
        avvisi += av
    return tutte, avvisi


def tabella(df: pd.DataFrame, foglio: str, blocco: str) -> pd.DataFrame:
    """Un blocco come nel foglio (righe × colonne); il dettaglio porta in
    fondo la riga TOTALE. Gli errori di formula (#DIV/0!) restano testo."""
    blocchi = ["dettaglio", "totale"] if blocco == "dettaglio" else [blocco]
    d = df[(df["foglio"] == foglio) & df["blocco"].isin(blocchi)]
    if d.empty:
        return pd.DataFrame()
    colonne = d.sort_values("posizione")["colonna"].drop_duplicates().tolist()
    con_gruppo = bool((d["gruppo"] != "").any())
    etichetta = "Agente / agenzia" if blocco == "dettaglio" else "Voce"
    righe = []
    for _, r in d.sort_values(["ordine", "posizione"]).groupby("ordine", sort=True):
        x = {"Agenzia": r["gruppo"].iloc[0]} if con_gruppo else {}
        x[etichetta] = r["nome"].iloc[0]
        for c, v, t in zip(r["colonna"], r["valore"], r["testo"]):
            x[c] = t if v is None or pd.isna(v) else float(v)
        righe.append(x)
    return pd.DataFrame(righe, columns=(["Agenzia"] if con_gruppo else []) + [etichetta] + colonne)


def _a_video(v, u: str) -> str:
    if isinstance(v, str):
        return v
    if v is None or pd.isna(v):
        return ""
    if u == "%":
        return f"{v * 100:.1f}%".replace(".", ",")
    testo = f"{v:,.{ {'€': 2, 'mesi': 1}.get(u, 0)}f}"
    return testo.replace(",", "§").replace(".", ",").replace("§", ".") + (" €" if u == "€" else "")


def per_schermo(t: pd.DataFrame, blocco: str) -> pd.DataFrame:
    """Le colonne che mescolano numeri e testo (#DIV/0!) e il riepilogo, che ha
    un'unità per riga, diventano testo; le altre restano numeri ordinabili."""
    t = t.copy()
    nomi = t["Voce"] if "Voce" in t else t["Agente / agenzia"]
    for c in t.columns:
        if c in ("Agenzia", "Agente / agenzia", "Voce"):
            continue
        misto = any(isinstance(v, str) for v in t[c])
        if blocco == "riepilogo" or misto:
            t[c] = [_a_video(v, unita(blocco, n, c)) for v, n in zip(t[c], nomi)]
        else:
            t[c] = pd.to_numeric(t[c], errors="coerce").astype(float)
    return t


# =============================================================================
# Excel
# =============================================================================

_FORMATO = {"%": "0.0%", "€": '#,##0.00 "€"', "mesi": "0.0", "n": "#,##0"}


def _scrivi(ws, r: int, c: int, v, formato: str = "", grassetto: bool = False) -> None:
    from openpyxl.styles import Font
    cella = ws.cell(r, c)
    if isinstance(v, str):
        cella.value = v
        cella.data_type = "s"          # un nome che inizia con «=» resta testo, mai formula
    elif v is not None and v == v:
        cella.value = v
        cella.number_format = formato or "General"
    if grassetto:
        cella.font = Font(bold=True)


def _bytes(wb, ws) -> bytes:
    from openpyxl.utils import get_column_letter
    for i, col in enumerate(ws.iter_cols(min_row=2), start=1):
        largo = max((len(str(x.value)) for x in col if x.value is not None), default=0)
        ws.column_dimensions[get_column_letter(i)].width = min(46, max(10, 2 + largo))
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def excel_foglio(df: pd.DataFrame, foglio: str, titolo: str) -> bytes:
    """Excel di UN foglio e UN mese, blocco per blocco; numeri veri."""
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = foglio[:31]
    _scrivi(ws, 1, 1, titolo, grassetto=True)
    r = 3
    for blocco in TITOLO_BLOCCO:
        t = tabella(df, foglio, blocco)
        if t.empty:
            continue
        _scrivi(ws, r, 1, TITOLO_BLOCCO[blocco], grassetto=True)
        for c, nome in enumerate(t.columns, start=1):
            _scrivi(ws, r + 1, c, nome, grassetto=True)
        n_nomi = 2 if t.columns[0] == "Agenzia" else 1
        for i, riga in enumerate(t.itertuples(index=False), start=r + 2):
            nome = str(riga[n_nomi - 1])
            for c, v in enumerate(riga, start=1):
                _scrivi(ws, i, c, v, _FORMATO[unita(blocco, nome, t.columns[c - 1])],
                        blocco == "dettaglio" and nome == "TOTALE")
        r += len(t) + 4
    return _bytes(wb, ws)


def excel_storico(df: pd.DataFrame, foglio: str) -> bytes:
    """Excel di UN foglio con TUTTI i mesi salvati, in formato lungo (una riga
    per dato): pronto per pivot e analisi."""
    import openpyxl
    d = df[df["foglio"] == foglio].sort_values(["anno", "mese", "ordine", "posizione"])
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = ("Storico " + foglio)[:31]
    for c, t in enumerate(("Anno", "Mese", "Blocco", "Agenzia", "Nome", "Misura", "Valore", "Testo"), start=1):
        _scrivi(ws, 1, c, t, grassetto=True)
    for i, x in enumerate(d.itertuples(), start=2):
        for c, y in enumerate((int(x.anno), int(x.mese), x.blocco, x.gruppo, x.nome, x.colonna), start=1):
            _scrivi(ws, i, c, y)
        _scrivi(ws, i, 7, None if pd.isna(x.valore) else float(x.valore),
                _FORMATO[unita(x.blocco, x.nome, x.colonna)])
        _scrivi(ws, i, 8, x.testo or None)
    ws.freeze_panes = "A2"
    return _bytes(wb, ws)
