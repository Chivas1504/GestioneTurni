from __future__ import annotations

import os
from pathlib import Path


def _default_user_data_root() -> Path:
    override = os.environ.get("GESTIONE_TURNI_DATA_DIR", "").strip()
    if override:
        return Path(override).expanduser().resolve()
    return Path.home() / "GestioneTurniData"


DATA_ROOT = _default_user_data_root()
CONFIG_DIR = DATA_ROOT / "config"
QUEUE_DIR = DATA_ROOT / "queue"
HISTORY_DIR = DATA_ROOT / "history"
HISTORY_FILE = HISTORY_DIR / "history.json"
HISTORY_LOCK_FILE = HISTORY_DIR / "history.lock"


def ensure_data_directories() -> None:
    for directory in (DATA_ROOT, CONFIG_DIR, QUEUE_DIR, HISTORY_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def get_config_file(profile: str | None) -> Path:
    filename = "config.json" if profile is None else f"config_{profile}.json"
    return CONFIG_DIR / filename


def get_turns_file(profile: str | None) -> Path:
    filename = "turns.json" if profile is None else f"turns_{profile}.json"
    return QUEUE_DIR / filename


def get_turns_lock_file(profile: str | None) -> Path:
    filename = "turns.lock" if profile is None else f"turns_{profile}.lock"
    return QUEUE_DIR / filename
