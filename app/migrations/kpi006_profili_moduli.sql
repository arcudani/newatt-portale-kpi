-- ============================================================
-- Migrazione kpi006 — profilazione degli utenti per modulo.
-- Database: progetto Supabase `cte-newatt`. Solo additiva; idempotente.
--
-- Una riga per utente × modulo abilitato, con profilo e società visibili IN
-- QUEL modulo (vuoto = tutto il gruppo). Nessuna riga = nessun accesso.
-- kpi_utenti.admin_gruppo = gestisce utenti e accessi (fuori dai moduli: chi
-- amministra un modulo non può cambiare gli accessi agli altri).
--
-- Travaso una volta sola (tabella vuota): chi entra oggi mantiene profilo e
-- società nel modulo KPI, nessuno entra in Credito; gli amministratori attuali
-- diventano amministratori di gruppo. Rieseguirla non ridà accessi tolti.
-- Le colonne kpi_utenti.ruolo/societa restano (le legge il codice precedente)
-- ma non comandano più.
-- ============================================================

alter table public.kpi_utenti add column if not exists admin_gruppo boolean not null default false;

create table if not exists public.kpi_utenti_moduli (
    username text   not null references public.kpi_utenti (username)
                    on update cascade on delete cascade,
    modulo   text   not null check (modulo in ('kpi', 'credito')),
    ruolo    text   not null check (ruolo in ('admin', 'caricatore', 'lettore')),
    societa  text[] not null default '{}'
                    check (societa <@ array['lifegate', 'gazel', 'migliora']::text[]),
    primary key (username, modulo)
);
comment on table public.kpi_utenti_moduli is
    'Portale NeWatt: moduli abilitati per utente, con profilo e società (vuoto = tutto il gruppo).';

do $$
begin
    if not exists (select 1 from public.kpi_utenti_moduli) then
        insert into public.kpi_utenti_moduli (username, modulo, ruolo, societa)
        select username, 'kpi', ruolo, societa from public.kpi_utenti;
        update public.kpi_utenti set admin_gruppo = true where ruolo = 'admin';
    end if;
end $$;

alter table public.kpi_utenti_moduli enable row level security;
revoke all on public.kpi_utenti_moduli from anon, authenticated;
grant select, insert, update, delete on public.kpi_utenti_moduli to kpi_portale;
drop policy if exists kpi_portale_tutto on public.kpi_utenti_moduli;
create policy kpi_portale_tutto on public.kpi_utenti_moduli
    for all to kpi_portale using (true) with check (true);
