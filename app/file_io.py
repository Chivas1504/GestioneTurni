"""Scrittura sicura dei file JSON e blocco tra processi (unica versione).

- write_json_atomic: scrive su un file temporaneo, lo forza su disco e poi
  sostituisce l'originale. Un blackout a metà lascia intatta la versione precedente.
- file_lock: un solo processo alla volta (es. due istanze sullo stesso PC)
  modifica lo stesso file. Un lock rimasto da un crash scade da solo.
"""

from __future__ import annotations

import json
import os
import threading
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from pathlib import Path
from typing import Any

LOCK_TIMEOUT_SECONDS = 8.0
LOCK_RETRY_SECONDS = 0.05

# Antivirus e OneDrive possono bloccare un file per un attimo: si riprova.
REPLACE_ATTEMPTS = 20
REPLACE_RETRY_SECONDS = 0.10


def write_json_atomic(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_file = path.with_name(f"{path.stem}_{uuid.uuid4().hex}.tmp")
    try:
        with temporary_file.open("w", encoding="utf-8") as file:
            json.dump(data, file, ensure_ascii=False, indent=4)
            file.flush()
            os.fsync(file.fileno())
        replace_with_retries(temporary_file, path)
    finally:
        with suppress(OSError):
            temporary_file.unlink(missing_ok=True)


def replace_with_retries(source: Path, destination: Path) -> None:
    for attempt in range(REPLACE_ATTEMPTS):
        try:
            source.replace(destination)
            return
        except OSError:
            if attempt == REPLACE_ATTEMPTS - 1:
                raise
            time.sleep(REPLACE_RETRY_SECONDS)


def read_json_with_retries(path: Path) -> Any:
    """Legge un JSON riprovando se il file è momentaneamente bloccato."""
    for attempt in range(REPLACE_ATTEMPTS):
        try:
            with path.open("r", encoding="utf-8") as file:
                return json.load(file)
        except PermissionError:
            if attempt == REPLACE_ATTEMPTS - 1:
                raise
            time.sleep(REPLACE_RETRY_SECONDS)
    return None  # non raggiungibile


@contextmanager
def file_lock(lock_file: Path, description: str) -> Iterator[None]:
    lock_file.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + LOCK_TIMEOUT_SECONDS
    while True:
        try:
            descriptor = os.open(lock_file, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            break
        except FileExistsError:
            _remove_stale_lock(lock_file)
            if time.monotonic() >= deadline:
                raise TimeoutError(f"Impossibile ottenere il lock {description}.")
            time.sleep(LOCK_RETRY_SECONDS)
    try:
        os.write(
            descriptor,
            f"pid={os.getpid()}\nthread={threading.get_ident()}\ncreated={time.time()}\n".encode(),
        )
        yield
    finally:
        with suppress(OSError):
            os.close(descriptor)
        with suppress(OSError):
            lock_file.unlink()


def _remove_stale_lock(lock_file: Path) -> None:
    try:
        lock_age = time.time() - lock_file.stat().st_mtime
    except OSError:
        return
    if lock_age > LOCK_TIMEOUT_SECONDS:
        with suppress(OSError):
            lock_file.unlink()
