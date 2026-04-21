"""
rtfm/config.py
Manages ~/.rtfm/config.json — user preferences and path settings.
"""
import json
from pathlib import Path

CONFIG_DIR  = Path.home() / ".rtfm"
CONFIG_FILE = CONFIG_DIR / "config.json"
DB_FILE     = CONFIG_DIR / "rtfm.db"

DEFAULTS: dict = {
    "pdf_path":             "",
    "db_path":              str(DB_FILE),
    "fuzzy_threshold":      60,
    "history_limit":        50,
    "default_results_limit": 20,
}


def init_dirs() -> None:
    """Ensure the ~/.rtfm directory exists."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)


def load() -> dict:
    """Load config, merging with defaults for any missing keys."""
    if not CONFIG_FILE.exists():
        return DEFAULTS.copy()
    try:
        with open(CONFIG_FILE) as f:
            return {**DEFAULTS, **json.load(f)}
    except (json.JSONDecodeError, OSError):
        return DEFAULTS.copy()


def save(cfg: dict) -> None:
    """Persist config to disk."""
    init_dirs()
    with open(CONFIG_FILE, "w") as f:
        json.dump(cfg, f, indent=2)


def get(key: str):
    """Get a single config value."""
    return load().get(key)


def set_value(key: str, value) -> None:
    """Set a single config value and save."""
    cfg = load()
    cfg[key] = value
    save(cfg)
