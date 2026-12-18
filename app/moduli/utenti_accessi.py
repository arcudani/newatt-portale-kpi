"""
Utenti e accessi — solo amministratori di gruppo, fuori dai moduli.

* Nuovo utente: anagrafica e, per OGNI modulo, se entra, con quale profilo e
  per quali società. Alla creazione parte l'email con moduli, profili e link
  personale per scegliere la password (utenti.py; nessuna password per email).
* Utenti: tabella modificabile (profilo e società per modulo, amministratore
  di gruppo, attivo); si salvano solo le righe cambiate.
* Nuovo link: reinvia l'invito o fa reimpostare una password dimenticata.
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

import auth
import branding
import kpi_catalogo as kc
import moduli_portale as mp
import registro_moduli
import utenti

io = st.session_state.get("utente_autenticato", "")
if not st.session_state.get("admin_gruppo"):      # difesa in più: la pagina non è nemmeno registrata
    st.error("Pagina riservata agli amministratori di gruppo.")
    st.stop()

st.page_link(registro_moduli.PER_CODICE["HM"].file, label="Tutti i moduli", icon=":material/arrow_back:")
st.markdown(branding.testata("Utenti e accessi", "Chi entra, in quali moduli e per quali società", "",
                             tema="newatt"), unsafe_allow_html=True)
st.markdown(
    "<div class='mg-dom'>Per ogni <b>modulo</b> scegli se l'utente entra, con quale <b>profilo</b> e per quali "
    "<b>società</b> (per esempio KPI solo Gazel, Credito nessun accesso). Alla creazione l'utente riceve "
    "un'email con i suoi moduli e un <b>link personale</b> per scegliere la password: vale una sola volta, "
    f"per {utenti.GIORNI_VALIDITA} giorni. Nessuna password viaggia per email.</div>", unsafe_allow_html=True)

if not utenti.email_configurata():
    st.warning("L'invio delle email non è ancora configurato (BREVO_LOGIN, BREVO_SMTP_KEY, MAIL_FROM "
               "nei segreti): gli utenti si creano lo stesso e il link di accesso compare qui, da "
               "consegnare a mano.")


def _svuota_cache_auth() -> None:
    for f in (auth.load_credentials, auth._profilo, auth._canonical_username, auth._postit):
        f.clear()


def _esito(chiave: str) -> None:
    """Mostra (una volta) l'esito salvato prima del rerun."""
    es = st.session_state.pop(chiave, None)
    if not es:
        return
    (st.success if es["ok"] else st.warning)(es["msg"])
    if es.get("link"):
        st.code(es["link"], language=None)


try:
    righe = utenti.elenco()
except Exception as e:  # noqa: BLE001
    st.error(f"📡 Impossibile leggere gli utenti dal database: {e}")
    st.stop()
per_username = {r["username"]: r for r in righe}
NOMI_SOCIETA = {s: kc.SOCIETA[s] for s in kc.ORDINE_SOCIETA}
NOMI_BREVI = {"lifegate": "LifeGate", "gazel": "Gazel", "migliora": "Migliora"}   # tabella compatta
NESSUNO = "nessun accesso"
PROFILI = [NESSUNO, *(utenti.NOME_RUOLO[r] for r in utenti.RUOLI)]
RUOLO_DI = {utenti.NOME_RUOLO[r]: r for r in utenti.RUOLI}

# ---------------------------------------------------------------- nuovo utente
with st.container(key="panel_nuovo_utente"):
    st.markdown("<div class='mg-panel-title'>Nuovo utente</div>", unsafe_allow_html=True)
    _esito("ut_esito_nuovo")
    c1, c2, c3 = st.columns(3)
    nome = c1.text_input("Nome e cognome", key="ut_nome", placeholder="Mario Rossi")
    username = c2.text_input("Username", key="ut_username", placeholder="MarioRossi",
                             help="Con questo nome entra nel portale (maiuscole e minuscole indifferenti).")
    email = c3.text_input("Email", key="ut_email", placeholder="mario.rossi@azienda.it")
    st.markdown("<div style='font-weight:600;margin-bottom:6px'>Moduli abilitati</div>", unsafe_allow_html=True)
    scelti: dict = {}
    for col, m in zip(st.columns(len(mp.MODULI)), mp.MODULI):
        with col, st.container(border=True, key=f"ut_mod_{m.codice}"):
            attivo = st.toggle(f"**{m.nome}**" + ("" if m.online else " · in arrivo"), value=False,
                               key=f"ut_on_{m.codice}", help=m.descrizione)
            ruolo = st.selectbox("Profilo nel modulo", utenti.RUOLI, key=f"ut_ruolo_{m.codice}",
                                 format_func=utenti.NOME_RUOLO.get, disabled=not attivo,
                                 help="\n\n".join(utenti.DESCRIZIONE_RUOLO[r] for r in utenti.RUOLI))
            tutto = st.checkbox("Tutto il gruppo", value=False, key=f"ut_tutto_{m.codice}", disabled=not attivo,
                                help="Vede tutte le società, anche quelle che entreranno in futuro.")
            societa = st.multiselect("Società visibili nel modulo", list(NOMI_SOCIETA),
                                     key=f"ut_societa_{m.codice}", format_func=NOMI_SOCIETA.get,
                                     disabled=not attivo or tutto, placeholder="Scegli una o più società")
            if attivo:
                scelti[m.codice] = {"ruolo": ruolo, "societa": list(NOMI_SOCIETA) if tutto else societa}
    gruppo = st.checkbox("Amministratore di gruppo", value=False, key="ut_gruppo",
                         help="Gestisce utenti e accessi di tutti i moduli. Non dà da solo l'accesso ai moduli.")
    postit = st.checkbox("Può scrivere post-it sui KPI", value=False, key="ut_postit",
                         help="Aggiunge commenti ai KPI dei moduli e delle società che vede. Li leggono tutti "
                              "quelli che vedono lo stesso KPI.")
    if st.button("Crea utente e invia l'email", type="primary", key="ut_crea"):
        errori = utenti.valida_nuovo(username, nome, email, scelti, gruppo, per_username)
        for err in errori:
            st.error(err)
        if not errori:
            try:
                token, scade = utenti.crea_utente(username, nome, email, scelti, gruppo, io, postit)
            except Exception as e:  # noqa: BLE001
                st.error(f"**Utente non creato**, nessuna modifica salvata: {e}")
            else:
                nuovo = {"username": username.strip(), "nome": nome.strip(), "email": email.strip(),
                         "moduli": scelti, "admin_gruppo": gruppo}
                inviata, msg = utenti.manda_invito(token, scade, nuovo)
                st.session_state["ut_esito_nuovo"] = {
                    "ok": inviata, "msg": f"Utente **{nuovo['username']}** creato. {msg}",
                    "link": None if inviata else utenti.link_invito(token)}
                for k in ("ut_nome", "ut_username", "ut_email", "ut_gruppo", "ut_postit",
                          *(f"ut_{x}_{c}" for c in mp.CODICI for x in ("on", "ruolo", "tutto", "societa"))):
                    st.session_state.pop(k, None)
                _svuota_cache_auth()
                st.rerun()

# ---------------------------------------------------------------- elenco
with st.container(key="panel_utenti"):
    st.markdown("<div class='mg-panel-title'>Utenti</div>", unsafe_allow_html=True)
    _esito("ut_esito_elenco")


    def _riga(r: dict) -> dict:
        x = {"username": r["username"], "Nome": r["nome"]}
        for m in mp.MODULI:
            acc = (r["moduli"] or {}).get(m.codice)
            x[m.nome] = utenti.NOME_RUOLO[acc["ruolo"]] if acc else NESSUNO
            # «tutto il gruppo» (vuoto in DB) si vede con tutte le società spuntate
            x[f"{m.nome} · società"] = ([s for s in kc.ORDINE_SOCIETA
                                         if not acc["societa"] or s in acc["societa"]] if acc else [])
        return {**x, "Gruppo": bool(r["admin_gruppo"]), "Post-it": bool(r["postit"]), "Attivo": bool(r["attivo"]),
                "Accesso": utenti.stato_accesso(bool(r["ha_password"]), r if r.get("scade_il") else None),
                "Email": r["email"]}


    tabella = pd.DataFrame([_riga(r) for r in righe]).set_index("username")
    config_moduli: dict = {}
    for m in mp.MODULI:
        config_moduli[m.nome] = st.column_config.SelectboxColumn(
            m.nome, options=PROFILI, required=True, width=118,
            help=m.descrizione + ("" if m.online else " (in arrivo: vale da quando il modulo sarà online)"))
        config_moduli[f"{m.nome} · società"] = st.column_config.MultiselectColumn(
            f"{m.nome} · società", options=list(NOMI_SOCIETA), format_func=NOMI_BREVI.get, width=185,
            help="Tutte spuntate = tutto il gruppo")
    modificata = st.data_editor(
        tabella, key="ut_editor", num_rows="fixed", width="stretch", disabled=["Accesso"],
        column_config={
            "_index": st.column_config.TextColumn("Username", width=90),
            "Nome": st.column_config.TextColumn("Nome", width=115, required=True),
            **config_moduli,
            "Gruppo": st.column_config.CheckboxColumn("Gruppo", width=62,
                                                      help="Amministratore di gruppo: gestisce utenti e accessi"),
            "Post-it": st.column_config.CheckboxColumn("Post-it", width=62, help="Può scrivere post-it sui KPI dei "
                                                       "moduli e delle società che vede"),
            "Attivo": st.column_config.CheckboxColumn("Attivo", width=56, help="Disattivo = non può più entrare"),
            "Accesso": st.column_config.TextColumn("Accesso", width=150),
            "Email": st.column_config.TextColumn("Email", width=200),
        })

    modifiche, errori = [], []
    for username_, r in modificata.iterrows():
        prima = tabella.loc[username_]
        diversa = False
        for c in tabella.columns:
            a, b = r[c], prima[c]
            if c.endswith("· società"):
                a, b = sorted(a or []), sorted(b or [])
            diversa = diversa or a != b
        if not diversa:
            continue
        moduli_r: dict = {}
        for m in mp.MODULI:
            if r[m.nome] == NESSUNO:
                continue
            soc = list(r[f"{m.nome} · società"] or [])
            if not soc:
                errori.append(f"{username_}: per il modulo {m.nome} scegli almeno una società.")
            moduli_r[m.codice] = {"ruolo": RUOLO_DI[r[m.nome]], "societa": soc}
        if not str(r["Nome"] or "").strip():
            errori.append(f"{username_}: il nome non può essere vuoto.")
        if r["Email"] and not utenti._RE_EMAIL.match(str(r["Email"]).strip()):
            errori.append(f"{username_}: email non valida.")
        if username_.lower() == io.lower() and not (r["Gruppo"] and r["Attivo"]):
            errori.append("Non puoi toglierti da solo il ruolo di amministratore di gruppo o disattivarti.")
        modifiche.append({"username": username_, "nome": str(r["Nome"] or "").strip(),
                          "email": str(r["Email"] or "").strip(), "moduli": moduli_r,
                          "admin_gruppo": bool(r["Gruppo"]), "attivo": bool(r["Attivo"]), "postit": bool(r["Post-it"])})
    for err in errori:
        st.error(err)
    c_info, c_btn = st.columns([3, 1], vertical_alignment="center")
    c_info.caption(f"{len(righe)} utenti · " + (f"{len(modifiche)} da salvare" if modifiche
                                                 else "nessuna modifica"))
    if c_btn.button("Salva modifiche", type="primary", key="ut_salva", width="stretch",
                    disabled=bool(errori) or not modifiche):
        try:
            utenti.aggiorna_utenti(modifiche)
        except Exception as e:  # noqa: BLE001
            st.error(f"**Salvataggio non riuscito**, nessuna modifica applicata: {e}")
        else:
            _svuota_cache_auth()
            st.session_state["ut_esito_elenco"] = {
                "ok": True, "msg": f"Salvate le modifiche a {len(modifiche)} utenti. Valgono entro un minuto, "
                                   "anche per chi è già dentro."}
            st.session_state.pop("ut_editor", None)
            st.rerun()

# ---------------------------------------------------------------- nuovo link
with st.container(key="panel_link"):
    st.markdown("<div class='mg-panel-title'>Nuovo link di accesso</div>", unsafe_allow_html=True)
    st.markdown("<div class='mg-dom' style='margin:0 0 10px'>Per chi non ha ricevuto l'email, ha il link "
                "scaduto o ha dimenticato la password: il nuovo link sostituisce i precedenti.</div>",
                unsafe_allow_html=True)
    _esito("ut_esito_link")
    attivi = [r for r in righe if r["attivo"]]
    if modifiche:
        st.info("Prima salva le modifiche della tabella «Utenti» (per esempio un'email appena "
                "scritta): il link usa i dati salvati.")
    if attivi:
        c1, c2 = st.columns([2, 1], vertical_alignment="bottom")
        scelto = c1.selectbox("Utente", [r["username"] for r in attivi], key="ut_link_utente",
                              format_func=lambda u: f"{per_username[u]['nome'] or u} ({u})"
                                                    + ("" if per_username[u]["email"] else " · senza email"))
        if c2.button("Invia nuovo link", key="ut_link_btn", width="stretch", disabled=bool(modifiche)):
            r = per_username[scelto]
            try:
                token, scade = utenti.nuovo_invito(scelto, io)
            except Exception as e:  # noqa: BLE001
                st.error(f"Link non creato: {e}")
            else:
                if r["email"]:
                    inviata, msg = utenti.manda_invito(token, scade, dict(r),
                                                       reimpostazione=bool(r["ha_password"]))
                else:
                    inviata, msg = False, "L'utente non ha un'email: consegna tu il link qui sotto."
                st.session_state["ut_esito_link"] = {
                    "ok": inviata, "msg": msg, "link": None if inviata else utenti.link_invito(token)}
                st.rerun()
