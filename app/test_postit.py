"""
Test dei post-it sui KPI (nessun DB): validazione, permesso verificato nella
stessa istruzione che scrive, comandi solo per chi è abilitato, post-it nelle
pagine dei due moduli.

Esecuzione (da dentro app\\):  .venv\\Scripts\\python.exe test_postit.py
"""
from __future__ import annotations

import re
from contextlib import contextmanager
from pathlib import Path

import pandas as pd
from streamlit.testing.v1 import AppTest

import auth
import branding
import db
import postit_dati as pdt
import ui_postit
from postit_dati import Chiave

# le funzioni vere, prima che test_credito e test_kpi le sostituiscano (dati_prova.senza_postit)
CARICA_VERA, PUO_VERO = pdt.carica, auth.puo_postit
import test_credito as tc  # noqa: E402

CH = Chiave("credito", "gazel", "SCADUTO_PCT", 2026, 11, "Incidenza scaduto")


class _Conn:
    """Connessione finta: registra le istruzioni, risponde `riga`."""

    def __init__(self, riga):
        self.riga, self.viste = riga, []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def transaction(self):
        return self

    def execute(self, sql, params=None):
        assert sql.count("%s") == len(params), (sql.count("%s"), len(params))
        self.viste.append((sql, params))
        return self

    def fetchone(self):
        return self.riga


@contextmanager
def _db(riga):
    orig, conn = db.connect, _Conn(riga)
    db.connect = lambda *a, **k: conn
    try:
        yield conn
    finally:
        db.connect = orig


def _post(**k) -> dict:
    return {"id": 1, "codice": "SCADUTO_PCT", "anno": 2026, "mese": 11, "testo": "Nota <b>finta</b>",
            "autore": "Tester", "nome_autore": "Mario Rossi",
            "creato_il": pd.Timestamp("2026-12-16 23:30", tz="UTC"), **k}


def test_scrittura_e_permessi():
    assert pdt.pulisci("  riga 1  \n riga 2 ") == "riga 1\n riga 2"
    for vuoto in ("", "   \n ", None):
        try:
            pdt.pulisci(vuoto)
            raise AssertionError("testo vuoto accettato")
        except ValueError as e:
            assert "Scrivi il testo" in str(e)
    try:
        pdt.pulisci("x" * (pdt.MAX_TESTO + 1))
        raise AssertionError("testo troppo lungo accettato")
    except ValueError as e:
        assert "401" in str(e)
    pdt.carica = CARICA_VERA              # con la cache da svuotare dopo ogni scrittura
    with _db({"id": 7}) as c:
        pdt.aggiungi(CH, " ciao ", "Tester")
        pdt.rimuovi(7, "Tester")
    (ins, p_ins), (upd, p_upd) = c.viste
    assert p_ins == ("credito", "gazel", "SCADUTO_PCT", 2026, 11, "ciao", "Tester", "Tester", "credito", "gazel")
    # permesso nel DB, nella stessa istruzione: attivo, abilitato, modulo e società del profilo
    for sql in (ins, upd):
        for pezzo in ("EXISTS", "u.attivo", "u.postit", "m.modulo =", "ANY (m.societa)"):
            assert pezzo in sql, pezzo
    assert upd.startswith("UPDATE") and "rimosso_il = now()" in upd and p_upd == ("Tester", 7, "Tester")
    assert "lower(p.autore) = lower(u.username) OR m.ruolo = 'admin'" in upd, "il suo, o amministratore del modulo"
    with _db(None):                       # nessuna riga scritta = non abilitato
        for azione in (lambda: pdt.aggiungi(CH, "ciao", "Altro"), lambda: pdt.rimuovi(7, "Altro")):
            try:
                azione()
                raise AssertionError("scritto senza permesso")
            except pdt.PostitNonPermesso:
                pass
    # la migrazione dà a kpi_portale solo lettura, inserimento e le due colonne della rimozione
    sql = Path(__file__).with_name("migrations").joinpath("kpi009_postit.sql").read_text(encoding="utf-8")
    grant = re.findall(r"^grant (.+?) on public\.kpi_postit to kpi_portale", sql, re.M)
    assert grant == ["select, insert", "update (rimosso_da, rimosso_il)"], grant
    assert "postit boolean not null default false" in sql, "nessuno abilitato in partenza"
    assert f"between 1 and {pdt.MAX_TESTO}" in sql
    print("OK - scrittura: testo validato, permesso verificato nel DB a ogni scrittura, si toglie senza cancellare")


def test_lettura():
    orig, righe = pdt.carica, [_post(), _post(id=2, mese=10), _post(id=3, codice="PEC_PCT")]
    try:
        pdt.carica = lambda m, s: righe if (m, s) == ("credito", "gazel") else []
        assert [p["id"] for p in pdt.di(CH)] == [1], "solo quel KPI e quel mese"
        assert pdt.di(Chiave("kpi", "gazel", "SCADUTO_PCT", 2026, 11)) == [], "un altro modulo"
        voci = ui_postit.voci(CH)
        assert voci == [("Nota <b>finta</b>", "Mario Rossi · 17/12/2026")], "data nel fuso di Roma"
        html = branding.postit([("a\n<i>b</i>", "F")])
        assert "a<br>&lt;i&gt;b&lt;/i&gt;" in html and branding.postit([]) == ""
        pdt.carica = lambda m, s: (_ for _ in ()).throw(RuntimeError("giù"))
        assert pdt.di(CH) == [], "database giù: i KPI si vedono lo stesso"
    finally:
        pdt.carica = orig
    oq = db.query
    try:
        auth._postit.clear()
        db.query = lambda *a, **k: [(True,)]
        assert PUO_VERO("Tester") and not PUO_VERO("")
        for risposta in ([], [(False,)]):
            auth._postit.clear()
            db.query = lambda *a, r=risposta, **k: r
            assert not PUO_VERO("Tester")
        auth._postit.clear()
        db.query = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("giù"))
        assert not PUO_VERO("Tester"), "nel dubbio no"
    finally:
        db.query = oq
        auth._postit.clear()
    print("OK - lettura: per KPI, modulo e mese; testo con escape; database giù = nessun post-it, nessun errore")


@contextmanager
def _scenario(abilitato: bool, righe=()):
    orig = (auth.puo_postit, pdt.carica)
    auth.puo_postit = lambda u: abilitato
    pdt.carica = lambda m, s: [r for r in righe if r.get("modulo", "credito") == m and s == "gazel"]
    try:
        yield
    finally:
        auth.puo_postit, pdt.carica = orig


def _pulsanti(at) -> set:
    return {b.key for b in at.button if str(b.key).startswith("postit_")}


def _credito(pagina: str, modo: bool) -> AppTest:
    """Pagina del Credito (dati di test_credito), con la modalità post-it accesa o no."""
    orig = AppTest.from_file
    AppTest.from_file = lambda *a, **k: _con_modo(orig(*a, **k), modo)
    try:
        return tc._pagina(pagina)
    finally:
        AppTest.from_file = orig


def _con_modo(at, modo):
    at.session_state[ui_postit.MODO] = modo
    return at


def test_pagine():
    righe = [_post(), _post(id=2, codice="P_AGING", testo="Aging finto"),
             _post(id=3, codice="PDR_DEFAULT_PCT", testo="Rientro finto"),
             _post(id=4, codice="P_AGENZIE", testo="Agenzie finte"),
             _post(id=5, codice="P_RECOVERY", testo="Recovery finto")]
    attesi = {"moduli/credito_gazel.py": ("Nota &lt;b&gt;finta", "Aging finto", "Rientro finto"),
              "moduli/credito_gazel_recupero.py": ("Aging finto", "Recovery finto"),
              "moduli/credito_gazel_agenzie.py": ("Agenzie finte",),
              "moduli/credito_gruppo.py": ("Nota &lt;b&gt;finta", "Rientro finto")}
    for pagina, testi in attesi.items():
        # chi non è abilitato legge, ma non ha né interruttore né pulsanti (anche con la sessione forzata)
        with _scenario(False, righe):
            at = _credito(pagina, True)
        assert not at.exception, (pagina, [str(e.value)[:300] for e in at.exception])
        t = tc._testo(at)
        assert all(x in t for x in testi), (pagina, testi)
        assert not _pulsanti(at) and not [x for x in at.toggle if x.key == ui_postit.MODO], pagina
        # abilitato: interruttore sempre, pulsanti solo in modalità post-it
        with _scenario(True, righe):
            spento, acceso = _credito(pagina, False), _credito(pagina, True)
        assert [x for x in spento.toggle if x.key == ui_postit.MODO] and not _pulsanti(spento), pagina
        assert not acceso.exception and _pulsanti(acceso), (pagina, [str(e.value)[:300] for e in acceso.exception])
    with _scenario(True):
        at = _credito("moduli/credito_gazel.py", True)
    import credito_catalogo as cc
    assert _pulsanti(at) == {*(f"postit_credito_gazel_{t.codice}" for t in cc.TESSERE),
                             "postit_credito_gazel_P_AGING"}, "un pulsante per ogni KPI"
    # confronto società: tabella normale da spenta; da accesa un pulsante sotto ogni valore, stessi dati
    with _scenario(True, righe):
        spento, acceso = _credito("moduli/credito_gruppo.py", False), _credito("moduli/credito_gruppo.py", True)
    assert "<table class='cr-conf'>" in tc._testo(spento) and "<table class='cr-conf'>" not in tc._testo(acceso)
    assert _pulsanti(acceso) == {f"postit_credito_gazel_{codice}" for codice, _, _ in cc.CONFRONTO}, _pulsanti(acceso)
    assert all(x in tc._testo(acceso) for x in ("Rientro finto", "class='mg-pn'", "Piani di rientro in default"))
    print("OK - pagine del Credito: post-it visibili a tutti, comandi solo a chi è abilitato e in modalità post-it; "
          "nel confronto un pulsante sotto ogni valore")


def test_pagine_kpi():
    import kpi_catalogo as kc
    import test_kpi as tk
    righe = [_post(modulo="kpi", codice="EBITDA", mese=10, testo="Ebitda finto")]
    for pagina in ("moduli/gruppo.py", "moduli/kpi_gazel.py"):
        with _scenario(False, righe):
            at = tk._portale(pagina)
        assert not at.exception and "Ebitda finto" in tk._testo(at) and not _pulsanti(at), pagina
    with _scenario(True, righe):
        at = tk._portale("moduli/kpi_gazel_l2.py", stato={ui_postit.MODO: True})
    assert not at.exception
    assert _pulsanti(at) == {f"postit_kpi_gazel_{t.codice}" for t in kc.TESSERE if t.livello == 2}
    # panoramica di gruppo: da accesa un pulsante per riquadro, e quei riquadri non sono più collegamenti
    import ui_kpi
    with _scenario(True, righe):
        spento = tk._portale("moduli/gruppo.py")
        acceso = tk._portale("moduli/gruppo.py", stato={ui_postit.MODO: True})
    assert not acceso.exception and "Ebitda finto" in tk._testo(acceso)
    assert _pulsanti(acceso) == {f"postit_kpi_gazel_{c}" for c in ui_kpi.TESSERE_PANORAMICA}, _pulsanti(acceso)
    assert len(spento.get("page_link")) - len(acceso.get("page_link")) == len(ui_kpi.TESSERE_PANORAMICA)
    assert "Modalità post-it accesa" in tk._testo(acceso) and "Modalità post-it accesa" not in tk._testo(spento)
    print("OK - pagine KPI: lo stesso post-it nella panoramica di gruppo e nella pagina della società; "
          "in modalità post-it i riquadri della panoramica hanno il pulsante")


def _mini():
    import streamlit as st
    import ui_postit
    from postit_dati import Chiave
    st.session_state["utente_autenticato"] = "Tester"
    ui_postit.contenuto(Chiave("credito", "gazel", "SCADUTO_PCT", 2026, 11, "Incidenza scaduto"))


def test_finestra():
    righe = [_post(), _post(id=2, autore="Altro", nome_autore="Lucia Bianchi")]
    fatti = []
    orig = (auth.ruolo, pdt.aggiungi, pdt.rimuovi)
    pdt.aggiungi = lambda ch, testo, u: fatti.append((ch.codice, pdt.pulisci(testo), u))
    pdt.rimuovi = lambda i, u: fatti.append((i, u))
    try:
        for ruolo, togli in (("lettore", {1}), ("admin", {1, 2})):
            auth.ruolo = lambda u, m="kpi", r=ruolo: r
            with _scenario(True, righe):
                at = AppTest.from_function(_mini, default_timeout=60).run()
            assert not at.exception, [str(e.value)[:300] for e in at.exception]
            assert {int(b.key.rsplit("_", 1)[1]) for b in at.button if "togli" in b.key} == togli, ruolo
        with _scenario(True, righe):
            at.button(key="postit_aggiungi").click().run()
            assert at.error and "Scrivi il testo" in at.error[0].value and not fatti
            at.text_area[0].set_value("Commento finto")
            at.button(key="postit_aggiungi").click().run()
            at.button(key="postit_togli_2").click().run()
            assert fatti == [("SCADUTO_PCT", "Commento finto", "Tester"), (2, "Tester")], fatti
            # abilitazione tolta mentre la finestra è aperta
            pdt.aggiungi = lambda *a: (_ for _ in ()).throw(pdt.PostitNonPermesso("Non sei abilitato"))
            at.text_area[0].set_value("x")
            at.button(key="postit_aggiungi").click().run()
            assert "Non sei abilitato" in at.error[0].value
    finally:
        auth.ruolo, pdt.aggiungi, pdt.rimuovi = orig
    print("OK - finestra: aggiunge, toglie i propri (l'amministratore del modulo tutti), errori leggibili")


if __name__ == "__main__":
    test_scrittura_e_permessi()
    test_lettura()
    test_pagine()
    test_pagine_kpi()
    test_finestra()
    print("\nTutti i test dei post-it OK")
