"""
Invio TEMPORANEO di un file intero a chi sviluppa il portale.

Serve quando arriva un Excel con una struttura nuova e bisogna guardarlo per
adattare la lettura. È l'unico punto del portale in cui un file viene
conservato per intero (quindi, potenzialmente, con i dati dei clienti): per
questo è spento di norma e si accende e si spegne DAL DATABASE, senza
ripubblicare l'app.

  * acceso  = il ruolo del portale ha il permesso INSERT su
              public.file_condivisi_pezzi (migrazione `file_condivisi_temporaneo`);
  * spento  = permesso revocato o tabelle assenti: il riquadro non compare.

Il portale può solo SCRIVERE i pezzi del file, non rileggerli: il file si
scarica dal PC di chi sviluppa (script in _logs, non nel repo) e poi si
cancella dal database.

Funzioni pure: pezzi(), ricomponi(). Il resto parla con il DB.
"""
from __future__ import annotations

import hashlib
from typing import Callable, Optional

import streamlit as st

import db

BASE = "newatt"
PEZZO = 1024 * 1024               # il file viaggia in pezzi da 1 MB
MAX_FILE_MB = 100
MAX_TOTALE_MB = 300               # spazio massimo occupato dai file in attesa di essere scaricati
T_FILE, T_PEZZI = "public.file_condivisi", "public.file_condivisi_pezzi"


class InvioError(Exception):
    """Errore con un messaggio da mostrare a chi invia il file."""


def pezzi(contenuto: bytes, dimensione: int = PEZZO) -> list[bytes]:
    """Il file tagliato in pezzi consecutivi (l'ultimo può essere più corto)."""
    return [contenuto[i:i + dimensione] for i in range(0, len(contenuto), dimensione)]


def ricomponi(parti: list, sha256: str = "") -> bytes:
    """I pezzi (in ordine) riuniti nel file; se è data l'impronta la controlla."""
    contenuto = b"".join(bytes(p) for p in parti)
    if sha256 and hashlib.sha256(contenuto).hexdigest() != sha256:
        raise ValueError("Il file ricomposto non corrisponde all'impronta salvata.")
    return contenuto


@st.cache_data(ttl=60, show_spinner=False)
def attiva() -> bool:
    """True se l'invio è acceso (vedi il docstring del modulo). Mai un errore:
    senza database o senza tabelle è semplicemente spento."""
    try:
        r = db.query("SELECT coalesce(has_table_privilege(to_regclass(%s), 'INSERT'), false)", (T_PEZZI,),
                     base=BASE)
        return bool(r and r[0][0])
    except Exception:  # noqa: BLE001
        return False


def gia_inviato(sha256: str) -> Optional[int]:
    """Numero dell'invio se questo stesso file è già arrivato, altrimenti None."""
    r = db.query(f"SELECT id FROM {T_FILE} WHERE sha256 = %s ORDER BY id LIMIT 1", (sha256,), base=BASE)
    return int(r[0][0]) if r else None


def invia(contenuto: bytes, file_nome: str, modulo: str, utente: str, nota: str = "",
          avanzamento: Optional[Callable[[float], None]] = None) -> int:
    """Salva il file (intestazione + pezzi) in UNA transazione e ritorna il
    numero dell'invio. InvioError se è vuoto, troppo grande, già arrivato o
    se non c'è più spazio."""
    if not contenuto:
        raise InvioError("Il file è vuoto.")
    if len(contenuto) > MAX_FILE_MB * 1024 * 1024:
        raise InvioError(f"Il file pesa {len(contenuto) / 1024 / 1024:.0f} MB: il massimo è {MAX_FILE_MB} MB.")
    sha = hashlib.sha256(contenuto).hexdigest()
    gia = gia_inviato(sha)
    if gia is not None:
        raise InvioError(f"Questo stesso file è già arrivato (invio n. {gia}): non serve mandarlo di nuovo.")
    occupato = db.query(f"SELECT coalesce(sum(dimensione), 0) FROM {T_FILE}", base=BASE)[0][0]
    if int(occupato) + len(contenuto) > MAX_TOTALE_MB * 1024 * 1024:
        raise InvioError("Lo spazio per i file in attesa è pieno: avvisa Daniele, che deve prima scaricare "
                         "quelli già arrivati.")
    parti = pezzi(contenuto)
    with db.connect(base=BASE) as conn:
        with conn.transaction():
            cur = conn.cursor()
            cur.execute(
                f"INSERT INTO {T_FILE} (modulo, file_nome, dimensione, sha256, n_pezzi, nota, caricato_da) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id",
                (modulo, file_nome[:200], len(contenuto), sha, len(parti), nota.strip()[:500], utente))
            fid = cur.fetchone()["id"]
            for n, parte in enumerate(parti):
                cur.execute(f"INSERT INTO {T_PEZZI} (file_id, n, dati) VALUES (%s, %s, %s)", (fid, n, parte))
                if avanzamento:
                    avanzamento((n + 1) / len(parti))
    return int(fid)
