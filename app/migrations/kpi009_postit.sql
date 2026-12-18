-- ============================================================
-- Migrazione kpi009 — post-it (commenti) sui KPI.
-- Database: progetto Supabase `cte-newatt`. Solo additiva; idempotente.
--
-- kpi_utenti.postit = chi può scrivere post-it (nessuno finché un
-- amministratore di gruppo non lo accende in «Utenti e accessi»). Vale nei
-- moduli e per le società che l'utente già vede: lo verifica l'INSERT
-- dell'app (postit_dati.aggiungi), nella stessa istruzione.
--
-- Un post-it sta su UN KPI (codice del catalogo, o P_… per i riquadri senza
-- codice) di una società, in un modulo, per il report di UN mese.
-- Togliere un post-it non lo cancella (rimosso_il / rimosso_da) e il testo non
-- si modifica: kpi_portale può aggiornare solo quelle due colonne.
-- ============================================================

alter table public.kpi_utenti add column if not exists postit boolean not null default false;
comment on column public.kpi_utenti.postit is 'Può scrivere post-it sui KPI dei moduli e delle società che vede.';

create table if not exists public.kpi_postit (
    id          bigint      generated always as identity primary key,
    modulo      text        not null check (modulo in ('kpi', 'credito')),
    societa     text        not null check (societa in ('lifegate', 'gazel', 'migliora')),
    codice      text        not null check (char_length(codice) between 1 and 60),
    anno        integer     not null check (anno between 2024 and 2100),
    mese        integer     not null check (mese between 1 and 12),
    testo       text        not null check (char_length(btrim(testo)) between 1 and 400),
    autore      text        not null,
    creato_il   timestamptz not null default now(),
    rimosso_da  text,
    rimosso_il  timestamptz,
    check ((rimosso_il is null) = (rimosso_da is null))
);
comment on table public.kpi_postit is
    'Portale NeWatt: post-it sui KPI (modulo × società × KPI × mese del report). Nessun dato di cliente.';

create index if not exists kpi_postit_attivi
    on public.kpi_postit (modulo, societa) where rimosso_il is null;

alter table public.kpi_postit enable row level security;
revoke all on public.kpi_postit from anon, authenticated;
grant select, insert on public.kpi_postit to kpi_portale;
grant update (rimosso_da, rimosso_il) on public.kpi_postit to kpi_portale;
drop policy if exists kpi_portale_tutto on public.kpi_postit;
create policy kpi_portale_tutto on public.kpi_postit
    for all to kpi_portale using (true) with check (true);
