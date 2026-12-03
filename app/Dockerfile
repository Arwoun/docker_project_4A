# Image légère officielle ; version mineure fixée pour la reproductibilité
FROM python:3.12-slim

# Pas de .pyc, logs non bufferisés (visibles dans `docker logs`)
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# 1) requirements d'abord : la couche pip reste en cache tant qu'ils ne changent pas
COPY requirements.txt .
RUN pip install -r requirements.txt

# 2) puis le code (change souvent)
COPY . .

# Utilisateur non-root
RUN useradd --create-home appuser && chown -R appuser /app
USER appuser

EXPOSE 8501

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request as u; u.urlopen('http://localhost:8501/_stcore/health')" || exit 1

CMD ["streamlit", "run", "app.py", "--server.port=8501", "--server.address=0.0.0.0", "--browser.gatherUsageStats=false"]
