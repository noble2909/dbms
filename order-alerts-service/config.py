import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

class Config:
    SERVICE_NAME = "order-alerts-service"
    PORT = int(os.getenv("PORT", 5002))
    DEBUG = os.getenv("DEBUG", "True").lower() in ("true", "1", "yes")
    DATABASE_PATH = Path(os.getenv("DATABASE_PATH", BASE_DIR / "order_alerts.db"))
    PRODUCTION_SERVICE_URL = os.getenv("PRODUCTION_SERVICE_URL", "http://127.0.0.1:5001")
    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "car-plant-super-secret-jwt-key-2026")
    JWT_EXPIRATION_HOURS = int(os.getenv("JWT_EXPIRATION_HOURS", 24))
