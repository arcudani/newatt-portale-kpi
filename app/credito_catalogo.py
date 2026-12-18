"""
Catalogo del modulo Credito: i KPI del foglio DASHBOARD dell'Excel mensile
«KPI CREDITO» (stesso formato per LifeGate, Gazel e Migliora).

Funzioni pure, nessun IO. Ogni Voce dice DOVE si trova nel foglio (etichetta
esatta, con le alternative) e COME si legge; ogni Tessera dice come si mostra
nella Panoramica.

Formato: quello dei file dell'11/12/2026 (cartella E_KPI\\CREDITO): sotto
molte etichette c'è una riga di descrizione («Fatture pagate tra…») e poi
«Percentuale / Importo», prima del valore.

Dove si trova il valore di un'etichetta (credito_import.leggi):
  * a destra nella stessa riga, se lì c'è un numero (es. «SDD INSOLUTO»);
  * altrimenti il primo numero sotto, nella stessa colonna, entro 4 righe
    (saltando le righe di testo: descrizione, «Percentuale» / «Importo»);
  * `importo`: il numero accanto al valore (colonna dopo), es. l'importo
    incassato accanto alla percentuale;
  * `base`: per i recovery rate, il numero a destra di «ORIGINARIAMENTE
    SCADUTO…» sotto il titolo.

Note dell'etichetta (salvate come testo del KPI e mostrate nel riquadro):
  * `prefisso`: quello che segue l'etichetta nel file, es. «(Periodo
    osservato 24/11-02/12)» delle strong call;
  * etichetta alternativa con nota, es. LifeGate scrive lo scaduto dei soli
    attivi: (etichetta, occorrenza, "Solo clienti attivi").
La colonna NOTE del DASHBOARD non si legge mai: può citare clienti per nome.

Rif. temporali (il mese del report è M-1, l'ultimo mese chiuso: il file del
02/12 è il report di novembre):  M-1 = mese del report · M-2 = mese prima ·
M = mese in corso · storico = da inizio storico alla data del file.
Le percentuali sono frazioni (0,79 = 79%).
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Optional

FAMIGLIE = ["Business", "Qualità base clienti", "Processo di incasso"]


def norm(testo) -> str:
    """Etichetta confrontabile: maiuscole, senza accenti, spazi né punteggiatura."""
    s = unicodedata.normalize("NFKD", str(testo or "")).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Z0-9%]", "", s.upper())


@dataclass(frozen=True)
class Voce:
    codice: str
    etichette: tuple                 # ((etichetta, occorrenza[, nota]), …): la prima trovata vince
    unita: str = "%"                 # "%" | "€" | "N."
    rif: str = "M-1"
    importo: Optional[str] = None    # codice del numero accanto (colonna dopo il valore)
    base: Optional[str] = None       # codice dello «originariamente scaduto» (recovery rate)
    prefisso: bool = False           # l'etichetta del file continua (es. «(emesse a Nov)»)
    nome: str = ""                   # etichetta leggibile nel portale
    nota_resto: bool = False         # il seguito dell'etichetta (prefisso) è una nota da salvare

    @property
    def etichetta(self) -> str:
        return self.nome or self.etichette[0][0]


def _v(codice, etichetta, unita="%", rif="M-1", occ=1, alt=(), **k) -> Voce:
    return Voce(codice, ((etichetta, occ), *alt), unita, rif, **k)


_RR = "ORIGINARIAMENTE SCADUTO PER PIU DI 3 GIORNI"
_SOLL2 = "% PAGAMENTO DOPO 2 SMS/EMAIL SOLLECITO BONARIO"
SOLO_ATTIVI = "Solo clienti attivi"

VOCI: list[Voce] = [
    # ---------------------------------------------------------------- Business
    # LifeGate: «CASH AT RISK > 60 GG (Attivi)» -> nota «Solo clienti attivi»
    _v("CASH_RISK_60", "CASH AT RISK > 60 GG", "€", "data", prefisso=True, nota_resto=True,
       nome="Cash at risk > 60 gg"),
    _v("SCADUTO_PCT", "% Scaduto totali / crediti commerciali totali", rif="storico",
       alt=(("% Scaduto Attivi/ crediti commerciali Attivi", 1, SOLO_ATTIVI),),
       importo="SCADUTO_EUR", nome="Incidenza scaduto"),
    _v("SCADUTO_M1_PCT", "% Scaduto M-1/ crediti commerciali M-1", prefisso=True,
       importo="SCADUTO_M1_EUR", nome="Incidenza scaduto delle fatture emesse nel mese"),
    # insoluto delle fatture del mese per modo di pagamento: la somma è SCADUTO_M1_EUR
    _v("SCADUTO_M1_SDD_EUR", "SDD INSOLUTO", "€", nome="Insoluto delle fatture del mese · SDD"),
    _v("SCADUTO_M1_PAGOPA_EUR", "PAGOPA", "€", prefisso=True,
       nome="Insoluto delle fatture del mese · PagoPA e bollettini"),
    _v("SCADUTO_M2_PCT", "% Scaduto M-2/ crediti commerciali M-2", rif="M-2", prefisso=True,
       importo="SCADUTO_M2_EUR", nome="Incidenza scaduto delle fatture emesse il mese prima"),
    _v("RR_TOT_PCT", "RECOVERY RATE (Attivi)", rif="storico", importo="RR_TOT_CASH", base="RR_TOT_BASE",
       nome="Recovery rate attivi"),
    _v("RR_ATT_PCT", "RECOVERY RATE (Attivi) esclusi gli ultimi 2 mesi", rif="storico",
       importo="RR_ATT_CASH", base="RR_ATT_BASE", nome="Recovery rate attivi (esclusi ultimi 2 mesi)"),
    _v("RR_M1_PCT", "RECOVERY RATE M-1", importo="RR_M1_CASH", base="RR_M1_BASE",
       nome="Recovery rate del mese"),
    _v("RR_M1_ATT_PCT", "RECOVERY RATE M-1 (Attivi)", importo="RR_M1_ATT_CASH", base="RR_M1_ATT_BASE",
       nome="Recovery rate del mese · attivi"),
    _v("RR_M1_CES_PCT", "RECOVERY RATE M-1 (Cessati)", importo="RR_M1_CES_CASH", base="RR_M1_CES_BASE",
       nome="Recovery rate del mese · cessati"),
    _v("RR_M2_PCT", "RECOVERY RATE M-2", rif="M-2", importo="RR_M2_CASH", base="RR_M2_BASE",
       nome="Recovery rate del mese prima"),
    _v("RR_M2_ATT_PCT", "RECOVERY RATE M-2 (Attivi)", rif="M-2", importo="RR_M2_ATT_CASH",
       base="RR_M2_ATT_BASE", nome="Recovery rate del mese prima · attivi"),
    _v("RR_M2_CES_PCT", "RECOVERY RATE M-2 (Cessati)", rif="M-2", importo="RR_M2_CES_CASH",
       base="RR_M2_CES_BASE", nome="Recovery rate del mese prima · cessati"),
    # recupero affidato a Sistema Cliente: dal 12/2026 importi, non più percentuali
    _v("SC_REC_M1_EUR", "Incasso delle fatture insolute affidate a Sistema Cliente M - 1", "€",
       alt=(("Recuperato nel mese su portafoglio cessati affidato", 1),),
       nome="Recuperato da Sistema Cliente nel mese"),
    _v("SC_REC_TOT_EUR", "Totale recuperato", "€", "storico", prefisso=True, nota_resto=True,
       alt=(("Recuperato da inizio", 1),), nome="Recuperato da Sistema Cliente dall'inizio"),
    # sotto l'etichetta: «Annullati 10 PDR su 102 nel periodo di novembre» -> PDR_ANNULLATI_N / PDR_N
    _v("PDR_DEFAULT_PCT", "PDR DEFAULT RATE", nome="Piani di rientro in default"),
    # ---------------------------------------------------- Qualità base clienti
    _v("SDD_PCT", "PERCENTUALE CLIENTI CON SDD M -1", nome="Clienti con SDD"),
    _v("PEC_PCT", "PERCENTUALE CLIENTI CON INDIRIZZO PEC", rif="data", nome="Clienti con PEC"),
    _v("PUNTUALITA_PCT", "% PUNTUALITA' DI PAGAMENTO M -1", importo="PUNTUALITA_EUR",
       nome="Puntualità di pagamento"),
    _v("KO_CREDITO_PCT", "% CONTRATTI KO CREDITO M -1", nome="Contratti KO credito"),
    # pratiche del mese / forniture attive (fino al 12/2026 erano del mese in corso)
    _v("SOSPENSIONI_PCT", "% SOSPENSIONI M-1", nome="Sospensioni"),
    _v("CESSAZIONI_PCT", "% CESSAZIONI AMMINISTRATIVE M-1", nome="Cessazioni amministrative"),
    _v("RIMBORSI_PCT", "% RIMBORSI M-1", nome="Rimborsi"),
    _v("PRESTAZIONI_PCT", "% PRESTAZIONI COMMERCIALI M-1", nome="Prestazioni commerciali"),
    # ------------------------------------------------------ Processo di incasso
    _v("SMS1_M1_PCT", "% PAGAMENTO DOPO 1 SMS (per importo) M -1", importo="SMS1_M1_EUR",
       nome="Pagamento dopo 1 SMS"),
    _v("SMS1_SDD_M1_PCT", "% PAGAMENTO DOPO 1 SMS (per importo) CONTANDO SDD M - 1",
       importo="SMS1_SDD_M1_EUR", nome="Pagamento dopo 1 SMS, contando gli SDD"),
    _v("SMS2_M1_PCT", f"{_SOLL2} M - 1", importo="SMS2_M1_EUR", nome="Pagamento dopo 2 solleciti"),
    _v("SMS1_M2_PCT", "% PAGAMENTO DOPO 1 SMS (per importo) M -2", rif="M-2", importo="SMS1_M2_EUR",
       nome="Pagamento dopo 1 SMS · mese prima"),
    _v("SMS1_SDD_M2_PCT", "% PAGAMENTO DOPO 1 SMS (per importo) CONTANDO SDD M - 2", rif="M-2",
       importo="SMS1_SDD_M2_EUR", nome="Pagamento dopo 1 SMS, contando gli SDD · mese prima"),
    _v("SMS2_M2_PCT", f"{_SOLL2} M - 2", rif="M-2", importo="SMS2_M2_EUR",
       nome="Pagamento dopo 2 solleciti · mese prima"),
    _v("SDD_RICARICATI_PCT", "% PAGAMENTO SDD RICARICATI POST FONDI INSUFFICIENTI",
       importo="SDD_RICARICATI_EUR", nome="SDD ricaricati dopo fondi insufficienti"),
    _v("SDD_RICARICATO_EUR", "IMPORTO RICARICATO", "€", nome="SDD ricaricati · importo ricaricato"),
    _v("MESSA_MORA_M1_PCT", "% PAGAMENTO DOPO MESSA IN MORA M - 1", importo="MESSA_MORA_M1_EUR",
       nome="Pagamento dopo messa in mora"),
    _v("MESSA_MORA_M2_PCT", "% PAGAMENTO DOPO MESSA IN MORA M - 2", rif="M-2", importo="MESSA_MORA_M2_EUR",
       nome="Pagamento dopo messa in mora · mese prima"),
    _v("SOSPENSIONE_PAG_PCT", "% PAGAMENTO DOPO SMS DI SOSPENSIONE", importo="SOSPENSIONE_PAG_EUR",
       nome="Pagamento dopo la sospensione"),
    # strong call: «(Periodo osservato 24/11-02/12)» dopo l'etichetta -> nota del KPI
    _v("STRONG_KO_PCT", "% STRONG CALL KO", prefisso=True, nota_resto=True, nome="Strong call con esito KO"),
    _v("STRONG_PAG_EUR", "IMPORTO PAGATO POST STRONG CALL", "€", prefisso=True, nota_resto=True,
       nome="Pagato dopo strong call"),
    _v("STRONG_PAG_PCT", "% PAGAMENTO POST STRONG CALL", prefisso=True, nota_resto=True,
       nome="Pagamento dopo strong call"),
]
# riga di descrizione sotto «PDR DEFAULT RATE»: solo i due conteggi
RE_PDR = re.compile(r"annullati\s+(\d+)\s+pdr\s+su\s+(\d+)", re.I)
# «% Scaduto totali 2026/ crediti commerciali totali 2026 …»: una riga per anno,
# l'anno cambia ogni gennaio -> codici SCADUTO_<anno>_PCT / _EUR
RE_SCADUTO_ANNO = re.compile(r"^%SCADUTOTOTALI(20\d\d)CREDITICOMMERCIALITOTALI")


def _secondari() -> dict:
    out = {}
    for v in VOCI:
        if v.importo:
            unita = "€" if v.importo.endswith(("_EUR", "_CASH")) else "N."
            out[v.importo] = Voce(v.importo, (), unita, v.rif, nome=f"{v.etichetta} · importo")
        if v.base:
            out[v.base] = Voce(v.base, (), "€", v.rif, nome=f"{v.etichetta} · scaduto di partenza")
    out["PDR_ANNULLATI_N"] = Voce("PDR_ANNULLATI_N", (), "N.", nome="Piani di rientro annullati")
    out["PDR_N"] = Voce("PDR_N", (), "N.", nome="Piani di rientro nel periodo")
    # dal foglio DIFFIDE E SOSPENSIONI (credito_import.piani_rientro), non dal DASHBOARD
    out["PDR_DA_PAGARE_EUR"] = Voce("PDR_DA_PAGARE_EUR", (), "€", nome="Piani di rientro · rate da pagare")
    out["PDR_PAGATO_EUR"] = Voce("PDR_PAGATO_EUR", (), "€", nome="Piani di rientro · rate pagate")
    out["PDR_PAGATO_PCT"] = Voce("PDR_PAGATO_PCT", (), "%", nome="Piani di rientro · pagato su da pagare")
    return out


SECONDARI = _secondari()
PER_CODICE: dict[str, Voce] = {v.codice: v for v in VOCI} | SECONDARI


def voce(codice: str) -> Voce:
    """Anche i codici per anno (SCADUTO_2026_PCT)."""
    if codice in PER_CODICE:
        return PER_CODICE[codice]
    m = re.fullmatch(r"SCADUTO_(20\d\d)_(PCT|EUR)", codice)
    if m:
        return Voce(codice, (), "%" if m.group(2) == "PCT" else "€", "storico",
                    nome=f"Incidenza scaduto delle fatture {m.group(1)}")
    return Voce(codice, (), "N.", "", nome=codice)


# =============================================================================
# Panoramica: riquadri per famiglia
# =============================================================================

@dataclass(frozen=True)
class Tessera:
    codice: str                      # valore principale
    famiglia: str
    nome: str
    direzione: int = 1               # +1 più alto è meglio, -1 più basso è meglio
    righe: tuple = ()                # ((etichetta, codice), …) sotto la cifra
    nota: str = ""
    anni: bool = False               # aggiunge una riga per ogni anno (SCADUTO_<anno>)
    verifica: str = ""               # chiave in credito_import.verifiche


TESSERE: list[Tessera] = [
    Tessera("CASH_RISK_60", "Business", "Cash at risk > 60 gg", -1,
            nota="Scaduto da più di 60 giorni", verifica="cash_risk"),
    Tessera("SCADUTO_PCT", "Business", "Incidenza scaduto", -1,
            (("Scaduto totale", "SCADUTO_EUR"), ("Fatture del mese", "SCADUTO_M1_PCT"),
             ("Insoluto del mese · SDD", "SCADUTO_M1_SDD_EUR"),
             ("Insoluto del mese · PagoPA e bollettini", "SCADUTO_M1_PAGOPA_EUR"),
             ("Fatture del mese prima", "SCADUTO_M2_PCT")), anni=True, verifica="scaduto"),
    Tessera("RR_TOT_PCT", "Business", "Recovery rate attivi", 1,
            (("Cash recuperato", "RR_TOT_CASH"), ("Esclusi ultimi 2 mesi", "RR_ATT_PCT"),
             ("Nel mese", "RR_M1_PCT"), ("Nel mese prima", "RR_M2_PCT")),
            nota="Cash recuperato / (scaduto residuo + cash recuperato)", verifica="recovery_m1"),
    Tessera("SC_REC_M1_EUR", "Business", "Recupero affidato a Sistema Cliente", 1,
            (("Recuperato dall'inizio", "SC_REC_TOT_EUR"),),
            nota="Incassato nel mese sulle fatture insolute affidate"),
    Tessera("PDR_DEFAULT_PCT", "Business", "Piani di rientro in default", -1,
            (("Piani annullati", "PDR_ANNULLATI_N"), ("Piani nel periodo", "PDR_N"),
             ("Rate da pagare", "PDR_DA_PAGARE_EUR"), ("Rate pagate", "PDR_PAGATO_EUR"),
             ("Pagato su da pagare", "PDR_PAGATO_PCT"))),
    Tessera("SDD_PCT", "Qualità base clienti", "Clienti con SDD", 1),
    Tessera("PUNTUALITA_PCT", "Qualità base clienti", "Puntualità di pagamento", 1,
            (("Importo pagato", "PUNTUALITA_EUR"),),
            nota="Fatture pagate entro scadenza / fatture in scadenza"),
    Tessera("KO_CREDITO_PCT", "Qualità base clienti", "Contratti KO credito", -1),
    Tessera("PEC_PCT", "Qualità base clienti", "Clienti con PEC", 1),
    Tessera("SOSPENSIONI_PCT", "Qualità base clienti", "Eventi del mese", -1,
            (("Cessazioni amministrative", "CESSAZIONI_PCT"), ("Rimborsi", "RIMBORSI_PCT"),
             ("Prestazioni commerciali", "PRESTAZIONI_PCT")),
            nota="Sospensioni: pratiche del mese / forniture attive", verifica="eventi"),
    Tessera("SMS1_M1_PCT", "Processo di incasso", "Pagamento dopo 1 SMS", 1,
            (("Importo incassato", "SMS1_M1_EUR"), ("Contando gli SDD", "SMS1_SDD_M1_PCT"),
             ("Mese prima", "SMS1_M2_PCT"), ("Mese prima, contando gli SDD", "SMS1_SDD_M2_PCT"))),
    Tessera("SMS2_M1_PCT", "Processo di incasso", "Pagamento dopo 2 solleciti", 1,
            (("Importo incassato", "SMS2_M1_EUR"), ("Mese prima", "SMS2_M2_PCT"))),
    Tessera("SDD_RICARICATI_PCT", "Processo di incasso", "SDD ricaricati dopo fondi insufficienti", 1,
            (("Importo incassato", "SDD_RICARICATI_EUR"), ("Importo ricaricato", "SDD_RICARICATO_EUR"))),
    Tessera("MESSA_MORA_M1_PCT", "Processo di incasso", "Pagamento dopo messa in mora", 1,
            (("Importo incassato", "MESSA_MORA_M1_EUR"), ("Mese prima", "MESSA_MORA_M2_PCT"),
             ("Dopo l'SMS di sospensione", "SOSPENSIONE_PAG_PCT")), verifica="diffide"),
    Tessera("STRONG_PAG_PCT", "Processo di incasso", "Pagamento dopo strong call", 1,
            (("Importo pagato", "STRONG_PAG_EUR"), ("Esito KO", "STRONG_KO_PCT"))),
]
PER_TESSERA = {t.codice: t for t in TESSERE}

# Confronto tra società: soprattutto percentuali (gli importi dipendono dalla dimensione)
CONFRONTO: list[tuple[str, str, int]] = [
    ("SCADUTO_PCT", "Incidenza scaduto", -1),
    ("SCADUTO_M1_PCT", "Incidenza scaduto delle fatture del mese", -1),
    ("CASH_RISK_60", "Cash at risk > 60 gg", -1),
    ("RR_TOT_PCT", "Recovery rate attivi", 1),
    ("PUNTUALITA_PCT", "Puntualità di pagamento", 1),
    ("SDD_PCT", "Clienti con SDD", 1),
    ("MESSA_MORA_M1_PCT", "Pagamento dopo messa in mora", 1),
    ("PDR_DEFAULT_PCT", "Piani di rientro in default", -1),
]

# Recovery rate: righe della tabella della pagina Recupero
RECOVERY = [("Attivi", "RR_TOT"), ("Attivi, esclusi ultimi 2 mesi", "RR_ATT"),
            ("Mese", "RR_M1"), ("Mese · attivi", "RR_M1_ATT"), ("Mese · cessati", "RR_M1_CES"),
            ("Mese prima", "RR_M2"), ("Mese prima · attivi", "RR_M2_ATT"),
            ("Mese prima · cessati", "RR_M2_CES")]

# =============================================================================
# Obiettivi (tabella credito_obiettivi, pagina «Obiettivi credito»)
# =============================================================================

# KPI per cui «più basso è meglio»; tutti gli altri: più alto è meglio
_BASSO_MEGLIO = {"CASH_RISK_60", "SCADUTO_PCT", "SCADUTO_M1_PCT", "SCADUTO_M2_PCT", "PDR_DEFAULT_PCT",
                 "KO_CREDITO_PCT", "SOSPENSIONI_PCT", "CESSAZIONI_PCT", "RIMBORSI_PCT", "PRESTAZIONI_PCT",
                 "STRONG_KO_PCT"}


def direzione(codice: str) -> int:
    """+1 più alto è meglio, -1 più basso è meglio (verso proposto)."""
    return -1 if codice in _BASSO_MEGLIO else 1


def codice_obiettivo(codice: str) -> str:
    """Codice sotto cui sta l'obiettivo di un KPI: i valori del «mese prima»
    (M-2) usano l'obiettivo del loro KPI del mese (M-1), che è lo stesso
    indicatore un mese dopo — così l'obiettivo si scrive una volta sola."""
    return codice.replace("_M2", "_M1")


def obiettivo_di(obiettivi: dict, codice: str) -> Optional[tuple]:
    """(direzione, obiettivo, soglia) di un KPI, o None."""
    return (obiettivi or {}).get(codice_obiettivo(codice))


def _con_obiettivo() -> list[tuple[str, str]]:
    """(famiglia, codice) dei KPI a cui si può dare un obiettivo: la cifra di
    ogni riquadro, le sue righe in percentuale e i recovery rate della pagina
    Recupero. Gli importi di dettaglio no: dipendono dalla dimensione."""
    out, visti = [], set()

    def aggiungi(famiglia, codice):
        if codice == codice_obiettivo(codice) and codice not in visti:
            visti.add(codice)
            out.append((famiglia, codice))

    for t in sorted(TESSERE, key=lambda t: FAMIGLIE.index(t.famiglia)):
        aggiungi(t.famiglia, t.codice)
        for _, codice in t.righe:
            if voce(codice).unita == "%":
                aggiungi(t.famiglia, codice)
        if t.codice == "RR_TOT_PCT":
            for _, pref in RECOVERY:
                aggiungi(t.famiglia, f"{pref}_PCT")
    return out


CON_OBIETTIVO: list[tuple[str, str]] = _con_obiettivo()
CODICI_OBIETTIVO = {c for _, c in CON_OBIETTIVO}


def esito_obiettivo(valore: Optional[float], obiettivo: Optional[tuple]) -> Optional[tuple[str, str]]:
    """(stato, freccia) di un valore rispetto al suo obiettivo
    (direzione, obiettivo, soglia), o None se manca uno dei due.
    stato: "ok" in target (verde) · "warn" tra soglia di attenzione e
    obiettivo (giallo) · "crit" fuori obiettivo (rosso).
    freccia: ▲ valore sopra l'obiettivo, ▼ sotto, ● uguale — il colore dice
    se è un bene, la freccia da che parte sta il valore."""
    if valore is None or obiettivo is None:
        return None
    d, ob, so = obiettivo
    if valore * d >= ob * d:
        stato = "ok"
    elif so is not None and valore * d >= so * d:
        stato = "warn"
    else:
        stato = "crit"
    freccia = "●" if abs(valore - ob) < 1e-12 else ("▲" if valore > ob else "▼")
    return stato, freccia


# Fasce dell'Aging (intestazioni del foglio, normalizzate) -> etichetta
FASCE_AGING = [("30GG", "Entro 30 gg"), ("3060GG", "30–60 gg"), ("6090GG", "60–90 gg"),
               ("90120GG", "90–120 gg"), ("120365GG", "120–365 gg"), ("OLTRE365GG", "Oltre 365 gg")]

# Ripartizione dello scaduto per anzianità nel riquadro «% Insoluto» del modulo
# KPI: 4 fasce che coprono TUTTO l'Aging, così la somma fa sempre 100%.
FASCE_INSOLUTO = [("Entro 30 gg", ("30GG",)), ("30–60 gg", ("3060GG",)), ("60–90 gg", ("6090GG",)),
                  ("Oltre 90 gg", ("90120GG", "120365GG", "OLTRE365GG"))]


def importi_scaduto(fasce: dict) -> Optional[list[tuple[str, float]]]:
    """Scaduto in euro nelle 4 fasce di FASCE_INSOLUTO, None se le fasce mancano."""
    if not any(k in fasce for k, _ in FASCE_AGING):
        return None
    return [(nome, sum(float(fasce.get(k) or 0.0) for k in chiavi)) for nome, chiavi in FASCE_INSOLUTO]


def parti_aging(righe) -> dict:
    """Scaduto per anzianità di un report: totale = clienti attivi + cessati.
    righe = [(blocco, colonna, importo)] dell'Aging salvate nel dettaglio:
    blocco «totali» = foglio Aging (solo clienti attivi), «attivi» e «cessati»
    = tabella «AGING MIGRATION RATE» del DASHBOARD.
    -> {"totale", "attivi", "cessati": {intestazione normalizzata: importo},
        "completo": bool}. Senza i cessati (report letti prima del 17/12/2026 o
    tabella assente) completo = False e il totale è quello dei soli attivi."""
    per: dict = {}
    for blocco, colonna, valore in righe:
        if valore is not None and valore == valore:
            per.setdefault(blocco, {})[norm(colonna)] = float(valore)
    foglio, cessati = per.get("totali", {}), per.get("cessati", {})
    attivi = per.get("attivi") or foglio
    if not attivi or not cessati:
        return {"totale": foglio or attivi, "attivi": foglio or attivi, "cessati": {}, "completo": False}
    chiavi = [k for k in ("SCADUTOATTUALE", *(k for k, _ in FASCE_AGING)) if k in attivi or k in cessati]
    return {"totale": {k: attivi.get(k, 0.0) + cessati.get(k, 0.0) for k in chiavi},
            "attivi": attivi, "cessati": cessati, "completo": True}


def quote_scaduto(fasce: dict) -> Optional[list[tuple[str, float]]]:
    """Quote dello scaduto per anzianità dai totali dell'Aging.
    fasce = {intestazione normalizzata: importo}. Ritorna [(fascia, quota)]
    con le quote arrotondate al decimo di punto in modo che la somma sia
    ESATTAMENTE 100,0% (resti più grandi); None se le fasce mancano, il
    totale non è positivo o una fascia è negativa (ripartizione senza senso)."""
    per_fascia = importi_scaduto(fasce)
    if per_fascia is None:
        return None
    importi = [x for _, x in per_fascia]
    totale = sum(importi)
    if totale <= 0 or any(x < 0 or x != x for x in importi):
        return None
    grezzi = [x / totale * 1000 for x in importi]          # in decimi di punto
    decimi = [int(g) for g in grezzi]
    resto = 1000 - sum(decimi)
    for i in sorted(range(len(decimi)), key=lambda i: grezzi[i] - decimi[i], reverse=True)[:resto]:
        decimi[i] += 1
    return [(nome, d / 1000) for (nome, _), d in zip(FASCE_INSOLUTO, decimi)]


MESI_IT = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto",
           "settembre", "ottobre", "novembre", "dicembre"]


def mese_lungo(anno: int, mese: int) -> str:
    return f"{MESI_IT[mese - 1]} {anno}"


def sposta(anno: int, mese: int, delta: int) -> tuple[int, int]:
    n = anno * 12 + (mese - 1) + delta
    return n // 12, n % 12 + 1


def testo_rif(rif: str, anno: int, mese: int, data_rif=None, periodo: str = "") -> str:
    """Riferimento leggibile per il report (anno, mese) = M-1."""
    data = f"{data_rif:%d/%m/%Y}" if data_rif is not None and hasattr(data_rif, "strftime") else ""
    if rif == "M-1":
        return mese_lungo(anno, mese)
    if rif == "M-2":
        return mese_lungo(*sposta(anno, mese, -1))
    if rif == "M":
        return f"{mese_lungo(*sposta(anno, mese, 1))} (mese in corso)"
    if rif == "storico":
        return f"storico al {data}" if data else "storico"
    if rif == "diffide":
        return periodo or "periodo delle diffide"
    return data or mese_lungo(anno, mese)


def nome_blocco_agenzie(i: int, titolo: str = "") -> str:
    if titolo:
        return titolo
    return "Storico" if i == 1 else f"Periodo {i}"
