"""Capture agent: takes screenshots and POSTs them to a backend."""

from __future__ import annotations

import logging
import time
from typing import TYPE_CHECKING

import httpx
import mss
from mss.tools import to_png

from .config import Config, load_config

if TYPE_CHECKING:
    pass

log = logging.getLogger(__name__)


class CaptureAgent:
    """Takes screenshots on an interval and POSTs them to a backend."""

    def __init__(self, config: Config) -> None:
        self._config = config
        self._sct = mss.mss()
        self._client = httpx.Client(timeout=30.0)

    def capture_and_send(self) -> None:
        """Take one screenshot and POST it to the backend."""
        monitor = self._sct.monitors[self._config.monitor_index]
        shot = self._sct.grab(monitor)
        png_bytes = to_png(shot.rgb, shot.size)

        response = self._client.post(
            self._config.backend_url,
            files={"frame": ("screenshot.png", png_bytes, "image/png")},
        )
        response.raise_for_status()

        log.info(
            "Captured and sent %d-byte screenshot to %s",
            len(png_bytes),
            self._config.backend_url,
        )

    def run_forever(self) -> None:
        """Run the capture loop until interrupted."""
        log.info(
            "Starting capture agent: interval=%.1fs, backend=%s, monitor=%d",
            self._config.interval_seconds,
            self._config.backend_url,
            self._config.monitor_index,
        )

        while True:
            try:
                self.capture_and_send()
            except KeyboardInterrupt:
                log.info("Interrupted by user")
                break
            except Exception as exc:
                log.exception("Capture/send failed: %s", exc)

            time.sleep(self._config.interval_seconds)

    def close(self) -> None:
        """Clean up resources."""
        self._client.close()
        self._sct.close()

    def __enter__(self) -> CaptureAgent:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()