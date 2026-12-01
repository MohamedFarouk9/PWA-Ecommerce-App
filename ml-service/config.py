"""
Shared configuration and MySQL connection helper for the PWA E-Commerce ML Service.

Loads environment variables from `ml-service/.env` first, and automatically falls back
to `../backend/.env` so you don't have to duplicate Laravel's MySQL credentials.
"""

from pathlib import Path
import os
import pymysql
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
ARTIFACTS_DIR = BASE_DIR / "artifacts"
ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)

# Load ml-service/.env if present, then backfill any missing vars from backend/.env
load_dotenv(BASE_DIR / ".env", override=False)
load_dotenv(BASE_DIR.parent / "backend" / ".env", override=False)


def get_db_config() -> dict:
    return {
        "host": os.getenv("DB_HOST", "127.0.0.1"),
        "port": int(os.getenv("DB_PORT", "3306")),
        "database": os.getenv("DB_DATABASE", "pwa-ecommrce"),
        "user": os.getenv("DB_USERNAME", "root"),
        "password": os.getenv("DB_PASSWORD", ""),
        "charset": "utf8mb4",
        "cursorclass": pymysql.cursors.DictCursor,
    }


def get_mysql_connection():
    """Return an open PyMySQL connection to the Laravel database."""
    return pymysql.connect(**get_db_config())


CONTENT_WEIGHT = float(os.getenv("CONTENT_WEIGHT", "0.55"))
COPURCHASE_WEIGHT = float(os.getenv("COPURCHASE_WEIGHT", "0.45"))
