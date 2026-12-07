"""Dashboard Streamlit - Marché de l'emploi IA 2025-2026 (données lues dans MongoDB)."""
import pandas as pd
import plotly.express as px
import streamlit as st
from pymongo.errors import PyMongoError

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


@st.cache_data(ttl=60)
def load_import_log():
    """Dernier compte rendu de nettoyage écrit par l'import (collection import_log)."""
    log = get_collection(client()).database["import_log"]
    return log.find_one({}, {"_id": 0}, sort=[("imported_at", -1)])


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

tab_home, tab_dash, tab_analysis = st.tabs(["🏠 Accueil", "📊 Dashboard", "🧪 Analyses originales"])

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

    # Contrôle qualité : ce que le nettoyage a trouvé lors du dernier import
    st.subheader("✅ Contrôle qualité du dernier import")
    rapport = load_import_log()
    if rapport is None:
        st.info("Aucun compte rendu d'import trouvé (collection `import_log` vide).")
    else:
        avant = rapport.get("rows_before", 0)
        apres = rapport.get("rows_after", 0)
        q1, q2, q3 = st.columns(3)
        q1.metric("Lignes lues dans le CSV", avant)
        q2.metric("Lignes importées", apres)
        q3.metric("Lignes retirées", avant - apres)

        manquantes = sum(rapport.get("missing_values", {}).values())
        hors_plage = sum(rapport.get("out_of_bounds_values", {}).values())
        controles = [
            ["Valeurs manquantes", manquantes, "Comptées"],
            ["Doublons de job_id", rapport.get("duplicate_job_id", 0), "Supprimés"],
            ["Valeurs hors plage (mois, score...)", hors_plage, "Lignes retirées"],
            ["Expérience incohérente avec le niveau", rapport.get("experience_inconsistent", 0), "Signalées"],
            ["Compétences en double dans une offre", rapport.get("rows_with_duplicate_skill", 0), "Doublon retiré"],
            ["Salaire hors de la fourchette min/max", rapport.get("salary_out_of_range", 0), "Signalés"],
            ["Erreurs sur salary_tier", rapport.get("salary_tier_mismatch", 0), "Vérifiées"],
            ["Erreurs sur is_senior", rapport.get("is_senior_mismatch", 0), "Vérifiées"],
            ["Erreurs sur is_remote_friendly", rapport.get("is_remote_friendly_mismatch", 0), "Vérifiées"],
            ["Localisation « Global »", rapport.get("global_location_rows", 0), "Signalées"],
            ["Ville Remote avec travail sur site", rapport.get("location_inconsistent", 0), "Signalées"],
        ]
        tableau = pd.DataFrame(controles, columns=["Contrôle", "Nombre d'offres", "Traitement"])
        st.dataframe(tableau, use_container_width=True, hide_index=True)
        date = rapport.get("imported_at")
        if date is not None:
            st.caption(f"Import du {date:%d/%m/%Y à %H:%M} (UTC) · "
                       f"{rapport.get('total_in_collection', apres)} offres dans la collection `jobs`.")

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
