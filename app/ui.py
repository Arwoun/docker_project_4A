"""Design de l'interface, inspiré des interfaces Apple.

Principes : fond gris très clair, cartes blanches arrondies, typographie système,
un seul accent (bleu), beaucoup d'espace, graphiques épurés.
Tout le style est ici ; app.py ne contient que la logique et la mise en page.
"""
import html

import plotly.express as px
import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

# Palette (couleurs système Apple)
BLUE = "#0071E3"
INK = "#1D1D1F"
GREY = "#6E6E73"
LIGHT = "#86868B"
LINE = "#E8E8ED"
BG = "#F5F5F7"
SERIES = ["#0071E3", "#34C759", "#FF9500", "#AF52DE", "#FF2D55", "#5AC8FA", "#FFCC00", "#8E8E93"]
FONT = ('-apple-system, BlinkMacSystemFont, "SF Pro Display", "SF Pro Text", "Inter", '
        '"Helvetica Neue", Helvetica, Arial, sans-serif')

CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

html, body, [class*="css"], .stApp, .stMarkdown, button, input, textarea, select {{
  font-family: {FONT} !important;
  -webkit-font-smoothing: antialiased;
}}
.stApp {{ background: {BG}; color: {INK}; }}

/* Barre du haut : transparente, sans bouton Deploy */
[data-testid="stHeader"] {{ background: transparent; }}
[data-testid="stToolbar"], [data-testid="stDecoration"], footer {{ display: none !important; }}
.block-container {{ padding-top: 2.2rem; padding-bottom: 4rem; max-width: 1180px; }}

/* Titres */
h1, h2, h3, h4 {{ color: {INK}; letter-spacing: -0.022em; font-weight: 600 !important; }}
p, li {{ color: {INK}; }}

/* Pas de barre latérale : les filtres sont dans une barre en haut des pages */
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"] {{ display: none !important; }}

/* Menus de sélection (barre de filtres) */
[data-testid="stMultiSelect"] label p {{ font-size: 0.78rem; font-weight: 500; color: {GREY}; }}
[data-testid="stMultiSelect"] [data-baseweb="select"] > div {{
  background: {BG}; border: 1px solid transparent; border-radius: 10px; min-height: 40px;
}}
[data-testid="stMultiSelect"] [data-baseweb="select"] > div:focus-within {{ border-color: {BLUE}; background: #fff; }}
[data-baseweb="tag"] {{ background: {BLUE} !important; border-radius: 999px !important; }}
[data-baseweb="tag"] span {{ color: #fff !important; }}
[data-baseweb="tag"] {{ max-width: 100% !important; }}
[data-baseweb="tag"] span[title] {{ max-width: 140px; }}

/* Navigation : boutons radio affichés en contrôle segmenté */
[data-testid="stRadio"] > div[role="radiogroup"] {{
  gap: 2px; background: #E8E8ED; padding: 3px; border-radius: 12px; width: fit-content;
  margin: 0 auto 1.4rem auto; flex-wrap: nowrap;
}}
[data-testid="stRadio"] label[data-baseweb="radio"] {{
  margin: 0; padding: 7px 18px; border-radius: 9px; cursor: pointer; transition: background .15s ease;
}}
[data-testid="stRadio"] label[data-baseweb="radio"] > div:first-child {{ display: none; }}
[data-testid="stRadio"] label[data-baseweb="radio"] p {{ font-size: .9rem; font-weight: 500; color: {INK}; }}
[data-testid="stRadio"] label[data-baseweb="radio"]:has(input:checked) {{
  background: #fff; box-shadow: 0 1px 3px rgba(0,0,0,.12), 0 1px 1px rgba(0,0,0,.04);
}}
[data-testid="stRadio"] {{ display: flex; justify-content: center; }}

/* Onglets : contrôle segmenté */
.stTabs [data-baseweb="tab-list"] {{
  gap: 2px; background: #E8E8ED; padding: 3px; border-radius: 12px; width: fit-content;
  margin: 0 auto 1.6rem auto;
}}
.stTabs [data-baseweb="tab"] {{
  height: 34px; padding: 0 18px; border-radius: 9px; background: transparent;
  color: {INK}; font-size: 0.9rem; font-weight: 500;
}}
.stTabs [aria-selected="true"] {{
  background: #fff !important; box-shadow: 0 1px 3px rgba(0,0,0,.12), 0 1px 1px rgba(0,0,0,.04);
}}
.stTabs [data-baseweb="tab-highlight"], .stTabs [data-baseweb="tab-border"] {{ display: none; }}

/* Cartes : conteneurs avec bordure -> cartes blanches arrondies */
/* (seuls les blocs dont le 1er niveau contient un .card-title, pas la page ni la barre latérale) */
[data-testid="stVerticalBlockBorderWrapper"]:has(> div > [data-testid="stVerticalBlock"] > [data-testid="stElementContainer"] > [data-testid="stMarkdown"] .card-title) {{
  background: #fff; border: none !important; border-radius: 18px;
  box-shadow: 0 1px 2px rgba(0,0,0,.04), 0 4px 24px rgba(0,0,0,.04);
  padding: 6px 8px;
}}

/* Boutons */
.stButton > button, .stFormSubmitButton > button {{
  border-radius: 999px; border: none; background: #fff; color: {BLUE};
  font-weight: 500; box-shadow: 0 0 0 1px {LINE} inset; transition: all .15s ease;
}}
.stButton > button:hover {{ background: #F0F6FF; color: {BLUE}; box-shadow: 0 0 0 1px {BLUE} inset; }}
.stFormSubmitButton > button {{ background: {BLUE}; color: #fff; box-shadow: none; padding: 0 22px; }}
.stFormSubmitButton > button:hover {{ background: #0077ED; color: #fff; }}
.stFormSubmitButton > button p, .stFormSubmitButton > button:hover p {{ color: #fff !important; }}
.stFormSubmitButton > button:disabled {{ background: #D2D2D7; color: #fff; }}

/* Champs de saisie */
[data-testid="stForm"] {{ border: none; padding: 0; }}
[data-testid="stTextInput"] input {{
  border-radius: 12px; background: {BG}; border: 1px solid transparent; padding: 12px 14px;
}}
[data-testid="stTextInput"] input:focus {{ border-color: {BLUE}; background: #fff; }}

/* Expander, tableaux, alertes */
[data-testid="stExpander"] details {{ border: none; border-radius: 14px; background: #fff; }}
[data-testid="stExpander"] summary p {{ font-weight: 500; }}
[data-testid="stAlert"] {{ border-radius: 14px; border: none; }}
[data-testid="stDataFrame"] {{ border-radius: 12px; overflow: hidden; }}
/* Plotly empile plusieurs calques .main-svg : seul le premier (le fond) est repeint en blanc */
[data-testid="stPlotlyChart"] .svg-container > .main-svg:first-child {{ background: #FFFFFF !important; }}
[data-testid="stPlotlyChart"] .svg-container > .main-svg:not(:first-child) {{ background: transparent !important; }}

/* Messages de l'assistant */
[data-testid="stChatMessage"] {{ background: transparent; padding: 4px 0; }}
[data-testid="stChatMessageAvatarUser"], [data-testid="stChatMessageAvatarAssistant"] {{ display: none; }}

/* ---- Composants HTML maison ---- */
.hero {{ text-align: center; padding: 2.4rem 1rem 1.2rem; }}
.eyebrow {{ color: {BLUE}; font-size: .95rem; font-weight: 600; letter-spacing: .01em; margin-bottom: .4rem; }}
.hero h1 {{ font-size: clamp(2.4rem, 5vw, 3.6rem); line-height: 1.05; margin: 0 0 .9rem; font-weight: 700 !important; }}
.hero p {{ color: {GREY}; font-size: 1.25rem; line-height: 1.45; max-width: 720px; margin: 0 auto; }}

.section {{ margin: 2.2rem 0 .9rem; }}
.section h2 {{ font-size: 1.75rem; margin: 0; }}
.section p {{ color: {GREY}; margin: .25rem 0 0; font-size: 1rem; }}

.kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 14px; margin: .4rem 0 1rem; }}
.kpi {{ background: #fff; border-radius: 18px; padding: 20px 22px;
        box-shadow: 0 1px 2px rgba(0,0,0,.04), 0 4px 24px rgba(0,0,0,.04); }}
.kpi .label {{ color: {GREY}; font-size: .85rem; font-weight: 500; }}
.kpi .value {{ font-size: 2rem; font-weight: 600; letter-spacing: -0.03em; margin-top: 4px; color: {INK}; }}
.kpi .sub {{ color: {LIGHT}; font-size: .8rem; margin-top: 2px; }}
.kpi.accent .value {{ color: {BLUE}; }}

.card-title {{ font-size: 1.05rem; font-weight: 600; margin: 6px 0 0; color: {INK}; letter-spacing: -0.01em; }}
.card-sub {{ color: {GREY}; font-size: .85rem; margin: 2px 0 0; }}
.note {{ color: {GREY}; font-size: .9rem; line-height: 1.5; }}

.pills {{ display: flex; flex-wrap: wrap; gap: 8px; justify-content: center; margin: 1.2rem 0 .4rem; }}
.pill {{ background: #fff; border-radius: 999px; padding: 7px 14px; font-size: .88rem; color: {INK};
         box-shadow: 0 0 0 1px {LINE} inset; }}
.pill b {{ font-weight: 600; }}
.arrow {{ color: {LIGHT}; align-self: center; }}

.badge {{ display: inline-flex; align-items: center; gap: 8px; border-radius: 999px; padding: 6px 14px;
          font-size: .85rem; font-weight: 500; }}
.badge.ok {{ background: #E9F8EE; color: #1E7F3C; }}
.badge.off {{ background: #FFF4E5; color: #9A5B00; }}
.badge .dot {{ width: 8px; height: 8px; border-radius: 50%; background: currentColor; }}

.bubble-q {{ display: flex; justify-content: flex-end; margin: 14px 0 6px; }}
.bubble-q span {{ background: {BLUE}; color: #fff; padding: 10px 16px; border-radius: 20px 20px 6px 20px;
                  max-width: 75%; font-size: .98rem; line-height: 1.4; }}
.bubble-a {{ background: #fff; padding: 14px 18px; border-radius: 20px 20px 20px 6px; max-width: 85%;
             box-shadow: 0 1px 2px rgba(0,0,0,.04), 0 4px 24px rgba(0,0,0,.04); line-height: 1.55; }}

.compare {{ display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }}
.compare .kpi .value {{ font-size: 1.6rem; }}
.footer {{ text-align: center; color: {LIGHT}; font-size: .8rem; margin-top: 3rem; }}
</style>
"""


def apply_theme() -> None:
    """Injecte le CSS et définit le modèle des graphiques Plotly."""
    st.markdown(CSS, unsafe_allow_html=True)
    tpl = go.layout.Template()
    tpl.layout = go.Layout(
        font=dict(family=FONT, color=INK, size=13),
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        colorway=SERIES,
        margin=dict(l=10, r=10, t=16, b=10, pad=4),
        hoverlabel=dict(bgcolor="#fff", bordercolor=LINE, font=dict(family=FONT, color=INK)),
        xaxis=dict(automargin=True, showgrid=False, zeroline=False, linecolor=LINE, tickfont=dict(color=GREY), title_font=dict(color=GREY)),
        yaxis=dict(automargin=True, showgrid=True, gridcolor="#F0F0F2", zeroline=False, linecolor="rgba(0,0,0,0)",
                   tickfont=dict(color=GREY), title_font=dict(color=GREY)),
        legend=dict(orientation="h", y=-0.18, x=0, title_text="", bgcolor="rgba(0,0,0,0)", font=dict(color=GREY)),
        bargap=0.35,
    )
    pio.templates["apple"] = tpl
    px.defaults.template = "apple"
    px.defaults.color_discrete_sequence = SERIES


def e(text) -> str:
    return html.escape(str(text))


def hero(eyebrow: str, title: str, subtitle: str) -> None:
    st.markdown(f'<div class="hero"><div class="eyebrow">{e(eyebrow)}</div>'
                f'<h1>{e(title)}</h1><p>{e(subtitle)}</p></div>', unsafe_allow_html=True)


def section(title: str, subtitle: str = "") -> None:
    sub = f"<p>{e(subtitle)}</p>" if subtitle else ""
    st.markdown(f'<div class="section"><h2>{e(title)}</h2>{sub}</div>', unsafe_allow_html=True)


def kpis(items: list[tuple]) -> None:
    """items = [(libellé, valeur, sous-titre, accent?)]"""
    cards = "".join(
        f'<div class="kpi{" accent" if (len(i) > 3 and i[3]) else ""}"><div class="label">{e(i[0])}</div>'
        f'<div class="value">{e(i[1])}</div><div class="sub">{e(i[2]) if len(i) > 2 and i[2] else "&nbsp;"}</div></div>'
        for i in items)
    st.markdown(f'<div class="kpis">{cards}</div>', unsafe_allow_html=True)


def card_header(title: str, subtitle: str = "") -> None:
    sub = f'<p class="card-sub">{e(subtitle)}</p>' if subtitle else ""
    st.markdown(f'<p class="card-title">{e(title)}</p>{sub}', unsafe_allow_html=True)


def chart(fig, height: int = 340) -> None:
    fig.update_layout(height=height)
    st.plotly_chart(fig, use_container_width=True, theme=None, config={"displayModeBar": False})


def badge(ok: bool, text: str) -> None:
    st.markdown(f'<span class="badge {"ok" if ok else "off"}"><span class="dot"></span>{e(text)}</span>',
                unsafe_allow_html=True)


def pills(parts: list[str]) -> None:
    """Petit schéma en pastilles : ['**Streamlit**', '->', ...]"""
    out = []
    for p in parts:
        if p == "->":
            out.append('<span class="arrow">→</span>')
        else:
            out.append(f'<span class="pill">{p}</span>')
    st.markdown(f'<div class="pills">{"".join(out)}</div>', unsafe_allow_html=True)


def bubble_question(text: str) -> None:
    st.markdown(f'<div class="bubble-q"><span>{e(text)}</span></div>', unsafe_allow_html=True)


def bubble_answer(markdown_text: str) -> None:
    with st.container():
        st.markdown(f'<div class="bubble-a">{e(markdown_text).replace(chr(10), "<br>")}</div>', unsafe_allow_html=True)


def note(text: str) -> None:
    st.markdown(f'<p class="note">{e(text)}</p>', unsafe_allow_html=True)


def footer(text: str) -> None:
    st.markdown(f'<div class="footer">{e(text)}</div>', unsafe_allow_html=True)
