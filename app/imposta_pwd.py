"""Crea un utente del Portale KPI NeWatt e/o ne imposta la password.

Password chiesta UNA volta (non si vede mentre scrivi), mostrato solo il
numero di caratteri, conferma s/n. Si salva solo l'hash bcrypt nella tabella
public.kpi_utenti del progetto cte-newatt: la password non passa mai in chiaro.

Uso (da C:\\Code\\Migliora_BP\\app):
    .\\.venv\\Scripts\\python.exe imposta_pwd.py                      # elenca gli utenti
    .\\.venv\\Scripts\\python.exe imposta_pwd.py Daniele              # imposta la password
    .\\.venv\\Scripts\\python.exe imposta_pwd.py MarioRossi --ruolo lettore --societa gazel
    .\\.venv\\Scripts\\python.exe imposta_pwd.py Virginia --ruolo caricatore

--societa: una o più tra lifegate, gazel, migliora (separate da virgola);
omessa = tutto il gruppo. Su un utente esistente ruolo e società si cambiano
solo se li indichi.
"""
from __future__ import annotations

import argparse
import getpass
import sys

import bcrypt

import config  # noqa: F401  (carica il .env)
import db
import kpi_catalogo as kc

BASE = "newatt"


def elenca() -> None:
    rows = db.query("SELECT u.username, u.nome, m.ruolo, m.societa, u.attivo, u.password_hash IS NOT NULL "
                    "FROM public.kpi_utenti u LEFT JOIN public.kpi_utenti_moduli m "
                    "ON m.username = u.username AND m.modulo = 'kpi' ORDER BY u.username", base=BASE)
    if not rows:
        print("Nessun utente. Creane uno: python imposta_pwd.py <Nome> --ruolo admin")
        return
    for u, nome, ruolo, societa, attivo, ha_pwd in rows:
        perim = "nessun accesso KPI" if ruolo is None else ", ".join(societa) if societa else "tutto il gruppo"
        print(f"  {u:<14} {nome:<20} ruolo={ruolo or '-':<10} società={perim:<28} attivo={attivo} "
              f"password={'impostata' if ha_pwd else 'MANCANTE'}")


def imposta(username: str, ruolo: str | None, societa: list[str] | None, nome: str | None) -> int:
    pwd = getpass.getpass(f"Nuova password per {username}: ")
    print(f"Ricevuti {len(pwd)} caratteri.")
    if len(pwd) < 8:
        print("ERRORE: minimo 8 caratteri.")
        return 1
    if input("Confermi? [s/n] ").strip().lower() != "s":
        print("Annullato.")
        return 1
    h = bcrypt.hashpw(pwd.encode(), bcrypt.gensalt()).decode()
    with db.connect(base=BASE) as conn:
        with conn.transaction():
            esiste = conn.execute("SELECT 1 FROM public.kpi_utenti WHERE username = %s",
                                  (username,)).fetchone()
            if esiste:
                conn.execute("UPDATE public.kpi_utenti SET password_hash = %s, nome = coalesce(%s, nome) "
                             "WHERE username = %s", (h, nome, username))
            else:
                conn.execute("INSERT INTO public.kpi_utenti (username, nome, password_hash) VALUES (%s, %s, %s)",
                             (username, nome or username, h))
            # accesso al modulo KPI: si tocca solo se chiesto, o per un utente nuovo
            # (gli altri moduli e l'amministratore di gruppo: pagina «Utenti e accessi»)
            if ruolo or societa is not None or not esiste:
                conn.execute(
                    "INSERT INTO public.kpi_utenti_moduli (username, modulo, ruolo, societa) "
                    "VALUES (%s, 'kpi', %s, %s) ON CONFLICT (username, modulo) DO UPDATE SET "
                    "ruolo = coalesce(%s, kpi_utenti_moduli.ruolo), societa = coalesce(%s, kpi_utenti_moduli.societa)",
                    (username, ruolo or "lettore", societa or [], ruolo, societa))
    print(f"OK: password di {username} impostata.")
    elenca()
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("username", nargs="?", help="utente da creare/aggiornare")
    ap.add_argument("--ruolo", choices=["admin", "caricatore", "lettore"])
    ap.add_argument("--societa", help="lifegate,gazel,migliora (omessa = tutto il gruppo)")
    ap.add_argument("--nome", help="nome e cognome da mostrare")
    args = ap.parse_args()
    if not args.username:
        elenca()
        sys.exit(0)
    scelte = None
    if args.societa:
        scelte = [s.strip().lower() for s in args.societa.split(",") if s.strip()]
        ignote = [s for s in scelte if s not in kc.SOCIETA]
        if ignote:
            print(f"ERRORE: società sconosciute {ignote}. Valide: {', '.join(kc.SOCIETA)}")
            sys.exit(1)
    sys.exit(imposta(args.username, args.ruolo, scelte, args.nome))
