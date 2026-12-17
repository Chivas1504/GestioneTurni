from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.file_io import file_lock, read_json_with_retries, write_json_atomic
from app.paths import QUEUE_DIR
from app.paths import get_turns_file as resolve_turns_file
from app.paths import get_turns_lock_file as resolve_turns_lock_file
from app.values import safe_number

_active_storage_profile: str | None = None


def set_active_storage_profile(profile: str | None) -> None:
    global _active_storage_profile

    if profile is not None and not str(profile).strip():
        raise ValueError(f"Profilo di salvataggio non valido: {profile}")

    _active_storage_profile = profile


def get_turns_file() -> Path:
    return resolve_turns_file(_active_storage_profile)


def get_turns_lock_file() -> Path:
    return resolve_turns_lock_file(_active_storage_profile)


def load_turns() -> dict[str, int]:
    QUEUE_DIR.mkdir(parents=True, exist_ok=True)

    try:
        with file_lock(get_turns_lock_file(), "del file dei turni"):
            return _load_turns_unlocked()

    except (OSError, TimeoutError, ValueError, TypeError, json.JSONDecodeError):
        raise OSError(
            "Impossibile leggere i turni salvati. La coda non è stata azzerata. "
            "Controlla il file dei turni e riprova."
        )


def save_turns(turns: dict[str, Any]) -> None:
    QUEUE_DIR.mkdir(parents=True, exist_ok=True)

    safe_turns = _normalise_turns(turns)

    with file_lock(get_turns_lock_file(), "del file dei turni"):
        write_json_atomic(get_turns_file(), safe_turns)


def _normalise_turns(turns: dict[str, Any]) -> dict[str, int]:
    result: dict[str, int] = {}
    for key, value in turns.items():
        doctor_id = str(key).strip()
        if doctor_id:
            result[doctor_id] = safe_number(value)
    if _active_storage_profile and _active_storage_profile not in result:
        result[_active_storage_profile] = 0
    return result


def _default_turns() -> dict[str, int]:
    if _active_storage_profile:
        return {_active_storage_profile: 0}
    return {}


def _load_turns_unlocked() -> dict[str, int]:
    turns_file = get_turns_file()
    if not turns_file.exists():
        return _default_turns()
    raw_turns = read_json_with_retries(turns_file)
    if not isinstance(raw_turns, dict):
        raise ValueError("Formato dei turni non valido.")
    return _normalise_turns(raw_turns)
