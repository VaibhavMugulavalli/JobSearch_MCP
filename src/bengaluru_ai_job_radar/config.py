"""Configuration management — loads settings from environment variables."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

# ---------------------------------------------------------------------------
# Load .env if present (project root or cwd)
# ---------------------------------------------------------------------------
_project_root = Path(__file__).resolve().parent.parent.parent
_env_file = _project_root / ".env"
if _env_file.exists():
    load_dotenv(_env_file)
else:
    load_dotenv()  # fallback: look in cwd


def get_tavily_api_key() -> str | None:
    """Return the Tavily API key or None if not set."""
    return os.getenv("TAVILY_API_KEY")


def get_database_path() -> str:
    """Return the JSON database path, defaulting to data/bengaluru_ai_job_radar.json."""
    default = str(_project_root / "data" / "bengaluru_ai_job_radar.json")
    return os.getenv("DATABASE_PATH", default)
