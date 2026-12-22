import os
from pathlib import Path

from dotenv import load_dotenv

RACINE = Path(__file__).resolve().parents[1]

# Charge le fichier .env du projet. Une variable déjà définie dans l'environnement
# (par exemple sur Railway) garde sa valeur.
load_dotenv(RACINE / ".env")

DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql://pipeline:pipeline@localhost:5433/news_energie"
)
