"""
Central configuration and logging setup for SmartRecall AI.
Reads optional environment overrides without hardcoding production secrets.
"""
from __future__ import annotations

import logging
import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def _load_dotenv(env_path: Path) -> None:
    """Minimal, dependency-free .env loader that populates unset env vars."""
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


_load_dotenv(BASE_DIR / ".env")

DATA_DIR = BASE_DIR / "data"
RAW_DATA_PATH = DATA_DIR / "raw" / "skill_builder_data.csv"
PROCESSED_DIR = DATA_DIR / "processed"
CLEANED_DATA_PATH = PROCESSED_DIR / "cleaned_dataset.csv"
INTERACTION_FEATURES_PATH = PROCESSED_DIR / "interaction_features.csv"

MODELS_DIR = BASE_DIR / "models"
RF_MODEL_PATH = MODELS_DIR / "random_forest_model.pkl"
LR_MODEL_PATH = MODELS_DIR / "logistic_regression_model.pkl"
FEATURE_COLUMNS_PATH = MODELS_DIR / "feature_columns.json"
MODEL_METADATA_PATH = MODELS_DIR / "model_metadata.json"

REPORTS_DIR = BASE_DIR / "reports"
FIGURES_DIR = REPORTS_DIR / "figures"
DATASET_ANALYSIS_REPORT = REPORTS_DIR / "dataset_analysis.txt"
MODEL_EVALUATION_REPORT = REPORTS_DIR / "model_evaluation.txt"

DATABASE_DIR = BASE_DIR / "database"
_db_override = os.environ.get("SMARTRECALL_DB_PATH", "").strip()
if _db_override:
    _p = Path(_db_override)
    DB_PATH = _p if _p.is_absolute() else (BASE_DIR / _p)
else:
    DB_PATH = DATABASE_DIR / "smartrecall.db"
SCHEMA_PATH = DATABASE_DIR / "schema.sql"

ASSETS_DIR = BASE_DIR / "assets"
STYLE_CSS_PATH = ASSETS_DIR / "style.css"

# Ephemeral runtime secret fallback when SMARTRECALL_SECRET_KEY is not configured
_RUNTIME_EPHEMERAL_SECRET = secrets.token_hex(32)


def get_secret_key() -> str:
    """Return configured secret key from environment or process-ephemeral secret."""
    val = os.environ.get("SMARTRECALL_SECRET_KEY", "").strip()
    if val and val != "change-this-to-a-strong-random-secret-key":
        return val
    return _RUNTIME_EPHEMERAL_SECRET


# Risk thresholds based on predicted probability of answering the next question correctly
RISK_THRESHOLDS = {
    "HIGH_MAX": 0.55,    # < 0.55 -> HIGH RISK
    "MEDIUM_MAX": 0.75,  # 0.55 to < 0.75 -> MEDIUM RISK
    # >= 0.75 -> LOW RISK
}

# Minimum interactions before ML prediction is considered sufficiently personalized
MIN_HISTORY_FOR_PERSONALIZED_PRED = 3

# Random seed for reproducibility
RANDOM_STATE = 42

# Response time cap in milliseconds (5 minutes) to prevent extreme session-idle outliers
MAX_RESPONSE_TIME_MS = 300_000
MAX_ATTEMPT_CAP = 20

# Brand Design System Tokens
BRAND = {
    "name": "SmartRecall AI",
    "tagline": "Learn Smarter. Remember Longer.",
    "primary": "#172554",      # Deep Navy
    "secondary": "#2563EB",    # Royal Blue
    "accent": "#8B5CF6",       # Soft Purple
    "background": "#F5F7FC",
    "card_bg": "#FFFFFF",
    "text_primary": "#172033",
    "text_secondary": "#64748B",
    "success": "#16A34A",
    "warning": "#F59E0B",
    "danger": "#DC2626",
}


def get_logger(name: str) -> logging.Logger:
    """Return a configured logger without duplicate handlers."""
    logger = logging.getLogger(name)
    if not logger.handlers:
        level_name = os.environ.get("SMARTRECALL_LOG_LEVEL", "INFO").upper()
        level = getattr(logging, level_name, logging.INFO)
        logger.setLevel(level)
        handler = logging.StreamHandler()
        handler.setLevel(level)
        formatter = logging.Formatter(
            "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)
        logger.propagate = False
    return logger
