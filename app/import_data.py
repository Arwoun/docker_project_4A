"""Import reproductible du CSV vers MongoDB (nettoyage + upsert idempotent).

Lancé par le service Compose `importer`. Peut être relancé sans créer de doublons
(upsert sur job_id). Chaque transformation est journalisée.
"""
import ast
import os
import re
import sys
import time

import pandas as pd
from pymongo import ASCENDING, ReplaceOne
from pymongo.errors import PyMongoError

from db import get_client, get_collection

CSV_PATH = os.environ.get("CSV_PATH", "/data/ai_jobs_market_2025_2026.csv")

NUMERIC = ["annual_salary_usd", "years_of_experience", "demand_score",
           "demand_growth_yoy_pct", "posting_year", "posting_month"]
TEXT = ["job_title", "job_category", "experience_level", "city", "country",
        "remote_work", "company_size", "industry"]
EXPERIENCE_MAP = {"entry": "Entry", "junior": "Entry", "mid": "Mid",
                  "senior": "Senior", "lead": "Lead"}
REMOTE_MAP = {"on-site": "On-site", "onsite": "On-site", "on site": "On-site",
              "hybrid": "Hybrid", "fully remote": "Fully Remote",
              "remote": "Fully Remote"}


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


def clean(df: pd.DataFrame) -> pd.DataFrame:
    log(f"Lecture : {len(df)} lignes, {df.shape[1]} colonnes")
    log(f"Valeurs manquantes avant : {int(df.isna().sum().sum())}")

    df.columns = [c.strip() for c in df.columns]

    # Doublons sur l'identifiant d'offre
    if "job_id" in df.columns:
        n = int(df.duplicated(subset="job_id").sum())
        df = df.drop_duplicates(subset="job_id", keep="first")
        log(f"Doublons job_id supprimés : {n}")
    else:
        df.insert(0, "job_id", range(1, len(df) + 1))
        log("Pas de colonne job_id : identifiant généré")

    # Types numériques
    for c in [c for c in NUMERIC if c in df.columns]:
        df[c] = pd.to_numeric(df[c], errors="coerce")

    # Textes : espaces + normalisation de catégories
    for c in [c for c in TEXT if c in df.columns]:
        df[c] = df[c].astype("string").str.strip()
    if "experience_level" in df.columns:
        base = df["experience_level"].str.replace(r"\s*\(.*\)", "", regex=True).str.strip()  # "Senior (6-9 yrs)" -> "Senior"
        df["experience_level"] = base.str.lower().map(EXPERIENCE_MAP).fillna(base)
    if "remote_work" in df.columns:
        df["remote_work"] = df["remote_work"].str.lower().map(REMOTE_MAP) \
            .fillna(df["remote_work"])

    if "is_llm_role" in df.columns:
        df["is_llm_role"] = df["is_llm_role"].map(to_bool)

    # Salaires invalides (<= 0) -> manquants (non supprimés : l'offre reste utile)
    if "annual_salary_usd" in df.columns:
        bad = int((df["annual_salary_usd"] <= 0).sum())
        df.loc[df["annual_salary_usd"] <= 0, "annual_salary_usd"] = pd.NA
        log(f"Salaires <= 0 mis à NaN : {bad}")

    # Compétences -> tableau
    if "required_skills" in df.columns:
        df["required_skills"] = df["required_skills"].map(parse_skills)
    log(f"Valeurs manquantes après (hors skills) : {int(df.drop(columns=['required_skills'], errors='ignore').isna().sum().sum())}")
    return df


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
    df = clean(pd.read_csv(CSV_PATH))
    docs = to_documents(df)

    col = get_collection()
    res = col.bulk_write([ReplaceOne({"_id": d["_id"]}, d, upsert=True) for d in docs])
    log(f"Upsert : {res.upserted_count} insérés, {res.modified_count} modifiés")

    for field in ("country", "job_category", "experience_level", "industry", "remote_work"):
        col.create_index([(field, ASCENDING)])
    col.create_index([("required_skills", ASCENDING)])
    log(f"Terminé : {col.count_documents({})} documents dans la collection '{col.name}'")


if __name__ == "__main__":
    main()
