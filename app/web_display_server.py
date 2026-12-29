from __future__ import annotations

import base64
import io
import json
import logging
import math
import socket
import struct
import threading
import time
import wave
from collections.abc import Callable
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import urlparse

from app.resources import resource_path
from app.version import APP_VERSION

LOGGER = logging.getLogger(__name__)

WEB_DISPLAY_PORT = 8080


def _build_notification_wav() -> bytes:
    """Crea un breve ding WAV senza dipendenze esterne."""
    sample_rate = 22050
    duration = 0.32
    frequency = 880.0
    sample_count = int(sample_rate * duration)
    frames = bytearray()

    for index in range(sample_count):
        time_value = index / sample_rate
        envelope = max(0.0, 1.0 - (time_value / duration))
        value = int(32767 * 0.42 * envelope * math.sin(2.0 * math.pi * frequency * time_value))
        frames.extend(struct.pack("<h", value))

    output = io.BytesIO()
    with wave.open(output, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(bytes(frames))
    return output.getvalue()


NOTIFICATION_WAV = _build_notification_wav()

# MP3 incorporato per browser Smart TV che non riproducono WAV/PCM.
NOTIFICATION_MP3 = base64.b64decode(
    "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798YYcvjCxx/34+199+9Fiz8ow5L69vq63HejHew4w5j69+kr238gYzZcYp0Ld4YGCgmmMwzmKAXgQEjD8YjHUcDGUZjGcNDDIoTJ9BDa2TjnuCDT0jDFkbDGMLhCD5j8e5qYtZmuTRiiIhiGEBCBpuUnhacSo0SYLhuTnM+aQKwBjnGqkZ4yZwgDMUoBBJXQGjyXJRReVeSJqDrBZQuZMZY0ibisMsZxptrK7WuyGAmss5fmo7TOnenoi7TlRavDLkv7ZlT+v7LbkNP9D1qZhqHpduUxmW8FAEAosDAIKWaDAJJyIBCUTgUiixIBP/7ksT5gmZ+CP4PbY+EN7ag1dyaOUtNJEknNIkcOIkUWOJEtkkSSc0ijhxEjPOJEtc4lXmZyjSM+qrZOJU8kUcY1GWqq16rXk1HGmZ9VWvSRUFFQQXIKbCjgUVBBeBTYU2CmjJMQU1FMy4xMDCqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqBotpfi6mEZpgG+ZBXBhBehnBiiDBth+CFiACAiHCOi7DRGQLONwcZtmScyJTCTRCfUDQFETiyjyCaRE4SBAZhNBEkacWUeYfef//////vRI04SBFmE0AkkCigMQLIE7j//5RIiKEgQsQTQRJLLHR7//5rLLHImWWVDZQwMEDCOgllBAwTo9llmRsoYGCBhAcAQSFhYXFRUVSBRUVFWf/x4qKsMVMQU1FMy4xMDBVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVX/+5LEiwPUdXaGJ5h3QAAANIAAAARVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVV"
)


class _ReusableThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


class WebDisplayServer:
    """Server HTTP di sola lettura per il display della Fire TV."""

    def __init__(
        self,
        *,
        state_provider: Callable[[], dict[str, dict[str, Any]]],
        role_provider: Callable[[], str],
        server_address_provider: Callable[[], str],
        local_address_provider: Callable[[], str],
        peer_addresses_provider: Callable[[], list[str]],
        port: int = WEB_DISPLAY_PORT,
    ) -> None:
        self._state_provider = state_provider
        self._role_provider = role_provider
        self._server_address_provider = server_address_provider
        self._local_address_provider = local_address_provider
        self._peer_addresses_provider = peer_addresses_provider
        self.port = int(port)

        self._lock = threading.RLock()
        self._http_server: _ReusableThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        # Ultima richiesta di stato da un display (TV) diverso da questo PC (time.monotonic).
        self._last_display_poll: float | None = None

    def note_display_poll(self, client_address: str) -> None:
        address = str(client_address or "")
        # Un browser aperto su questo stesso PC non e' la TV della sala d'attesa.
        if address.startswith("127.") or address in {"::1", self._local_address_provider()}:
            return
        self._last_display_poll = time.monotonic()

    def seconds_since_display_poll(self) -> float | None:
        last = self._last_display_poll
        return None if last is None else max(0.0, time.monotonic() - last)

    def start(self) -> None:
        with self._lock:
            if self._http_server is not None:
                return

            handler_class = self._build_handler_class()

            try:
                http_server = _ReusableThreadingHTTPServer(("", self.port), handler_class)
            except OSError as error:
                LOGGER.error(
                    "Impossibile avviare il display web sulla porta %s: %s", self.port, error
                )
                return

            self._http_server = http_server
            self._thread = threading.Thread(
                target=http_server.serve_forever, name="gestione-turni-web-display", daemon=True
            )
            self._thread.start()

        LOGGER.info(
            "Display web avviato su http://%s:%s", self._local_address_provider(), self.port
        )

    def stop(self) -> None:
        with self._lock:
            http_server = self._http_server
            thread = self._thread
            self._http_server = None
            self._thread = None

        if http_server is None:
            return

        http_server.shutdown()
        http_server.server_close()

        if thread is not None and thread.is_alive():
            thread.join(timeout=2.0)

        LOGGER.info("Display web arrestato")

    def _build_handler_class(self):
        owner = self

        class DisplayRequestHandler(BaseHTTPRequestHandler):
            server_version = "GestioneTurniDisplay/1.0"

            def do_GET(self) -> None:  # noqa: N802
                path = urlparse(self.path).path

                if path in {"/", "/index.html"}:
                    self._send_html(DISPLAY_HTML.replace("__APP_VERSION__", APP_VERSION))
                    return

                if path == "/api/state":
                    owner.note_display_poll(self.client_address[0])
                    self._send_json(owner._build_payload())
                    return

                if path == "/health":
                    self._send_json({"status": "ok"})
                    return

                if path == "/turn.mp3":
                    self._send_bytes(NOTIFICATION_MP3, content_type="audio/mpeg")
                    return

                if path == "/turn.wav":
                    self._send_bytes(NOTIFICATION_WAV, content_type="audio/wav")
                    return

                if path == "/favicon.ico":
                    self.send_response(204)
                    self._send_common_headers(content_length=0)
                    self.end_headers()
                    return

                self._send_json({"error": "Risorsa non trovata"}, status_code=404)

            def do_OPTIONS(self) -> None:  # noqa: N802
                self.send_response(204)
                self._send_common_headers(content_length=0)
                self.end_headers()

            def _send_html(self, content: str) -> None:
                encoded = content.encode("utf-8")
                self.send_response(200)
                self._send_common_headers(
                    content_type="text/html; charset=utf-8", content_length=len(encoded)
                )
                self.end_headers()
                self.wfile.write(encoded)

            def _send_bytes(
                self, content: bytes, *, content_type: str, status_code: int = 200
            ) -> None:
                self.send_response(status_code)
                self._send_common_headers(content_type=content_type, content_length=len(content))
                self.end_headers()
                self.wfile.write(content)

            def _send_json(self, payload: dict[str, Any], *, status_code: int = 200) -> None:
                encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode(
                    "utf-8"
                )
                self.send_response(status_code)
                self._send_common_headers(
                    content_type="application/json; charset=utf-8", content_length=len(encoded)
                )
                self.end_headers()
                self.wfile.write(encoded)

            def _send_common_headers(
                self, *, content_type: str | None = None, content_length: int | None = None
            ) -> None:
                if content_type:
                    self.send_header("Content-Type", content_type)
                if content_length is not None:
                    self.send_header("Content-Length", str(content_length))

                self.send_header("Cache-Control", "no-store, max-age=0")
                self.send_header("Pragma", "no-cache")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "Content-Type")
                self.send_header("Access-Control-Allow-Private-Network", "true")
                self.send_header("X-Content-Type-Options", "nosniff")

            def log_message(self, format_string: str, *args: object) -> None:
                LOGGER.debug("Display web %s - %s", self.client_address[0], format_string % args)

        return DisplayRequestHandler

    def _build_payload(self) -> dict[str, Any]:
        local_address = self._clean_ip(self._local_address_provider())
        server_address = self._clean_ip(self._server_address_provider())

        candidates: list[str] = []
        for address in [local_address, server_address, *self._peer_addresses_provider()]:
            clean_address = self._clean_ip(address)
            if clean_address and clean_address not in candidates:
                candidates.append(clean_address)

        return {
            "application": "Gestione Turni",
            "role": str(self._role_provider()),
            "local_address": local_address,
            "server_address": server_address,
            "web_port": self.port,
            "candidates": candidates,
            "server_epoch_ms": int(time.time() * 1000),
            "utc_offset_minutes": int(datetime.now().astimezone().utcoffset().total_seconds() / 60),
            "state": self._state_provider(),
        }

    @staticmethod
    def _clean_ip(value: object) -> str:
        address = str(value or "").strip()
        if not address or address == "0.0.0.0":
            return ""

        try:
            socket.inet_aton(address)
        except OSError:
            return ""

        return address


# Pagina del display (TV e browser): assets/display.html, inclusa nell'eseguibile.
DISPLAY_HTML = resource_path("assets/display.html").read_text(encoding="utf-8")
