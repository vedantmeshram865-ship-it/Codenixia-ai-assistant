"""Central configuration. Reads Streamlit secrets first, then environment variables."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "app.db"
CSV_LOG_PATH = DATA_DIR / "leads_log.csv"
KB_PATH = DATA_DIR / "knowledge_base.json"

COMPANY_NAME = "Codenixia"
COMPANY_SITE = "www.codenixia.com"


def get_setting(key: str, default: str = "") -> str:
    """Return a setting from st.secrets (if available) or the environment."""
    try:
        import streamlit as st

        if key in st.secrets:
            value = st.secrets[key]
            if value is not None and str(value).strip() != "":
                return str(value).strip()
    except Exception:
        pass
    return os.getenv(key, default).strip()


def smtp_configured() -> bool:
    return all(get_setting(k) for k in ("SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD", "ADMIN_EMAIL"))
