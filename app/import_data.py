"""Import reproductible du CSV vers MongoDB (nettoyage + upsert idempotent).

Lancé par le service Compose `importer`. Peut être relancé sans créer de doublons
(upsert sur job_id). Chaque transformation est journalisée.
"""
import ast
import os
import re
import sys
import time
from datetime import datetime, timezone

import pandas as pd
from pymongo import ASCENDING, ReplaceOne
from pymongo.errors import PyMongoError

from db import get_client, get_collection

CSV_PATH = os.environ.get("CSV_PATH", "/data/ai_jobs_market_2025_2026.csv")

NUMERIC = ["annual_salary_usd", "salary_min_usd", "salary_max_usd", "years_of_experience",
           "demand_score", "demand_growth_yoy_pct", "benefits_score_10",
           "posting_year", "posting_month"]
TEXT = ["job_title", "job_category", "experience_level", "city", "country",
        "remote_work", "company_size", "industry"]
EXPERIENCE_MAP = {"entry": "Entry", "junior": "Entry", "mid": "Mid",
                  "senior": "Senior", "lead": "Lead"}
REMOTE_MAP = {"on-site": "On-site", "onsite": "On-site", "on site": "On-site",
              "hybrid": "Hybrid", "fully remote": "Fully Remote",
              "remote": "Fully Remote"}

# Années d'expérience annoncées par chaque niveau ("Senior (6-9 yrs)" -> 6 à 9 ans)
EXPERIENCE_RANGES = {"Entry": (0, 2), "Mid": (3, 5), "Senior": (6, 9), "Lead": (10, 50)}

# Plages de valeurs acceptables (une valeur en dehors = erreur de saisie)
VALID_RANGES = {
    "years_of_experience": (0, 50),
    "demand_score": (0, 100),
    "benefits_score_10": (0, 10),
    "posting_year": (2025, 2026),
    "posting_month": (1, 12),
}


def log(msg: str) -> None:
    print(f"[import] {msg}", flush=True)


def parse_skills(value) -> list[str]:
    """required_skills : chaîne 'Python, SQL' | 'a;b' | 'a|b' | liste '[\"a\",\"b\"]' -> liste propre."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return []
    s = str(value).strip()
    if s.startswith("[") and s.endswith("]"):
        try:
            return sorted({str(x).strip() for x in ast.literal_eval(s) if str(x).strip()})
        except (ValueError, SyntaxError):
            s = s.strip("[]")
    parts = re.split(r"[,;|]", s)
    return sorted({p.strip().strip("'\"") for p in parts if p.strip().strip("'\"")})


def to_bool(v):
    if isinstance(v, str):
        return v.strip().lower() in ("true", "1", "yes", "oui")
    return bool(v) if not pd.isna(v) else False


def salary_tier_from_amount(salary):
    """Tranche de salaire recalculée à partir du montant (mêmes bornes que le dataset)."""
    if salary <= 100000:
        return "Entry"
    if salary <= 150000:
        return "Mid"
    if salary <= 200000:
        return "Upper-Mid"
    if salary <= 300000:
        return "Senior"
    return "Elite"


def clean(df: pd.DataFrame):
    """Nettoie le DataFrame et renvoie (df, rapport). Le rapport compte chaque contrôle."""
    rapport = {"rows_before": len(df), "cols_before": df.shape[1]}
    log(f"Lecture : {len(df)} lignes, {df.shape[1]} colonnes")

    df.columns = [c.strip() for c in df.columns]

    # 1. Valeurs manquantes, comptées colonne par colonne
    manquantes = {}
    for c in df.columns:
        n = int(df[c].isna().sum())
        if n > 0:
            manquantes[c] = n
    rapport["missing_values"] = manquantes
    log(f"Valeurs manquantes avant : {manquantes if manquantes else 0}")

    # 2. Doublons : lignes identiques, puis identifiant d'offre
    rapport["duplicate_rows"] = int(df.duplicated().sum())
    if "job_id" in df.columns:
        n = int(df.duplicated(subset="job_id").sum())
        df = df.drop_duplicates(subset="job_id", keep="first")
        rapport["duplicate_job_id"] = n
        log(f"Doublons job_id supprimés : {n}")
    else:
        df.insert(0, "job_id", range(1, len(df) + 1))
        log("Pas de colonne job_id : identifiant généré")

    # 3. Types numériques (une valeur non convertible devient NaN)
    for c in [c for c in NUMERIC if c in df.columns]:
        df[c] = pd.to_numeric(df[c], errors="coerce")

    # 4. Valeurs hors plage : la ligne est retirée (mois 13, score > 100...)
    hors_plage = {}
    for c in VALID_RANGES:
        if c in df.columns:
            bas = VALID_RANGES[c][0]
            haut = VALID_RANGES[c][1]
            mauvais = (df[c] < bas) | (df[c] > haut)
            if mauvais.sum() > 0:
                hors_plage[c] = int(mauvais.sum())
            df = df[~mauvais]
    rapport["out_of_bounds_values"] = hors_plage
    log(f"Valeurs hors plage retirées : {hors_plage if hors_plage else 0}")

    # 5. Textes : espaces + normalisation de catégories
    for c in [c for c in TEXT if c in df.columns]:
        df[c] = df[c].astype("string").str.strip()
    if "experience_level" in df.columns:
        df["experience_label"] = df["experience_level"]  # libellé d'origine conservé
        base = df["experience_level"].str.replace(r"\s*\(.*\)", "", regex=True).str.strip()  # "Senior (6-9 yrs)" -> "Senior"
        df["experience_level"] = base.str.lower().map(EXPERIENCE_MAP).fillna(base)
    if "remote_work" in df.columns:
        df["remote_work"] = df["remote_work"].str.lower().map(REMOTE_MAP) \
            .fillna(df["remote_work"])

    # 6. Booléens 0/1 -> True/False
    for c in ["is_llm_role", "is_senior", "is_remote_friendly"]:
        if c in df.columns:
            df[c] = df[c].map(to_bool)

    # 7. Salaires invalides (<= 0) -> manquants (non supprimés : l'offre reste utile)
    if "annual_salary_usd" in df.columns:
        bad = int((df["annual_salary_usd"] <= 0).sum())
        df.loc[df["annual_salary_usd"] <= 0, "annual_salary_usd"] = pd.NA
        log(f"Salaires <= 0 mis à NaN : {bad}")

    # 8. Cohérence années d'expérience / niveau
    #    Ex. : "Senior (6-9 yrs)" avec 2 ans. On ne sait pas laquelle des deux valeurs
    #    est juste : on ne corrige pas, on signale. Le dashboard utilise experience_level.
    if "years_of_experience" in df.columns and "experience_level" in df.columns:
        incoherent = []
        for niveau, annees in zip(df["experience_level"], df["years_of_experience"]):
            if niveau in EXPERIENCE_RANGES and not pd.isna(annees):
                bas = EXPERIENCE_RANGES[niveau][0]
                haut = EXPERIENCE_RANGES[niveau][1]
                incoherent.append(annees < bas or annees > haut)
            else:
                incoherent.append(False)
        df["experience_inconsistent"] = incoherent
        rapport["experience_inconsistent"] = int(df["experience_inconsistent"].sum())
        log(f"Années d'expérience incohérentes avec le niveau (signalées) : {rapport['experience_inconsistent']}")

    # 9. Compétences -> tableau (sans doublon), en comptant les doublons trouvés
    if "required_skills" in df.columns:
        doublons = 0
        for texte in df["required_skills"]:
            if isinstance(texte, str):
                morceaux = [m.strip() for m in texte.split("|")]
                if len(morceaux) != len(set(morceaux)):
                    doublons += 1
        rapport["rows_with_duplicate_skill"] = doublons
        log(f"Offres avec une compétence en double (doublon retiré) : {doublons}")
        df["required_skills"] = df["required_skills"].map(parse_skills)
        df["nb_skills"] = df["required_skills"].map(len)
        rapport["distinct_skills"] = int(df["required_skills"].explode().nunique())

    # 10. Salaire en dehors de sa fourchette [min, max] : signalé, offre conservée
    if {"annual_salary_usd", "salary_min_usd", "salary_max_usd"} <= set(df.columns):
        df["salary_out_of_range"] = (df["annual_salary_usd"] < df["salary_min_usd"]) | \
                                    (df["annual_salary_usd"] > df["salary_max_usd"])
        rapport["salary_out_of_range"] = int(df["salary_out_of_range"].sum())
        rapport["salary_min_above_max"] = int((df["salary_min_usd"] > df["salary_max_usd"]).sum())
        log(f"Salaires hors fourchette (signalés) : {rapport['salary_out_of_range']}")

    # 11. Contrôles croisés entre colonnes (on vérifie et on compte)
    if "salary_tier" in df.columns and "annual_salary_usd" in df.columns:
        ecarts = 0
        for salaire, tranche in zip(df["annual_salary_usd"], df["salary_tier"]):
            if not pd.isna(salaire) and isinstance(tranche, str):
                if salary_tier_from_amount(salaire) != tranche.split(" ")[0]:
                    ecarts += 1
        rapport["salary_tier_mismatch"] = ecarts
    if "is_senior" in df.columns:
        attendu = df["experience_level"].isin(["Senior", "Lead"])
        rapport["is_senior_mismatch"] = int((attendu != df["is_senior"]).sum())
    if "is_remote_friendly" in df.columns:
        attendu = df["remote_work"] != "On-site"
        rapport["is_remote_friendly_mismatch"] = int((attendu != df["is_remote_friendly"]).sum())
    log("Contrôles croisés (salary_tier, is_senior, is_remote_friendly) : "
        f"{rapport.get('salary_tier_mismatch')}, {rapport.get('is_senior_mismatch')}, "
        f"{rapport.get('is_remote_friendly_mismatch')} incohérence(s)")

    # 12. Localisation : "Global" n'est pas un pays ; ville "Remote" mais travail sur site
    if "country" in df.columns:
        df["is_global_location"] = df["country"] == "Global"
        rapport["global_location_rows"] = int(df["is_global_location"].sum())
    if "city" in df.columns and "remote_work" in df.columns:
        df["location_inconsistent"] = (df["city"] == "Remote") & (df["remote_work"] == "On-site")
        rapport["location_inconsistent"] = int(df["location_inconsistent"].sum())

    rapport["rows_after"] = len(df)
    rapport["cols_after"] = df.shape[1]
    log(f"Valeurs manquantes après (hors skills) : {int(df.drop(columns=['required_skills'], errors='ignore').isna().sum().sum())}")
    log(f"Lignes après nettoyage : {len(df)}")
    return df, rapport


def to_documents(df: pd.DataFrame) -> list[dict]:
    docs = []
    for rec in df.to_dict(orient="records"):
        # NaN/NA -> None (absent de Mongo = valeur manquante explicite)
        doc = {k: (None if (not isinstance(v, list) and pd.isna(v)) else v) for k, v in rec.items()}
        for k in ("job_id", "posting_year", "posting_month"):
            if doc.get(k) is not None:
                try:
                    doc[k] = int(doc[k])
                except (TypeError, ValueError):
                    pass
        doc["_id"] = doc["job_id"]
        docs.append(doc)
    return docs


def wait_for_mongo(retries: int = 20) -> None:
    for i in range(1, retries + 1):
        try:
            get_client(2000).admin.command("ping")
            return
        except PyMongoError as e:
            log(f"MongoDB indisponible ({i}/{retries}) : {e.__class__.__name__}")
            time.sleep(3)
    sys.exit("MongoDB injoignable")


def main() -> None:
    if not os.path.exists(CSV_PATH):
        sys.exit(f"CSV introuvable : {CSV_PATH} (placez le fichier dans ./data/)")
    wait_for_mongo()
    df, rapport = clean(pd.read_csv(CSV_PATH))
    docs = to_documents(df)

    col = get_collection()
    res = col.bulk_write([ReplaceOne({"_id": d["_id"]}, d, upsert=True) for d in docs])
    log(f"Upsert : {res.upserted_count} insérés, {res.modified_count} modifiés")

    for field in ("country", "job_category", "experience_level", "industry", "remote_work"):
        col.create_index([(field, ASCENDING)])
    col.create_index([("required_skills", ASCENDING)])
    # Compte rendu du nettoyage gardé dans la base (preuve avant/après pour le rapport)
    rapport["imported_at"] = datetime.now(timezone.utc)
    rapport["total_in_collection"] = col.count_documents({})
    col.database["import_log"].insert_one(rapport)
    log(f"Terminé : {col.count_documents({})} documents dans la collection '{col.name}'")


if __name__ == "__main__":
    main()
