"""Stato del collegamento della TV (display sala d'attesa), visto da questo PC.

La TV chiede lo stato a uno solo dei PC (il primo che risponde), circa una volta al
secondo. Quel PC lo segnala agli altri aggiornando ogni 30 secondi il campo
"display_seen_at" del proprio stato. Gli altri PC non confrontano quell'orario con il
proprio orologio (i PC possono avere ore diverse): contano solo che il valore cambi.
Tutti i tempi qui sono time.monotonic() del PC locale.
"""

from __future__ import annotations

from typing import Any

CONNECTED = "connected"
DISCONNECTED = "disconnected"
CHECKING = "checking"


class DisplayLinkMonitor:
    # La TV interroga il PC ogni secondo: 15 s di silenzio vogliono dire TV scollegata.
    LOCAL_WINDOW = 15.0
    # Il PC con la TV conferma ogni 30 s: oltre 75 s senza conferme la TV non c'e' piu'.
    PUBLISH_INTERVAL = 30.0
    REMOTE_WINDOW = 75.0
    # All'avvio si aspetta la prima conferma degli altri PC prima di dire "non collegata".
    STARTUP_GRACE = 40.0

    def __init__(self, local_doctor_id: str, now: float) -> None:
        self.local_doctor_id = local_doctor_id
        self._started_at = now
        # medico -> (ultimo valore visto, istante locale in cui e' cambiato; None = solo base)
        self._remote: dict[str, tuple[Any, float | None]] = {}
        self._last_publish: float | None = None
        self._connected = False
        self._lost_at: float | None = None

    def observe_state(self, complete_state: object, now: float) -> None:
        if not isinstance(complete_state, dict):
            return
        for doctor_id, doctor_state in complete_state.items():
            if doctor_id == self.local_doctor_id or not isinstance(doctor_state, dict):
                continue
            value = doctor_state.get("display_seen_at")
            previous = self._remote.get(doctor_id)
            if previous is None:
                # Primo valore ricevuto: potrebbe essere vecchio, non conta come conferma.
                self._remote[doctor_id] = (value, None)
            elif value is not None and value != previous[0]:
                self._remote[doctor_id] = (value, now)

    def should_publish(self, local_poll_age: float | None, now: float) -> bool:
        """True quando questo PC deve confermare agli altri che la TV e' collegata a lui."""
        if not self._local_seen(local_poll_age):
            return False
        if self._last_publish is not None and now - self._last_publish < self.PUBLISH_INTERVAL:
            return False
        self._last_publish = now
        return True

    def status(self, local_poll_age: float | None, now: float) -> dict[str, Any]:
        """{"state": connected|disconnected|checking, "minutes": minuti senza TV o None}."""
        connected = self._local_seen(local_poll_age) or any(
            changed_at is not None and now - changed_at <= self.REMOTE_WINDOW
            for _value, changed_at in self._remote.values()
        )
        if connected:
            self._connected = True
            self._lost_at = None
            return {"state": CONNECTED, "minutes": None}
        if self._connected:
            self._connected = False
            self._lost_at = now
        if self._lost_at is None and now - self._started_at < self.STARTUP_GRACE:
            return {"state": CHECKING, "minutes": None}
        minutes = int((now - self._lost_at) // 60) if self._lost_at is not None else None
        return {"state": DISCONNECTED, "minutes": minutes}

    def _local_seen(self, local_poll_age: float | None) -> bool:
        return local_poll_age is not None and local_poll_age <= self.LOCAL_WINDOW


def describe(status: dict[str, Any]) -> str:
    state = status.get("state")
    if state == CONNECTED:
        return "● TV collegata"
    if state == CHECKING:
        return "Verifica del collegamento della TV…"
    minutes = status.get("minutes")
    if not minutes:
        return "● TV non collegata"
    if minutes < 60:
        return f"● TV non collegata da {minutes} min"
    hours, rest = divmod(int(minutes), 60)
    return (
        f"● TV non collegata da {hours} h {rest} min"
        if rest
        else f"● TV non collegata da {hours} h"
    )
