"""
Runtime settings, read once from the environment and the first `.env` found.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

HOME = Path.home() / ".swarm_squad"
ENV_FILE = next(
    (
        p
        for p in (
            Path.cwd() / ".env",
            Path(__file__).resolve().parents[2] / ".env",
            HOME / ".env",
        )
        if p.exists()
    ),
    None,
)
if ENV_FILE:
    load_dotenv(ENV_FILE)


def path_setting(name, default):
    """Path setting; relative values are relative to the `.env` that set them."""
    value = os.getenv(name)
    if not value:
        return default
    path = Path(value).expanduser()
    return path if path.is_absolute() or not ENV_FILE else ENV_FILE.parent / path


MAPBOX_TOKEN = os.getenv("MAPBOX_ACCESS_TOKEN", "")
OLLAMA_API_URL = os.getenv("OLLAMA_API_URL", "http://localhost:11434")
DB_PATH = path_setting("DATABASE_PATH", HOME / "swarm_squad.db")
SENTINEL_DIR = path_setting("SENTINEL_DIR", HOME / "sentinel")
ORIGIN = (-81.049, 29.189)  # lon, lat of the map centre (Embry-Riddle, Daytona Beach)
