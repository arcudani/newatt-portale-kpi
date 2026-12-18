"""
Test degli accessi per modulo e della pagina iniziale (nessun DB): profili,
pagine registrate, amministratore di gruppo, satelliti.

Esecuzione (da dentro app\\):  .venv\\Scripts\\python.exe test_moduli.py
"""
from __future__ import annotations

from contextlib import contextmanager

import pandas as pd
import streamlit as st
from streamlit.testing.v1 import AppTest

import auth
import credito_dati as cd
import dati_prova as dp
import db
import kpi_dati
import moduli_portale as mp
import registro_moduli as rm
import ui_home
import utenti

dp.senza_postit()

# (admin_gruppo, modulo, ruolo, societa) come li restituisce la query di auth._profilo
DB = {"Solo_kpi": [(False, "kpi", "lettore", ["gazel"])],
      "Solo_credito": [(False, "credito", "admin", [])],
      "Due": [(False, "kpi", "caricatore", []), (False, "credito", "lettore", ["lifegate"])],
      "Gruppo": [(True, None, None, None)],
      "Tutto": [(True, "kpi", "admin", []), (True, "credito", "admin", [])]}


@contextmanager
def _db_finto():
    orig = db.query
    db.query = lambda sql, p=None, base="newatt": DB.get(p[0], []) if "kpi_utenti_moduli" in sql else []
    auth._profilo.clear()
    try:
        yield
    finally:
        db.query = orig
        auth._profilo.clear()


def test_profili():
    with _db_finto():
        assert (auth.ruolo("Solo_kpi"), auth.perimetro("Solo_kpi")) == ("lettore", ["gazel"])
        assert (auth.ruolo("Solo_kpi", "credito"), auth.perimetro("Solo_kpi", "credito")) == ("", [])
        # amministratore del SOLO credito: nessun ruolo e nessuna società nei KPI
        assert (auth.ruolo("Solo_credito"), auth.perimetro("Solo_credito")) == ("", [])
        assert auth.ruolo("Solo_credito", "credito") == "admin" and not auth.admin_gruppo("Solo_credito")
        assert auth.perimetro("Due") == ["lifegate", "gazel", "migliora"]      # vuoto in DB = tutto il gruppo
        assert auth.perimetro("Due", "credito") == ["lifegate"], "società indipendenti per modulo"
        assert auth.moduli("Due") == ["kpi", "credito"] and auth.moduli("Gruppo") == []
        assert auth.admin_gruppo("Gruppo") and auth.ruolo("Gruppo") == "", "gestire gli utenti non apre i moduli"
        for u in ("Inesistente", "", None):        # disattivati compresi: la query filtra gli attivi
            assert auth._profilo(u) is None and auth.ruolo(u) == "" and auth.perimetro(u) == []
            assert auth.moduli(u) == [] and not auth.admin_gruppo(u)
    print("OK - profili per modulo: nessun accesso di ripiego, società indipendenti, gruppo separato dai moduli")


def _codici(*a, **k):
    return {m.codice for m in rm.moduli_visibili(*a, **k)}


def test_pagine_registrate():
    assert _codici("", []) == {"HM"}, "senza profilo KPI solo la pagina iniziale"
    assert _codici("", [], True) == {"HM", "US"}
    assert _codici("lettore", ["gazel"]) == {"HM", "G0", "GZ", "GZ2"}
    admin = _codici("admin", ["lifegate", "gazel", "migliora"])
    assert "DC" in admin and "US" not in admin, "l'admin di un modulo non gestisce gli utenti"
    for ruolo in ("admin", "caricatore", "lettore", ""):
        for gruppo in (True, False):
            assert all(m.area in ("kpi", "gruppo") for m in rm.moduli_visibili(ruolo, None, gruppo))
    assert rm.url_di(rm.PER_CODICE["HM"]) == "/" and rm.url_di(rm.PER_CODICE["G0"]) == "/panoramica"
    assert sum(m.default for m in rm.MODULI) == 1 and rm.URL_PIENE == {"", "utenti"}
    # Credito: pagine per ruolo e società del SUO profilo, indipendenti dai KPI
    cr = {"credito": ("lettore", ["lifegate"])}
    assert _codici("", [], altri=cr) == {"HM", "C0", "CLP", "CLR", "CLA"}
    assert {"CU", "CO"} <= _codici("", [], altri={"credito": ("caricatore", ["gazel"])}), \
        "chi carica definisce anche gli obiettivi"
    assert _codici("lettore", ["gazel"], altri={"credito": ("", [])}) == {"HM", "G0", "GZ", "GZ2"}
    tutte = _codici("admin", ["lifegate", "gazel", "migliora"],
                    altri={"credito": ("admin", ["lifegate", "gazel", "migliora"])})
    assert {"C0", "CU", "CO", "CGP", "CMA"} <= tutte
    assert rm.area_di("credito-gazel-recupero") == "credito" and rm.area_di("panoramica") == "kpi"
    # nel menu solo le pagine del modulo attivo: le altre registrate ma nascoste
    nav = rm.build_navigation("admin", ["gazel"], altri={"credito": ("admin", ["gazel"])}, attivo="credito")
    conta = {sez: len(pp) for sez, pp in nav.items()}
    assert conta == {"": 7, "Gruppo NeWatt": 1, "Gazel": 3, "Dati": 2}, conta    # le 6 KPI nascoste in ""
    for m in mp.MODULI:
        assert not m.online or m.ingresso in rm.PER_CODICE, "un modulo online ha una pagina d'ingresso"
    print("OK - pagine registrate per profilo: niente ripieghi, utenti solo al gruppo")


def _app(utente: str, pagina: str | None = None, sessione=None) -> AppTest:
    st.cache_data.clear()
    orig = (auth.require_login, kpi_dati.carica_valori, kpi_dati.carica_obiettivi,
            cd.carica_valori, cd.carica_dettaglio, cd.carica_caricamenti, cd.carica_obiettivi)
    auth.require_login = lambda: utente
    cd.carica_obiettivi = lambda s: pd.DataFrame(columns=cd.COLONNE_OBIETTIVI)
    cd.carica_valori = lambda s: pd.DataFrame(columns=cd.COLONNE_VALORI)
    cd.carica_dettaglio = lambda s: pd.DataFrame(columns=cd.COLONNE_DETTAGLIO)
    cd.carica_caricamenti = lambda s=None: pd.DataFrame(columns=cd.COLONNE_CARICAMENTI)
    kpi_dati.carica_valori = lambda s: dp.valori_kpi_df().iloc[0:0]
    kpi_dati.carica_obiettivi = lambda s: pd.DataFrame(columns=kpi_dati.COLONNE_OBIETTIVI)
    try:
        with _db_finto():
            at = AppTest.from_file("app.py", default_timeout=120)
            at.session_state["authentication_status"] = True
            at.session_state["utente_autenticato"] = utente
            for k, v in (sessione or {}).items():
                at.session_state[k] = v
            at.run()
            if pagina:
                at.switch_page(pagina)
                at.run()
            return at
    finally:
        (auth.require_login, kpi_dati.carica_valori, kpi_dati.carica_obiettivi,
         cd.carica_valori, cd.carica_dettaglio, cd.carica_caricamenti, cd.carica_obiettivi) = orig


def _testo(at) -> str:
    return " ".join(str(x.value) for x in [*at.markdown, *at.error, *at.info])


def test_home():
    at = _app("Tutto", sessione={"name": "Mario Rossi"})
    t = _testo(at)
    assert not at.exception, [str(e.value)[:300] for e in at.exception]
    assert "Ciao Mario, dove vuoi entrare?" in t and "nw-sole" in t and "Portale di gruppo" in t
    assert "nw-sat entra" in t and ">KPI<" in t and ">Credito<" in t and "nw-sat arrivo" not in t
    link = [x.proto.label for x in at.get("page_link")]
    assert link == ["Entra in KPI", "Entra in Credito", "Utenti e accessi"], link
    # non abilitato: lucchetto e nessun collegamento
    at = _app("Solo_credito")
    t = _testo(at)
    assert not at.exception and "nw-sat lucchetto" in t and "nw-sat entra" in t
    assert [x.proto.label for x in at.get("page_link")] == ["Entra in Credito"],         "KPI bloccato, Credito aperto, nessun accesso agli utenti"
    at = _app("Solo_kpi", sessione={"name": "<b>x</b> y"})
    assert "Ciao &lt;b&gt;x&lt;/b&gt;" in _testo(at), "nome sempre con escape"
    assert [x.proto.label for x in at.get("page_link")] == ["Entra in KPI"]
    for n in (1, 2, 3, 6):
        p = ui_home.posizioni(n)
        assert len(set(p)) == n and all(10 < x < 90 and 0 < y < 100 for x, y in p), "spazio per i moduli futuri"
    assert [mp.stato(m, []) for m in mp.MODULI] == ["lucchetto", "lucchetto"]
    print("OK - pagina iniziale: satelliti entra / lucchetto / in arrivo, utenti solo al gruppo")


def _arriva(utente: str, pagina: str, sessione=None) -> str:
    """Testo mostrato provando ad aprire la pagina (anche se non registrata)."""
    try:
        return _testo(_app(utente, pagina, sessione))
    except Exception:  # noqa: BLE001 — pagina non registrata: AppTest la rifiuta
        return ""


def test_nessun_accesso_abusivo():
    vecchia = {"ruolo": "admin", "perimetro": ["lifegate", "gazel", "migliora"], "admin_gruppo": True,
               "moduli": ["kpi"]}
    for pagina, segno in (("moduli/gruppo.py", "Portale KPI · Gruppo NeWatt"),
                          ("moduli/kpi_gazel.py", "Cruscotto KPI · Gazel"),
                          ("moduli/dati_commerciali.py", "Vendite e switch out per agente"),
                          ("moduli/carica_kpi.py", "Nuovo caricamento"),
                          ("moduli/utenti_accessi.py", "Chi entra, in quali moduli")):
        # anche con una sessione rimasta da amministratore (accesso appena tolto)
        assert segno not in _arriva("Solo_credito", pagina, vecchia), pagina
    # già al PRIMO giro con la sessione vecchia il menu segue il DB, non la sessione
    visti, orig = [], rm.build_navigation
    rm.build_navigation = lambda *a, **k: (visti.append(a), orig(*a, **k))[1]
    try:
        _app("Solo_credito", sessione=vecchia)
    finally:
        rm.build_navigation = orig
    assert visti and all(tuple(v[:3]) == ("", [], False) for v in visti), visti
    assert "Cruscotto KPI · Gazel" in _arriva("Solo_kpi", "moduli/kpi_gazel.py"), "controprova: chi può entra"
    assert "Cruscotto KPI · LifeGate" not in _arriva("Solo_kpi", "moduli/kpi_lifegate.py"), "società fuori perimetro"
    assert "Chi entra, in quali moduli" not in _arriva("Due", "moduli/utenti_accessi.py", vecchia)
    # Credito: stesso controllo, con il ruolo e le società del profilo Credito
    assert "Credito · Gazel" not in _arriva("Solo_kpi", "moduli/credito_gazel.py", vecchia)
    assert "Credito · LifeGate Energy" in _arriva("Due", "moduli/credito_lifegate.py"), "controprova"
    assert "Credito · Gazel" not in _arriva("Due", "moduli/credito_gazel.py", vecchia), "fuori perimetro"
    assert "Nuovo caricamento" not in _arriva("Due", "moduli/carica_credito.py", vecchia), "il lettore non carica"
    assert "Nuovo caricamento" in _arriva("Solo_credito", "moduli/carica_credito.py"), "controprova admin"
    assert "Obiettivi credito" not in _arriva("Due", "moduli/obiettivi_credito.py", vecchia), \
        "il lettore non tocca gli obiettivi"
    assert "Obiettivi credito" in _arriva("Solo_credito", "moduli/obiettivi_credito.py"), "controprova admin"
    print("OK - nessun accesso abusivo: pagine fuori profilo non aperte, nemmeno con una sessione vecchia")


def test_uscita_e_disattivati():
    """Il gate vero (auth.require_login), con un authenticator finto."""
    class Finto:
        def login(self, **k):
            pass

        def logout(self, etichetta, **k):
            st.button(etichetta, key="esci_prova")

    DB_COPIA = dict(DB)
    orig = (auth.get_authenticator, auth._canonical_username, db.query)
    auth.get_authenticator = lambda: Finto()
    auth._canonical_username = lambda n: n
    try:
        for utente, pagina, in_barra in (("Tutto", None, False), ("Tutto", "moduli/kpi_gazel.py", True)):
            st.cache_data.clear()
            db.query = lambda sql, p=None, base="newatt": DB.get(p[0], []) if "kpi_utenti_moduli" in sql else []
            auth._profilo.clear()
            o2 = (kpi_dati.carica_valori, kpi_dati.carica_caricamenti, kpi_dati.carica_obiettivi)
            kpi_dati.carica_valori = lambda s: dp.valori_kpi_df()
            kpi_dati.carica_caricamenti = lambda s=None: dp.caricamenti_prova()
            kpi_dati.carica_obiettivi = lambda s: pd.DataFrame(columns=kpi_dati.COLONNE_OBIETTIVI)
            try:
                at = AppTest.from_file("app.py", default_timeout=120)
                at.session_state["authentication_status"] = True
                at.session_state["username"] = at.session_state["utente_autenticato"] = utente
                at.run()
                if pagina:
                    at.switch_page(pagina)
                    at.run()
            finally:
                kpi_dati.carica_valori, kpi_dati.carica_caricamenti, kpi_dati.carica_obiettivi = o2
            assert not at.exception, [str(e.value)[:300] for e in at.exception]
            assert len([b for b in at.button if b.label == "Esci"]) == 1, "si può sempre uscire, una volta sola"
            assert (len([b for b in at.sidebar.button if b.label == "Esci"]) == 1) is in_barra
        # disattivato a sessione aperta: nessuna pagina, solo l'uscita
        st.cache_data.clear()
        DB.pop("Tutto")
        auth._profilo.clear()
        at = AppTest.from_file("app.py", default_timeout=120)
        at.session_state["authentication_status"] = True
        at.session_state["username"] = at.session_state["utente_autenticato"] = "Tutto"
        at.run()
        assert not at.exception and "non è più attivo" in _testo(at) and "nw-sole" not in _testo(at)
        assert [b.label for b in at.button] == ["Esci"]
    finally:
        auth.get_authenticator, auth._canonical_username, db.query = orig
        DB.clear()
        DB.update(DB_COPIA)
        auth._profilo.clear()
    print("OK - uscita sempre presente (in alto nella home, nel menu nei moduli); disattivato = fuori subito")


class _Conn:
    def __init__(self, admin=1):
        self.log, self.admin, self.annullata = [], admin, False

    @contextmanager
    def transaction(self):
        try:
            yield
        except Exception:
            self.annullata = True
            raise

    def execute(self, sql, p=None):
        self.log.append((" ".join(sql.split()), p))
        return self

    def fetchone(self):
        return {"n": self.admin}


def _con(conn, f):
    orig = db.connect

    @contextmanager
    def finta(**k):
        yield conn
    db.connect = finta
    try:
        return f()
    finally:
        db.connect = orig


def test_scrittura_profili():
    kpi = {"kpi": {"ruolo": "lettore", "societa": ["gazel"]}}
    c = _Conn()
    _con(c, lambda: utenti.crea_utente(" Mario ", "M R", "m@x.it", kpi, False, "io"))
    ins = [p for s, p in c.log if "INTO public.kpi_utenti_moduli" in s]
    assert ins == [("Mario", "kpi", "lettore", ["gazel"])], "una riga per modulo abilitato, niente Credito"
    assert not any("password" in s.lower() for s, _ in c.log), "l'utente nasce senza password"
    # modifica: i moduli tolti si cancellano
    c = _Conn()
    m = {"username": "Mario", "nome": "M", "email": "", "moduli": kpi, "admin_gruppo": False, "attivo": True,
         "postit": True}
    _con(c, lambda: utenti.aggiorna_utenti([m]))
    assert ("Mario", ["kpi"]) in [p for s, p in c.log if s.startswith("DELETE FROM public.kpi_utenti_moduli")]
    assert ("M", "", False, True, True, "Mario") in [p for s, p in c.log if "postit = %s" in s]
    # elenco vuoto di società = errore, mai «tutto il gruppo»
    for cattivi in ({"kpi": {"ruolo": "lettore", "societa": []}}, {"kpi": {"ruolo": "capo", "societa": ["gazel"]}},
                    {"paghe": {"ruolo": "lettore", "societa": ["gazel"]}},
                    {"kpi": {"ruolo": "lettore", "societa": ["altra"]}}):
        c = _Conn()
        try:
            _con(c, lambda: utenti.aggiorna_utenti([{**m, "moduli": cattivi}]))
            raise AssertionError(cattivi)
        except ValueError:
            assert c.annullata and not any("INTO public.kpi_utenti_moduli" in s for s, _ in c.log)
    # ultimo amministratore di gruppo: tutto annullato
    c = _Conn(admin=0)
    try:
        _con(c, lambda: utenti.aggiorna_utenti([m]))
        raise AssertionError("doveva rifiutare")
    except ValueError as e:
        assert "almeno un amministratore di gruppo" in str(e) and c.annullata
    print("OK - scrittura profili: moduli tolti cancellati, elenchi vuoti rifiutati, resta sempre un amministratore")


if __name__ == "__main__":
    test_profili()
    test_pagine_registrate()
    test_home()
    test_nessun_accesso_abusivo()
    test_scrittura_profili()
    test_uscita_e_disattivati()
    print("\nTutti i test dei moduli OK")
