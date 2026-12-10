"""
Catalogo del modulo Credito: i KPI del foglio DASHBOARD dell'Excel mensile
«KPI CREDITO» (stesso formato per LifeGate, Gazel e Migliora).

Funzioni pure, nessun IO. Ogni Voce dice DOVE si trova nel foglio (etichetta
esatta, con le alternative) e COME si legge; ogni Tessera dice come si mostra
nella Panoramica.

Dove si trova il valore di un'etichetta (credito_import.leggi):
  * a destra nella stessa riga, se lì c'è un numero (es. «INCASSO TOTALE»);
  * altrimenti il primo numero sotto, nella stessa colonna, entro 4 righe
    (saltando le righe di testo come «Percentuale» / «Importo»);
  * `importo`: il numero accanto al valore (colonna dopo), es. l'importo
    incassato accanto alla percentuale;
  * `base`: per i recovery rate, il numero a destra di «ORIGINARIAMENTE
    SCADUTO…» sotto il titolo.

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
    etichette: tuple                 # ((etichetta, occorrenza), …): la prima trovata vince
    unita: str = "%"                 # "%" | "€" | "N."
    rif: str = "M-1"
    importo: Optional[str] = None    # codice del numero accanto (colonna dopo il valore)
    base: Optional[str] = None       # codice dello «originariamente scaduto» (recovery rate)
    prefisso: bool = False           # l'etichetta del file continua (es. «(emesse a Nov)»)
    nome: str = ""                   # etichetta leggibile nel portale

    @property
    def etichetta(self) -> str:
        return self.nome or self.etichette[0][0]


def _v(codice, etichetta, unita="%", rif="M-1", occ=1, alt=(), **k) -> Voce:
    return Voce(codice, ((etichetta, occ), *alt), unita, rif, **k)


_RR = "ORIGINARIAMENTE SCADUTO PER PIU DI 3 GIORNI"
_SOLL2 = "% PAGAMENTO DOPO 2 SMS/EMAIL SOLLECITO BONARIO"

VOCI: list[Voce] = [
    # ---------------------------------------------------------------- Business
    _v("CASH_RISK_60", "CASH AT RISK > 60 GG", "€", "data", nome="Cash at risk > 60 gg"),
    _v("SCADUTO_PCT", "% Scaduto totali / crediti commerciali totali", rif="storico",
       importo="SCADUTO_EUR", nome="Incidenza scaduto"),
    _v("SCADUTO_M1_PCT", "% Scaduto M-1/ crediti commerciali M-1", prefisso=True,
       importo="SCADUTO_M1_EUR", nome="Incidenza scaduto delle fatture emesse nel mese"),
    _v("SCADUTO_M2_PCT", "% Scaduto M-2/ crediti commerciali M-2", rif="M-2", prefisso=True,
       importo="SCADUTO_M2_EUR", nome="Incidenza scaduto delle fatture emesse il mese prima"),
    _v("RR_PORT_PCT", "RECOVERY RATE (PORTFOLIO)", rif="storico", importo="RR_PORT_CASH",
       base="RR_PORT_BASE", nome="Recovery rate portafoglio"),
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
    _v("CESSATI_REC_PCT", "% Recuperato su portafoglio cessati affidato", rif="storico",
       nome="Recuperato sui cessati affidati"),
    _v("CESSATI_REC_MESE_PCT", "% Recuperato nel mese su portafoglio cessati affidato",
       nome="Recuperato nel mese sui cessati affidati"),
    _v("AFFIDATO_EUR", "TOTALE DA PAGARE INIZIALE (solo sollecitabili)", "€", "storico",
       nome="Affidato a recupero (solo sollecitabili)"),
    _v("AFFIDATO_INC_M1_EUR", "INCASSO M-1", "€", nome="Incassato nel mese sui cessati affidati"),
    _v("AFFIDATO_INC_EUR", "INCASSO TOTALE", "€", "storico", nome="Incassato sui cessati affidati"),
    _v("PDR_DEFAULT_PCT", "PDR DEFAULT RATE", rif="data", nome="Piani di rientro in default"),
    # ---------------------------------------------------- Qualità base clienti
    _v("SDD_PCT", "PERCENTUALE CLIENTI CON SDD M -1", nome="Clienti con SDD"),
    _v("PEC_PCT", "PERCENTUALE CLIENTI CON INDIRIZZO PEC", rif="data", nome="Clienti con PEC"),
    _v("PUNTUALITA_PCT", "% PUNTUALITA' DI PAGAMENTO M -1", nome="Puntualità di pagamento"),
    _v("KO_CREDITO_PCT", "% CONTRATTI KO CREDITO M -1", nome="Contratti KO credito"),
    _v("SOSPENSIONI_PCT", "% SOSPENSIONI M", rif="M", nome="Sospensioni"),
    _v("CESSAZIONI_PCT", "% CESSAZIONI AMMINISTRATIVE M", rif="M", nome="Cessazioni amministrative"),
    _v("RIMBORSI_PCT", "% RIMBORSI M", rif="M", nome="Rimborsi"),
    _v("PRESTAZIONI_PCT", "% PRESTAZIONI COMMERCIALI M", rif="M", nome="Prestazioni commerciali"),
    # ------------------------------------------------------ Processo di incasso
    _v("SMS1_M1_PCT", "% PAGAMENTO DOPO 1 SMS (per importo) M -1", importo="SMS1_M1_EUR",
       nome="Pagamento dopo 1 SMS"),
    _v("SMS1_SDD_M1_PCT", "% PAGAMENTO DOPO 1 SMS (per importo) CONTANDO SDD M - 1",
       importo="SMS1_SDD_M1_EUR", nome="Pagamento dopo 1 SMS, contando gli SDD"),
    _v("SMS2_M1_PCT", f"{_SOLL2} M - 1", importo="SMS2_M1_EUR", nome="Pagamento dopo 2 solleciti"),
    # nel file di prova l'etichetta «contando SDD» manca: è la SECONDA riga uguale
    _v("SMS2_SDD_M1_PCT", f"{_SOLL2} CONTANDO SDD M - 1", alt=((f"{_SOLL2} M - 1", 2),),
       importo="SMS2_SDD_M1_EUR", nome="Pagamento dopo 2 solleciti, contando gli SDD"),
    _v("SMS1_M2_PCT", "% PAGAMENTO DOPO 1 SMS (per importo) M -2", rif="M-2", importo="SMS1_M2_EUR",
       nome="Pagamento dopo 1 SMS · mese prima"),
    _v("SMS1_SDD_M2_PCT", "% PAGAMENTO DOPO 1 SMS (per importo) CONTANDO SDD M - 2", rif="M-2",
       importo="SMS1_SDD_M2_EUR", nome="Pagamento dopo 1 SMS, contando gli SDD · mese prima"),
    _v("SMS2_M2_PCT", f"{_SOLL2} M - 2", rif="M-2", importo="SMS2_M2_EUR",
       nome="Pagamento dopo 2 solleciti · mese prima"),
    _v("SMS2_SDD_M2_PCT", f"{_SOLL2} CONTANDO SDD M - 2", rif="M-2", alt=((f"{_SOLL2} M - 2", 2),),
       importo="SMS2_SDD_M2_EUR", nome="Pagamento dopo 2 solleciti, contando gli SDD · mese prima"),
    _v("SDD_RICARICATI_PCT", "% PAGAMENTO SDD RICARICATI POST FONDI INSUFFICIENTI",
       importo="SDD_RICARICATI_EUR", nome="SDD ricaricati dopo fondi insufficienti"),
    _v("MESSA_MORA_PCT", "% PAGAMENTO DOPO MESSA IN MORA", rif="diffide",
       nome="Pagamento dopo messa in mora"),
    _v("SOSPENSIONE_PAG_PCT", "% PAGAMENTO DOPO SMS DI SOSPENSIONE", rif="diffide",
       nome="Pagamento dopo la sospensione"),
    _v("STRONG_KO_PCT", "% STRONG CALL KO", nome="Strong call con esito KO"),
    _v("STRONG_PAG_EUR", "IMPORTO PAGATO POST STRONG CALL", "€", nome="Pagato dopo strong call"),
    _v("STRONG_PAG_PCT", "% PAGAMENTO POST STRONG CALL", nome="Pagamento dopo strong call"),
    _v("CLIENTI_PDR_N", "N CLIENTI CON PDR", "N.", nome="Clienti con piano di rientro"),
    _v("STRONG_SENZA_PDR_EUR", "IMPORTO PAGATO POST STRONG CALL SENZA PDR", "€",
       nome="Pagato dopo strong call senza piano di rientro"),
    _v("STRONG_SENZA_PDR_PCT", "% PAGAMENTO POST STRONG CALL SENZA PDR",
       nome="Pagamento dopo strong call senza piano di rientro"),
]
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
             ("Fatture del mese prima", "SCADUTO_M2_PCT")), anni=True, verifica="scaduto"),
    Tessera("RR_PORT_PCT", "Business", "Recovery rate portafoglio", 1,
            (("Cash recuperato", "RR_PORT_CASH"), ("Attivi, esclusi ultimi 2 mesi", "RR_ATT_PCT"),
             ("Nel mese", "RR_M1_PCT"), ("Nel mese prima", "RR_M2_PCT"))),
    Tessera("CESSATI_REC_PCT", "Business", "Cessati affidati a recupero", 1,
            (("Affidato (sollecitabile)", "AFFIDATO_EUR"), ("Incassato totale", "AFFIDATO_INC_EUR"),
             ("Incassato nel mese", "AFFIDATO_INC_M1_EUR"), ("Recuperato nel mese", "CESSATI_REC_MESE_PCT")),
            nota="Recuperato sul portafoglio affidato"),
    Tessera("PDR_DEFAULT_PCT", "Business", "Piani di rientro in default", -1,
            (("Clienti con piano di rientro", "CLIENTI_PDR_N"),)),
    Tessera("SDD_PCT", "Qualità base clienti", "Clienti con SDD", 1),
    Tessera("PUNTUALITA_PCT", "Qualità base clienti", "Puntualità di pagamento", 1,
            nota="Fatture pagate entro scadenza / fatture in scadenza"),
    Tessera("KO_CREDITO_PCT", "Qualità base clienti", "Contratti KO credito", -1),
    Tessera("PEC_PCT", "Qualità base clienti", "Clienti con PEC", 1),
    Tessera("SOSPENSIONI_PCT", "Qualità base clienti", "Eventi del mese in corso", -1,
            (("Cessazioni amministrative", "CESSAZIONI_PCT"), ("Rimborsi", "RIMBORSI_PCT"),
             ("Prestazioni commerciali", "PRESTAZIONI_PCT")), nota="Sospensioni", verifica="eventi"),
    Tessera("SMS1_M1_PCT", "Processo di incasso", "Pagamento dopo 1 SMS", 1,
            (("Importo incassato", "SMS1_M1_EUR"), ("Contando gli SDD", "SMS1_SDD_M1_PCT"),
             ("Mese prima", "SMS1_M2_PCT"), ("Mese prima, contando gli SDD", "SMS1_SDD_M2_PCT"))),
    Tessera("SMS2_M1_PCT", "Processo di incasso", "Pagamento dopo 2 solleciti", 1,
            (("Importo incassato", "SMS2_M1_EUR"), ("Contando gli SDD", "SMS2_SDD_M1_PCT"),
             ("Mese prima", "SMS2_M2_PCT"), ("Mese prima, contando gli SDD", "SMS2_SDD_M2_PCT")),
            verifica="solleciti"),
    Tessera("SDD_RICARICATI_PCT", "Processo di incasso", "SDD ricaricati dopo fondi insufficienti", 1,
            (("Importo incassato", "SDD_RICARICATI_EUR"),)),
    Tessera("MESSA_MORA_PCT", "Processo di incasso", "Pagamento dopo messa in mora", 1,
            (("Dopo la sospensione", "SOSPENSIONE_PAG_PCT"),), verifica="diffide"),
    Tessera("STRONG_PAG_PCT", "Processo di incasso", "Pagamento dopo strong call", 1,
            (("Importo pagato", "STRONG_PAG_EUR"), ("Esito KO", "STRONG_KO_PCT"),
             ("Senza piano di rientro", "STRONG_SENZA_PDR_PCT"),
             ("Pagato senza piano di rientro", "STRONG_SENZA_PDR_EUR"))),
]
PER_TESSERA = {t.codice: t for t in TESSERE}

# Confronto tra società: solo percentuali (gli importi dipendono dalla dimensione)
CONFRONTO: list[tuple[str, str, int]] = [
    ("SCADUTO_PCT", "Incidenza scaduto", -1),
    ("SCADUTO_M1_PCT", "Incidenza scaduto delle fatture del mese", -1),
    ("CASH_RISK_60", "Cash at risk > 60 gg", -1),
    ("RR_PORT_PCT", "Recovery rate portafoglio", 1),
    ("PUNTUALITA_PCT", "Puntualità di pagamento", 1),
    ("SDD_PCT", "Clienti con SDD", 1),
    ("MESSA_MORA_PCT", "Pagamento dopo messa in mora", 1),
    ("PDR_DEFAULT_PCT", "Piani di rientro in default", -1),
]

# Recovery rate: righe della tabella della pagina Recupero
RECOVERY = [("Portafoglio", "RR_PORT"), ("Attivi, esclusi ultimi 2 mesi", "RR_ATT"),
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
        if t.codice == "RR_PORT_PCT":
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


def quote_scaduto(fasce: dict) -> Optional[list[tuple[str, float]]]:
    """Quote dello scaduto per anzianità dai totali dell'Aging.
    fasce = {intestazione normalizzata: importo}. Ritorna [(fascia, quota)]
    con le quote arrotondate al decimo di punto in modo che la somma sia
    ESATTAMENTE 100,0% (resti più grandi); None se le fasce mancano, il
    totale non è positivo o una fascia è negativa (ripartizione senza senso)."""
    if not any(k in fasce for k, _ in FASCE_AGING):
        return None
    importi = [sum(float(fasce.get(k) or 0.0) for k in chiavi) for _, chiavi in FASCE_INSOLUTO]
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
