# Rapport Projet Docker 4A - trame à compléter (15-20 pages -> exporter en PDF : rapport/Rapport_Projet_Docker_4A.pdf)

Page de garde : établissement, promo 4A, titre, membres, enseignant, année 2026-2027. Sommaire paginé.

1. Introduction - contexte (métiers IA, télétravail, écarts salariaux), problématique, objectifs.
2. Dataset - 1 500 lignes, 25 colonnes ; variables clés ; qualité et limites (dataset pédagogique).
3. Architecture - schéma app / mongo / importer / volume / réseau `backend` ; flux.
4. Choix de la base - MongoDB : modèle (collection `jobs`, `required_skills` = tableau), 2 avantages (tableau natif, schéma souple/import simple) + 1 limite (pas de jointures riches / intégrité). Requêtes dashboard (agrégations).
5. Préparation - tableau AVANT/APRÈS : manquants, doublons job_id, types, normalisation experience_level/remote_work, salaires <= 0, parsing skills. Sortie du log `docker compose logs importer` à citer. Import = upsert idempotent.
6. Application Streamlit - connexion (db.py, variables d'env), filtres, KPI, gestion d'erreurs (Mongo down / base vide).
7. Dockerfile - python:3.12-slim (léger, officiel) ; WORKDIR /app ; COPY requirements avant le code (cache) ; utilisateur non-root ; EXPOSE 8501 ; CMD streamlit ; .dockerignore ; HEALTHCHECK.
8. Docker Compose - services, ports (8501 seul publié), réseau, volume mongo_data, variables .env, depends_on (service_healthy / service_completed_successfully), restart unless-stopped.
9. Dashboard - 4 KPI, 5 filtres, 7 visualisations, 2 analyses originales (télétravail x expérience ; compétences x salaire) + interprétation prudente.
10. Tests T1-T8 - une preuve courte chacun :
    T1 `docker compose build` | T2 `up -d` | T3 `docker compose ps` | T4 capture http://localhost:8501 |
    T5 KPI = nb documents (`countDocuments`) | T6 capture avant/après filtre pays | T7 down/up puis KPI identiques | T8 `down -v --rmi local` puis reconstruction.
11. Difficultés - ex. ordre de démarrage (healthcheck), mot de passe root appliqué au 1er init seulement.
12. Conclusion - bilan, améliorations (Mongo Express, tests automatiques, CI, Kubernetes).
Annexes - extraits de code, commandes.
