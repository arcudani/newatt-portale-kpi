"""
Pagina iniziale del portale: logo NeWatt al centro e moduli come satelliti.
Il satellite abilitato è cliccabile per intero (page_link invisibile disteso
sopra, come i riquadri KPI: la sessione non si perde); gli altri no.
"""
from __future__ import annotations

import math
from html import escape

import streamlit as st

import branding
import moduli_portale as mp
import registro_moduli

ALTEZZA = 590                     # px della scena su schermo largo
CENTRO_Y, RX, RY = 43.0, 25.5, 33.0   # % della scena: centro e orbita dei moduli
LUCCHETTO = "<rect x='5' y='11' width='14' height='9' rx='2'/><path d='M8 11V8a4 4 0 0 1 8 0v3'/>"
PILLOLA = {"entra": "Entra", "arrivo": "In arrivo", "lucchetto": "Non abilitato"}


def posizioni(n: int) -> list[tuple[float, float]]:
    """Centro di ogni satellite in % della scena, sull'orbita, da sinistra."""
    return [(50 + RX * math.cos(math.radians(180 + i * 360 / n)),
             CENTRO_Y + RY * math.sin(math.radians(180 + i * 360 / n))) for i in range(n)]


def _svg(tracciati: str, lato: int) -> str:
    return (f"<svg viewBox='0 0 24 24' width='{lato}' height='{lato}' fill='none' stroke='currentColor' "
            f"stroke-width='1.8' stroke-linecap='round' stroke-linejoin='round' aria-hidden='true'>{tracciati}</svg>")


def scena(stati: list[str]) -> str:
    """Orbite, raggi e disco NeWatt (i satelliti sono contenitori a parte)."""
    raggi = "".join(
        f"<line x1='500' y1='{CENTRO_Y * 10:.0f}' x2='{x * 10:.0f}' y2='{y * 10:.0f}' vector-effect='non-scaling-stroke' "
        + ("stroke='#0000FF' stroke-width='2'/>" if s == "entra" else
           "stroke='#AEB6CC' stroke-width='1.6' stroke-dasharray='5 7'/>")
        for (x, y), s in zip(posizioni(len(stati)), stati))
    logo = branding._b64(branding.LOGO_NEWATT_PATH)
    return ("<div class='nw-scena'><svg viewBox='0 0 1000 1000' preserveAspectRatio='none' aria-hidden='true'>"
            f"<ellipse cx='500' cy='{CENTRO_Y * 10:.0f}' rx='{RX * 10:.0f}' ry='{RY * 10:.0f}' fill='none' "
            "stroke='#C5C5FF' stroke-width='1.6' vector-effect='non-scaling-stroke'/>"
            f"<ellipse cx='500' cy='{CENTRO_Y * 10:.0f}' rx='370' ry='425' fill='none' stroke='#D3D8E8' "
            "stroke-width='1.4' stroke-dasharray='3 8' vector-effect='non-scaling-stroke'/>"
            f"{raggi}</svg><div class='nw-sole'><img src='data:image/png;base64,{logo}' alt='NeWatt'/></div></div>")


def satellite(m: mp.ModuloPortale, stato: str) -> str:
    icona = LUCCHETTO if stato == "lucchetto" else m.icona
    return (f"<div class='nw-sat {stato}'><div class='nw-cerchio'>{_svg(icona, 54)}</div>"
            f"<div class='nw-testo'><div class='nw-nome'>{escape(m.nome)}</div>"
            f"<div class='nw-desc'>{escape(m.descrizione)}</div>"
            f"<span class='nw-pill'>{PILLOLA[stato]}</span></div></div>")


def css(n: int) -> str:
    posti = "".join(
        f"[data-testid='stLayoutWrapper']:has(> .st-key-sat_{m.codice}) {{ left:{x:.2f}%; top:calc({y:.2f}% - 64px); }}"
        for m, (x, y) in zip(mp.MODULI, posizioni(n)))
    return f"""<style>
    .stApp {{ background:radial-gradient(900px 560px at 50% 52%, #fff 0%, #EEF1FF 48%, #F4F6FB 100%) fixed; }}
    .nw-ciao {{ text-align:center; font-family:var(--mg-font-t); }}
    .nw-ciao b {{ display:block; font-size:27px; line-height:34px; font-weight:600; color:#14162B; }}
    .nw-ciao span {{ font-size:14.5px; color:#434861; }}
    .st-key-home_scena {{ position:relative; width:100%; max-width:1120px; height:{ALTEZZA}px !important; min-height:{ALTEZZA}px;
        flex:0 0 auto !important; margin:0 auto; overflow:visible !important; }}
    .st-key-home_scena > [data-testid='stElementContainer'] {{ position:absolute; inset:0; width:100% !important; }}
    .st-key-home_scena [data-testid='stMarkdown'], .st-key-home_scena [data-testid='stMarkdownContainer'] {{ height:100%; margin:0 !important; }}
    .nw-scena {{ position:absolute; inset:0; }}
    .nw-scena > svg {{ position:absolute; inset:0; width:100%; height:100%; }}
    .nw-sole {{ position:absolute; left:50%; top:{CENTRO_Y}%; width:220px; height:220px; transform:translate(-50%,-50%);
        border-radius:50%; display:grid; place-items:center;
        background:radial-gradient(circle at 35% 28%, #3F3FFF, #0000FF 55%, #0000C4);
        box-shadow:0 0 0 12px rgba(0,0,255,.07), 0 0 0 28px rgba(0,0,255,.035), 0 18px 60px rgba(0,0,255,.35); }}
    .nw-sole img {{ width:156px; height:auto; }}
    [data-testid='stLayoutWrapper']:has(> [class*='st-key-sat_']) {{ position:absolute; width:240px !important; transform:translateX(-50%); z-index:2; }}
    {posti}
    [class*='st-key-sat_'] {{ position:relative; }}
    .nw-sat {{ text-align:center; }}
    .nw-cerchio {{ width:128px; height:128px; border-radius:50%; margin:0 auto; display:grid; place-items:center;
        background:#FAFBFE; border:2px dashed #AEB6CC; color:#8B93AC; box-sizing:border-box; transition:transform .15s; }}
    .nw-sat.entra .nw-cerchio {{ background:#fff; border:2.5px solid #0000FF; color:#0000FF; box-shadow:0 10px 34px rgba(0,0,255,.20); }}
    .nw-sat.lucchetto .nw-cerchio {{ border-style:solid; border-color:#CDD3E6; background:#F1F3F9; }}
    [class*='st-key-sat_']:hover .nw-sat.entra .nw-cerchio {{ transform:scale(1.04); }}
    .nw-testo {{ display:inline-block; background:#F5F6FF; border-radius:16px; padding:6px 14px 8px; margin-top:8px; }}
    .nw-nome {{ font-family:var(--mg-font-t); font-size:20px; line-height:26px; font-weight:600; color:#14162B; }}
    .nw-sat:not(.entra) .nw-nome {{ color:#656B82; }}
    .nw-desc {{ font-size:13px; line-height:18px; color:#5A6178; margin:2px 0 8px; }}
    .nw-pill {{ display:inline-block; font-size:13px; line-height:18px; font-weight:600; padding:5px 18px; border-radius:999px;
        background:#E7EAF3; color:#565D75; }}
    .nw-sat.entra .nw-pill {{ background:#0000FF; color:#fff; }}
    [class*='st-key-sat_'] [data-testid='stElementContainer']:has([data-testid='stPageLink']) {{ position:absolute; inset:0; z-index:6; margin:0; width:auto !important; }}
    [class*='st-key-sat_'] [data-testid='stPageLink'], [class*='st-key-sat_'] [data-testid='stPageLink'] a {{ position:absolute; inset:0; margin:0; padding:0; width:auto !important; height:auto !important; }}
    [class*='st-key-sat_'] [data-testid='stPageLink'] a {{ opacity:0; border-radius:18px; }}
    [class*='st-key-sat_'] [data-testid='stPageLink'] a:focus-visible {{ opacity:1; background:transparent; outline:3px solid #0000FF; color:transparent; }}
    [class*='st-key-sat_'] [data-testid='stPageLink'] a:focus-visible * {{ opacity:0; }}
    .st-key-home_gruppo {{ align-items:center; margin-top:14px; }}
    .st-key-mg_uscita {{ margin-bottom:-58px; position:relative; z-index:5; }}
    @media (max-width: 760px) {{
        .st-key-mg_uscita {{ margin-bottom:0; }}
        .st-key-home_scena {{ height:auto !important; min-height:0; display:flex; flex-direction:column; align-items:center; gap:22px; }}
        .st-key-home_scena > [data-testid='stElementContainer'],
        [data-testid='stLayoutWrapper']:has(> [class*='st-key-sat_']) {{ position:static; transform:none; width:100% !important; max-width:320px; }}
        .nw-scena {{ position:static; }} .nw-scena > svg {{ display:none; }}
        .nw-sole {{ position:static; transform:none; margin:10px auto 14px; width:150px; height:150px; }}
        .nw-sole img {{ width:108px; }}
    }}
    </style>"""


def pagina(nome: str, abilitati, admin_gruppo: bool) -> None:
    stati = [mp.stato(m, abilitati) for m in mp.MODULI]
    st.markdown(css(len(stati)), unsafe_allow_html=True)
    ciao = escape(nome.split()[0]) if nome.strip() else ""
    sotto = ("Scegli un modulo abilitato per il tuo profilo" if "entra" in stati else
             "Nessun modulo è ancora abilitato per il tuo profilo: chiedi all'amministratore")
    st.markdown(f"<div class='nw-ciao'><b>Ciao{' ' + ciao if ciao else ''}, dove vuoi entrare?</b>"
                f"<span>{sotto}</span></div>", unsafe_allow_html=True)
    with st.container(key="home_scena"):
        st.markdown(scena(stati), unsafe_allow_html=True)
        for m, s in zip(mp.MODULI, stati):
            with st.container(key=f"sat_{m.codice}"):
                st.markdown(satellite(m, s), unsafe_allow_html=True)
                if s == "entra":
                    st.page_link(registro_moduli.PER_CODICE[m.ingresso].file, label=f"Entra in {m.nome}")
    st.markdown(branding.loghi_societa_html(), unsafe_allow_html=True)
    if admin_gruppo:
        with st.container(key="home_gruppo"):
            st.page_link(registro_moduli.PER_CODICE["US"].file, label="Utenti e accessi",
                         icon=":material/manage_accounts:")
