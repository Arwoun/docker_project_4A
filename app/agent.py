"""
Assistant IA : répond en français à des questions sur les offres stockées dans MongoDB.

Fonctionnement en 3 étapes :
  1. Le modèle de langage traduit la question en pipeline d'agrégation MongoDB (JSON).
  2. Le pipeline est vérifié (lecture seule, opérateurs autorisés) puis exécuté sur `jobs`.
  3. Le modèle rédige la réponse à partir des résultats réels (il n'invente pas les chiffres).

Deux fournisseurs, tous deux via l'API compatible OpenAI (/chat/completions) :
  - "ollama"     : modèle local, gratuit, dans le conteneur `ollama` (par défaut) ;
  - "openrouter" : modèle gratuit en ligne (`openrouter/free`), nécessite OPENROUTER_API_KEY.
"""

import json
import os
import re
import urllib.error
import urllib.request
from datetime import date, datetime

# ------------------------------------------------------------------
# Configuration (variables d'environnement transmises par Docker Compose)
# ------------------------------------------------------------------
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "").strip()
LLM_PROVIDER = (os.getenv("LLM_PROVIDER", "") or ("openrouter" if OPENROUTER_API_KEY else "ollama")).lower()

if LLM_PROVIDER == "openrouter":
    BASE_URL = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
    MODEL = os.getenv("OPENROUTER_MODEL", "openrouter/free")
else:
    LLM_PROVIDER = "ollama"
    BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://ollama:11434/v1")
    MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:3b")

TIMEOUT_S = int(os.getenv("LLM_TIMEOUT", "180"))  # un petit modèle sur CPU peut être lent
MAX_ROWS = 50

# ------------------------------------------------------------------
# Sécurité : seuls des pipelines en lecture seule sont exécutés
# ------------------------------------------------------------------
ALLOWED_STAGES = {
    "$match", "$group", "$sort", "$limit", "$project", "$unwind", "$count",
    "$addFields", "$set", "$sortByCount", "$bucket", "$skip",
}
FORBIDDEN_KEYS = {
    "$out", "$merge", "$lookup", "$graphLookup", "$unionWith", "$function",
    "$accumulator", "$where", "$facet", "$documents", "$currentOp", "$collStats",
}


class AgentError(Exception):
    pass


def _scan_forbidden(obj) -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in FORBIDDEN_KEYS:
                raise AgentError(f"Opérateur interdit dans la requête : {k}")
            _scan_forbidden(v)
    elif isinstance(obj, list):
        for v in obj:
            _scan_forbidden(v)


def validate_pipeline(pipeline) -> list:
    """Vérifie le pipeline proposé par le modèle et ajoute une limite de lignes."""
    if not isinstance(pipeline, list) or not pipeline:
        raise AgentError("La requête doit être une liste d'étapes non vide.")
    for stage in pipeline:
        if not isinstance(stage, dict) or len(stage) != 1:
            raise AgentError(f"Étape invalide : {stage!r}")
        name = next(iter(stage))
        if name not in ALLOWED_STAGES:
            raise AgentError(f"Étape non autorisée : {name}")
    _scan_forbidden(pipeline)
    if not any("$limit" in s or "$count" in s for s in pipeline):
        pipeline = pipeline + [{"$limit": MAX_ROWS}]
    return pipeline


# ------------------------------------------------------------------
# Appel au modèle (API compatible OpenAI, bibliothèque standard uniquement)
# ------------------------------------------------------------------
def chat(messages: list, json_mode: bool = False, temperature: float = 0.0) -> str:
    payload = {"model": MODEL, "messages": messages, "temperature": temperature, "stream": False}
    if json_mode and LLM_PROVIDER == "ollama":
        payload["response_format"] = {"type": "json_object"}
    headers = {"Content-Type": "application/json"}
    if LLM_PROVIDER == "openrouter":
        headers["Authorization"] = f"Bearer {OPENROUTER_API_KEY}"
        headers["X-Title"] = "Projet Docker 4A - AI Jobs"
    req = urllib.request.Request(
        f"{BASE_URL.rstrip('/')}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:300]
        raise AgentError(f"Le modèle a renvoyé une erreur HTTP {exc.code} : {detail}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise AgentError(f"Modèle injoignable ({BASE_URL}) : {exc}") from exc
    try:
        return data["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, TypeError) as exc:
        raise AgentError(f"Réponse inattendue du modèle : {str(data)[:300]}") from exc


def status() -> dict:
    """Indique si le modèle est joignable (pour l'affichage dans l'onglet)."""
    info = {"provider": LLM_PROVIDER, "model": MODEL, "base_url": BASE_URL, "ok": False, "detail": ""}
    if LLM_PROVIDER == "openrouter" and not OPENROUTER_API_KEY:
        info["detail"] = "OPENROUTER_API_KEY manquante dans .env"
        return info
    url = f"{BASE_URL.rstrip('/')}/models"
    headers = {"Authorization": f"Bearer {OPENROUTER_API_KEY}"} if LLM_PROVIDER == "openrouter" else {}
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=5) as resp:
            models = json.loads(resp.read().decode("utf-8")).get("data", [])
        ids = {m.get("id", "") for m in models}
        if LLM_PROVIDER == "ollama" and not any(i == MODEL or i.startswith(MODEL + ":") for i in ids):
            info["detail"] = f"Ollama répond mais le modèle {MODEL} n'est pas encore téléchargé (service ollama-pull)."
            return info
        info["ok"] = True
    except Exception as exc:  # noqa: BLE001 — on affiche simplement la cause
        info["detail"] = f"Injoignable : {exc}"
    return info


# ------------------------------------------------------------------
# Prompts
# ------------------------------------------------------------------
FIELD_HINTS = {
    "annual_salary_usd": "salaire annuel en dollars",
    "demand_score": "score de demande 0-100",
    "demand_growth_yoy_pct": "croissance de la demande sur un an, en %",
    "is_llm_role": "rôle LLM / IA générative",
    "experience_level": "niveau d'expérience",
    "remote_work": "mode de travail",
}


def _type_name(v) -> str:
    if isinstance(v, bool):
        return "bool"
    if isinstance(v, int):
        return "int"
    if isinstance(v, float):
        return "float"
    if isinstance(v, list):
        return "tableau de str"
    if isinstance(v, (datetime, date)):
        return "date"
    return "str"


def skills_field(collection) -> str:
    """Nom du champ tableau des compétences (skills ou required_skills selon la version)."""
    doc = collection.find_one({}, {"_id": 0}) or {}
    for k, v in doc.items():
        if isinstance(v, list):
            return k
    return "skills"


def describe_schema(collection) -> str:
    """Décrit la collection au modèle à partir d'un document réel, avec les valeurs exactes
    des champs texte peu variés (pays, niveaux, secteurs…)."""
    doc = collection.find_one({}, {"_id": 0}) or {}
    total = collection.estimated_document_count()
    lines = [f"Collection MongoDB `{collection.name}` : une offre d'emploi IA par document ({total} offres).",
             "Champs (type) :"]
    values_lines = []
    for k, v in doc.items():
        hint = f", {FIELD_HINTS[k]}" if k in FIELD_HINTS else ""
        if isinstance(v, list):
            hint += f" -> utiliser {{\"$unwind\": \"${k}\"}} pour compter"
        lines.append(f"- {k} ({_type_name(v)}{hint})")
        if isinstance(v, str):
            distinct = [x for x in collection.distinct(k) if x is not None]
            if len(distinct) <= 30:
                values_lines.append(f"- {k} : {', '.join(sorted(map(str, distinct)))}")
    if values_lines:
        lines.append("Valeurs exactes des champs texte (respecter majuscules et orthographe) :")
        lines += values_lines
    return "\n".join(lines)


PIPELINE_INSTRUCTIONS = """Tu es un assistant d'analyse de données. Tu traduis la question de l'utilisateur
en pipeline d'agrégation MongoDB sur la collection décrite dans le schéma.

Réponds UNIQUEMENT avec un objet JSON, sans texte autour, de la forme :
{"pipeline": [ ...étapes... ], "explication": "une phrase en français"}

Règles :
- Étapes autorisées : $match, $group, $sort, $limit, $project, $unwind, $count, $addFields, $sortByCount, $bucket.
- Utilise exactement les noms de champs et les valeurs données dans le schéma.
- Arrondis les moyennes avec {"$round": [ ... , 0]}.
- Termine par $sort puis $limit (20 au maximum) quand le résultat est une liste.
- Si la question ne porte pas sur les données, réponds {"pipeline": null, "explication": "..."}.

Exemples :
Question : Quel est le salaire moyen par pays ?
{"pipeline": [{"$group": {"_id": "$country", "salaire_moyen": {"$avg": "$annual_salary_usd"}, "offres": {"$sum": 1}}}, {"$project": {"salaire_moyen": {"$round": ["$salaire_moyen", 0]}, "offres": 1}}, {"$sort": {"salaire_moyen": -1}}, {"$limit": 20}], "explication": "Moyenne du salaire annuel regroupée par pays."}

Question : Quelles sont les 5 compétences les plus demandées pour les postes Senior ?
{"pipeline": [{"$match": {"experience_level": "Senior"}}, {"$unwind": "$__SKILLS__"}, {"$group": {"_id": "$__SKILLS__", "offres": {"$sum": 1}}}, {"$sort": {"offres": -1}}, {"$limit": 5}], "explication": "Compte des compétences dans les offres Senior."}

Question : Combien d'offres LLM en télétravail complet en France ?
{"pipeline": [{"$match": {"is_llm_role": true, "remote_work": "Fully Remote", "country": "France"}}, {"$count": "offres"}], "explication": "Nombre d'offres correspondant aux trois critères."}
"""

ANSWER_INSTRUCTIONS = """Tu es un assistant d'analyse du marché de l'emploi en IA.
Réponds en français, en 2 à 5 phrases, à partir UNIQUEMENT des résultats fournis
(issus de la base MongoDB). Donne les chiffres clés (salaires en dollars, arrondis).
N'invente aucune donnée. Si les résultats sont vides, dis-le simplement.
Rappelle si utile que le dataset est pédagogique (1 500 offres, pas tout le marché)."""


def _extract_json(text: str) -> dict:
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()  # modèles « raisonnants »
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, flags=re.S)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError:
                pass
    raise AgentError(f"Le modèle n'a pas renvoyé de JSON exploitable : {text[:200]}")


def _jsonable(rows: list) -> list:
    def conv(v):
        if isinstance(v, (datetime, date)):
            return v.isoformat()[:10]
        if isinstance(v, dict):
            return {k: conv(x) for k, x in v.items()}
        if isinstance(v, list):
            return [conv(x) for x in v]
        return v
    return [conv(r) for r in rows]


# ------------------------------------------------------------------
# Agent
# ------------------------------------------------------------------
def ask(collection, question: str, schema: str | None = None) -> dict:
    """Répond à une question sur la collection. Renvoie {answer, pipeline, explication, rows, error}."""
    schema = schema or describe_schema(collection)
    instructions = PIPELINE_INSTRUCTIONS.replace("__SKILLS__", skills_field(collection))
    messages = [
        {"role": "system", "content": instructions + "\n\nSchéma :\n" + schema},
        {"role": "user", "content": f"Question : {question}"},
    ]
    result = {"answer": "", "pipeline": None, "explication": "", "rows": [], "error": None}

    rows, last_error = None, None
    for _attempt in range(2):  # une seconde chance si la requête est invalide
        plan = _extract_json(chat(messages, json_mode=True))
        result["explication"] = str(plan.get("explication", ""))
        pipeline = plan.get("pipeline")
        if pipeline is None:  # question hors données
            result["answer"] = result["explication"] or "Je ne peux répondre qu'aux questions sur les offres du dataset."
            return result
        try:
            pipeline = validate_pipeline(pipeline)
            rows = _jsonable(list(collection.aggregate(pipeline, maxTimeMS=10000)))
            result["pipeline"] = pipeline
            break
        except Exception as exc:  # noqa: BLE001 — erreur renvoyée au modèle pour correction
            last_error = str(exc)
            messages += [
                {"role": "assistant", "content": json.dumps(plan, ensure_ascii=False)},
                {"role": "user", "content": f"Cette requête a échoué : {last_error}. Corrige-la et renvoie uniquement le JSON."},
            ]
    if rows is None:
        result["error"] = last_error
        result["answer"] = "Je n'ai pas réussi à construire une requête valide pour cette question. Essayez de la reformuler."
        return result

    result["rows"] = rows
    payload = json.dumps(rows[:MAX_ROWS], ensure_ascii=False, default=str)[:6000]
    result["answer"] = chat(
        [
            {"role": "system", "content": ANSWER_INSTRUCTIONS},
            {"role": "user", "content": f"Question : {question}\n\nRésultats de la base (JSON) :\n{payload}"},
        ],
        temperature=0.2,
    ).strip()
    result["answer"] = re.sub(r"<think>.*?</think>", "", result["answer"], flags=re.S).strip()
    return result
