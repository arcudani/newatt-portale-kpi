"""
Moduli del portale NeWatt: i «satelliti» della pagina iniziale e le unità
della profilazione utenti (tabella kpi_utenti_moduli).

Aggiungere un modulo = una riga qui + il suo codice nel vincolo della
migrazione kpi006 + le sue pagine in registro_moduli (campo `area`).
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ModuloPortale:
    codice: str            # chiave in kpi_utenti_moduli.modulo e Modulo.area
    nome: str
    descrizione: str
    icona: str             # tracciati SVG (griglia 24, tratto)
    ingresso: str = ""     # codice registro_moduli della pagina d'ingresso
    online: bool = False   # False = «In arrivo»


MODULI: list[ModuloPortale] = [
    ModuloPortale("kpi", "KPI", "Cruscotti e dati commerciali delle società",
                  "<path d='M4 20V11M10 20V4M16 20v-7M21 20H3'/>", ingresso="G0", online=True),
    ModuloPortale("credito", "Credito", "Scaduto, recupero e incasso delle società",
                  "<rect x='3' y='5.5' width='18' height='13' rx='2.5'/><path d='M3 10h18M7 15h4'/>",
                  ingresso="C0", online=True),
]
PER_CODICE = {m.codice: m for m in MODULI}
CODICI = tuple(PER_CODICE)


def stato(m: ModuloPortale, abilitati) -> str:
    """"entra" | "arrivo" | "lucchetto" per la pagina iniziale."""
    if not m.online:
        return "arrivo"
    return "entra" if m.codice in abilitati else "lucchetto"
