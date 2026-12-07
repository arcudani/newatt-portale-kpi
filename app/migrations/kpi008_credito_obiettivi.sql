-- ============================================================
-- Migrazione kpi008 — obiettivi dei KPI del modulo Credito.
-- Database: progetto Supabase `cte-newatt`.
--
-- Una riga per società × anno × KPI (codice del catalogo del credito,
-- es. SCADUTO_PCT, RR_PORT_PCT, PUNTUALITA_PCT). Valori nella stessa
-- unità dei dati salvati: euro per gli importi, frazione per le
-- percentuali (8% = 0.08). La pagina «Obiettivi credito» converte
-- da/verso k€ e %.
--   direzione  +1 = più alto è meglio, -1 = più basso è meglio
--   obiettivo  raggiunto = in target (freccia verde)
--   soglia     facoltativa: tra soglia e obiettivo = da attenzionare
--              (giallo), oltre la soglia = fuori obiettivo (rosso);
--              senza soglia il mancato obiettivo è rosso
-- I KPI del «mese prima» (M-2) usano l'obiettivo del KPI del mese (M-1):
-- lo decide l'app (credito_catalogo.codice_obiettivo), qui c'è solo M-1.
-- Stessa forma di kpi_obiettivi (kpi003), tabella separata per modulo.
-- ============================================================

create table if not exists public.credito_obiettivi (
    societa        text        not null check (societa in ('lifegate', 'gazel', 'migliora')),
    anno           integer     not null check (anno between 2024 and 2100),
    codice         text        not null,
    direzione      smallint    not null check (direzione in (1, -1)),
    obiettivo      numeric     not null,
    soglia         numeric,
    aggiornato_da  text        not null,
    aggiornato_il  timestamptz not null default now(),
    primary key (societa, anno, codice),
    check (soglia is null
           or (direzione = 1 and soglia <= obiettivo)
           or (direzione = -1 and soglia >= obiettivo))
);

alter table public.credito_obiettivi enable row level security;
revoke all on public.credito_obiettivi from anon, authenticated;

grant select, insert, update, delete on public.credito_obiettivi to kpi_portale;
drop policy if exists kpi_portale_tutto on public.credito_obiettivi;
create policy kpi_portale_tutto on public.credito_obiettivi
    for all to kpi_portale using (true) with check (true);
