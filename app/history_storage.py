from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from typing import Any

from app.file_io import file_lock, read_json_with_retries, write_json_atomic
from app.paths import HISTORY_DIR, HISTORY_FILE, HISTORY_LOCK_FILE
from app.values import clean_queue_prefix, safe_number


def load_history() -> list[dict[str, Any]]:
    HISTORY_DIR.mkdir(parents=True, exist_ok=True)

    try:
        with file_lock(HISTORY_LOCK_FILE, "dello storico"):
            return _load_history_unlocked()

    except (OSError, TimeoutError, ValueError, TypeError, json.JSONDecodeError):
        return []


def start_daily_queue(*, doctor_id: str, doctor_name: str, starting_number: int) -> dict[str, Any]:
    _validate_doctor_id(doctor_id)

    clean_name = _clean_doctor_name(doctor_name)
    clean_number = safe_number(starting_number)

    HISTORY_DIR.mkdir(parents=True, exist_ok=True)

    with file_lock(HISTORY_LOCK_FILE, "dello storico"):
        history = _load_history_unlocked()
        today = date.today().isoformat()
        _close_previous_days(history, doctor_id, today)

        existing_entry = _find_open_entry(history=history, doctor_id=doctor_id, entry_date=today)

        if existing_entry is not None:
            existing_entry["doctor_name"] = clean_name
            _set_last_number(existing_entry, clean_number)

            _update_statistics(existing_entry)
            _save_history_unlocked(history)

            return dict(existing_entry)

        entry = {
            "date": today,
            "doctor_id": doctor_id,
            "doctor_name": clean_name,
            "starting_number": clean_number,
            "last_number": clean_number,
            "patients_served": 0,
            "started_at": _current_time(),
            "ended_at": None,
            "duration_minutes": None,
            "patients_per_hour": None,
            "patient_visits": [],
        }

        history.append(entry)
        _save_history_unlocked(history)

        return dict(entry)


def update_daily_queue(*, doctor_id: str, doctor_name: str, current_number: int) -> dict[str, Any]:
    _validate_doctor_id(doctor_id)

    clean_name = _clean_doctor_name(doctor_name)
    clean_number = safe_number(current_number)

    HISTORY_DIR.mkdir(parents=True, exist_ok=True)

    with file_lock(HISTORY_LOCK_FILE, "dello storico"):
        history = _load_history_unlocked()
        today = date.today().isoformat()
        _close_previous_days(history, doctor_id, today)

        entry = _find_open_entry(history=history, doctor_id=doctor_id, entry_date=today)

        if entry is None:
            entry = {
                "date": today,
                "doctor_id": doctor_id,
                "doctor_name": clean_name,
                "starting_number": clean_number,
                "last_number": clean_number,
                "patients_served": 0,
                "started_at": _current_time(),
                "ended_at": None,
                "duration_minutes": None,
                "patients_per_hour": None,
                "patient_visits": [],
            }

            history.append(entry)

        else:
            entry["doctor_name"] = clean_name
            _set_last_number(entry, clean_number)

        _update_statistics(entry)
        _save_history_unlocked(history)

        return dict(entry)


def end_daily_queue(
    *, doctor_id: str, doctor_name: str, final_number: int
) -> dict[str, Any] | None:
    _validate_doctor_id(doctor_id)

    clean_name = _clean_doctor_name(doctor_name)
    clean_number = safe_number(final_number)

    HISTORY_DIR.mkdir(parents=True, exist_ok=True)

    with file_lock(HISTORY_LOCK_FILE, "dello storico"):
        history = _load_history_unlocked()
        today = date.today().isoformat()

        entry = _find_open_entry(history=history, doctor_id=doctor_id, entry_date=today)

        if entry is None:
            return None

        entry["doctor_name"] = clean_name
        _set_last_number(entry, clean_number)
        entry["ended_at"] = _current_time()

        _update_statistics(entry)
        _save_history_unlocked(history)

        return dict(entry)


def record_patient_visit(
    *,
    doctor_id: str,
    doctor_name: str,
    queue_prefix: str,
    patient_number: int,
    started_at_epoch: float,
    ended_at_epoch: float,
) -> dict[str, Any] | None:
    """Registra la durata di un singolo paziente nella sessione aperta."""
    _validate_doctor_id(doctor_id)

    clean_name = _clean_doctor_name(doctor_name)
    clean_number = safe_number(patient_number)
    clean_prefix = clean_queue_prefix(queue_prefix)

    try:
        started_at = datetime.fromtimestamp(float(started_at_epoch))
        ended_at = datetime.fromtimestamp(float(ended_at_epoch))
    except (TypeError, ValueError, OSError):
        return None

    if ended_at < started_at:
        ended_at = started_at

    duration_seconds = max(0, round((ended_at - started_at).total_seconds()))

    HISTORY_DIR.mkdir(parents=True, exist_ok=True)

    with file_lock(HISTORY_LOCK_FILE, "dello storico"):
        history = _load_history_unlocked()
        entry_date = started_at.date().isoformat()

        entry = _find_open_entry(history=history, doctor_id=doctor_id, entry_date=entry_date)

        if entry is None:
            return None

        patient_visits = entry.setdefault("patient_visits", [])
        if not isinstance(patient_visits, list):
            patient_visits = []
            entry["patient_visits"] = patient_visits

        patient_visits.append(
            {
                "number": clean_number,
                "queue_prefix": clean_prefix,
                "ticket": f"{clean_prefix}{clean_number}",
                "started_at": started_at.isoformat(timespec="seconds"),
                "ended_at": ended_at.isoformat(timespec="seconds"),
                "duration_seconds": duration_seconds,
            }
        )

        entry["doctor_name"] = clean_name
        _update_statistics(entry)
        _save_history_unlocked(history)
        return dict(entry)


def get_history_for_doctor(doctor_id: str) -> list[dict[str, Any]]:
    _validate_doctor_id(doctor_id)

    personal_history = [entry for entry in load_history() if entry.get("doctor_id") == doctor_id]

    return sorted(
        personal_history,
        key=lambda entry: (str(entry.get("date", "")), str(entry.get("started_at", ""))),
        reverse=True,
    )


def clear_history_for_doctor(doctor_id: str) -> None:
    _validate_doctor_id(doctor_id)

    HISTORY_DIR.mkdir(parents=True, exist_ok=True)

    with file_lock(HISTORY_LOCK_FILE, "dello storico"):
        history = _load_history_unlocked()

        remaining_history = [entry for entry in history if entry.get("doctor_id") != doctor_id]

        _save_history_unlocked(remaining_history)


def _load_history_unlocked() -> list[dict[str, Any]]:
    if not HISTORY_FILE.exists():
        return []

    raw_history = read_json_with_retries(HISTORY_FILE)

    if not isinstance(raw_history, list):
        raise ValueError("Formato dello storico non valido.")

    history: list[dict[str, Any]] = []

    for raw_entry in raw_history:
        if not isinstance(raw_entry, dict):
            continue

        try:
            history.append(_normalise_entry(raw_entry))
        except ValueError:
            continue

    return history


def _save_history_unlocked(history: list[dict[str, Any]]) -> None:
    safe_history: list[dict[str, Any]] = []

    for raw_entry in history:
        if not isinstance(raw_entry, dict):
            continue

        try:
            safe_history.append(_normalise_entry(raw_entry))
        except ValueError:
            continue

    write_json_atomic(HISTORY_FILE, safe_history)


def _set_last_number(entry: dict[str, Any], number: int) -> None:
    """Aggiorna l'ultimo numero senza perdere i pazienti già contati.

    Se il numero scende sotto quello di partenza (Azzera, o numero impostato
    più basso) i pazienti contati finora vengono conservati in
    carried_patients e il conteggio riparte dal nuovo numero.
    """
    starting_number = safe_number(entry.get("starting_number", 0))
    last_number = safe_number(entry.get("last_number", 0))
    if number < starting_number:
        entry["carried_patients"] = safe_number(entry.get("carried_patients", 0)) + max(
            0, last_number - starting_number
        )
        entry["starting_number"] = number
    entry["last_number"] = number


def _update_statistics(entry: dict[str, Any]) -> None:
    starting_number = safe_number(entry.get("starting_number", 0))

    last_number = safe_number(entry.get("last_number", 0))

    patients_served = safe_number(entry.get("carried_patients", 0)) + max(
        0, last_number - starting_number
    )

    entry["patients_served"] = patients_served

    duration_minutes = _calculate_duration_minutes(
        entry_date=str(entry.get("date", "")),
        started_at=entry.get("started_at"),
        ended_at=entry.get("ended_at"),
    )

    entry["duration_minutes"] = duration_minutes

    if duration_minutes is None or duration_minutes <= 0:
        entry["patients_per_hour"] = None
        return

    patients_per_hour = patients_served / duration_minutes * 60

    entry["patients_per_hour"] = round(patients_per_hour, 2)


def _calculate_duration_minutes(
    *, entry_date: str, started_at: object, ended_at: object
) -> int | None:
    if ended_at is None:
        return None

    start_time = _normalise_optional_time(started_at)
    end_time = _normalise_optional_time(ended_at)

    if start_time is None or end_time is None:
        return None

    try:
        session_date = date.fromisoformat(entry_date)

        start_datetime = datetime.combine(
            session_date, datetime.strptime(start_time, "%H:%M:%S").time()
        )

        end_datetime = datetime.combine(
            session_date, datetime.strptime(end_time, "%H:%M:%S").time()
        )

        if end_datetime < start_datetime:
            end_datetime += timedelta(days=1)

        duration_seconds = (end_datetime - start_datetime).total_seconds()

        return max(0, round(duration_seconds / 60))

    except ValueError:
        return None


def _close_previous_days(history: list[dict[str, Any]], doctor_id: str, today: str) -> None:
    """Chiude le sessioni lasciate aperte nei giorni precedenti (coda attiva oltre mezzanotte).

    Come fine si usa l'ultimo paziente visitato quel giorno, altrimenti 23:59:59.
    """
    for entry in history:
        if (
            entry.get("doctor_id") != doctor_id
            or entry.get("ended_at") is not None
            or str(entry.get("date", "")) >= today
        ):
            continue
        ended_at = "23:59:59"
        visit_ends = [
            str(visit.get("ended_at", ""))
            for visit in entry.get("patient_visits") or []
            if isinstance(visit, dict) and str(visit.get("ended_at", "")).startswith(entry["date"])
        ]
        if visit_ends:
            ended_at = max(visit_ends)[11:19]
        entry["ended_at"] = ended_at
        _update_statistics(entry)


def _find_open_entry(
    *, history: list[dict[str, Any]], doctor_id: str, entry_date: str
) -> dict[str, Any] | None:
    for entry in reversed(history):
        if entry.get("doctor_id") != doctor_id:
            continue

        if entry.get("date") != entry_date:
            continue

        if entry.get("ended_at") is not None:
            continue

        return entry

    return None


def _normalise_entry(raw_entry: dict[str, Any]) -> dict[str, Any]:
    doctor_id = str(raw_entry.get("doctor_id", ""))

    _validate_doctor_id(doctor_id)

    entry_date = str(raw_entry.get("date", ""))

    try:
        date.fromisoformat(entry_date)

    except ValueError as error:
        raise ValueError("Data dello storico non valida.") from error

    started_at = _normalise_optional_time(raw_entry.get("started_at"))

    ended_at = _normalise_optional_time(raw_entry.get("ended_at"))

    if started_at is None:
        raise ValueError("Ora di inizio mancante.")

    entry = {
        "date": entry_date,
        "doctor_id": doctor_id,
        "doctor_name": (_clean_doctor_name(raw_entry.get("doctor_name", ""))),
        "starting_number": (safe_number(raw_entry.get("starting_number", 0))),
        "last_number": (safe_number(raw_entry.get("last_number", 0))),
        "carried_patients": safe_number(raw_entry.get("carried_patients", 0)),
        "patients_served": 0,
        "started_at": started_at,
        "ended_at": ended_at,
        "duration_minutes": None,
        "patients_per_hour": None,
        "patient_visits": _normalise_patient_visits(raw_entry.get("patient_visits", [])),
    }

    _update_statistics(entry)

    return entry


def _normalise_optional_time(value: object) -> str | None:
    if value is None:
        return None

    clean_value = str(value).strip()

    if not clean_value:
        return None

    try:
        datetime.strptime(clean_value, "%H:%M:%S")

    except ValueError as error:
        raise ValueError("Orario dello storico non valido.") from error

    return clean_value


def _normalise_patient_visits(value: object) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []

    visits: list[dict[str, Any]] = []

    for raw_visit in value:
        if not isinstance(raw_visit, dict):
            continue

        number = safe_number(raw_visit.get("number", 0))
        prefix = clean_queue_prefix(raw_visit.get("queue_prefix", ""))
        started_at = _normalise_optional_datetime(raw_visit.get("started_at"))
        ended_at = _normalise_optional_datetime(raw_visit.get("ended_at"))

        if started_at is None or ended_at is None:
            continue

        try:
            duration_seconds = max(0, int(raw_visit.get("duration_seconds", 0)))
        except (TypeError, ValueError):
            duration_seconds = 0

        visits.append(
            {
                "number": number,
                "queue_prefix": prefix,
                "ticket": f"{prefix}{number}",
                "started_at": started_at,
                "ended_at": ended_at,
                "duration_seconds": duration_seconds,
            }
        )

    return visits


def _normalise_optional_datetime(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        datetime.fromisoformat(text)
    except ValueError:
        return None
    return text


def _validate_doctor_id(doctor_id: str) -> None:
    if not str(doctor_id).strip():
        raise ValueError(f"Identificativo medico non valido: {doctor_id}")


def _clean_doctor_name(doctor_name: object) -> str:
    clean_name = str(doctor_name).strip()

    if not clean_name:
        raise ValueError("Il nome del medico non può essere vuoto.")

    return clean_name


def _current_time() -> str:
    return datetime.now().strftime("%H:%M:%S")
