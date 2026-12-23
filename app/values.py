"""Pulizia dei valori che arrivano da file, rete o interfaccia (unica versione)."""

from __future__ import annotations

SURNAME_MAX_LENGTH = 60
WAITING_MESSAGE_MAX_LENGTH = 120


def clean_queue_prefix(value: object) -> str:
    """Lettera della coda: una sola lettera A-Z maiuscola, altrimenti vuota."""
    text = str(value or "").strip().upper()
    return text[0] if text and "A" <= text[0] <= "Z" else ""


def clean_queue_mode(value: object) -> str:
    """Modalità della coda: "surname" oppure "number" (predefinita)."""
    return "surname" if str(value or "").strip().lower() == "surname" else "number"


def clean_surname(value: object) -> str:
    """Cognome con spazi normalizzati e lunghezza massima."""
    return " ".join(str(value or "").split())[:SURNAME_MAX_LENGTH]


def clean_waiting_message(value: object) -> str:
    """Messaggio per la sala d'attesa: una riga, senza caratteri di controllo, lunghezza massima."""
    text = "".join(char if char.isprintable() else " " for char in str(value or ""))
    return " ".join(text.split())[:WAITING_MESSAGE_MAX_LENGTH]


def safe_number(value: object) -> int:
    """Intero non negativo; 0 se il valore non è valido."""
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return 0


def optional_number(value: object) -> int | None:
    """Intero non negativo, oppure None se assente o non valido."""
    if value is None:
        return None
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return None


def optional_timestamp(value: object) -> float | None:
    """Istante (secondi epoch) positivo, oppure None."""
    if value is None:
        return None
    try:
        timestamp = float(value)
    except (TypeError, ValueError):
        return None
    return timestamp if timestamp > 0 else None
