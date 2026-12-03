"""Connexion MongoDB partagée par l'import et l'application.

Aucune IP codée en dur : l'hôte vient de MONGO_HOST (= nom du service Compose,
résolu par le DNS interne de Docker).
"""
import os
from urllib.parse import quote_plus

from pymongo import MongoClient

COLLECTION = "jobs"


def get_client(timeout_ms: int = 5000) -> MongoClient:
    host = os.environ.get("MONGO_HOST", "mongo")
    port = os.environ.get("MONGO_PORT", "27017")
    user = quote_plus(os.environ["MONGO_USER"])
    pwd = quote_plus(os.environ["MONGO_PASSWORD"])
    uri = f"mongodb://{user}:{pwd}@{host}:{port}/?authSource=admin"
    return MongoClient(uri, serverSelectionTimeoutMS=timeout_ms)


def get_collection(client: MongoClient | None = None):
    client = client or get_client()
    return client[os.environ.get("MONGO_DB", "ai_jobs")][COLLECTION]
