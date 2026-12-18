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
  **Ricaricare un mese già caricato** (KPI e Credito): la pagina mostra il caricamento in uso (`*_dati.in_uso`)
  e chiede la spunta «Confermo: sostituisco i dati» (`ui_kpi.conferma_sostituzione`); i dati nuovi prendono
  per intero il posto dei vecchi nelle pagine, il vecchio resta nello storico come «sostituito»
  (`ui_kpi.stati_caricamenti`) e torna «in uso» se l'admin annulla il nuovo. Niente DELETE: il ruolo non l'ha.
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
  «satellite»). I moduli stanno in `moduli_portale.py` (KPI e Credito online). Profilazione **per modulo**
  in `kpi_utenti_moduli` (migrazione `kpi006`): una riga = modulo abilitato, con ruolo e società (vuoto = tutto il
  gruppo); **nessuna riga = nessun accesso, mai un ruolo di ripiego**. `kpi_utenti.admin_gruppo` gestisce «Utenti e
  accessi», fuori dai moduli. Le pagine non permesse **non si registrano** (`registro_moduli.moduli_visibili`); ruolo e
  società si rileggono dal DB a ogni giro (cache 1'), mai dalla sessione. `kpi_utenti.ruolo/societa` non comandano più.
  Nel menu laterale ci sono solo le pagine del **modulo attivo** (`st.session_state["_modulo_attivo"]`, ricavato
  dall'URL con `registro_moduli.area_di`; se cambia, un solo `st.rerun()` come nella danza del login): le pagine degli
  altri moduli restano registrate ma nascoste, così i link diretti e i satelliti funzionano.
- **Modulo Credito** (dicembre 2026; area `"credito"`, profilo proprio in `kpi_utenti_moduli`): Excel mensile
  «KPI CREDITO», **stesso formato per le tre società**, caricato da admin e caricatori del modulo.
  - `credito_catalogo.py` — 39 voci del DASHBOARD cercate **per etichetta** (valore a destra o sotto, anche dopo
    le righe di descrizione e «Percentuale / Importo»; importo accanto, «originariamente scaduto» dei recovery rate;
    una riga per anno `SCADUTO_<anno>_*`), 15 riquadri in 3 famiglie (Business, Qualità base clienti, Processo di
    incasso), KPI del confronto, KPI con obiettivo. **Mese del report = ultimo mese chiuso** (M-1 del file: il file
    del 02/12 è il report di novembre). **Formato = file dell'11/12/2026** (cartella Drive `E_KPI\CREDITO`):
    recovery rate «(Attivi)» al posto del «PORTFOLIO», Sistema Cliente in euro, messa in mora M-1 e M-2, insoluto
    del mese SDD + PagoPA, eventi del mese a M-1. Differenze tra società gestite: LifeGate scrive lo scaduto dei
    soli attivi (etichetta alternativa → nota «Solo clienti attivi», niente confronto con le agenzie), «AGENZIA»
    al singolare, colonna Aging «cash at risk», DIFFIDE col periodo; Gazel DIFFIDE a blocchi per mese.
    Il seguito delle etichette a prefisso (`nota_resto`: «(Periodo osservato …)», «(Attivi)») è salvato come nota
    del KPI e mostrato nel riquadro. **La colonna NOTE del DASHBOARD non si legge mai** (cita clienti per nome).
  - **Gli Excel si aprono in streaming** (`kpi_import._apri`: `read_only=True` + `reset_dimensions()`), sia KPI sia
    Credito: dei fogli non richiesti non si legge una cella. Aperto per intero un file costa ~60 MB di RAM per MB e
    l'11/12/2026 un file da 40 MB ha fatto cadere l'app su SCC («Oh no», nessun log). Limiti: `MAX_FILE_MB` = 100
    (uguale a `maxUploadSize` nei due `config.toml`), griglie a 5.000 righe, Aging a 200.000: oltre, un avviso.
  - `file_condivisi.py` — **invio TEMPORANEO di un file intero** a chi sviluppa (riquadro «Invia il file a Daniele»
    in Carica credito, per i file con struttura nuova). È l'unico punto in cui un file resta salvato per intero,
    quindi anche con dati di clienti: tabelle `file_condivisi` + `file_condivisi_pezzi` (bytea da 1 MB, migrazione
    `file_condivisi_temporaneo`). **Si accende e si spegne dal DB, senza push**: il riquadro compare solo se
    `kpi_portale` ha INSERT su `file_condivisi_pezzi` (`REVOKE INSERT` = spento). Il portale scrive i pezzi ma non
    può rileggerli; lo scarico si fa dal PC con `_logs\scarica_file_condiviso.py` (serve un GRANT SELECT
    temporaneo), poi le righe si cancellano. Da rimuovere del tutto quando non serve più.
  - `credito_import.py` — legge SOLO DASHBOARD, DIFFIDE E SOSPENSIONI, PERFORMANCE AGENZIE e i **totali** dell'Aging
    (somme per fascia e conteggi: nessuna riga di cliente esce dal parser); INSOLUTO SU PORTAFOGLIO non si apre.
    `verifiche()` confronta i KPI del DASHBOARD con i fogli di dettaglio (✓ quadra / ⚠ da controllare).
  - `credito_dati.py` — tabelle `credito_caricamenti` / `credito_valori` / `credito_dettaglio` + viste
    `*_correnti` (migrazione `kpi007`, stessa logica a versioni dei KPI) e `credito_obiettivi` (`kpi008`).
  - `ui_credito.py` + `moduli/credito_*.py`: Confronto società (ingresso), per società Panoramica / Recupero /
    Agenzie e agenti, Carica credito, **Obiettivi credito**.
  - **Obiettivi**: per società × anno × KPI (verso, obiettivo, soglia di attenzione facoltativa), stessa logica pura
    di `kpi_obiettivi`. Dove c'è un obiettivo compare una **freccia colorata** (`branding.freccia_obiettivo`): ▲/▼ =
    valore sopra/sotto l'obiettivo, verde in target, giallo tra soglia e obiettivo, rosso fuori obiettivo — nello
    stato dei riquadri, nelle righe di dettaglio, nella tabella dei recovery rate e nel confronto. I KPI del «mese
    prima» (`_M2`) usano l'obiettivo del loro `_M1` (`credito_catalogo.codice_obiettivo`): si scrive una volta sola.
- **BP Migliora rimosso** (decisione utente 01/12/2026): il codice è nella cronologia git, non va ripristinato.
- **Dati commerciali** (Amministrazione, solo admin: `moduli/dati_commerciali.py` + `kpi_commerciali.py`,
  funzioni pure): **solo** i fogli VENDITE e SWITCH OUT (scelta dell'utente, 01/12/2026) si salvano con
  lo stesso caricamento dei KPI in `kpi_commerciali` (formato lungo, migrazione `kpi005`; per le analisi la
  vista `kpi_commerciali_correnti`). La riga TOTALE è un blocco a parte. Gli altri fogli, compresi quelli con i
  dati dei clienti (SWITCH OUT CON CAUS, CRM FORNITURE…), **non si leggono**. Un Excel per foglio + storico di tutti i mesi.
- **Aging attivi / cessati / totale** (17/12/2026): il foglio Aging ha i soli clienti ATTIVI; gli attivi e i
  CESSATI per fascia stanno nella tabella «AGING MIGRATION RATE» del DASHBOARD (`credito_import.leggi_aging_clienti`:
  ultima data comune ai due blocchi, solo numeri sotto le intestazioni note). In `credito_dettaglio` sono i blocchi
  `totali` (foglio Aging), `attivi`, `cessati`; `credito_catalogo.parti_aging` li unisce: **totale = attivi +
  cessati**, mostrato in Panoramica e Recupero con i due come dettaglio. Un report salvato prima non ha i cessati
  (`completo` = False): resta «Solo clienti attivi» finché non si ricarica il file. Variazioni solo tra perimetri
  uguali; con una fascia negativa niente quote.
- **Piani di rientro**: rate da pagare, pagate e loro rapporto vengono dal foglio DIFFIDE E SOSPENSIONI
  (`credito_import.piani_rientro`), calcolati a video dal dettaglio salvato: riquadro e Confronto.
- **Post-it sui KPI** (`postit_dati.py`, `ui_postit.py`, tabella `kpi_postit`, migrazione `kpi009`): commento su un KPI
  di una società, modulo e mese del report. Lo legge chi vede il KPI; lo scrive solo chi ha `kpi_utenti.postit`
  (colonna «Post-it» in Utenti e accessi), accendendo **Modalità post-it** nel menu laterale. Il permesso si verifica
  nell'INSERT/UPDATE stesso. Si toglie senza cancellare. Pagina nuova: `vm["chiave_postit"]` per i riquadri,
  `ui_postit.pannello` per i pannelli. Nei test delle pagine: `dati_prova.senza_postit()`.
  Aspetto: foglietto adesivo (`branding.postit`, CSS `.mg-post .mg-pn`), sempre **nel flusso** sotto i valori, mai
  sovrapposto ai dati. In modalità post-it il **Confronto società** del Credito si disegna a righe di Streamlit
  (`cr_confp`, stesso contenuto della tabella) per avere il pulsante sotto ogni valore, e nella **Panoramica di
  gruppo** i riquadri non sono collegamenti (resta solo il pulsante). Verificato anche su Streamlit 1.67.
- **Insoluto per anzianità**: il riquadro «% Insoluto» (KPI, Livello I) mostra una barra al 100% con 4 fasce
  (entro 30, 30–60, 60–90, oltre 90 gg; `credito_catalogo.FASCE_INSOLUTO`, quote arrotondate in modo che la somma
  sia esattamente 100,0%). I dati sono i **soli totali dell'Aging del modulo Credito** (`credito_dati.carica_aging`
  → `ripartizione_scaduto`) e le quote sono sullo scaduto **totale** (attivi + cessati; importi al posto delle quote se
  una fascia è negativa): vale il report Credito dello stesso mese del report KPI o, se manca, del mese prima;
  altrimenti resta una nota. È l'unico punto in cui il modulo KPI legge tabelle `credito_*` (solo percentuali).
- **Confronto con il mese prima** (KPI e Credito): ogni riquadro ha la riga «▲/▼ … vs <mese>» («= invariato» se
  uguale). Per i flussi da inizio anno il confronto è tra i valori dei SOLI mesi (`ui_kpi._solo_mese`, per mese di
  competenza: servono tre report di fila, altrimenti resta la nota «Nel solo mese di …»). Le righe di dettaglio hanno
  la piccola variazione accanto al valore (`ui_kpi.delta_breve`, `vm["split_delta"]`; non per le righe di un flusso
  né per massimo/minimo); nel Credito è verde/rossa solo per i codici con un verso definito (`CODICI_OBIETTIVO`).
- **Linea dell'andamento**: `ui_kpi._serie` + `ui_kpi.andamento` → `branding.andamento`: tutto lo storico caricato
  (max `MESI_ANDAMENTO` = 36 mesi), un punto per mese di calendario con il valore scritto sopra e il mese sotto (oltre
  `MAX_ETICHETTE` = 6 mesi i numeri sono uno ogni due o più, e nei riquadri stretti uno sì e uno no: classe `alt` +
  container query); tutti i valori al passaggio del mouse; per i flussi è il valore di ogni singolo mese. Ogni
  report caricato aggiunge un punto.
- **Gas in Smc**: nel riquadro «Energia venduta» sotto i MWh del gas c'è l'equivalente in Smc, con il PCS
  convenzionale ARERA 0,03852 GJ/Smc (`kpi_catalogo.SMC_PER_MWH` ≈ 93,46 Smc/MWh); il dato salvato resta in MWh.
- Test del portale: `test_kpi.py`, `test_commerciali.py`, `test_moduli.py` (accessi), `test_utenti.py`, `test_formato.py`,
  `test_shell_smoke.py`, `test_credito.py`, `test_postit.py`; Excel fittizi in `dati_prova.workbook_kpi` e `dati_prova.workbook_credito`.

## Comandi (dalla cartella `app/`, con il python della venv)

```bash
python -m streamlit run app.py --server.port 8540     # avvio locale (serve .env con NEWATT_DB_URL)
python run_tests.py                                   # tutta la suite
python imposta_pwd.py Nome                            # emergenza: password da riga di comando
```

Test: **non pytest**, script con `__main__` e righe `OK - ...`, offline e con dati inventati (solo il gate di login
reale tocca il DB). Ogni harness che simula `auth.ruolo`/`perimetro` simula anche `auth.moduli` e `auth.admin_gruppo`;
`auth.ruolo` e `auth.perimetro` prendono il modulo come secondo argomento (`lambda u, modulo="kpi": …`).
Sul PC di sviluppo Smart App Control di Windows blocca a tratti la DLL di psycopg («no pq wrapper available»): è un
blocco locale, si rilancia il test.
Il dev server e Streamlit Cloud **non ricaricano i moduli importati**: dopo averli toccati si riavvia.

## Architettura

`app.py`: bridge segreti → `set_page_config` → CSS → `st.navigation` (sempre, subito, una volta: la danza
navigation/login è load-bearing) → gate di login → `pg.run()`. Le viste in `moduli/` sono script top-level: niente
`set_page_config`, login o CSS. Una vista nuova = 1 file + 1 riga in `registro_moduli.MODULI` (campo `area` = modulo).
`db.py`: psycopg 3 con `prepare_threshold=None` (obbligatorio sul Transaction pooler). Migrazioni `kpi###`: solo
additive, RLS attiva con policy solo per `kpi_portale` (tabelle `kpi_*` e `credito_*`); si applicano PRIMA del push.

## Riservatezza

Il repo è **pubblico**: nessun numero reale, nome di cliente o agente, segreto. `.xlsx/.csv/.pdf` e `.env` sono
gitignored. I fogli con i dati dei clienti non si leggono e non si aprono nemmeno per prova. Nel database del
Credito non entra nessun dato di cliente (codici, nomi, CF, POD): dall'Aging solo somme e conteggi; restano i nomi
di agenzie e agenti di PERFORMANCE AGENZIE, come per i dati commerciali.

## Deploy

Online su https://newatt-kpi.streamlit.app, checklist in [DEPLOY.md](DEPLOY.md). **Mai push senza conferma esplicita**;
dopo il push serve Reboot app.
