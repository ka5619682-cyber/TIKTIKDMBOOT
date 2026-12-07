import os
from pathlib import Path

import yaml


def env(name: str, default: str | None = None) -> str | None:
    v = os.environ.get(name, default)
    return v if v not in ("", None) else default


TIKTOK_APP_ID = env("TIKTOK_APP_ID")
TIKTOK_APP_SECRET = env("TIKTOK_APP_SECRET")
PUBLIC_URL = (env("PUBLIC_URL", "http://localhost:8000") or "").rstrip("/")
ADMIN_TOKEN = env("ADMIN_TOKEN")  # protects /admin/* and /oauth/start
ORDER_WEBHOOK_URL = env("ORDER_WEBHOOK_URL")  # Vaxaro webhook or Google Apps Script URL
ORDER_WEBHOOK_TOKEN = env("ORDER_WEBHOOK_TOKEN")  # sent as Authorization: Bearer ...
CLAUDE_MODEL = env("CLAUDE_MODEL", "claude-opus-5-5")
DATA_DIR = Path(env("DATA_DIR", "./data"))
CATALOG_FILE = Path(env("CATALOG_FILE", "./catalog.yaml"))
REPLY_DELAY_SECONDS = float(env("REPLY_DELAY_SECONDS", "4"))
BOT_PAUSE_HOURS = float(env("BOT_PAUSE_HOURS", "24"))
TIKTOK_API = "https://business-api.tiktok.com/open_api/v1.3"


def load_catalog() -> dict:
    with open(CATALOG_FILE, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}
