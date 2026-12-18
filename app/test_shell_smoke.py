"""
Smoke test della shell (headless, streamlit.testing.v1.AppTest).

Come negli altri repo Bros: script con runner __main__, righe "OK - ...".
Va seminato session_state (authentication_status + utente + ruolo) o la
shell cicla sul login. Il gate di login reale richiede NEWATT_DB_URL e
si salta se manca.

Esecuzione (da dentro app\\):  .venv\\Scripts\\python.exe test_shell_smoke.py
"""
from __future__ import annotations

from streamlit.testing.v1 import AppTest

import auth
import config
import dati_prova as dp
import registro_moduli

dp.senza_postit()


def test_registro():
    codici = set(registro_moduli.PER_CODICE)
    portale = {"G0", "LG", "LG2", "GZ", "GZ2", "MG", "MG2", "UP", "OB", "US", "DC", "HM",
               # Credito: confronto, carica, obiettivi e 3 pagine per società
               "C0", "CU", "CO", *(f"C{s}{p}" for s in "LGM" for p in "PRA")}
    assert codici == portale, codici ^ portale
    assert registro_moduli.url_di(registro_moduli.PER_CODICE["HM"]) == "/"
    assert sum(m.default for m in registro_moduli.MODULI) == 1
    assert all(m.url_path for m in registro_moduli.MODULI if not m.default)
    print("OK - registro: pagina iniziale, panoramica, 3 società, dati, amministrazione, utenti, credito")


def test_shell_login_simulato():
    orig = (auth.require_login, auth.ruolo)
    import kpi_dati
    orig_kpi = (auth.perimetro, kpi_dati.carica_valori, kpi_dati.carica_caricamenti)
    auth.require_login = lambda: "TestAdmin"
    auth.ruolo = lambda u, modulo="kpi": ("admin") if modulo == "kpi" else ""
    auth.moduli = lambda u: ["kpi"]
    auth.admin_gruppo = lambda u: True
    auth.perimetro = lambda u, modulo="kpi": (["lifegate", "gazel", "migliora"]) if modulo == "kpi" else []
    kpi_dati.carica_valori = lambda s: dp.valori_kpi_df(s)
    kpi_dati.carica_caricamenti = lambda s=None: dp.caricamenti_prova()
    try:
        at = AppTest.from_file("app.py", default_timeout=60)
        at.session_state["authentication_status"] = True
        at.session_state["utente_autenticato"] = "TestAdmin"
        at.run()
        assert not at.exception, [str(e.value) for e in at.exception]
        # atterraggio sulla pagina iniziale a satelliti; da lì si entra nei KPI
        assert any("nw-sole" in str(m.value) for m in at.markdown)
        at.switch_page("moduli/gruppo.py")
        at.run()
        assert not at.exception and any("Portale KPI · Gruppo NeWatt" in str(m.value) for m in at.markdown)
        assert at.session_state["ruolo"] == "admin"
        assert at.session_state["perimetro"] == ["lifegate", "gazel", "migliora"]
    finally:
        auth.require_login, auth.ruolo = orig
        (auth.perimetro, kpi_dati.carica_valori, kpi_dati.carica_caricamenti) = orig_kpi
    print("OK - shell con login simulato: pagina iniziale, poi panoramica KPI, 0 eccezioni")


def test_gate_login_reale():
    if not config.newatt_db_url():
        print("SKIP - gate login reale (NEWATT_DB_URL non configurata)")
        return
    at = AppTest.from_file("app.py", default_timeout=60)
    at.run()
    assert not at.exception, [str(e.value) for e in at.exception]
    testo = " ".join(str(m.value) for m in at.markdown)
    assert ">Portale di gruppo</div>" in testo, "schermata di login NeWatt"
    assert "Portale KPI · Gruppo NeWatt" not in testo and "class='mg-k" not in testo and "nw-sole" not in testo, \
        "senza login nessuna vista deve essere renderizzata"
    print("OK - gate login reale: si ferma al login, 0 eccezioni, DB raggiungibile")


if __name__ == "__main__":
    test_registro()
    test_shell_login_simulato()
    test_gate_login_reale()
    print("\nSmoke test shell: TUTTO OK")
