-- ============================================================
-- Migrazione kpi005 — storico dei dati commerciali.
-- Database: progetto Supabase `cte-newatt`. Solo additiva; idempotente.
--
-- Una riga per dato dei fogli VENDITE e SWITCH OUT (dati per
-- agente/agenzia), legata allo stesso caricamento mensile dei KPI: versioni e
-- annullo valgono per entrambi e nulla si sovrascrive. Nessun altro foglio si
-- salva, tanto meno quelli con i dati dei clienti.
--   blocco  riepilogo | dettaglio | totale | mensile
--           (la riga TOTALE è separata: sommando il dettaglio non si conta
--           due volte)
-- Per le analisi: vista kpi_commerciali_correnti (ultima versione non
-- annullata di ogni società e mese).
-- ============================================================

create table if not exists public.kpi_commerciali (
    id             bigint generated always as identity primary key,
    caricamento_id bigint   not null references public.kpi_caricamenti (id) on delete cascade,
    foglio         text     not null check (foglio in ('VENDITE', 'SWITCH OUT')),
    blocco         text     not null check (blocco in ('riepilogo', 'dettaglio', 'totale', 'mensile')),
    ordine         integer  not null,               -- riga nel foglio
    gruppo         text     not null default '',    -- agenzia, se il foglio ha agenzia + agente
    nome           text     not null,               -- agente, agenzia o voce
    posizione      smallint not null,               -- colonna nel foglio
    colonna        text     not null,
    valore         numeric,                         -- NULL = cella di testo o errore di formula
    testo          text     not null default '',
    unique (caricamento_id, foglio, blocco, ordine, posizione)
);
comment on table public.kpi_commerciali is
    'Dati commerciali per agente/agenzia dei fogli Vendite e Switch out, per caricamento mensile.';

create or replace view public.kpi_commerciali_correnti
with (security_invoker = true) as
select c.societa, c.anno, c.mese, c.id as caricamento_id, c.caricato_il, c.caricato_da,
       d.foglio, d.blocco, d.ordine, d.gruppo, d.nome, d.posizione, d.colonna, d.valore, d.testo
from public.kpi_caricamenti c
join public.kpi_commerciali d on d.caricamento_id = c.id
where not c.annullato
  and c.id = (select max(c2.id) from public.kpi_caricamenti c2
              where c2.societa = c.societa and c2.anno = c.anno and c2.mese = c.mese
                and not c2.annullato);

alter table public.kpi_commerciali enable row level security;
revoke all on public.kpi_commerciali, public.kpi_commerciali_correnti from anon, authenticated;
grant select, insert on public.kpi_commerciali to kpi_portale;
grant select on public.kpi_commerciali_correnti to kpi_portale;
drop policy if exists kpi_portale_tutto on public.kpi_commerciali;
create policy kpi_portale_tutto on public.kpi_commerciali
    for all to kpi_portale using (true) with check (true);
