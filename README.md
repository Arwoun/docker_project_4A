# Projet Docker 4A - Marché de l'emploi IA 2025-2026

Application **Streamlit** lisant une base **MongoDB**, orchestrées par **Docker Compose**.

```
Navigateur -> app (Streamlit :8501) --réseau Docker "backend"--> mongo (MongoDB 7) -> volume mongo_data
                                          ^ importer (one-shot : CSV -> MongoDB)
```

## Prérequis
- Docker (Desktop ou Engine) avec le plugin Compose v2. Rien d'autre (pas de MongoDB/Python local).
- Le fichier `data/ai_jobs_market_2025_2026.csv` (dataset fourni) dans le dossier `data/`.

## Lancement
```bash
cp .env.example .env        # Windows : copy .env.example .env  puis modifier MONGO_PASSWORD
docker compose up -d --build
docker compose ps           # mongo = healthy, importer = Exited (0), app = running
```
Ouvrir http://localhost:8501

Ordre de démarrage : `mongo` (healthcheck) -> `importer` (charge le CSV puis s'arrête) -> `app`.

## Commandes utiles
| Action | Commande |
|---|---|
| Logs | `docker compose logs -f app` / `docker compose logs importer` |
| Ré-importer le CSV (idempotent) | `docker compose run --rm importer` |
| Compter les documents | `docker compose exec mongo mongosh -u $MONGO_USER -p $MONGO_PASSWORD --authenticationDatabase admin ai_jobs --eval "db.jobs.countDocuments()"` |
| Arrêt (données conservées) | `docker compose down` |
| Redémarrage | `docker compose up -d` |

## Reconstruction complète (test T8)
```bash
docker compose down -v --rmi local   # supprime conteneurs, volume (DONNÉES), images
docker compose up -d --build
```

## Persistance (test T7)
`docker compose down` puis `docker compose up -d` : le dashboard affiche toujours les offres
(volume nommé `mongo_data`). Seul `down -v` efface les données.

## Assistant IA (questions en langage naturel)

L'onglet **🤖 Assistant IA** répond en français à des questions sur les données
(« Quel est le salaire moyen par niveau d'expérience ? »). Le modèle traduit la question en
pipeline d'agrégation MongoDB, l'application le vérifie (lecture seule, opérateurs autorisés),
l'exécute, puis le modèle rédige la réponse à partir des résultats réels. La requête est affichée.
Code : `app/agent.py` (bibliothèque standard Python uniquement, aucune dépendance ajoutée).

**Mode local, gratuit (par défaut)** : le profil `ia` (`COMPOSE_PROFILES=ia` dans `.env`) démarre
un conteneur **Ollama** et télécharge le modèle `qwen2.5:3b` (≈ 2 Go, une seule fois, conservé dans
le volume `ollama_models`). Fonctionne sur CPU ; une réponse prend de 30 s à 2 min.

```bash
docker compose up -d --build
docker compose logs -f ollama-pull        # suivre le téléchargement du modèle
```

PC peu puissant : `OLLAMA_MODEL=qwen2.5:1.5b`. Sans IA : vider `COMPOSE_PROFILES` (le reste du projet
fonctionne normalement).

**Mode en ligne, gratuit** : créer une clé sur https://openrouter.ai/keys, puis dans `.env`
`OPENROUTER_API_KEY=sk-or-...` (le modèle `openrouter/free` choisit un modèle gratuit disponible).
Ollama devient inutile. Ne jamais committer la clé.

## Structure du projet
```
docker_project_4A/
├── app/                       # Image applicative (Streamlit)
│   ├── app.py                 # Dashboard : KPI, filtres, graphiques, analyses
│   ├── db.py                  # Connexion MongoDB (via variables d'environnement)
│   ├── agent.py               # Assistant IA (Ollama local ou OpenRouter gratuit)
│   ├── import_data.py         # Import CSV -> MongoDB (nettoyage, idempotent)
│   ├── requirements.txt       # Dépendances Python
│   ├── Dockerfile             # Construction de l'image de l'application
│   └── .dockerignore
├── data/
│   └── ai_jobs_market_2025_2026.csv   # Dataset source (lu par l'importer)
├── database/
│   └── scripts_initialisation/
│       └── 01_init.js         # Collection + index unique (1er démarrage mongo)
├── rapport/
│   └── Trame_Rapport.md       # Trame du rapport PDF
├── compose.yaml               # Orchestration : mongo, importer, app (+ ollama, profil « ia »)
├── .env.example               # Variables d'environnement (sans secret réel)
├── .gitignore
└── README.md
```

## Choix techniques
- **MongoDB** : offres = documents autonomes, `required_skills` est un tableau natif (pas de table de jointure), schéma souple. Limite : jointures/contraintes d'intégrité moins naturelles qu'en SQL.
- **Réseau** : l'app joint `mongo` par son nom de service (DNS Docker), aucune IP codée en dur. Le port 27017 n'est pas publié.
- **Secrets** : dans `.env` (ignoré par git) ; `.env.example` ne contient que des valeurs factices.

## Dépannage
- *CSV introuvable* : vérifier le nom exact dans `data/`.
- *Dashboard vide* : `docker compose logs importer`, puis `docker compose run --rm importer`.
- *Changement de mot de passe sans effet* : l'utilisateur root n'est créé qu'à la 1re initialisation -> `docker compose down -v`.
- *Port 8501 occupé* : changer `APP_PORT` dans `.env`.
