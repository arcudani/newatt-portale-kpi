"""
Registro delle viste del Portale KPI NeWatt — aggiungere una vista = 1 file
in moduli\\ + 1 riga qui (stesso pattern di Bros_ERP e Gas_Monitor).

Sezioni della sidebar:
  * (senza titolo)     — «Tutti i moduli»: la pagina iniziale a satelliti;
  * Gruppo NeWatt      — panoramica delle tre società (ingresso del modulo KPI);
  * LifeGate Energy / Gazel / Migliora — una sezione per società con due
                         voci, «Livello I» e «Livello II» del foglio
                         DASHBOARD, con colori e logo della società;
                         visibili solo alle società del perimetro dell'utente;
  * Dati               — caricamento dell'Excel mensile e obiettivi dei KPI
                         (admin, caricatore: Daniele e Virginia);
  * Amministrazione    — dati commerciali (solo admin del modulo KPI);
  * fuori dal menu     — utenti e accessi, dalla pagina iniziale (solo
                         amministratori di gruppo).

Modulo Credito (area "credito", stesse sezioni): «Confronto società» sotto
Gruppo NeWatt; per ogni società Panoramica, Recupero e Agenzie e agenti; sotto
Dati «Carica credito» e «Obiettivi credito» (admin e caricatori del modulo).
Ruolo e società sono quelli del profilo dell'utente NEL MODULO (parametro
`altri` di moduli_visibili / build_navigation). Nel menu laterale si vedono
solo le pagine del modulo in cui si è entrati (`attivo`): le altre restano
registrate ma nascoste, così i link diretti funzionano.

Ogni vista è uno script-pagina Streamlit: codice top-level, NIENTE
st.set_page_config / login / CSS di base (li fa la shell app.py). Utente,
ruolo e perimetro si leggono da st.session_state["utente_autenticato"] /
["ruolo"] / ["perimetro"].
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import streamlit as st

TUTTI = ("admin", "caricatore", "lettore")
CARICANO = ("admin", "caricatore")
SOLO_ADMIN = ("admin",)

SEZ_HOME = ""                 # senza titolo: la voce «Tutti i moduli» in cima
SEZ_GRUPPO = "Gruppo NeWatt"
SEZ_DATI = "Dati"
SEZ_ADMIN = "Amministrazione"


@dataclass(frozen=True)
class Modulo:
    file: str                 # percorso dello script-pagina, relativo ad app/
    titolo: str
    icona: str
    codice: str               # es. HM, G0, LG/GZ/MG, UP, OB, DC, US
    descrizione: str = ""
    url_path: Optional[str] = None
    sezione: str = SEZ_GRUPPO
    default: bool = False
    attivo: bool = True       # False = segnaposto "in arrivo"
    ruoli: tuple = TUTTI
    societa: Optional[str] = None   # dashboard di una società: visibile solo nel perimetro
    livello: Optional[int] = None   # 1 o 2: livello del foglio DASHBOARD mostrato
    area: str = "kpi"               # modulo del portale (moduli_portale) o "gruppo"
    solo_gruppo: bool = False       # riservata agli amministratori di gruppo
    nascosta: bool = False          # raggiungibile ma fuori dal menu laterale


MODULI: list[Modulo] = [
    # ---------------- Fuori dai moduli ----------------
    Modulo("moduli/home.py", "Tutti i moduli", ":material/apps:", "HM",
           "Pagina iniziale: i moduli del portale", sezione=SEZ_HOME, default=True,
           area="gruppo"),
    # ---------------- Portale KPI del gruppo ----------------
    Modulo("moduli/gruppo.py", "Panoramica gruppo", ":material/hub:", "G0",
           "Le società del gruppo NeWatt in un colpo d'occhio",
           url_path="panoramica", sezione=SEZ_GRUPPO),
    # una sezione per società, due voci: Livello I (url storico, es. /gazel) e Livello II
    Modulo("moduli/kpi_lifegate.py", "Livello I", ":material/looks_one:", "LG",
           "KPI di Livello I di LifeGate Energy", url_path="lifegate",
           sezione="LifeGate Energy", societa="lifegate", livello=1),
    Modulo("moduli/kpi_lifegate_l2.py", "Livello II", ":material/looks_two:", "LG2",
           "KPI di Livello II di LifeGate Energy", url_path="lifegate-livello-2",
           sezione="LifeGate Energy", societa="lifegate", livello=2),
    Modulo("moduli/kpi_gazel.py", "Livello I", ":material/looks_one:", "GZ",
           "KPI di Livello I di Gazel", url_path="gazel",
           sezione="Gazel", societa="gazel", livello=1),
    Modulo("moduli/kpi_gazel_l2.py", "Livello II", ":material/looks_two:", "GZ2",
           "KPI di Livello II di Gazel", url_path="gazel-livello-2",
           sezione="Gazel", societa="gazel", livello=2),
    Modulo("moduli/kpi_migliora.py", "Livello I", ":material/looks_one:", "MG",
           "KPI di Livello I di Migliora", url_path="migliora",
           sezione="Migliora", societa="migliora", livello=1),
    Modulo("moduli/kpi_migliora_l2.py", "Livello II", ":material/looks_two:", "MG2",
           "KPI di Livello II di Migliora", url_path="migliora-livello-2",
           sezione="Migliora", societa="migliora", livello=2),
    Modulo("moduli/carica_kpi.py", "Carica KPI", ":material/upload_file:", "UP",
           "Caricamento dell'Excel mensile «Dashboard KPI» e storico dei caricamenti",
           url_path="carica", sezione=SEZ_DATI, ruoli=CARICANO),
    Modulo("moduli/obiettivi_kpi.py", "Obiettivi KPI", ":material/flag:", "OB",
           "Soglie obiettivo del semaforo per ogni KPI e società",
           url_path="obiettivi", sezione=SEZ_DATI, ruoli=CARICANO),
    Modulo("moduli/utenti_accessi.py", "Utenti e accessi", ":material/manage_accounts:", "US",
           "Utenti, moduli, profili e società; inviti di accesso via email",
           url_path="utenti", sezione=SEZ_HOME, area="gruppo", solo_gruppo=True,
           nascosta=True),
    Modulo("moduli/dati_commerciali.py", "Dati commerciali", ":material/storefront:", "DC",
           "Vendite e switch out per agente, con Excel per foglio",
           url_path="dati-commerciali", sezione=SEZ_ADMIN, ruoli=SOLO_ADMIN),
    # ---------------- Modulo Credito ----------------
    Modulo("moduli/credito_gruppo.py", "Confronto società", ":material/compare_arrows:", "C0",
           "Le società del gruppo a confronto sui KPI del credito",
           url_path="credito", sezione=SEZ_GRUPPO, area="credito"),
    *[Modulo(f"moduli/credito_{s}{suf}.py", titolo, icona, f"C{s[0].upper()}{cod}", f"{titolo} del credito di {nome}",
             url_path=f"credito-{s}{suf.replace('_', '-')}", sezione=nome, societa=s, area="credito")
      for s, nome in (("lifegate", "LifeGate Energy"), ("gazel", "Gazel"), ("migliora", "Migliora"))
      for suf, titolo, icona, cod in (("", "Panoramica", ":material/dashboard:", "P"),
                                      ("_recupero", "Recupero", ":material/currency_exchange:", "R"),
                                      ("_agenzie", "Agenzie e agenti", ":material/groups:", "A"))],
    Modulo("moduli/carica_credito.py", "Carica credito", ":material/upload_file:", "CU",
           "Caricamento dell'Excel mensile «KPI CREDITO» e storico dei caricamenti",
           url_path="carica-credito", sezione=SEZ_DATI, ruoli=CARICANO, area="credito"),
    Modulo("moduli/obiettivi_credito.py", "Obiettivi credito", ":material/flag:", "CO",
           "Obiettivi dei KPI del credito per società e anno (frecce verdi e rosse)",
           url_path="obiettivi-credito", sezione=SEZ_DATI, ruoli=CARICANO, area="credito"),
]
PER_CODICE = {m.codice: m for m in MODULI}
PER_CREDITO = {m.societa: m for m in MODULI if m.area == "credito" and m.societa and m.codice.endswith("P")}
PER_URL = {("" if m.default else m.url_path): m for m in MODULI}


def area_di(url_path: str) -> str:
    """Modulo (kpi, credito) o "gruppo" della pagina con questo url."""
    m = PER_URL.get(url_path or "")
    return m.area if m else "gruppo"


PER_SOCIETA = {m.societa: m for m in MODULI if m.societa and m.livello == 1}   # atterraggio
PER_SOCIETA_LIVELLO = {(m.societa, m.livello): m for m in MODULI if m.societa}
URL_PIENE = {"" if m.default else m.url_path for m in MODULI if m.area == "gruppo"}   # senza menu laterale


def url_di(m: Modulo) -> str:
    if m.default:
        return "/"
    return "/" + (m.url_path or Path(m.file).stem)


def moduli_visibili(ruolo: str, perimetro: Optional[list] = None, gruppo: bool = False,
                    altri: Optional[dict] = None) -> list[Modulo]:
    """Pagine a cui l'utente può accedere (le altre non si registrano proprio):
    quelle di ogni modulo per il suo profilo in quel modulo (ruolo vuoto =
    nessuna), le pagine di società solo nel perimetro del modulo (None =
    nessun filtro, prima del login); la pagina iniziale sempre; utenti e
    accessi solo con gruppo=True. ruolo/perimetro = modulo KPI; altri =
    {"credito": (ruolo, perimetro)}."""
    profili = {"kpi": (ruolo, perimetro), **(altri or {})}

    def ammessa(m: Modulo) -> bool:
        r, p = profili[m.area]
        return r in m.ruoli and (m.societa is None or p is None or m.societa in p)

    return [m for m in MODULI
            if (m.area == "gruppo" and (gruppo or not m.solo_gruppo))
            or (m.area in profili and ammessa(m))]


def build_navigation(ruolo: str, perimetro: Optional[list] = None, gruppo: bool = False,
                     altri: Optional[dict] = None, attivo: str = "kpi") -> dict[str, list]:
    """Argomento di st.navigation: {sezione: [st.Page, ...]}.
    Prima del login si chiama con ruolo "admin", gruppo=True e tutti i moduli
    (nav nascosta, pagine mai eseguite): deve conoscere tutte le pagine perché
    un URL profondo sopravviva al login. Ruolo vuoto = nessuna pagina del modulo.
    Nel menu laterale compaiono solo le pagine del modulo `attivo`: quelle
    degli altri moduli restano registrate (raggiungibili dalla pagina iniziale)
    ma nascoste, nella sezione senza titolo."""
    sezioni: dict[str, list] = {}
    for m in moduli_visibili(ruolo, perimetro, gruppo, altri):
        titolo = m.titolo if m.attivo else f"{m.titolo} · in arrivo"
        kwargs = dict(title=titolo, icon=m.icona, default=m.default)
        sezione = m.sezione
        if m.nascosta or m.area not in ("gruppo", attivo):
            kwargs["visibility"] = "hidden"
            if m.area not in ("gruppo", attivo):
                sezione = SEZ_HOME
        if m.url_path:
            kwargs["url_path"] = m.url_path
        sezioni.setdefault(sezione, []).append(st.Page(m.file, **kwargs))
    return sezioni
