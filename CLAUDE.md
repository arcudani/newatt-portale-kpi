# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Cos'è (da novembre 2026: Portale KPI del gruppo NeWatt)

**Portale KPI NeWatt** (decisione utente 24/11/2026: "portale NeWatt, stessa app"). Grafica NeWatt
(blu notte `#080337`, blu `#0000FF`, Poppins) e a sinistra le tre società del gruppo — **LifeGate
Energy · Gazel · Migliora** — ognuna con una dashboard nei suoi colori e logo (`branding.TEMI`,
`branding.applica_tema`). I KPI vengono dal **foglio DASHBOARD** dell'Excel mensile «Dashboard KPI»
di ogni società (stessi KPI per tutte), caricato in app da admin e caricatori (Daniele, Virginia):
- `kpi_catalogo.py` — 37 **misure** (una per cella: etichetta, M o M-1, unità, natura flusso/stock/
  rapporto) e 20 **tessere** (Livello I e II × Finanziario/Vendite/Cliente; regola: nessuna tessera
  divisa per commodity, il dettaglio luce/gas sta dentro).
- `kpi_import.py` — lettura per **etichetta** (non per cella), titolo «KPI MONITORING <SOCIETÀ>
  <MESE> <ANNO>» → società e mese; `ImportKPIError` con messaggi per chi carica (.xls, csv, protetto,
  danneggiato, senza DASHBOARD, foglio sbagliato) e avvisi (mancanti, #DIV/0!, celle vuote).
- `kpi_dati.py` — IO sul progetto Supabase **`cte-newatt`** (db base `"newatt"`, env `NEWATT_DB_URL`)
  con l'utente di database dedicato **`kpi_portale`** (vede solo `kpi_*`; migrazioni `kpi001`,
  `kpi002`). Storico: ogni Excel = un record `kpi_caricamenti` + `kpi_valori`; ricaricare un mese crea
  una nuova versione (vale l'ultima non annullata, vista `kpi_valori_correnti`); l'admin può annullare.
  I valori sono **year-to-date**: il valore del singolo mese dei flussi si ricava per differenza.
- `ui_kpi.py` — dashboard di società (`pagina_societa`) e panoramica di gruppo (`panoramica`).
- Login su `kpi_utenti` (`auth.py`): ruoli admin / caricatore / lettore, **perimetro** di società
  (vuoto = tutto il gruppo). Gli utenti si creano dalla pagina **Utenti e accessi** (solo admin,
  `moduli/utenti_accessi.py` + `utenti.py`): l'utente nasce senza password e riceve un'email (Brevo
  SMTP: `BREVO_LOGIN`, `BREVO_SMTP_KEY`, `MAIL_FROM`, link su `PORTALE_URL`) con username, società e un
  link personale `/?invito=<token>` (monouso, 7 giorni, nel DB solo lo SHA-256: tabella `kpi_inviti`,
  migrazione `kpi004`) dove sceglie la password (`accesso.py`, gestito in `app.py` PRIMA del login).
  Senza SMTP configurato il link compare in pagina da consegnare a mano. `imposta_pwd.py` resta per
  l'emergenza da riga di comando.
- **Moduli e pagina iniziale**: dopo il login si atterra su `moduli/home.py` (`ui_home.py`: logo NeWatt e moduli
  «satellite»). I moduli stanno in `moduli_portale.py` (KPI online, Credito in arrivo). Profilazione **per modulo**
  in `kpi_utenti_moduli` (migrazione `kpi006`): una riga = modulo abilitato, con ruolo e società (vuoto = tutto il
  gruppo); **nessuna riga = nessun accesso, mai un ruolo di ripiego**. `kpi_utenti.admin_gruppo` gestisce «Utenti e
  accessi», fuori dai moduli. Le pagine non permesse **non si registrano** (`registro_moduli.moduli_visibili`); ruolo e
  società si rileggono dal DB a ogni giro (cache 1'), mai dalla sessione. `kpi_utenti.ruolo/societa` non comandano più.
- **BP Migliora rimosso** (decisione utente 01/12/2026): il codice è nella cronologia git, non va ripristinato.
- **Dati commerciali** (Amministrazione, solo admin: `moduli/dati_commerciali.py` + `kpi_commerciali.py`,
  funzioni pure): **solo** i fogli VENDITE e SWITCH OUT (scelta dell'utente, 01/12/2026) si salvano con
  lo stesso caricamento dei KPI in `kpi_commerciali` (formato lungo, migrazione `kpi005`; per le analisi la
  vista `kpi_commerciali_correnti`). La riga TOTALE è un blocco a parte. Gli altri fogli, compresi quelli con i
  dati dei clienti (SWITCH OUT CON CAUS, CRM FORNITURE…), **non si leggono**. Un Excel per foglio + storico di tutti i mesi.
- Test del portale: `test_kpi.py`, `test_commerciali.py`, `test_moduli.py` (accessi), `test_utenti.py`, `test_formato.py`,
  `test_shell_smoke.py`; Excel fittizio in `dati_prova.workbook_kpi`.

## Comandi (dalla cartella `app/`, con il python della venv)

```bash
python -m streamlit run app.py --server.port 8540     # avvio locale (serve .env con NEWATT_DB_URL)
python run_tests.py                                   # tutta la suite
python imposta_pwd.py Nome                            # emergenza: password da riga di comando
```

Test: **non pytest**, script con `__main__` e righe `OK - ...`, offline e con dati inventati (solo il gate di login
reale tocca il DB). Ogni harness che simula `auth.ruolo`/`perimetro` simula anche `auth.moduli` e `auth.admin_gruppo`.
Il dev server e Streamlit Cloud **non ricaricano i moduli importati**: dopo averli toccati si riavvia.

## Architettura

`app.py`: bridge segreti → `set_page_config` → CSS → `st.navigation` (sempre, subito, una volta: la danza
navigation/login è load-bearing) → gate di login → `pg.run()`. Le viste in `moduli/` sono script top-level: niente
`set_page_config`, login o CSS. Una vista nuova = 1 file + 1 riga in `registro_moduli.MODULI` (campo `area` = modulo).
`db.py`: psycopg 3 con `prepare_threshold=None` (obbligatorio sul Transaction pooler). Migrazioni `kpi###`: solo
additive, RLS attiva con policy solo per `kpi_portale`; si applicano PRIMA del push.

## Riservatezza

Il repo è **pubblico**: nessun numero reale, nome di cliente o agente, segreto. `.xlsx/.csv/.pdf` e `.env` sono
gitignored. I fogli con i dati dei clienti non si leggono e non si aprono nemmeno per prova.

## Deploy

Online su https://newatt-kpi.streamlit.app, checklist in [DEPLOY.md](DEPLOY.md). **Mai push senza conferma esplicita**;
dopo il push serve Reboot app.
