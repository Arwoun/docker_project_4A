"""Dashboard Streamlit - Marché de l'emploi IA 2025-2026 (données lues dans MongoDB).

Logique et mise en page ici ; tout le style (thème, cartes, graphiques) est dans ui.py.
"""
import json

import pandas as pd
import plotly.express as px
import streamlit as st
from pymongo.errors import PyMongoError

import agent as ag
import ui
from db import get_client, get_collection

st.set_page_config(page_title="Marché de l'emploi IA 2025-2026", page_icon="📊", layout="wide",
                   initial_sidebar_state="collapsed")
ui.apply_theme()

FILTERS = [  # (champ Mongo, libellé)
    ("country", "Pays"),
    ("experience_level", "Niveau d'expérience"),
    ("industry", "Secteur"),
    ("remote_work", "Mode de travail"),
    ("job_category", "Catégorie de métier"),
]
EXP_ORDER = ["Entry", "Mid", "Senior", "Lead"]


@st.cache_resource
def client():
    return get_client()


@st.cache_data(ttl=60, show_spinner="Lecture de MongoDB…")
def load_data() -> pd.DataFrame:
    docs = list(get_collection(client()).find({}, {"_id": 0}))
    return pd.DataFrame(docs)


def fmt(v, suffix=""):
    return "n/a" if pd.isna(v) else f"{v:,.0f}{suffix}".replace(",", " ")


def k(v):
    """Montant en milliers de dollars : 194 892 -> '195 k$'."""
    return "n/a" if pd.isna(v) else f"{v / 1000:,.0f} k$".replace(",", " ")


# ---------------------------------------------------------------- connexion
try:
    client().admin.command("ping")
    df = load_data()
except PyMongoError as e:
    ui.hero("Connexion", "Base de données injoignable.",
            "Vérifiez que le service mongo est démarré avec docker compose ps.")
    st.caption(f"Détail technique : {e.__class__.__name__}")
    st.stop()

if df.empty:
    ui.hero("Base vide", "Aucune offre en base.",
            "Relancez l'import avec docker compose run --rm importer.")
    st.stop()

# ------------------------------------------------- navigation et barre de filtres
PAGES = ["Vue d'ensemble", "Tableau de bord", "Analyses", "Assistant"]
page = st.radio("Navigation", PAGES, horizontal=True, label_visibility="collapsed", key="page")


def reset_filters() -> None:
    for field, _ in FILTERS:
        st.session_state[f"f_{field}"] = []
        st.session_state[f"keep_{field}"] = []


def filter_bar(data: pd.DataFrame) -> pd.DataFrame:
    """Barre de filtres horizontale (carte blanche en haut des pages Tableau de bord et Analyses).

    Streamlit efface l'état d'un widget quand sa page n'est pas affichée : les choix sont
    recopiés dans session_state["keep_..."] et restaurés au retour sur la page.
    """
    fields = [(f, lbl) for f, lbl in FILTERS if f in data.columns]
    out = data
    for field, _ in fields:  # restauration + calcul du résultat avant d'afficher le compteur
        key = f"f_{field}"
        if key not in st.session_state:
            st.session_state[key] = st.session_state.get(f"keep_{field}", [])
        if st.session_state[key]:
            out = out[out[field].isin(st.session_state[key])]
    active = sum(bool(st.session_state[f"f_{f}"]) for f, _ in fields)
    detail = (f"{active} filtre{'s' if active > 1 else ''} actif{'s' if active > 1 else ''}"
              if active else "aucun filtre, toutes les offres")

    with st.container(border=True):
        ui.card_header("Filtres", f"{len(out)} offres sur {len(data)} · {detail}")
        cols = st.columns([1] * len(fields) + [0.8], vertical_alignment="bottom")
        for col, (field, label) in zip(cols, fields):
            chosen = col.multiselect(label, sorted(data[field].dropna().unique()),
                                     key=f"f_{field}", placeholder="Tous")
            st.session_state[f"keep_{field}"] = chosen
        cols[-1].button("Réinitialiser", on_click=reset_filters, disabled=not active,
                        use_container_width=True)
    return out


# -------------------------------------------------------------------- accueil
if page == PAGES[0]:
    ui.hero("Projet Docker 4A",
            "Le marché de l'emploi en IA.",
            "1 500 offres d'emploi analysées, servies par MongoDB et explorées dans une application "
            "entièrement conteneurisée.")
    ui.pills(["Navigateur", "->", "<b>Streamlit</b>", "->", "réseau Docker", "->", "<b>MongoDB</b>",
              "->", "volume persistant"])
    ui.kpis([
        ("Offres en base", fmt(len(df)), "collection jobs", True),
        ("Pays", df["country"].nunique() if "country" in df else "n/a", "dont « Global »"),
        ("Métiers", df["job_title"].nunique() if "job_title" in df else "n/a", "intitulés distincts"),
        ("Colonnes", df.shape[1], "après nettoyage"),
    ])
    with st.container(border=True):
        ui.card_header("Le dataset",
                       "AI Jobs Market 2025-2026 | Salaries : métiers, expérience, salaires, localisation, "
                       "télétravail, secteurs, compétences et demande.")
        ui.note("Dataset pédagogique : les résultats décrivent cet échantillon, pas l'ensemble du marché réel.")
        with st.expander("Aperçu des données"):
            st.dataframe(df.head(50), use_container_width=True, hide_index=True)

if page in (PAGES[1], PAGES[2]):
    filtered = filter_bar(df)
    if filtered.empty:
        ui.hero("Filtres", "Aucune offre.", "Aucune offre ne correspond aux filtres sélectionnés.")
        st.stop()
    sal = filtered.get("annual_salary_usd")

# ------------------------------------------------------------------ dashboard
if page == PAGES[1]:
    ui.section("Tableau de bord", "Indicateurs et graphiques recalculés à chaque changement de filtre.")
    ui.kpis([
        ("Offres disponibles", fmt(len(filtered)), f"{len(filtered) / len(df):.0%} du dataset"),
        ("Salaire moyen", k(sal.mean()) if sal is not None else "n/a", "annuel, en dollars", True),
        ("Salaire médian", k(sal.median()) if sal is not None else "n/a", "moins sensible aux extrêmes"),
        ("Demande moyenne", f"{filtered['demand_score'].mean():.1f}" if "demand_score" in filtered else "n/a",
         "score sur 100"),
    ])

    left, right = st.columns(2, gap="medium")

    # 1. Métiers les mieux payés
    if {"job_title", "annual_salary_usd"} <= set(filtered.columns):
        g = (filtered.groupby("job_title")["annual_salary_usd"].agg(["mean", "count"])
             .query("count >= 3").sort_values("mean", ascending=False).head(10).reset_index())
        with left.container(border=True):
            ui.card_header("Métiers les mieux payés", "Salaire moyen, métiers avec au moins 3 offres.")
            fig = px.bar(g, x="mean", y="job_title", orientation="h",
                         labels={"mean": "Salaire moyen (USD)", "job_title": ""})
            fig.update_traces(marker_color=[ui.BLUE] + ["#C7DDF6"] * (len(g) - 1))
            ui.chart(fig.update_yaxes(autorange="reversed", showgrid=False))

    # 2. Salaire par pays
    if {"country", "annual_salary_usd"} <= set(filtered.columns):
        g = (filtered.groupby("country")["annual_salary_usd"].mean()
             .sort_values(ascending=False).head(15).reset_index())
        with right.container(border=True):
            ui.card_header("Salaire moyen par pays", "Les 15 pays les mieux rémunérés.")
            fig = px.bar(g, x="country", y="annual_salary_usd",
                         labels={"annual_salary_usd": "Salaire moyen (USD)", "country": ""})
            fig.update_traces(marker_color=[ui.BLUE] + ["#C7DDF6"] * (len(g) - 1))
            if len(g) < 5:  # peu de pays filtrés : barres fines plutôt qu'un bloc pleine largeur
                fig.update_traces(width=0.35)
            ui.chart(fig)

    left, right = st.columns(2, gap="medium")

    # 3. Télétravail
    if "remote_work" in filtered.columns:
        g = filtered["remote_work"].value_counts().reset_index()
        with left.container(border=True):
            ui.card_header("Mode de travail", "Répartition On-site, Hybrid et Fully Remote.")
            fig = px.pie(g, names="remote_work", values="count", hole=0.62)
            fig.update_traces(textinfo="percent", marker=dict(line=dict(color="#fff", width=3)))
            ui.chart(fig)

    # 4. Salaire selon expérience
    if {"experience_level", "annual_salary_usd"} <= set(filtered.columns):
        with right.container(border=True):
            ui.card_header("Salaire selon l'expérience", "Distribution par niveau, de Entry à Lead.")
            fig = px.box(filtered, x="experience_level", y="annual_salary_usd",
                         category_orders={"experience_level": EXP_ORDER},
                         labels={"annual_salary_usd": "Salaire (USD)", "experience_level": ""})
            fig.update_traces(marker_color=ui.BLUE, line_color=ui.BLUE, fillcolor="rgba(0,113,227,.12)")
            ui.chart(fig)

    left, right = st.columns(2, gap="medium")

    # 5. Compétences les plus demandées
    if "required_skills" in filtered.columns:
        skills = filtered["required_skills"].explode().dropna().value_counts().head(15).reset_index()
        skills.columns = ["skill", "offres"]
        with left.container(border=True):
            ui.card_header("Compétences les plus demandées", "Nombre d'offres qui citent chaque compétence.")
            fig = px.bar(skills, x="offres", y="skill", orientation="h", labels={"offres": "Offres", "skill": ""})
            fig.update_traces(marker_color=[ui.BLUE] + ["#C7DDF6"] * (len(skills) - 1))
            ui.chart(fig.update_yaxes(autorange="reversed", showgrid=False), height=420)

    # 6. Secteurs
    if {"industry", "annual_salary_usd"} <= set(filtered.columns):
        g = (filtered.groupby("industry")
             .agg(offres=("job_id", "count"), salaire_moyen=("annual_salary_usd", "mean")).reset_index())
        with right.container(border=True):
            ui.card_header("Secteurs", "Volume d'offres et salaire moyen par secteur.")
            fig = px.scatter(g, x="offres", y="salaire_moyen", text="industry", size="offres",
                             labels={"offres": "Offres", "salaire_moyen": "Salaire moyen (USD)"})
            fig.update_traces(marker=dict(color="rgba(0,113,227,.25)", line=dict(color=ui.BLUE, width=1.5)),
                              textposition="top center", textfont=dict(size=11, color=ui.GREY))
            ui.chart(fig, height=420)

    # 7. LLM / GenAI
    if {"is_llm_role", "annual_salary_usd"} <= set(filtered.columns):
        is_llm = filtered["is_llm_role"].astype(bool)
        has_demand = "demand_score" in filtered
        ui.section("Rôles LLM et IA générative", "Comparés aux autres rôles de l'IA.")
        items = []
        for name, part in (("LLM / GenAI", filtered[is_llm]), ("Autres rôles IA", filtered[~is_llm])):
            demand = f" · demande {part['demand_score'].mean():.1f}" if has_demand and len(part) else ""
            items.append((name, k(part["annual_salary_usd"].mean()) if len(part) else "n/a",
                          f"{len(part)} offres{demand}", name.startswith("LLM")))
        ui.kpis(items)

# ------------------------------------------------------------ analyses originales
if page == PAGES[2]:
    ui.section("Analyses", "Deux questions originales, avec une lecture prudente des résultats.")

    with st.container(border=True):
        ui.card_header("Le télétravail est-il associé à un écart de salaire à expérience égale ?",
                       "Salaire médian par niveau d'expérience et mode de travail.")
        if {"remote_work", "experience_level", "annual_salary_usd"} <= set(filtered.columns):
            p = (filtered.pivot_table(index="experience_level", columns="remote_work",
                                      values="annual_salary_usd", aggfunc="median")
                 .reindex([e for e in EXP_ORDER if e in filtered["experience_level"].unique()]))
            ui.chart(px.bar(p.reset_index().melt(id_vars="experience_level", value_name="Salaire médian (USD)"),
                            x="experience_level", y="Salaire médian (USD)", color="remote_work",
                            barmode="group", labels={"experience_level": "", "remote_work": ""}))
            spread = (p.max(axis=1) - p.min(axis=1)).mean()
            ui.note(f"Lecture prudente : l'écart moyen entre modes de travail est d'environ {fmt(spread, ' $')} "
                    "par niveau. C'est une corrélation sur un échantillon pédagogique : pays, métier et "
                    "secteur ne sont pas contrôlés, on ne peut donc pas conclure à un effet du télétravail.")
        else:
            ui.note("Colonnes nécessaires absentes du dataset.")

    with st.container(border=True):
        ui.card_header("Quelles compétences sont associées aux salaires les plus élevés ?",
                       "Salaire moyen des offres qui citent la compétence (au moins 10 offres).")
        if {"required_skills", "annual_salary_usd"} <= set(filtered.columns):
            ex = filtered[["required_skills", "annual_salary_usd"]].explode("required_skills").dropna()
            g = (ex.groupby("required_skills")["annual_salary_usd"].agg(["mean", "count"])
                 .query("count >= 10").sort_values("mean", ascending=False).head(12).reset_index())
            if g.empty:
                ui.note("Pas assez d'offres par compétence (seuil : 10) avec les filtres actuels.")
            else:
                fig = px.bar(g, x="mean", y="required_skills", orientation="h", color="count",
                             color_continuous_scale=["#C7DDF6", ui.BLUE],
                             labels={"mean": "Salaire moyen (USD)", "required_skills": "", "count": "Offres"})
                ui.chart(fig.update_yaxes(autorange="reversed", showgrid=False), height=420)
                ui.note("Lecture prudente : une compétence bien payée est souvent demandée dans des postes "
                        "seniors ou spécialisés ; l'association n'implique pas que la compétence cause le salaire.")
        else:
            ui.note("Colonnes nécessaires absentes du dataset.")


# ------------------------------------------------------------------ assistant IA
@st.cache_data(ttl=600, show_spinner=False)
def llm_status() -> dict:
    return ag.status()


@st.cache_data(ttl=3600, show_spinner=False)
def schema_text() -> str:
    return ag.describe_schema(get_collection(client()))


if page == PAGES[3]:
    ui.hero("Assistant", "Posez une question.",
            "L'assistant traduit votre question en requête MongoDB, l'exécute en lecture seule, "
            "puis répond à partir des résultats réels.")
    info = llm_status()
    where = "local · Ollama" if info["provider"] == "ollama" else "en ligne · OpenRouter"
    c1, c2, c3 = st.columns([1, 2, 1])
    with c2:
        if info["ok"]:
            ui.badge(True, f"{info['model']} prêt ({where})")
        else:
            ui.badge(False, f"{info['model']} indisponible ({where})")
            ui.note(f"{info['detail']} Mode local : COMPOSE_PROFILES=ia dans .env, puis suivre "
                    "docker compose logs -f ollama-pull. Mode en ligne : OPENROUTER_API_KEY dans .env.")
            if st.button("Revérifier"):
                llm_status.clear()
                st.rerun()

        with st.form("ai_form", border=False):
            question = st.text_input("Votre question", key="ai_question", label_visibility="collapsed",
                                     placeholder="Ex. : Quel secteur paie le mieux les postes Lead ?")
            submitted = st.form_submit_button("Demander", disabled=not info["ok"])

        examples = [
            "Quel est le salaire moyen par niveau d'expérience ?",
            "Quels sont les 5 pays qui paient le mieux les Data Scientists ?",
            "Quelles compétences reviennent le plus dans les rôles LLM ?",
            "Combien d'offres en Fully Remote en France ?",
        ]
        ex_cols = st.columns(2)
        for i, ex in enumerate(examples):
            # on_click : la question est placée avant que le champ soit redessiné
            ex_cols[i % 2].button(ex, use_container_width=True,
                                  on_click=lambda q=ex: st.session_state.update(ai_question=q))

        if submitted and question.strip():
            with st.spinner("Réflexion en cours…"):
                try:
                    res = ag.ask(get_collection(client()), question.strip(), schema_text())
                except ag.AgentError as exc:
                    res = {"answer": "", "error": str(exc), "pipeline": None, "rows": [], "explication": ""}
            st.session_state.setdefault("ai_history", []).insert(0, {"q": question.strip(), **res})

        for item in st.session_state.get("ai_history", []):
            ui.bubble_question(item["q"])
            if item["answer"]:
                ui.bubble_answer(item["answer"])
            if item.get("error"):
                st.error(item["error"])
            if item.get("pipeline"):
                with st.expander("Requête MongoDB et résultats"):
                    if item.get("explication"):
                        st.caption(item["explication"])
                    st.code(json.dumps(item["pipeline"], ensure_ascii=False, indent=2), language="json")
                    st.dataframe(pd.DataFrame(item["rows"]), use_container_width=True, hide_index=True)

ui.footer("Projet Docker 4A · ESIEA · Données : AI Jobs Market 2025-2026 (pédagogique)")
