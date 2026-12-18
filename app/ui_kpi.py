"""
Interfaccia del Portale KPI NeWatt: dashboard di società e panoramica di
gruppo, sui valori storicizzati in cte-newatt (kpi_dati).

Ogni riquadro (una Tessera del catalogo) mostra il valore year-to-date del
mese del report scelto, il mese di competenza (M o M-1), il dettaglio per
commodity o le righe di dettaglio, e il confronto con il report precedente:
  * flussi (EBITDA, fatturato, MWh…): il valore del SOLO mese, ricavato per
    differenza tra due YTD dello stesso anno;
    con tre report di fila anche il confronto con il solo mese prima;
  * stock e rapporti: la variazione rispetto al report precedente;
  * righe di dettaglio: la variazione accanto al valore (non per i flussi).
Semaforo: se per la società e l'anno del report c'è un obiettivo (pagina
«Obiettivi KPI», tabella kpi_obiettivi) lo stato è In target / Da
attenzionare / Critico; senza obiettivo resta «Consuntivo» (dato presente) o
«In attesa» (dato mancante).
Il riquadro «% Insoluto» porta anche la ripartizione dello scaduto per
anzianità, dai soli totali dell'Aging del modulo Credito (anzianita_insoluto).
"""
from __future__ import annotations

import dataclasses
from html import escape
from typing import Optional

import pandas as pd
import streamlit as st

import branding
import credito_dati
import formato as fmt
import kpi_catalogo as kc
import kpi_dati
import kpi_obiettivi as ko
import registro_moduli
import ui_postit
from postit_dati import Chiave

MESI_IT = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto",
           "settembre", "ottobre", "novembre", "dicembre"]
COMMODITY_SLICER = {"Tutte": None, "Energia elettrica": "Power", "Gas naturale": "Gas"}
# tema grafico di ogni società (design system NeWatt + identità della società)
TEMA = {"lifegate": "lifegate", "gazel": "gazel", "migliora": "migliora_kpi"}
CONTATORI = [("ok", "In target"), ("warn", "Da attenzionare"), ("crit", "Critico"),
             ("bp", "Senza obiettivo"), ("pend", "Dato mancante")]


def mese_lungo(anno: int, mese: int) -> str:
    return f"{MESI_IT[mese - 1]} {anno}"


def _testo_valore(v: Optional[float], unita: str) -> str:
    if v is None or pd.isna(v):
        return "—"
    numero, piccola = fmt.formatta(v, unita)
    return f"{numero} {piccola}".strip()


def _mappa(df: pd.DataFrame, anno: int, mese: int) -> dict:
    """codice -> (valore, testo, anno_comp, mese_comp) di un report."""
    sel = df[(df["anno"] == anno) & (df["mese"] == mese)]
    return {r.codice: (None if pd.isna(r.valore) else float(r.valore), r.testo,
                       int(r.anno_comp), int(r.mese_comp)) for r in sel.itertuples()}


def _somma(mappa: dict, codici) -> Optional[float]:
    vals = [mappa.get(c, (None,))[0] for c in codici]
    return None if any(v is None for v in vals) else float(sum(vals))


def _mese_prima(anno: int, mese: int) -> tuple[int, int]:
    return (anno - 1, 12) if mese == 1 else (anno, mese - 1)


def _solo_mese(attuale: dict, precedente: Optional[dict], codici) -> Optional[tuple]:
    """Valore del SOLO mese di competenza di un flusso da inizio anno:
    (valore, anno, mese). A gennaio è il dato stesso; negli altri mesi la
    differenza con il report del mese prima; None se quel report manca."""
    v, comp = _somma(attuale, codici), attuale.get(codici[0])
    if v is None or comp is None:
        return None
    if comp[3] == 1:
        return v, comp[2], comp[3]
    p = _somma(precedente, codici) if precedente else None
    pc = precedente.get(codici[0]) if precedente else None
    if p is None or pc is None or (pc[2], pc[3]) != (comp[2], comp[3] - 1):
        return None
    return v - p, comp[2], comp[3]


def delta_breve(diff: float, prima: Optional[float], unita: str, direzione: int) -> tuple[str, str]:
    """Variazione compatta per le righe di dettaglio: (testo, tono).
    Percentuali in punti («▲ +0,3 pp»), il resto in variazione relativa
    («▼ -1,2%»); «=» se arrotondata è zero. Tono dal verso del KPI."""
    if unita == "%":
        arrotondato, testo = round(diff * 100, 1), f"{fmt.segno(diff, fmt._it(diff * 100, 1))} pp"
    elif prima:
        rel = diff / abs(prima)
        arrotondato, testo = round(rel * 100, 1), fmt.pct_segno(rel, 1)
    else:
        arrotondato, testo = diff, fmt.formatta_delta(diff, None, unita)
    if not arrotondato:
        return "=", "neutro"
    tono = "neutro" if direzione == 0 else "buono" if diff * direzione > 0 else "cattivo"
    return f"{'▲' if diff > 0 else '▼'} {testo}", tono


def _delta_riga(attuale: dict, precedente: dict, codice: str, direzione: int) -> Optional[tuple]:
    """(testo, tono, suggerimento) della riga di dettaglio rispetto al report
    precedente; None per i flussi da inizio anno (il confronto è sul riquadro),
    per le righe con un testo accanto (massimo/minimo) e senza dato prima."""
    v, p = attuale.get(codice), (precedente or {}).get(codice)
    if kc.PER_CODICE[codice].natura == "flusso" or not v or not p or v[1]:
        return None
    if v[0] is None or p[0] is None or pd.isna(v[0]) or pd.isna(p[0]):
        return None
    testo, tono = delta_breve(v[0] - p[0], p[0], PER_UNITA(codice), direzione)
    return testo, tono, f"rispetto a {mese_lungo(p[2], p[3])}"


def modello(t: kc.Tessera, attuale: dict, precedente: dict, serie: list,
            commodity: Optional[str] = None, obiettivo: Optional[tuple] = None,
            prima_ancora: Optional[dict] = None) -> dict:
    """Riquadro di una tessera per il report scelto (attuale) rispetto al
    report precedente (precedente, può essere vuoto); prima_ancora = il
    report prima di quello, per confrontare i flussi mese su mese.
    obiettivo = (direzione, obiettivo, soglia) della società per l'anno del
    report: accende il semaforo (non sul dettaglio di una sola commodity)."""
    m = t.misura
    codici = t.misure
    ripartito = commodity is not None and commodity in t.commodity
    if ripartito:
        codici = (t.commodity[commodity],)
    valore = _somma(attuale, codici)
    prima = _somma(precedente, codici) if precedente else None
    comp = attuale.get(codici[0])
    vm = {"nome": t.nome, "definizione": t.definizione, "owner": "", "note": [],
          "codice": f"Liv. {'I' if t.livello == 1 else 'II'} · {m.rif}", "split": {},
          "valore": None, "unita": "", "split_sotto": {}, "split_delta": {}}

    # dettaglio per commodity (lampadina / fiamma) e righe di dettaglio
    for c, codice in t.commodity.items():
        if ripartito and c != commodity:
            continue
        testo = _testo_valore(attuale.get(codice, (None,))[0], PER_UNITA(codice))
        if c in t.quota and attuale.get(t.quota[c], (None,))[0] is not None:
            testo += f" · {fmt.pct(attuale[t.quota[c]][0], 1)}"
        vm["split"][c] = testo
        v_c = attuale.get(codice, (None,))[0]
        if c == "Gas" and PER_UNITA(codice) == "MWh" and v_c is not None and not pd.isna(v_c):
            vm["split_sotto"][c] = f"≈ {fmt.numero(v_c * kc.SMC_PER_MWH)} Smc"
        d_riga = _delta_riga(attuale, precedente, codice, t.direzione)
        if d_riga:
            vm["split_delta"][c] = d_riga
    if not ripartito:
        for etichetta, codice in t.dettaglio:
            v = attuale.get(codice)
            testo = _testo_valore(v[0] if v else None, PER_UNITA(codice))
            if v and v[1]:
                testo += f" · {v[1]}"
            vm["split"][etichetta] = testo
            d_riga = _delta_riga(attuale, precedente, codice, t.direzione)
            if d_riga:
                vm["split_delta"][etichetta] = d_riga

    if comp is not None:
        anno_c, mese_c = comp[2], comp[3]
        etichetta_comp = {"flusso": "da inizio anno", "stock": "a fine mese"}.get(m.natura, "")
        vm["rif"] = f"{mese_lungo(anno_c, mese_c)}" + (f" · {etichetta_comp}" if etichetta_comp else "")
        if m.natura == "stima":
            vm["rif"] = f"stima dell'intero anno {anno_c}"
    else:
        vm["rif"] = "—"
    if ripartito:
        vm["note"].append(f"Solo {branding.NOME_COMMODITY[commodity].lower()}")
    if t.affianco and not ripartito:      # il churn progressivo non è ripartito per commodity
        etichetta, codice = t.affianco
        v = attuale.get(codice, (None,))[0]
        if v is not None:
            vm["affianco"] = (etichetta, _testo_valore(v, PER_UNITA(codice)))

    if valore is None:
        vm["stato"] = "pend"
        vm["note"].append("Dato mancante nel foglio DASHBOARD di questo mese.")
        return vm

    numero, piccola = fmt.formatta_hero(valore, m.unita)
    vm.update(stato="bp", label_stato="Stima" if m.natura == "stima" else "Consuntivo",
              valore=numero, unita=piccola)
    if obiettivo is not None and not ripartito and comp is not None:
        d, ob, so = obiettivo
        ob_m = ko.obiettivo_al_mese(ob, m.natura, comp[3])
        so_m = None if so is None else ko.obiettivo_al_mese(so, m.natura, comp[3])
        vm["stato"] = ko.stato(valore, d, ob_m, so_m)
        vm.pop("label_stato")
        segno = "≥" if d == 1 else "≤"
        testo = f"Obiettivo {comp[2]}: {segno} {_testo_valore(ob, m.unita)}"
        if m.natura == "flusso" and comp[3] < 12:
            testo += f" (a {MESI_IT[comp[3] - 1]}: {_testo_valore(ob_m, m.unita)})"
        if so is not None:
            testo += f" · attenzione {'sotto' if d == 1 else 'sopra'} {_testo_valore(so_m, m.unita)}"
        vm["note"].append(testo)

    # confronto con il report precedente
    if prima is not None and comp is not None:
        prec_comp = precedente.get(codici[0])
        if m.natura == "flusso":
            if prec_comp and prec_comp[2] == comp[2]:      # stesso anno: mese = differenza
                nel_mese = valore - prima
                vm["note"].insert(0, f"Nel solo mese di {MESI_IT[comp[3] - 1]}: "
                                     f"{_testo_valore(nel_mese, m.unita)}")
        else:
            diff = valore - prima
            if abs(diff) > 1e-12:
                tono = ("neutro" if t.direzione == 0 else
                        "buono" if diff * t.direzione > 0 else "cattivo")
                freccia = "▲" if diff > 0 else "▼"
                vm["delta"] = (f"{freccia} {fmt.formatta_delta(diff, diff / abs(prima) if prima else None, m.unita)}"
                               f" vs {MESI_IT[prec_comp[3] - 1]}", tono)
            else:
                vm["delta"] = (f"= invariato vs {MESI_IT[prec_comp[3] - 1]}", "neutro")
    elif comp is not None and m.natura == "flusso" and comp[3] == 1:
        vm["note"].insert(0, "Primo mese dell'anno: il dato YTD è il valore del mese.")

    # flussi da inizio anno: il confronto è tra i valori dei SOLI mesi
    # (questo mese vs il mese prima), ricavati per differenza tra i report
    if m.natura == "flusso":
        ora = _solo_mese(attuale, precedente, codici)
        prec_m = _solo_mese(precedente, prima_ancora, codici) if precedente else None
        if ora and prec_m and (prec_m[1], prec_m[2]) == _mese_prima(ora[1], ora[2]):
            diff = ora[0] - prec_m[0]
            nota = f"Nel solo mese di {MESI_IT[ora[2] - 1]}: {_testo_valore(ora[0], m.unita)}"
            vm["note"] = [n for n in vm["note"] if n != nota and not n.startswith("Primo mese dell'anno")]
            vm["delta_pre"] = nota
            if abs(diff) > 1e-12:
                tono = ("neutro" if t.direzione == 0 else
                        "buono" if diff * t.direzione > 0 else "cattivo")
                rel = diff / abs(prec_m[0]) if prec_m[0] else None
                vm["delta"] = (f"{'▲' if diff > 0 else '▼'} {fmt.formatta_delta(diff, rel, m.unita)}"
                               f" vs {MESI_IT[prec_m[2] - 1]}", tono)
            else:
                vm["delta"] = (f"= invariato vs {MESI_IT[prec_m[2] - 1]}", "neutro")

    if comp is not None and serie:
        # la serie finisce sul mese di competenza di questo report, un valore per mese
        # (con il filtro per commodity chi chiama passa la serie di quella commodity)
        k = comp[2] * 12 + comp[3] - len(serie)
        mesi = [((k + i) // 12, (k + i) % 12 + 1) for i in range(len(serie))]
        vm["spark"] = andamento(serie, mesi, m.unita,
                                "valore di ogni singolo mese" if m.natura == "flusso" else "andamento mensile")
    return vm


def PER_UNITA(codice: str) -> str:
    return kc.PER_CODICE[codice].unita


def anzianita_insoluto(vm: dict, rip: Optional[dict], anno: int, mese: int) -> None:
    """Completa il riquadro «% Insoluto» con la ripartizione dello scaduto
    TOTALE (clienti attivi + cessati) per anzianità (entro 30, 30–60, 60–90,
    oltre 90 giorni: somma 100%), presa dall'Aging del report Credito dello
    stesso mese (credito_dati.ripartizione_scaduto). Con una fascia negativa le
    quote non hanno senso: si mostrano gli importi. Senza quel report resta una
    nota che dice da dove arriverà il dettaglio."""
    if vm.get("valore") is None:
        return
    if not rip:
        vm["note"].append(f"Dettaglio per anzianità (entro 30, 30–60, 60–90, oltre 90 giorni): "
                          f"compare con il report Credito di {mese_lungo(anno, mese)}.")
        return
    data = rip.get("data_rif")
    sotto = (f"Aging al {data:%d/%m/%Y}" if data is not None
             else f"Aging del report di {mese_lungo(rip['anno'], rip['mese'])}")
    sotto = (f"Scaduto totale {fmt.eur_compatto(rip['totale'])}" if rip["completo"]
             else f"Solo clienti attivi {fmt.eur_compatto(rip['totale'])}") + f" · {sotto}"
    if not rip["completo"]:
        vm["note"].append("Scaduto dei soli clienti attivi: per il totale con i cessati ricarica il file "
                          "«KPI CREDITO» di quel mese.")
    if not rip["quote"]:
        negative = [nome for nome, x in rip["importi"] if x < 0]
        vm["ripartizione"] = {"titolo": "Insoluto per anzianità", "sotto": sotto,
                              "voci": [(nome, _testo_valore(x, "€"), 0.0) for nome, x in rip["importi"]]}
        vm["note"].append("Importi al posto delle percentuali: nel file lo scaduto è negativo nella fascia "
                          + " e ".join(negative) + "." if negative else "Importi al posto delle percentuali: "
                          "lo scaduto totale non è positivo.")
        return
    prima = rip.get("prima") or {}
    prima_q = dict(prima.get("quote") or [])
    voci = []
    for nome, q in rip["quote"]:
        d = None
        if nome in prima_q:      # quote: né bene né male in sé, la variazione resta neutra
            testo, _ = delta_breve(q - prima_q[nome], prima_q[nome], "%", 0)
            d = (testo, "neutro", f"rispetto all'Aging del report di {mese_lungo(prima['anno'], prima['mese'])}")
        voci.append((nome, fmt.pct(q, 1), q, d))
    vm["ripartizione"] = {"titolo": "Insoluto per anzianità", "sotto": sotto, "voci": voci}


MESI_ANDAMENTO = 36      # la linea parte dal primo report caricato; oltre, solo gli ultimi 36 mesi


MAX_ETICHETTE = 6        # numeri scritti sulla linea: oltre, uno ogni due o più mesi


def _valore_breve(v: float, unita: str) -> str:
    """Valore compatto da scrivere sopra un punto della linea (l'unità è
    quella della cifra grande): «255 k€», «5,4%», «12.240», «16,6»."""
    if unita == "€":
        return fmt.eur_compatto(v)
    if unita == "%":
        return fmt.pct(v, 1)
    return fmt.numero(v, 0 if unita == "N." or abs(v) >= 1000 else 1)


def andamento(serie: list, mesi: list, unita: str, descrizione: str = "andamento mensile") -> str:
    """Linea dell'andamento di un riquadro: serie = un valore per mese (None
    se manca), mesi = [(anno, mese)] allineati alla serie. Sopra ogni punto
    il valore del mese e sotto il mese; con più di MAX_ETICHETTE mesi i numeri
    si scrivono uno ogni due o più (contando dall'ultimo), gli altri restano
    al passaggio del mouse. Vuota con meno di due mesi."""
    pieni = [i for i, v in enumerate(serie) if v is not None and not pd.isna(v)]
    if len(pieni) < 2:
        return ""
    primo = pieni[0]
    serie, mesi, pieni = serie[primo:], mesi[primo:], [i - primo for i in pieni]
    testi = " · ".join(f"{fmt.mese_label(*mesi[i])}: {_testo_valore(serie[i], unita)}" for i in pieni)
    passo = -(-len(pieni) // MAX_ETICHETTE)
    scelti = pieni[::-1][::passo][::-1]
    etichette = []
    for j, i in enumerate(scelti):
        anno, mese = mesi[i]
        con_anno = j in (0, len(scelti) - 1) or mese == 1
        secondaria = len(scelti) > 3 and (len(scelti) - 1 - j) % 2 == 1
        etichette.append((i, _valore_breve(serie[i], unita),
                          fmt.mese_label(anno, mese) if con_anno else fmt.MESI[mese - 1], secondaria))
    return branding.andamento(serie, etichette, descrizione, testi)


def _serie(df: pd.DataFrame, t: kc.Tessera, anno: int, fino_a: int,
           commodity: Optional[str] = None, mappe: Optional[dict] = None) -> list:
    """Andamento della tessera dal primo report caricato a quello scelto (al
    massimo gli ultimi MESI_ANDAMENTO): un valore per mese di calendario, None
    dove il report manca, anche a cavallo d'anno. Ogni report caricato
    aggiunge un punto. Per i flussi da inizio anno è il valore di ogni
    SINGOLO mese (_solo_mese: differenza con il report del mese prima, per
    competenza), per gli altri il valore puntuale. commodity = la serie della
    sola commodity, se la tessera è ripartita; mappe = cache {(anno, mese):
    _mappa} condivisa tra le tessere della pagina."""
    codici = (t.commodity[commodity],) if commodity in t.commodity else t.misure
    mappe = {} if mappe is None else mappe
    if df.empty:
        return []
    fine = anno * 12 + fino_a - 1
    primo = int((df["anno"] * 12 + df["mese"] - 1).min())
    inizio = max(primo, fine - MESI_ANDAMENTO + 1)
    flusso = kc.PER_CODICE[codici[0]].natura == "flusso"

    def _report(k: int) -> dict:
        if k not in mappe:
            mappe[k] = _mappa(df, k // 12, k % 12 + 1)
        return mappe[k]

    out, prec = [], (_report(inizio - 1) if flusso else {})
    for k in range(inizio, fine + 1):
        mappa = _report(k)
        if flusso:
            solo = _solo_mese(mappa, prec, codici) if mappa else None
            out.append(None if solo is None else solo[0])
            prec = mappa
        else:
            out.append(_somma(mappa, codici) if mappa else None)
    return out


# =============================================================================
# Disegno
# =============================================================================

def _riquadro(chiave: str, vm: dict, dest: Optional[registro_moduli.Modulo] = None) -> None:
    ch = vm.get("chiave_postit")
    if ch:
        vm["postit"] = ui_postit.voci(ch)
    with st.container(key=f"kpi_{chiave}"):
        st.markdown(branding.riquadro_kpi(vm), unsafe_allow_html=True)
        # in modalità post-it il riquadro non è un collegamento: sotto c'è solo il pulsante del post-it
        if dest is not None and not (ch and ui_postit.attiva()):
            st.page_link(dest.file, label=f"Apri {kc.SOCIETA.get(dest.societa, '')} · {dest.titolo}")
        if ch:
            ui_postit.pulsante(ch)


def conferma_sostituzione(prec: Optional[dict], cosa: str, sha256: str, chiave: str) -> bool:
    """Pagine di caricamento: se il mese è già stato caricato (prec = *_dati.in_uso)
    avvisa che il nuovo file lo sostituisce e chiede la spunta. True = si può salvare."""
    if not prec:
        return True
    quando = pd.Timestamp(prec["caricato_il"])
    quando = (quando.tz_convert("Europe/Rome") if quando.tzinfo else quando).strftime("%d/%m/%Y alle %H:%M")
    dati_al = f", dati al {prec['data_rif']:%d/%m/%Y}" if prec.get("data_rif") else ""
    uguale = bool(sha256) and sha256 == prec.get("file_sha256")
    st.warning(
        f"**{cosa} è già stato caricato**: caricamento n. {prec['id']}, file «{prec['file_nome']}»{dati_al}, "
        f"salvato da {prec['caricato_da']} il {quando}.\n\n"
        + ("Il file che stai caricando è **identico** a quello: non serve salvarlo di nuovo.\n\n" if uguale else "")
        + "Se salvi, **i dati di questo file sostituiscono quelli esistenti** in tutte le pagine del portale. "
          "Il caricamento precedente non si cancella: resta nello storico come «sostituito» e un amministratore "
          "può tornare indietro annullando quello nuovo. I post-it del mese restano.")
    return st.checkbox(f"Confermo: sostituisco i dati di {cosa}", key=chiave)


def stati_caricamenti(reg: pd.DataFrame) -> list[str]:
    """Stato di ogni riga dello storico: «in uso» l'ultimo caricamento non annullato
    di società e mese (quello che il portale mostra), «sostituito» i precedenti."""
    validi = reg[~reg["annullato"].astype(bool)]
    ultimi = set(validi.groupby(["societa", "anno", "mese"])["id"].max()) if not validi.empty else set()
    return ["annullato" if a else "in uso" if i in ultimi else "sostituito"
            for i, a in zip(reg["id"], reg["annullato"].astype(bool))]


# Logo a colori di ogni società (file in assets/, altezza nel riquadro bianco)
LOGO_SOCIETA = {"lifegate": ("Logo_LifeGate.png", 15), "gazel": ("Logo_Gazel.png", 44),
                "migliora": ("Logo_Migliora_marchio.png", 24)}


def _logo_societa(societa: str) -> str:
    """Logo della società in un riquadro bianco: leggibile su ogni colore."""
    file, altezza = LOGO_SOCIETA[societa]
    b64 = branding._b64(branding.APP_DIR / "assets" / file)
    if not b64:
        return ""
    return ("<span style='display:inline-flex;align-items:center;justify-content:center;"
            "background:#fff;border-radius:12px;padding:8px 12px;margin-bottom:12px;"
            "box-shadow:0 1px 3px rgba(20,22,43,.18);max-width:100%'>"
            f"<img src='data:image/png;base64,{b64}' alt='{escape(kc.SOCIETA[societa])}' "
            f"style='height:{altezza}px;width:auto;max-width:100%;display:block'/></span>")


def _fascia(chiave: str, nome: str, indice: int, voci: list, sotto: str = "",
            logo: str = "") -> None:
    """voci = [(chiave_riquadro, vm, dest)]; stessa struttura delle fasce
    del design system (colonna del titolo + area riquadri auto-fill).
    logo = HTML del logo della società al posto dell'icona dell'ambito."""
    with st.container(key=f"band_{chiave}"):
        with st.container(key=f"bandh_{chiave}_a{indice % 4}"):
            testa = branding.testata_ambito(nome, len(voci))
            if logo:
                testa = logo + testa.split("</svg>", 1)[-1]
            if sotto == "nessun report":     # niente «1 KPI» su una società senza dati
                testa = testa.split("<span class='mg-amb-cnt'>")[0]
            if sotto:
                testa += f"<span class='mg-amb-cnt' style='text-transform:none;letter-spacing:0;" \
                         f"font-weight:600;opacity:.9'>{escape(sotto)}</span>"
            st.markdown(testa, unsafe_allow_html=True)
        with st.container(key=f"bandk_{chiave}"):
            for k, vm, dest in voci:
                _riquadro(k, vm, dest)


def _chips(caricamenti: pd.DataFrame, anno: int, mese: int, n_valori: int) -> str:
    versioni = caricamenti[(caricamenti["anno"] == anno) & (caricamenti["mese"] == mese)
                           & ~caricamenti["annullato"]]
    chips = [f"<span class='mg-chip'>Report <b>{escape(mese_lungo(anno, mese))}</b></span>",
             f"<span class='mg-chip'>Indicatori <b>{n_valori}/{len(kc.MISURE)}</b></span>"]
    if len(versioni) > 1:
        chips.append(f"<span class='mg-chip'>Versione <b>{len(versioni)}</b></span>")
    return "".join(chips)


ROMANI = {1: "I", 2: "II"}


def pagina_societa(societa: str, livello: int = 1) -> None:
    """Pagina di una società per UN livello del foglio DASHBOARD
    (moduli/kpi_<società>.py = Livello I, kpi_<società>_l2.py = Livello II):
    tema, testata, barra filtri, fasce del livello, storico del livello."""
    tema = TEMA[societa]
    branding.applica_tema(tema)
    nome = f"{kc.SOCIETA[societa]} · Livello {ROMANI[livello]}"
    testata = st.empty()     # la testata va SOPRA la barra filtri ma si scrive dopo
    try:
        df = kpi_dati.carica_valori(societa)
        caricamenti = kpi_dati.carica_caricamenti(societa)
    except Exception as e:  # rete/pooler giù: pagina informativa, non crash
        testata.markdown(branding.testata(f"Cruscotto KPI · {nome}", "", "", tema=tema),
                         unsafe_allow_html=True)
        st.error(f"📡 Impossibile leggere i KPI dal database: {e}")
        if st.button("🔄 Riprova"):
            kpi_dati.svuota_cache()
            st.rerun()
        st.stop()

    if df.empty:
        testata.markdown(branding.testata(f"Cruscotto KPI · {nome}", "Nessun report caricato",
                                          "", tema=tema), unsafe_allow_html=True)
        st.markdown(branding.stato_vuoto(
            "Ancora nessun report",
            f"Per {kc.SOCIETA[societa]} non è stato caricato nessun Excel «Dashboard KPI»: il "
            "cruscotto si riempie con il primo caricamento mensile."), unsafe_allow_html=True)
        if st.session_state.get("ruolo") in registro_moduli.CARICANO:
            st.page_link(registro_moduli.PER_CODICE["UP"].file, label="Vai a Carica KPI",
                         icon=":material/upload_file:")
        return

    mesi = sorted({(int(a), int(m)) for a, m in zip(df["anno"], df["mese"])})
    etichette = {f"{mese_lungo(a, m)}": (a, m) for a, m in reversed(mesi)}
    with st.container(key="mg_slicer"):
        c_mese, c_com, c_cnt = st.columns([1.3, 1.3, 3.4], vertical_alignment="bottom")
        scelta = c_mese.selectbox("Mese del report", list(etichette), key=f"kpi_mese_{societa}")
        com = c_com.selectbox("Commodity", list(COMMODITY_SLICER), key=f"kpi_com_{societa}")
    anno, mese = etichette[scelta]
    commodity = COMMODITY_SLICER[com]
    attuale = _mappa(df, anno, mese)
    precedenti = [x for x in mesi if x < (anno, mese)]
    precedente = _mappa(df, *precedenti[-1]) if precedenti else {}
    prima_ancora = _mappa(df, *precedenti[-2]) if len(precedenti) > 1 else {}

    righe = df[(df["anno"] == anno) & (df["mese"] == mese)]
    ultimo = righe.iloc[0]
    quando = pd.Timestamp(ultimo["caricato_il"])
    quando = quando.tz_convert("Europe/Rome") if quando.tzinfo else quando
    aggiornato = f"Caricato il {quando:%d/%m/%Y · %H:%M} da {ultimo['caricato_da']}"
    n_valori = int(righe["valore"].notna().sum())

    obiettivi = kpi_dati.obiettivi_anno(societa, anno)
    mappe: dict = {}
    modelli = {t.codice: modello(t, attuale, precedente, _serie(df, t, anno, mese, commodity, mappe),
                                 commodity, obiettivi.get(t.codice), prima_ancora)
               for t in kc.TESSERE if t.livello == livello}
    if "INSOLUTO" in modelli:
        anzianita_insoluto(modelli["INSOLUTO"], credito_dati.ripartizione_scaduto(societa, anno, mese),
                           anno, mese)
    for codice, vm in modelli.items():
        vm["chiave_postit"] = Chiave("kpi", societa, codice, anno, mese, vm["nome"])
    conteggi: dict[str, int] = {}
    for vm in modelli.values():
        conteggi[vm["stato"]] = conteggi.get(vm["stato"], 0) + 1
    c_cnt.markdown(branding.contatori(conteggi, CONTATORI), unsafe_allow_html=True)

    testata.markdown(
        branding.testata(f"Cruscotto KPI · {nome}", aggiornato,
                         _chips(caricamenti, anno, mese, n_valori), tema=tema),
        unsafe_allow_html=True)

    for i, ambito in enumerate(kc.AMBITI):
        voci = [(f"{societa}_{t.codice}", modelli[t.codice], None)
                for t in kc.tessere(livello, ambito)]
        if voci:
            _fascia(f"{societa}_L{livello}_{i}", ambito, i, voci)

    st.caption("Valori year-to-date del foglio DASHBOARD, tranne le perdite su crediti (stima "
               "dell'intero anno); «M-1» = mese precedente al report "
               "(dati contabili). Per i flussi la nota dà il valore del solo mese, ricavato per "
               "differenza con il report precedente. La linea in ogni riquadro è l'andamento mese per "
               "mese di tutto lo storico caricato: ogni report mensile aggiunge un punto, con il valore "
               "scritto sopra e il mese sotto (al massimo gli ultimi 36 mesi; oltre i 6 mesi i numeri "
               "sono scritti uno ogni due o più; per i flussi è il valore di ogni singolo mese, non il cumulato): "
               "passando il mouse sulla linea si leggono i valori. Ogni KPI è confrontato con il mese prima: "
               "i flussi sul valore del solo mese, le righe di dettaglio con la piccola variazione "
               "accanto al valore (▲/▼, verde = miglioramento, rosso = peggioramento). Il semaforo si accende sui KPI che hanno un "
               "obiettivo per l'anno (pagina «Obiettivi KPI»); per i flussi da inizio anno "
               "l'obiettivo annuo si confronta in proporzione ai mesi trascorsi.")
    with st.expander(f"Storico dei KPI di Livello {ROMANI[livello]}", expanded=False):
        storico = tabella_storico(df, livello)
        st.dataframe(storico, hide_index=True, width="stretch")
        st.download_button("⬇️ Scarica Excel", _excel(storico), file_name=f"storico_kpi_{societa}_livello_{livello}.xlsx",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           key=f"dl_storico_{societa}_{livello}")


def _excel(df: pd.DataFrame) -> bytes:
    import io
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        df.to_excel(xw, sheet_name="Storico KPI", index=False)
    return buf.getvalue()


def tabella_storico(df: pd.DataFrame, livello: Optional[int] = None) -> pd.DataFrame:
    """KPI × mese del report (ultima versione), valori formattati; con
    livello solo le misure di quel livello del foglio DASHBOARD."""
    mesi = sorted({(int(a), int(m)) for a, m in zip(df["anno"], df["mese"])})
    righe = []
    for misura in kc.MISURE:
        liv = kc.livello_misura(misura.codice)
        if livello is not None and liv != livello:
            continue
        riga = {"Livello": ROMANI[liv], "KPI": misura.etichetta,
                "Rif.": "stima anno" if misura.natura == "stima" else misura.rif}
        for a, m in mesi:
            v = _mappa(df, a, m).get(misura.codice, (None,))[0]
            riga[f"{MESI_IT[m - 1][:3]} {a}"] = _testo_valore(v, misura.unita)
        righe.append(riga)
    return pd.DataFrame(righe)


# =============================================================================
# Panoramica di gruppo
# =============================================================================

TESSERE_PANORAMICA = ("EBITDA", "SALES_BP", "PDP_ATTIVI", "COSTO_CLIENTE")
# seconda cifra, più piccola, accanto a quella principale (solo nella panoramica)
AFFIANCO_PANORAMICA = {"COSTO_CLIENTE": ("Cost to serve", "CTS")}
COLORE_SOCIETA = {"lifegate": "#006454", "gazel": "#354697", "migliora": "#28326f"}


def panoramica(perimetro: list[str]) -> None:
    st.markdown(branding.testata("Portale KPI · Gruppo NeWatt",
                                 "LifeGate Energy · Gazel · Migliora", "", tema="newatt"),
                unsafe_allow_html=True)
    if not perimetro:
        st.warning("Il tuo utente non ha società assegnate: chiedi all'amministratore.")
        return
    st.markdown("<style>" + "".join(
        f"div[class*='st-key-bandh_G_{s}'] {{ --amb:{COLORE_SOCIETA[s]} !important; }}"
        for s in perimetro) + "</style>", unsafe_allow_html=True)
    for i, societa in enumerate(perimetro):
        nome = kc.SOCIETA[societa]
        dest = registro_moduli.PER_SOCIETA[societa]          # Livello I
        try:
            df = kpi_dati.carica_valori(societa)
        except Exception as e:
            st.error(f"📡 {nome}: impossibile leggere i KPI ({e}).")
            continue
        if df.empty:
            vm = {"nome": nome, "stato": "pend", "valore": None, "rif": "nessun report caricato",
                  "note": ["Carica l'Excel «Dashboard KPI» dalla pagina Carica KPI."],
                  "codice": "—", "owner": "", "split": {}}
            _fascia(f"G_{societa}", nome, i, [(f"G_{societa}_vuoto", vm, dest)], "nessun report",
                    logo=_logo_societa(societa))
            continue
        mesi = sorted({(int(a), int(m)) for a, m in zip(df["anno"], df["mese"])})
        anno, mese = mesi[-1]
        attuale = _mappa(df, anno, mese)
        precedente = _mappa(df, *mesi[-2]) if len(mesi) > 1 else {}
        prima_ancora = _mappa(df, *mesi[-3]) if len(mesi) > 2 else {}
        obiettivi = kpi_dati.obiettivi_anno(societa, anno)
        voci = []
        for codice in TESSERE_PANORAMICA:
            t = kc.PER_TESSERA[codice]
            if codice in AFFIANCO_PANORAMICA:
                t = dataclasses.replace(t, affianco=AFFIANCO_PANORAMICA[codice])
            vm = modello(t, attuale, precedente, _serie(df, t, anno, mese),
                         obiettivo=obiettivi.get(codice), prima_ancora=prima_ancora)
            vm["chiave_postit"] = Chiave("kpi", societa, codice, anno, mese, vm["nome"])
            voci.append((f"G_{societa}_{codice}", vm,
                         registro_moduli.PER_SOCIETA_LIVELLO[(societa, t.livello)]))
        _fascia(f"G_{societa}", nome, i, voci, f"report {mese_lungo(anno, mese)}",
                logo=_logo_societa(societa))
    st.caption("Modalità post-it accesa: usa il pulsante «Post-it» sotto ogni KPI. Per aprire il cruscotto "
               "della società dal riquadro, spegnila." if ui_postit.attiva() else
               "Clicca un riquadro per aprire il cruscotto completo della società.")
