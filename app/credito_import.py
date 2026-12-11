"""
Lettura dell'Excel mensile «KPI CREDITO» (funzioni pure, nessun DB).

Si leggono SOLO:
  * DASHBOARD                — i KPI (credito_catalogo.VOCI), ovunque stiano
                               nel foglio: si cercano per etichetta;
  * DIFFIDE E SOSPENSIONI    — il percorso del recupero, tutto aggregato;
  * PERFORMANCE AGENZIE      — insoluto e fatturato per agenzia e agente;
  * Aging <data>             — SOLO i totali per fascia e il numero di clienti:
                               codici e nomi dei clienti non escono mai da qui.
INSOLUTO SU PORTAFOGLIO e ogni altro foglio non si aprono nemmeno: il file è
letto in streaming (kpi_import._apri), dei fogli non richiesti non si legge una cella.

verifiche() confronta i KPI copiati a mano nel DASHBOARD con il foglio da cui
vengono: serve al caricamento (avvisi) e ai riquadri («✓ quadra con…»).
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Optional

import credito_catalogo as cc
import kpi_import as ki

COLONNE = ["foglio", "blocco", "ordine", "gruppo", "nome", "posizione", "colonna", "valore", "testo"]
F_DIFFIDE, F_AGENZIE, F_AGING = "DIFFIDE E SOSPENSIONI", "PERFORMANCE AGENZIE", "AGING"
RIGHE_SOTTO = 4
MAX_RIGHE = 200_000           # righe lette al massimo in un foglio (l'Aging scorre una riga alla volta)
MAX_RIGHE_GRIGLIA = 5_000     # fogli tenuti in memoria come griglia: DASHBOARD, diffide, agenzie
MAX_COLONNE = 200
NOTA_SOLLECITI = "NOTA_SOLLECITI"      # codice-nota salvato con i valori (etichette doppie)


class ImportCreditoError(Exception):
    """Errore bloccante, con un messaggio da mostrare a chi carica il file."""


@dataclass
class CreditoImportato:
    societa: Optional[str]
    titolo: str
    data_rif: Optional[date]
    anno: Optional[int]                     # mese del report proposto (M-1 della data)
    mese: Optional[int]
    valori: dict                            # codice -> float | None
    dettaglio: list = field(default_factory=list)   # righe COLONNE
    avvisi: list = field(default_factory=list)
    mancanti: list = field(default_factory=list)
    testi: dict = field(default_factory=dict)       # codice -> testo (note)
    periodo_diffide: str = ""
    sha256: str = ""

    @property
    def n_valori(self) -> int:
        return sum(1 for v in self.valori.values() if v is not None)


def _num(v) -> Optional[float]:
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v) if v == v else None
    return None


def _testo(v) -> str:
    if v is None or isinstance(v, (int, float, datetime, date)):
        return ""
    return " ".join(str(v).replace("�", "–").split())


def _cella(g: list, r: int, c: int):
    return g[r][c] if 0 <= r < len(g) and 0 <= c < len(g[r]) else None


def _foglio(wb, *prefissi: str):
    for n in wb.sheetnames:
        if any(cc.norm(n).startswith(cc.norm(p)) for p in prefissi):
            return n
    return None


def _griglia(ws) -> tuple[list, bool]:
    """(righe, tagliato): il foglio come griglia, al massimo MAX_RIGHE_GRIGLIA
    righe per MAX_COLONNE colonne. tagliato = sotto il limite c'erano altri
    dati (le righe vuote in coda non contano)."""
    righe = []
    for r, riga in enumerate(ws.iter_rows(values_only=True)):
        if r >= MAX_RIGHE:
            break
        if r < MAX_RIGHE_GRIGLIA:
            righe.append(list(riga[:MAX_COLONNE]))
        elif any(v not in (None, "") for v in riga):
            return righe, True
    return righe, False


def _avviso_taglio(foglio: str) -> str:
    return (f"Il foglio «{foglio}» ha più di {MAX_RIGHE_GRIGLIA:,} righe: ho letto solo le prime. "
            "Controlla che sia il foglio giusto.").replace(",", ".")


# =============================================================================
# DASHBOARD
# =============================================================================

def _indice(g: list) -> dict:
    """etichetta normalizzata -> [(riga, colonna)] in ordine di colonna e riga."""
    idx: dict = {}
    for r, riga in enumerate(g):
        for c, v in enumerate(riga):
            t = cc.norm(_testo(v))
            if t:
                idx.setdefault(t, []).append((r, c))
    for k in idx:
        idx[k].sort(key=lambda rc: (rc[1], rc[0]))
    return idx


def _etichette_note() -> set:
    return {cc.norm(e) for v in cc.VOCI for e, _ in v.etichette}


def _valore(g: list, r: int, c: int, etichette: set) -> tuple[Optional[float], Optional[float]]:
    """(valore, importo accanto) di un'etichetta in (r, c)."""
    destra = _num(_cella(g, r, c + 1))
    if destra is not None:
        return destra, None
    for rr in range(r + 1, r + 1 + RIGHE_SOTTO):
        v = _cella(g, rr, c)
        n = _num(v)
        if n is not None:
            return n, _num(_cella(g, rr, c + 1))
        if cc.norm(_testo(v)) in etichette:      # etichetta successiva: valore mancante
            break
    return None, None


def _base(g: list, r: int, c: int) -> Optional[float]:
    obiettivo = cc.norm(cc._RR)
    for rr in range(r + 1, r + 6):
        if cc.norm(_testo(_cella(g, rr, c))) == obiettivo:
            return _num(_cella(g, rr, c + 1))
    return None


def _posizione(idx: dict, v: cc.Voce) -> tuple[Optional[tuple], int]:
    for etichetta, occ in v.etichette:
        e = cc.norm(etichetta)
        if v.prefisso:
            pos = sorted((rc for k, lista in idx.items() if k.startswith(e) for rc in lista),
                         key=lambda rc: (rc[1], rc[0]))
        else:
            pos = idx.get(e, [])
        if len(pos) >= occ:
            return pos[occ - 1], occ
    return None, 0


def leggi_dashboard(g: list) -> tuple[dict, dict, list, list]:
    """(valori, testi, mancanti, avvisi) dal foglio DASHBOARD come griglia."""
    idx, note = _indice(g), _etichette_note()
    valori: dict = {}
    testi: dict = {}
    mancanti, avvisi = [], []
    for v in cc.VOCI:
        pos, occ = _posizione(idx, v)
        if pos is None:
            mancanti.append(v.codice)
            valori[v.codice] = None
            continue
        valore, importo = _valore(g, *pos, note)
        valori[v.codice] = valore
        if v.importo:
            valori[v.importo] = importo
        if v.base:
            valori[v.base] = _base(g, *pos)
        if occ > 1:
            msg = (f"Nel DASHBOARD l'etichetta «{v.etichette[-1][0]}» compare due volte: la seconda "
                   f"è letta come «{v.etichetta}». Se non è così, correggi l'etichetta nel file.")
            avvisi.append(msg)
            testi[NOTA_SOLLECITI] = "Etichette doppie nel file: la seconda riga è letta come «contando gli SDD»."
    for k, lista in idx.items():                       # una riga per anno
        m = cc.RE_SCADUTO_ANNO.match(k)
        if m:
            valore, importo = _valore(g, *lista[0], note)
            valori[f"SCADUTO_{m.group(1)}_PCT"] = valore
            valori[f"SCADUTO_{m.group(1)}_EUR"] = importo
    return valori, testi, mancanti, avvisi


# =============================================================================
# Fogli di dettaglio
# =============================================================================

def _riga(foglio, blocco, ordine, gruppo, nome, pos, colonna, valore=None, testo="") -> dict:
    return {"foglio": foglio, "blocco": blocco, "ordine": int(ordine), "gruppo": gruppo, "nome": nome,
            "posizione": int(pos), "colonna": colonna, "valore": valore, "testo": testo}


def leggi_diffide(g: list) -> tuple[list, str]:
    """Righe del foglio DIFFIDE E SOSPENSIONI e periodo di riferimento."""
    out, periodo = [], ""
    colonne = {1: "Valore", 2: "Numero", 3: "Percentuale"}
    blocco = "Diffide"
    for r, riga in enumerate(g):
        a = _testo(_cella(g, r, 0))
        if not a:
            continue
        resto = [_cella(g, r, c) for c in range(1, len(riga))]
        numeri = [(c, _num(v)) for c, v in enumerate(resto, start=1) if _num(v) is not None]
        if cc.norm(a).startswith("PERIODO"):
            periodo = a
            out.append(_riga(F_DIFFIDE, "Periodo", r, "", a, 1, "Periodo", None, a))
            continue
        if not numeri:
            intest = {c: _testo(v) for c, v in enumerate(resto, start=1) if _testo(v)}
            if intest:
                colonne = intest
            blocco = a
            continue
        for c, n in numeri:
            out.append(_riga(F_DIFFIDE, blocco, r, "", a, c, colonne.get(c, f"Colonna {c + 1}"), n))
    return out, periodo


def leggi_agenzie(g: list) -> tuple[list, list]:
    """Agenzie e agenti dei blocchi affiancati di PERFORMANCE AGENZIE."""
    out, avvisi = [], []
    testa = next((r for r, riga in enumerate(g) if any(cc.norm(_testo(v)) == "AGENZIE" for v in riga)), None)
    if testa is None:
        return [], ["Foglio PERFORMANCE AGENZIE: non trovo l'intestazione AGENZIE, non lo salvo."]
    inizi = [c for c, v in enumerate(g[testa]) if cc.norm(_testo(v)) == "AGENZIE"]
    for i, s in enumerate(inizi, start=1):
        titolo = next((_testo(_cella(g, r, s)) for r in range(testa - 1, -1, -1)
                       if _testo(_cella(g, r, s)) and r > 0 and i > 1), "")
        blocco = cc.nome_blocco_agenzie(i, titolo.capitalize() if titolo else "")
        nomi = {c: _testo(_cella(g, testa, c)) for c in range(s, s + 10)}
        visti, totale = set(), False
        for r in range(testa + 1, len(g)):
            ag = _testo(_cella(g, r, s))
            if not ag:
                continue
            if cc.norm(ag) == "TOTALE":
                totale = True
                for c in [*range(s + 1, s + 5), *range(s + 6, s + 10)]:
                    n = _num(_cella(g, r, c))
                    if n is not None:
                        out.append(_riga(F_AGENZIE, blocco, r, "", "TOTALE", c, nomi[c], n))
                break
            if ag not in visti:
                visti.add(ag)
                for c in range(s + 1, s + 5):
                    out.append(_riga(F_AGENZIE, blocco, r, "", ag, c, nomi[c], _num(_cella(g, r, c))))
            agente = _testo(_cella(g, r, s + 5))
            if agente:
                for c in range(s + 6, s + 10):
                    out.append(_riga(F_AGENZIE, blocco, r, ag, agente, c, nomi[c], _num(_cella(g, r, c))))
        if not totale:
            avvisi.append(f"Foglio PERFORMANCE AGENZIE, blocco «{blocco}»: manca la riga TOTALE.")
    return out, avvisi


def _colonna_aging(intestazione: str) -> bool:
    n = cc.norm(intestazione)
    return (n == "SCADUTOATTUALE" or n in dict(cc.FASCE_AGING) or n.startswith("SCADUTODAPIUDI60")
            or n.startswith("SCADUTODAPIDI60"))


def leggi_aging(righe) -> tuple[list, list]:
    """SOLO totali per fascia e conteggi dal foglio Aging (per cliente).
    `righe` = iterabile di tuple di valori; nessun valore di riga viene
    conservato: si sommano le colonne numeriche e si contano i clienti."""
    out, avvisi = [], []
    sopra: list = []
    testa, somme, clienti, piani, col_piano = None, {}, 0, 0, None
    for r, riga in enumerate(righe):
        if r > MAX_RIGHE:
            avvisi.append(f"Foglio Aging: più di {MAX_RIGHE:,} righe, ho sommato solo le prime: i totali "
                          "per fascia sono incompleti.".replace(",", "."))
            break
        riga = list(riga)
        if testa is None:
            if any(cc.norm(_testo(v)) == "SCADUTOATTUALE" for v in riga):
                testa = {c: _testo(v) for c, v in enumerate(riga) if _testo(v)}
                somme = {c: 0.0 for c, t in testa.items() if _colonna_aging(t)}
                col_piano = next((c for c, t in testa.items() if cc.norm(t) == "PIANODIRIENTRO"), None)
                r_testa = r
            else:
                sopra.append(riga)
            continue
        if not any(v not in (None, "") for v in riga[:2]):
            continue
        clienti += 1
        for c in somme:
            n = _num(riga[c] if c < len(riga) else None)
            if n is not None:
                somme[c] += n
        if col_piano is not None and col_piano < len(riga):
            p = riga[col_piano]
            piani += bool(p) and not (_num(p) == 0)
    if testa is None:
        return [], ["Foglio Aging: non trovo l'intestazione «Scaduto Attuale», non lo salvo."]
    tot = next((rg for rg in sopra if any(cc.norm(_testo(v)) == "TOTALI" for v in rg)), None)
    for c, s in somme.items():
        out.append(_riga(F_AGING, "totali", r_testa, "", "Totale", c, testa[c], round(s, 2)))
        n = _num(tot[c]) if tot and c < len(tot) else None
        if n is not None and abs(n - s) > 1:
            avvisi.append(f"Foglio Aging, colonna «{testa[c]}»: la riga TOTALI dice "
                          f"{n:,.0f} ma la somma delle righe è {s:,.0f}.".replace(",", "."))
    out.append(_riga(F_AGING, "totali", r_testa, "", "Totale", 0, "Clienti con scaduto", float(clienti)))
    if col_piano is not None:
        out.append(_riga(F_AGING, "totali", r_testa, "", "Totale", 1, "Clienti con piano di rientro",
                         float(piani)))
    return out, avvisi


# =============================================================================
# Controlli di quadratura (anche sui dati già salvati)
# =============================================================================

def _cerca(dettaglio: list, foglio: str, nome_inizia: str, colonna_inizia: str,
           blocco_indice: Optional[int] = None) -> Optional[float]:
    righe = [d for d in dettaglio if d["foglio"] == foglio
             and cc.norm(d["nome"]).startswith(cc.norm(nome_inizia))
             and cc.norm(d["colonna"]).startswith(cc.norm(colonna_inizia)) and d["valore"] is not None]
    if blocco_indice is not None:
        blocchi = sorted({d["blocco"] for d in dettaglio if d["foglio"] == foglio},
                         key=lambda b: min(x["posizione"] for x in dettaglio
                                           if x["foglio"] == foglio and x["blocco"] == b))
        if len(blocchi) < blocco_indice:
            return None
        righe = [d for d in righe if d["blocco"] == blocchi[blocco_indice - 1]]
    return float(righe[0]["valore"]) if righe else None


def _eur(x: float) -> str:
    return f"{x:,.0f} €".replace(",", ".")


def _pct(x: float) -> str:
    return f"{x * 100:.1f}%".replace(".", ",")


def verifiche(valori: dict, dettaglio: list, testi: Optional[dict] = None) -> dict:
    """{chiave: (esito, testo)}: esito "ok" (quadra) o "ko" (da controllare).
    Le chiavi senza dati per il confronto non compaiono."""
    out: dict = {}

    def confronta(chiave, a, b, tol, fmt, fonte):
        if a is None or b is None:
            return
        out[chiave] = (("ok", f"quadra con {fonte}") if abs(a - b) <= tol else
                       ("ko", f"non quadra con {fonte}: {fmt(a)} contro {fmt(b)}"))

    confronta("cash_risk", valori.get("CASH_RISK_60"),
              _cerca(dettaglio, F_AGING, "Totale", "Scaduto da pi"), 1, _eur, "l'Aging")
    tot_agenzie = _cerca(dettaglio, F_AGENZIE, "TOTALE", "INSOLUTO PER AGENZIA", 1)
    confronta("scaduto", valori.get("SCADUTO_EUR"), tot_agenzie, 1, _eur, "le agenzie")
    anni = [v for k, v in valori.items() if re.fullmatch(r"SCADUTO_20\d\d_EUR", k) and v is not None]
    if anni and valori.get("SCADUTO_EUR") is not None and abs(sum(anni) - valori["SCADUTO_EUR"]) > 1:
        out["scaduto"] = ("ko", f"la somma per anno ({_eur(sum(anni))}) non è lo scaduto totale "
                                f"({_eur(valori['SCADUTO_EUR'])})")
    confronta("diffide", valori.get("MESSA_MORA_PCT"),
              _cerca(dettaglio, F_DIFFIDE, "Recuperato entro 15", "Percentuale"), 0.0005, _pct,
              "Diffide e sospensioni")
    if out.get("diffide", ("ok",))[0] == "ok":
        confronta("diffide", valori.get("SOSPENSIONE_PAG_PCT"),
                  _cerca(dettaglio, F_DIFFIDE, "Pagato dopo la sospensione", "Percentuale"), 0.0005, _pct,
                  "Diffide e sospensioni")
    r, c = valori.get("RIMBORSI_PCT"), valori.get("CESSAZIONI_PCT")
    if r is not None and c is not None and r != 0 and abs(r - c) < 1e-12:
        out["eventi"] = ("ko", "rimborsi e cessazioni hanno lo stesso identico valore: controlla il file")
    if (testi or {}).get(NOTA_SOLLECITI):
        out["solleciti"] = ("ko", "etichette doppie nel file: «contando gli SDD» da confermare")
    tot, att, ces = (valori.get(f"RR_M1{s}_CASH") for s in ("", "_ATT", "_CES"))
    if None not in (tot, att, ces) and abs(tot - att - ces) > 1:
        out["recovery_m1"] = ("ko", f"cash recuperato del mese {_eur(tot)}, ma attivi + cessati = "
                                    f"{_eur(att + ces)}")
    return out


# =============================================================================
# Lettura del file
# =============================================================================

def _data_rif(wb, griglia: list) -> Optional[date]:
    date_dash = [v.date() if isinstance(v, datetime) else v for riga in griglia for v in riga
                 if isinstance(v, (datetime, date))]
    nome = _foglio(wb, "AGING") or ""
    m = re.search(r"(\d{1,2})[.\-_/](\d{1,2})(?:[.\-_/](\d{2,4}))?", nome)
    if m:
        g, me = int(m.group(1)), int(m.group(2))
        anno = int(m.group(3)) if m.group(3) else None
        if anno is not None and anno < 100:
            anno += 2000
        if anno is None:
            uguali = [d.year for d in date_dash if (d.day, d.month) == (g, me)]
            anno = uguali[-1] if uguali else (max(date_dash).year if date_dash else date.today().year)
        try:
            return date(anno, me, g)
        except ValueError:
            pass
    return max(date_dash) if date_dash else None


def leggi(contenuto: bytes, nome_file: str = "") -> CreditoImportato:
    """Legge il file. ImportCreditoError se non è leggibile o non è il file
    «KPI CREDITO»; il resto sono avvisi."""
    try:
        wb = ki._apri(contenuto, nome_file)
    except ki.ImportKPIError as e:
        raise ImportCreditoError(str(e).replace("la «Dashboard KPI»", "il file «KPI CREDITO»")) from e
    try:
        return _leggi(wb, contenuto)
    finally:
        wb.close()


def _leggi(wb, contenuto: bytes) -> CreditoImportato:
    nome = _foglio(wb, "DASHBOARD")
    if nome is None:
        elenco = ", ".join(wb.sheetnames[:8]) + (" …" if len(wb.sheetnames) > 8 else "")
        raise ImportCreditoError("Non trovo il foglio DASHBOARD: controlla che sia l'Excel «KPI CREDITO». "
                                 f"Fogli trovati: {elenco}.")
    g, tagliato = _griglia(wb[nome])
    titolo = next((_testo(v) for riga in g[:3] for v in riga if _testo(v)), "")
    if "MONITORING" in cc.norm(titolo):
        raise ImportCreditoError("Questo è il file «Dashboard KPI» dei KPI direzionali: caricalo dalla "
                                 "pagina Carica KPI del modulo KPI.")
    valori, testi, mancanti, avvisi = leggi_dashboard(g)
    if tagliato:
        avvisi.append(_avviso_taglio(nome))
    if len(mancanti) > len(cc.VOCI) / 2:
        raise ImportCreditoError(
            f"Nel foglio DASHBOARD mancano {len(mancanti)} indicatori su {len(cc.VOCI)}: non sembra "
            "l'Excel «KPI CREDITO». Controlla di aver scelto il file giusto.")
    societa = next((s for k, s in sorted(ki.ALIAS_SOCIETA.items(), key=lambda x: -len(x[0]))
                    if k in cc.norm(titolo)), None)
    if mancanti:
        avvisi.append(f"Nel DASHBOARD non trovo {len(mancanti)} indicatori: "
                      + ", ".join(f"«{cc.PER_CODICE[c].etichette[0][0]}»" for c in mancanti) + ".")
    data_rif = _data_rif(wb, g)
    anno, mese = cc.sposta(data_rif.year, data_rif.month, -1) if data_rif else (None, None)

    dettaglio, periodo = [], ""
    n = _foglio(wb, "DIFFIDE")
    if n:
        gg, tagliato = _griglia(wb[n])
        righe, periodo = leggi_diffide(gg)
        dettaglio += righe
        avvisi += [_avviso_taglio(n)] if tagliato else []
    else:
        avvisi.append("Manca il foglio DIFFIDE E SOSPENSIONI.")
    n = _foglio(wb, "PERFORMANCE AGENZIE")
    if n:
        gg, tagliato = _griglia(wb[n])
        righe, av = leggi_agenzie(gg)
        dettaglio += righe
        avvisi += av + ([_avviso_taglio(n)] if tagliato else [])
    else:
        avvisi.append("Manca il foglio PERFORMANCE AGENZIE.")
    n = _foglio(wb, "AGING")
    if n:
        righe, av = leggi_aging(wb[n].iter_rows(values_only=True))
        dettaglio += righe
        avvisi += av
    else:
        avvisi.append("Manca il foglio Aging.")
    for chiave, (esito, testo) in verifiche(valori, dettaglio, testi).items():
        if esito == "ko" and chiave != "solleciti":     # le etichette doppie sono già negli avvisi
            avvisi.append(f"Controllo: {testo}.")
    return CreditoImportato(societa=societa, titolo=titolo, data_rif=data_rif, anno=anno, mese=mese,
                            valori=valori, dettaglio=dettaglio, avvisi=avvisi, mancanti=mancanti,
                            testi=testi, periodo_diffide=periodo,
                            sha256=hashlib.sha256(contenuto).hexdigest())


def righe_valori(imp: CreditoImportato) -> list[tuple[str, Optional[float], str]]:
    """(codice, valore, testo) da salvare in credito_valori."""
    out = [(k, v, "") for k, v in imp.valori.items()]
    out += [(k, None, t) for k, t in imp.testi.items()]
    if imp.periodo_diffide:
        out.append(("PERIODO_DIFFIDE", None, imp.periodo_diffide))
    return out
