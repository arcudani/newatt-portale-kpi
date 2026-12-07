-- ============================================================
-- Migrazione kpi007 — modulo Credito: storico dei caricamenti mensili.
-- Database: progetto Supabase `cte-newatt` (lo stesso dei KPI: utenti e
-- profili restano in kpi_utenti / kpi_utenti_moduli, modulo 'credito').
-- Solo additiva; idempotente.
--
-- Un Excel «KPI CREDITO» al mese per società, stesso formato per tutte.
--   credito_caricamenti  un record per file caricato (chi, quando, file);
--                        stesso mese caricato due volte = due versioni,
--                        vale l'ultima non annullata
--   credito_valori       i KPI del foglio DASHBOARD, uno per codice
--                        (il catalogo dei codici è nel codice dell'app)
--   credito_dettaglio    i fogli di dettaglio in formato lungo, una riga per
--                        dato: DIFFIDE E SOSPENSIONI, PERFORMANCE AGENZIE
--                        (per agenzia/agente) e AGING (SOLO la riga dei
--                        totali per fascia)
--   *_correnti           viste: ultima versione non annullata per società e mese
--
-- NESSUN dato di cliente: i fogli per cliente (Aging per codice cliente,
-- INSOLUTO SU PORTAFOGLIO) non si salvano; di Aging solo i totali.
-- RLS deny-all per anon/authenticated; aperto solo al ruolo kpi_portale.
-- ============================================================

create table if not exists public.credito_caricamenti (
    id             bigint generated always as identity primary key,
    societa        text     not null check (societa in ('lifegate', 'gazel', 'migliora')),
    anno           smallint not null check (anno between 2020 and 2100),
    mese           smallint not null check (mese between 1 and 12),   -- mese del report
    data_rif       date,                                  -- data dell'Aging (es. 02/12/2026)
    titolo_excel   text     not null default '',          -- es. «CREDITO GAZEL»
    file_nome      text     not null default '',
    file_sha256    text     not null default '',
    n_valori       integer  not null default 0,
    caricato_da    text     not null,
    caricato_il    timestamptz not null default now(),
    annullato      boolean  not null default false,
    note           text     not null default ''
);
create index if not exists credito_caricamenti_periodo
    on public.credito_caricamenti (societa, anno, mese, id desc);
comment on table public.credito_caricamenti is
    'Modulo Credito: un record per ogni Excel caricato; vale l''ultima versione non annullata del mese.';

create table if not exists public.credito_valori (
    caricamento_id bigint  not null references public.credito_caricamenti (id) on delete cascade,
    codice         text    not null,                      -- es. CASH_AT_RISK_60, SCADUTO_PCT_M1
    valore         numeric,                               -- NULL = cella vuota o non numerica
    testo          text    not null default '',
    primary key (caricamento_id, codice)
);
comment on table public.credito_valori is
    'Modulo Credito: KPI del foglio DASHBOARD per caricamento e codice.';

create table if not exists public.credito_dettaglio (
    id             bigint generated always as identity primary key,
    caricamento_id bigint   not null references public.credito_caricamenti (id) on delete cascade,
    foglio         text     not null check (foglio in ('DIFFIDE E SOSPENSIONI', 'PERFORMANCE AGENZIE', 'AGING')),
    blocco         text     not null,                     -- es. diffide | sospensioni | piani,
                                                          -- storico | m-2 …, totali
    ordine         integer  not null,                     -- riga nel foglio
    gruppo         text     not null default '',          -- agenzia, se la riga è di un agente
    nome           text     not null,                     -- voce, agenzia o agente
    posizione      smallint not null,                     -- colonna nel foglio
    colonna        text     not null,
    valore         numeric,
    testo          text     not null default '',
    unique (caricamento_id, foglio, blocco, ordine, posizione)
);
comment on table public.credito_dettaglio is
    'Modulo Credito: fogli di dettaglio aggregati (diffide, agenzie/agenti, totali Aging). Nessun dato di cliente.';

create or replace view public.credito_valori_correnti
with (security_invoker = true) as
select c.societa, c.anno, c.mese, c.data_rif, c.id as caricamento_id, c.caricato_il, c.caricato_da,
       v.codice, v.valore, v.testo
from public.credito_caricamenti c
join public.credito_valori v on v.caricamento_id = c.id
where not c.annullato
  and c.id = (select max(c2.id) from public.credito_caricamenti c2
              where c2.societa = c.societa and c2.anno = c.anno and c2.mese = c.mese
                and not c2.annullato);

create or replace view public.credito_dettaglio_correnti
with (security_invoker = true) as
select c.societa, c.anno, c.mese, c.data_rif, c.id as caricamento_id, c.caricato_il, c.caricato_da,
       d.foglio, d.blocco, d.ordine, d.gruppo, d.nome, d.posizione, d.colonna, d.valore, d.testo
from public.credito_caricamenti c
join public.credito_dettaglio d on d.caricamento_id = c.id
where not c.annullato
  and c.id = (select max(c2.id) from public.credito_caricamenti c2
              where c2.societa = c.societa and c2.anno = c.anno and c2.mese = c.mese
                and not c2.annullato);

alter table public.credito_caricamenti enable row level security;
alter table public.credito_valori enable row level security;
alter table public.credito_dettaglio enable row level security;
revoke all on public.credito_caricamenti, public.credito_valori, public.credito_dettaglio,
              public.credito_valori_correnti, public.credito_dettaglio_correnti
    from anon, authenticated;

grant select, insert, update on public.credito_caricamenti to kpi_portale;   -- update = annullo
grant select, insert on public.credito_valori, public.credito_dettaglio to kpi_portale;
grant select on public.credito_valori_correnti, public.credito_dettaglio_correnti to kpi_portale;
grant usage, select on all sequences in schema public to kpi_portale;

drop policy if exists kpi_portale_tutto on public.credito_caricamenti;
create policy kpi_portale_tutto on public.credito_caricamenti
    for all to kpi_portale using (true) with check (true);
drop policy if exists kpi_portale_tutto on public.credito_valori;
create policy kpi_portale_tutto on public.credito_valori
    for all to kpi_portale using (true) with check (true);
drop policy if exists kpi_portale_tutto on public.credito_dettaglio;
create policy kpi_portale_tutto on public.credito_dettaglio
    for all to kpi_portale using (true) with check (true);
