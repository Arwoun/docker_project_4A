"""Dashboard Streamlit - Marché de l'emploi IA 2025-2026 (données lues dans MongoDB)."""
import json

import pandas as pd
import plotly.express as px
import streamlit as st
from pymongo.errors import PyMongoError

import agent as ag
from db import get_client, get_collection

st.set_page_config(page_title="Marché de l'emploi IA 2025-2026", page_icon="📊", layout="wide")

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


# ---------------------------------------------------------------- connexion
try:
    client().admin.command("ping")
    df = load_data()
except PyMongoError as e:
    st.error("❌ Impossible de joindre MongoDB. Vérifiez que le service `mongo` est démarré "
             "(`docker compose ps`).")
    st.caption(f"Détail technique : {e.__class__.__name__}")
    st.stop()

if df.empty:
    st.warning("La base est connectée mais la collection `jobs` est vide. "
               "Relancez l'import : `docker compose run --rm importer`.")
    st.stop()

# ------------------------------------------------------------------ filtres
st.sidebar.header("🔎 Filtres")
filtered = df.copy()
for field, label in FILTERS:
    if field in df.columns:
        options = sorted(df[field].dropna().unique())
        chosen = st.sidebar.multiselect(label, options)
        if chosen:
            filtered = filtered[filtered[field].isin(chosen)]
st.sidebar.caption(f"{len(filtered)} / {len(df)} offres retenues")

tab_home, tab_dash, tab_analysis, tab_ai = st.tabs(
    ["🏠 Accueil", "📊 Dashboard", "🧪 Analyses originales", "🤖 Assistant IA"])

# -------------------------------------------------------------------- accueil
with tab_home:
    st.title("📊 Marché de l'emploi en IA 2025-2026")
    st.markdown(
        """
Application d'analyse d'offres d'emploi liées à l'IA (projet Docker 4A).
Architecture : **Streamlit** (ce conteneur) ⇄ réseau Docker ⇄ **MongoDB** (volume persistant).

**Dataset** : *AI Jobs Market 2025-2026 | Salaries* - métiers, expérience, salaires, localisation,
télétravail, secteurs, compétences et demande.
"""
    )
    c1, c2, c3 = st.columns(3)
    c1.metric("Offres en base", len(df))
    c2.metric("Colonnes", df.shape[1])
    c3.metric("Pays", df["country"].nunique() if "country" in df else "n/a")
    st.info("⚠️ Dataset pédagogique : les résultats ne constituent pas un recensement exhaustif du marché réel.")
    with st.expander("Aperçu des données"):
        st.dataframe(df.head(50), use_container_width=True)

if filtered.empty:
    for t in (tab_dash, tab_analysis):
        with t:
            st.warning("Aucune offre ne correspond aux filtres sélectionnés.")
    st.stop()

sal = filtered.get("annual_salary_usd")

# ------------------------------------------------------------------ dashboard
with tab_dash:
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Offres disponibles", fmt(len(filtered)))
    k2.metric("Salaire annuel moyen", fmt(sal.mean(), " $") if sal is not None else "n/a")
    k3.metric("Salaire annuel médian", fmt(sal.median(), " $") if sal is not None else "n/a")
    k4.metric("Score moyen de demande",
              f"{filtered['demand_score'].mean():.1f}" if "demand_score" in filtered else "n/a")
    st.divider()

    left, right = st.columns(2)

    # 1. Métiers les mieux payés
    if {"job_title", "annual_salary_usd"} <= set(filtered.columns):
        g = (filtered.groupby("job_title")["annual_salary_usd"].agg(["mean", "count"])
             .query("count >= 3").sort_values("mean", ascending=False).head(10).reset_index())
        left.subheader("1. Métiers aux salaires moyens les plus élevés")
        left.plotly_chart(px.bar(g, x="mean", y="job_title", orientation="h",
                                 labels={"mean": "Salaire moyen (USD)", "job_title": ""})
                          .update_yaxes(autorange="reversed"), use_container_width=True)
        left.caption("Métiers avec au moins 3 offres (limite le bruit des petits effectifs).")

    # 2. Salaire par pays
    if {"country", "annual_salary_usd"} <= set(filtered.columns):
        g = (filtered.groupby("country")["annual_salary_usd"].mean()
             .sort_values(ascending=False).head(15).reset_index())
        right.subheader("2. Salaire moyen par pays (top 15)")
        right.plotly_chart(px.bar(g, x="country", y="annual_salary_usd",
                                  labels={"annual_salary_usd": "Salaire moyen (USD)", "country": ""}),
                           use_container_width=True)

    left, right = st.columns(2)

    # 3. Télétravail
    if "remote_work" in filtered.columns:
        g = filtered["remote_work"].value_counts().reset_index()
        left.subheader("3. Répartition du mode de travail")
        left.plotly_chart(px.pie(g, names="remote_work", values="count", hole=0.45),
                          use_container_width=True)

    # 4. Salaire selon expérience
    if {"experience_level", "annual_salary_usd"} <= set(filtered.columns):
        right.subheader("4. Salaire selon le niveau d'expérience")
        right.plotly_chart(px.box(filtered, x="experience_level", y="annual_salary_usd",
                                  category_orders={"experience_level": EXP_ORDER},
                                  labels={"annual_salary_usd": "Salaire (USD)", "experience_level": ""}),
                           use_container_width=True)

    left, right = st.columns(2)

    # 5. Compétences les plus demandées
    if "required_skills" in filtered.columns:
        skills = filtered["required_skills"].explode().dropna().value_counts().head(15).reset_index()
        skills.columns = ["skill", "offres"]
        left.subheader("5. Compétences les plus demandées")
        left.plotly_chart(px.bar(skills, x="offres", y="skill", orientation="h")
                          .update_yaxes(autorange="reversed", title=""), use_container_width=True)

    # 6. Secteurs
    if {"industry", "annual_salary_usd"} <= set(filtered.columns):
        g = (filtered.groupby("industry")
             .agg(offres=("job_id", "count"), salaire_moyen=("annual_salary_usd", "mean")).reset_index())
        right.subheader("6. Secteurs : volume d'offres et salaire moyen")
        right.plotly_chart(px.scatter(g, x="offres", y="salaire_moyen", text="industry", size="offres"),
                           use_container_width=True)

    # 7. LLM / GenAI
    if {"is_llm_role", "annual_salary_usd"} <= set(filtered.columns):
        g = (filtered.assign(type=filtered["is_llm_role"].map({True: "LLM / GenAI", False: "Autres rôles IA"}))
             .groupby("type").agg(salaire_moyen=("annual_salary_usd", "mean"),
                                  demande_moyenne=("demand_score", "mean")
                                  if "demand_score" in filtered else ("job_id", "count")).reset_index())
        st.subheader("7. Rôles LLM / GenAI vs autres rôles")
        st.dataframe(g.round(1), use_container_width=True, hide_index=True)

# ------------------------------------------------------------ analyses originales
with tab_analysis:
    st.subheader("Analyse A - Le télétravail est-il associé à un écart de salaire à expérience égale ?")
    if {"remote_work", "experience_level", "annual_salary_usd"} <= set(filtered.columns):
        p = (filtered.pivot_table(index="experience_level", columns="remote_work",
                                  values="annual_salary_usd", aggfunc="median")
             .reindex([e for e in EXP_ORDER if e in filtered["experience_level"].unique()]))
        st.plotly_chart(px.bar(p.reset_index().melt(id_vars="experience_level",
                                                    value_name="Salaire médian (USD)"),
                               x="experience_level", y="Salaire médian (USD)", color="remote_work",
                               barmode="group"), use_container_width=True)
        spread = (p.max(axis=1) - p.min(axis=1)).mean()
        st.markdown(f"**Lecture prudente :** l'écart moyen entre modes de travail est d'environ "
                    f"**{fmt(spread, ' $')}** par niveau. Il s'agit d'une corrélation sur un échantillon "
                    "pédagogique : pays, métier et secteur ne sont pas contrôlés, on ne peut donc pas "
                    "conclure à un effet causal du télétravail.")
    else:
        st.info("Colonnes nécessaires absentes du dataset.")

    st.divider()
    st.subheader("Analyse B - Quelles compétences sont associées aux salaires les plus élevés ?")
    if {"required_skills", "annual_salary_usd"} <= set(filtered.columns):
        ex = filtered[["required_skills", "annual_salary_usd"]].explode("required_skills").dropna()
        g = (ex.groupby("required_skills")["annual_salary_usd"].agg(["mean", "count"])
             .query("count >= 10").sort_values("mean", ascending=False).head(12).reset_index())
        if g.empty:
            st.info("Pas assez d'offres par compétence (seuil : 10) avec les filtres actuels.")
        else:
            st.plotly_chart(px.bar(g, x="mean", y="required_skills", orientation="h", color="count",
                                   labels={"mean": "Salaire moyen (USD)", "required_skills": "",
                                           "count": "Nb offres"})
                            .update_yaxes(autorange="reversed"), use_container_width=True)
            st.markdown("**Lecture prudente :** une compétence bien payée est souvent demandée dans des "
                        "postes seniors ou spécialisés ; l'association n'implique pas que la compétence "
                        "*cause* le salaire. Seules les compétences présentes dans ≥ 10 offres sont affichées.")
    else:
        st.info("Colonnes nécessaires absentes du dataset.")

# ------------------------------------------------------------------ assistant IA
@st.cache_data(ttl=600, show_spinner=False)
def llm_status() -> dict:
    return ag.status()


@st.cache_data(ttl=3600, show_spinner=False)
def schema_text() -> str:
    return ag.describe_schema(get_collection(client()))


with tab_ai:
    st.subheader("Assistant IA - posez une question sur les données")
    st.markdown(
        "L'assistant traduit votre question en **requête d'agrégation MongoDB**, l'exécute en lecture seule "
        "sur la base, puis rédige la réponse à partir des résultats réels. La requête est affichée pour "
        "vérification. Il travaille sur **toute la collection** (les filtres de la barre latérale ne "
        "s'appliquent pas ici)."
    )
    info = llm_status()
    where = "local, conteneur `ollama`" if info["provider"] == "ollama" else "en ligne, OpenRouter"
    if info["ok"]:
        st.success(f"Modèle **{info['model']}** prêt ({where}).")
    else:
        st.warning(
            f"Modèle **{info['model']}** non disponible ({where}). {info['detail']}\n\n"
            "Mode local : `COMPOSE_PROFILES=ia` dans `.env`, puis suivre le téléchargement du modèle avec "
            "`docker compose logs -f ollama-pull`. Mode en ligne : renseigner `OPENROUTER_API_KEY` dans `.env`."
        )
        if st.button("Revérifier le modèle"):
            llm_status.clear()
            st.rerun()

    st.caption("Exemples de questions :")
    examples = [
        "Quel est le salaire moyen par niveau d'expérience ?",
        "Quels sont les 5 pays qui paient le mieux les Data Scientists ?",
        "Quelles compétences reviennent le plus dans les rôles LLM ?",
        "Combien d'offres en Fully Remote en France ?",
    ]
    for col, ex in zip(st.columns(len(examples)), examples):
        if col.button(ex, use_container_width=True):
            st.session_state["ai_question"] = ex

    with st.form("ai_form"):
        question = st.text_input("Votre question", key="ai_question",
                                 placeholder="Ex. : Quel secteur paie le mieux les postes Lead ?")
        submitted = st.form_submit_button("Demander", disabled=not info["ok"])

    if submitted and question.strip():
        with st.spinner("Le modèle réfléchit… (en local sur CPU : de 30 s à 2 min)"):
            try:
                res = ag.ask(get_collection(client()), question.strip(), schema_text())
            except ag.AgentError as exc:
                res = {"answer": "", "error": str(exc), "pipeline": None, "rows": [], "explication": ""}
        st.session_state.setdefault("ai_history", []).insert(0, {"q": question.strip(), **res})

    for item in st.session_state.get("ai_history", []):
        with st.chat_message("user"):
            st.write(item["q"])
        with st.chat_message("assistant"):
            if item["answer"]:
                st.markdown(item["answer"])
            if item.get("error"):
                st.error(item["error"])
            if item.get("pipeline"):
                with st.expander("Voir la requête MongoDB et les résultats bruts"):
                    if item.get("explication"):
                        st.caption(item["explication"])
                    st.code(json.dumps(item["pipeline"], ensure_ascii=False, indent=2), language="json")
                    st.dataframe(pd.DataFrame(item["rows"]), use_container_width=True)
