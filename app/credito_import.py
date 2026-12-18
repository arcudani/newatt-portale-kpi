"""
Lettura dell'Excel mensile «KPI CREDITO» (funzioni pure, nessun DB).

Si leggono SOLO:
  * DASHBOARD                — i KPI (credito_catalogo.VOCI), ovunque stiano
                               nel foglio: si cercano per etichetta; e la tabella
                               «AGING MIGRATION RATE» (scaduto per fascia dei
                               clienti attivi e dei cessati);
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

def _colonne_note(g: list) -> set:
    """Colonne con intestazione «NOTE»: testo libero che può citare clienti per
    nome, quindi non si legge mai (nemmeno per cercarci le etichette)."""
    return {c for riga in g[:40] for c, v in enumerate(riga) if cc.norm(_testo(v)) == "NOTE"}


def _indice(g: list) -> dict:
    """etichetta normalizzata -> [(riga, colonna)] in ordine di colonna e riga."""
    idx: dict = {}
    escluse = _colonne_note(g)
    for r, riga in enumerate(g):
        for c, v in enumerate(riga):
            t = "" if c in escluse else cc.norm(_testo(v))
            if t:
                idx.setdefault(t, []).append((r, c))
    for k in idx:
        idx[k].sort(key=lambda rc: (rc[1], rc[0]))
    return idx


def _etichette_note() -> set:
    return {cc.norm(e[0]) for v in cc.VOCI for e in v.etichette}


_TUTTE = None


def _etichette_lunghe(e: str) -> list:
    """Etichette di altre voci che cominciano con `e` e sono più lunghe: con
    l'etichetta a prefisso non vanno prese (la voce «X» a prefisso non deve
    prendere la riga della voce «X SENZA PDR»)."""
    global _TUTTE
    if _TUTTE is None:
        _TUTTE = sorted(_etichette_note(), key=len)
    return [x for x in _TUTTE if len(x) > len(e) and x.startswith(e)]


def _resto(testo: str, etichetta: str) -> str:
    """Quello che nel file segue l'etichetta, es. «Periodo osservato 24/11-02/12»."""
    n = len(cc.norm(etichetta))
    for i in range(len(testo) + 1):
        if len(cc.norm(testo[:i])) >= n:
            return testo[i:].strip(" ()/-–:")
    return ""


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


def _posizione(idx: dict, v: cc.Voce) -> tuple[Optional[tuple], str, str]:
    """(posizione, etichetta trovata, nota dell'etichetta alternativa)."""
    for etichetta, occ, *nota in v.etichette:
        e = cc.norm(etichetta)
        if v.prefisso:
            lunghe = _etichette_lunghe(e)
            pos = sorted((rc for k, lista in idx.items()
                          if k.startswith(e) and not any(k.startswith(x) for x in lunghe) for rc in lista),
                         key=lambda rc: (rc[1], rc[0]))
        else:
            pos = idx.get(e, [])
        if len(pos) >= occ:
            return pos[occ - 1], etichetta, (nota[0] if nota else "")
    return None, "", ""


def _nota_resto(testo: str, etichetta: str) -> str:
    resto = _resto(testo, etichetta)
    return cc.SOLO_ATTIVI if cc.norm(resto) == "ATTIVI" else resto


def leggi_dashboard(g: list) -> tuple[dict, dict, list, list]:
    """(valori, testi, mancanti, avvisi) dal foglio DASHBOARD come griglia.
    testi = note delle etichette (codice -> testo), mai la colonna NOTE."""
    idx, note = _indice(g), _etichette_note()
    valori: dict = {}
    testi: dict = {}
    mancanti, avvisi = [], []
    for v in cc.VOCI:
        pos, etichetta, nota = _posizione(idx, v)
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
        if v.nota_resto:
            nota = _nota_resto(_testo(_cella(g, *pos)), etichetta) or nota
        if nota:
            testi[v.codice] = nota
        if v.codice == "PDR_DEFAULT_PCT":              # «Annullati 10 PDR su 102 …» sotto l'etichetta
            r, c = pos
            for rr in range(r + 1, r + 1 + RIGHE_SOTTO):
                m = cc.RE_PDR.search(_testo(_cella(g, rr, c)))
                if m:
                    valori["PDR_ANNULLATI_N"], valori["PDR_N"] = float(m.group(1)), float(m.group(2))
                    break
    for k, lista in idx.items():                       # una riga per anno
        m = cc.RE_SCADUTO_ANNO.match(k)
        if m:
            valore, importo = _valore(g, *lista[0], note)
            valori[f"SCADUTO_{m.group(1)}_PCT"] = valore
            valori[f"SCADUTO_{m.group(1)}_EUR"] = importo
    return valori, testi, mancanti, avvisi


def _giorno(v) -> Optional[date]:
    return v.date() if isinstance(v, datetime) else v if isinstance(v, date) else None


def leggi_aging_clienti(g: list) -> tuple[list, list]:
    """Scaduto per fascia dei clienti attivi e dei cessati, dalla tabella
    «AGING MIGRATION RATE» del DASHBOARD: due blocchi (ATTIVI, CESSATI), ognuno
    con la riga «Data | Scaduto Attuale | 30 gg | …» e una riga per data (più
    «Delta» e «TOTALE», che si saltano). Vale la data più recente presente in
    entrambi i blocchi. Si leggono solo numeri sotto le intestazioni note: nessun
    testo esce da qui."""
    inizio = next((r for r, riga in enumerate(g)
                   if any(cc.norm(_testo(v)).startswith("AGINGMIGRATION") for v in riga)), None)
    if inizio is None:
        return [], ["Nel DASHBOARD non trovo la tabella «AGING MIGRATION RATE»: lo scaduto dei clienti "
                    "cessati manca e il totale per fascia resta quello dei soli attivi."]
    note = {"SCADUTOATTUALE", *(k for k, _ in cc.FASCE_AGING)}
    per: dict = {"attivi": {}, "cessati": {}}             # blocco -> {data: (riga, {colonna: (nome, importo)})}
    blocco, colonne = None, {}
    for r in range(inizio + 1, len(g)):
        prima = cc.norm(_testo(_cella(g, r, 0))).removeprefix("CLIENTI")
        if prima in ("ATTIVI", "CESSATI"):
            blocco, colonne = prima.lower(), {}
            continue
        if blocco is None:
            continue
        if any(cc.norm(_testo(v)) == "SCADUTOATTUALE" for v in g[r]):
            colonne = {}
            for c, v in enumerate(g[r]):
                if cc.norm(_testo(v)) in note - {cc.norm(x) for x in colonne.values()}:
                    colonne[c] = _testo(v)
            continue
        giorno = _giorno(_cella(g, r, 0))
        if giorno and colonne:
            valori = {c: (nome, _num(_cella(g, r, c))) for c, nome in colonne.items()}
            if any(n is not None for _, n in valori.values()):
                per[blocco][giorno] = (r, valori)
    mancano = [b for b, d in per.items() if not d]
    if mancano:
        return [], [f"Tabella «AGING MIGRATION RATE» del DASHBOARD: non trovo i clienti {' e '.join(mancano)}. "
                    "Il totale per fascia resta quello dei soli attivi."]
    comuni = set(per["attivi"]) & set(per["cessati"])
    if not comuni:
        return [], ["Tabella «AGING MIGRATION RATE» del DASHBOARD: clienti attivi e cessati non hanno una "
                    "data in comune, quindi non li sommo. Il totale per fascia resta quello dei soli attivi."]
    giorno, avvisi = max(comuni), []
    if giorno < max(*per["attivi"], *per["cessati"]):
        avvisi.append(f"Tabella «AGING MIGRATION RATE»: uso il {giorno:%d/%m/%Y}, l'ultima data presente sia "
                      "per gli attivi sia per i cessati.")
    out = []
    for nome_blocco, date_ in per.items():
        r, valori = date_[giorno]
        numeri = {cc.norm(nome): n for nome, n in valori.values()}
        totale, fasce = numeri.pop("SCADUTOATTUALE", None), [n or 0.0 for n in numeri.values()]
        if totale is not None and abs(totale - sum(fasce)) > 1:
            avvisi.append(f"Tabella «AGING MIGRATION RATE», clienti {nome_blocco}: la somma delle fasce "
                          f"({_eur(sum(fasce))}) non è lo scaduto attuale ({_eur(totale)}).")
        out += [_riga(F_AGING, nome_blocco, r, "", f"Clienti {nome_blocco}", c, nome, round(n, 2),
                      giorno.isoformat()) for c, (nome, n) in valori.items() if n is not None]
    return out, avvisi


# =============================================================================
# Fogli di dettaglio
# =============================================================================

def _riga(foglio, blocco, ordine, gruppo, nome, pos, colonna, valore=None, testo="") -> dict:
    return {"foglio": foglio, "blocco": blocco, "ordine": int(ordine), "gruppo": gruppo, "nome": nome,
            "posizione": int(pos), "colonna": colonna, "valore": valore, "testo": testo}


COLONNE_DIFFIDE = {1: "Valore", 2: "Numero", 3: "Percentuale"}     # senza intestazione


def _colonna_diffide(intestazione: str, c: int, n: float) -> str:
    """Nome uniforme della colonna: Valore · Importo (€) · Numero · Percentuale.
    Il formato del 12/2026 scrive «Ottobre – Valore», «Totale – %» e lascia
    senza intestazione la colonna delle percentuali: lì decide il numero
    (una frazione non intera è una percentuale)."""
    t = cc.norm(intestazione)
    if "%" in t or "PERCENTUALE" in t:
        return "Percentuale"
    if "NUMERO" in t:
        return "Numero"
    if "IMPORTO" in t:
        return "Importo"
    if "VALORE" in t:
        return "Valore"
    if c > 1 and abs(n) <= 1.5 and n != int(n):
        return "Percentuale"
    return COLONNE_DIFFIDE.get(c, f"Colonna {c + 1}")


def leggi_diffide(g: list) -> tuple[list, str]:
    """Righe del foglio DIFFIDE E SOSPENSIONI e periodo di riferimento.
    Blocchi: una riga con testo e senza numeri apre un blocco (Diffide,
    «DIFFIDE OTTOBRE», «SOSPENSIONI Novembre», Piani di rientro…); le sue
    intestazioni valgono fino alla prossima riga di intestazioni."""
    out, periodo = [], ""
    colonne: dict = {}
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
            out.append(_riga(F_DIFFIDE, blocco, r, "", a, c, _colonna_diffide(colonne.get(c, ""), c, n), n))
    return out, periodo


def _testa_agenzie(v) -> bool:
    return cc.norm(_testo(v)) in ("AGENZIE", "AGENZIA")


def leggi_agenzie(g: list) -> tuple[list, list]:
    """Agenzie e agenti dei blocchi affiancati di PERFORMANCE AGENZIE
    (intestazione «AGENZIE», in LifeGate «AGENZIA»)."""
    out, avvisi = [], []
    testa = next((r for r, riga in enumerate(g) if any(_testa_agenzie(v) for v in riga)), None)
    if testa is None:
        return [], ["Foglio PERFORMANCE AGENZIE: non trovo l'intestazione AGENZIE, non lo salvo."]
    inizi = [c for c, v in enumerate(g[testa]) if _testa_agenzie(v)]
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
            or n.startswith("SCADUTODAPIDI60") or n.startswith("CASHATRISK"))   # LifeGate: «cash at risk»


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


def _blocchi(dettaglio: list, foglio: str, inizia: str) -> list:
    """Blocchi di un foglio il cui nome comincia con `inizia`, nell'ordine del foglio."""
    pos: dict = {}
    for d in dettaglio:
        if d["foglio"] == foglio and cc.norm(d["blocco"]).startswith(cc.norm(inizia)):
            pos[d["blocco"]] = min(pos.get(d["blocco"], d["ordine"]), d["ordine"])
    return sorted(pos, key=pos.get)


def _in_blocco(dettaglio: list, foglio: str, blocco: str, nomi: tuple, colonna: str) -> Optional[float]:
    for nome in nomi:
        for d in dettaglio:
            if (d["foglio"] == foglio and d["blocco"] == blocco and d["valore"] is not None
                    and cc.norm(d["nome"]).startswith(cc.norm(nome)) and d["colonna"] == colonna):
                return float(d["valore"])
    return None


def piani_rientro(dettaglio: list) -> dict:
    """Rate dei piani di rientro, dal foglio DIFFIDE E SOSPENSIONI: importo da
    pagare, pagato e quanto del dovuto è stato pagato. Nomi diversi tra le
    società: «Rate del mese – totale importo / pagato» (Gazel), «Rate 01/11–01/12:
    importo da pagare / pagato (tutti i piani)» (LifeGate). {} se mancano."""
    blocchi = _blocchi(dettaglio, F_DIFFIDE, "PIANI DI RIENTRO")
    if not blocchi:
        return {}
    dovuto = pagato = None
    for d in dettaglio:
        n = cc.norm(d["nome"])
        if (d["foglio"] != F_DIFFIDE or d["blocco"] != blocchi[-1] or d["valore"] is None
                or d["colonna"] not in ("Importo", "Valore") or not n.startswith("RATE")):
            continue
        if dovuto is None and ("DAPAGARE" in n or "TOTALEIMPORTO" in n):
            dovuto = float(d["valore"])
        elif pagato is None and "PAGATO" in n and "NONPAGATO" not in n:
            pagato = float(d["valore"])
    out = {"PDR_DA_PAGARE_EUR": dovuto, "PDR_PAGATO_EUR": pagato,
           "PDR_PAGATO_PCT": pagato / dovuto if dovuto and pagato is not None else None}
    return {k: v for k, v in out.items() if v is not None}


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

    aging = _cerca(dettaglio, F_AGING, "Totale", "Scaduto da pi")
    confronta("cash_risk", valori.get("CASH_RISK_60"),
              aging if aging is not None else _cerca(dettaglio, F_AGING, "Totale", "Cash at risk"),
              1, _eur, "l'Aging")
    # le agenzie sono lo scaduto di tutti i clienti: con lo scaduto dei soli attivi non si confronta
    if (testi or {}).get("SCADUTO_PCT") != cc.SOLO_ATTIVI:
        tot_agenzie = _cerca(dettaglio, F_AGENZIE, "TOTALE", "INSOLUTO PER AGENZIA", 1)
        confronta("scaduto", valori.get("SCADUTO_EUR"), tot_agenzie, 1, _eur, "le agenzie")
    anni = [v for k, v in valori.items() if re.fullmatch(r"SCADUTO_20\d\d_EUR", k) and v is not None]
    if anni and valori.get("SCADUTO_EUR") is not None and abs(sum(anni) - valori["SCADUTO_EUR"]) > 1:
        out["scaduto"] = ("ko", f"la somma per anno ({_eur(sum(anni))}) non è lo scaduto totale "
                                f"({_eur(valori['SCADUTO_EUR'])})")
    m1, sdd, pago = (valori.get(k) for k in ("SCADUTO_M1_EUR", "SCADUTO_M1_SDD_EUR", "SCADUTO_M1_PAGOPA_EUR"))
    if None not in (m1, sdd, pago) and abs(sdd + pago - m1) > 1:
        out["scaduto_mese"] = ("ko", f"insoluto delle fatture del mese {_eur(m1)}, ma SDD + PagoPA = "
                                     f"{_eur(sdd + pago)}")
    # messa in mora = «Recuperato entro 15 giorni» delle diffide: l'ultimo blocco
    # è il mese del report (M-1), quello prima il mese prima (M-2)
    diffide = _blocchi(dettaglio, F_DIFFIDE, "DIFFIDE")
    for codice, i in (("MESSA_MORA_M1_PCT", -1), ("MESSA_MORA_M2_PCT", -2)):
        if len(diffide) >= -i and out.get("diffide", ("ok",))[0] == "ok":
            confronta("diffide", valori.get(codice),
                      _in_blocco(dettaglio, F_DIFFIDE, diffide[i], ("Recuperato entro 15",), "Percentuale"),
                      0.0005, _pct, "Diffide e sospensioni")
    attuale = {d["blocco"]: d["valore"] for d in dettaglio
               if d["foglio"] == F_AGING and cc.norm(d["colonna"]) == "SCADUTOATTUALE"}
    foglio, attivi = attuale.get("totali"), attuale.get("attivi")
    if None not in (foglio, attivi) and abs(foglio - attivi) > 1:
        out["aging_attivi"] = ("ko", f"scaduto dei clienti attivi {_eur(attivi)} nella tabella «AGING MIGRATION "
                                     f"RATE», ma il foglio Aging dice {_eur(foglio)}")
    sospensioni = _blocchi(dettaglio, F_DIFFIDE, "SOSPENSIONI")
    if sospensioni and out.get("diffide", ("ok",))[0] == "ok":
        confronta("diffide", valori.get("SOSPENSIONE_PAG_PCT"),
                  _in_blocco(dettaglio, F_DIFFIDE, sospensioni[-1],
                             ("Pagato dopo la sospensione", "Recuperato senza limiti"), "Percentuale"),
                  0.0005, _pct, "Diffide e sospensioni")
    r, c = valori.get("RIMBORSI_PCT"), valori.get("CESSAZIONI_PCT")
    if r is not None and c is not None and r != 0 and abs(r - c) < 1e-12:
        out["eventi"] = ("ko", "rimborsi e cessazioni hanno lo stesso identico valore: controlla il file")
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
    vuoti = [v for v in cc.VOCI if v.codice not in mancanti and valori.get(v.codice) is None]
    if vuoti:
        avvisi.append(f"Nel DASHBOARD {len(vuoti)} indicatori hanno l'etichetta ma nessun numero (cella vuota): "
                      + ", ".join(f"«{v.etichette[0][0]}»" for v in vuoti) + ". Nel portale restano vuoti.")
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
    righe, av = leggi_aging_clienti(g)
    dettaglio += righe
    avvisi += av
    for esito, testo in verifiche(valori, dettaglio, testi).values():
        if esito == "ko":
            avvisi.append(f"Controllo: {testo}.")
    return CreditoImportato(societa=societa, titolo=titolo, data_rif=data_rif, anno=anno, mese=mese,
                            valori=valori, dettaglio=dettaglio, avvisi=avvisi, mancanti=mancanti,
                            testi=testi, periodo_diffide=periodo,
                            sha256=hashlib.sha256(contenuto).hexdigest())


def righe_valori(imp: CreditoImportato) -> list[tuple[str, Optional[float], str]]:
    """(codice, valore, testo) da salvare in credito_valori: una riga per
    codice (chiave primaria), valore e nota dell'etichetta insieme."""
    out = [(k, v, imp.testi.get(k, "")) for k, v in imp.valori.items()]
    out += [(k, None, t) for k, t in imp.testi.items() if k not in imp.valori]
    if imp.periodo_diffide:
        out.append(("PERIODO_DIFFIDE", None, imp.periodo_diffide))
    return out
