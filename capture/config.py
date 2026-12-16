"""Configuration for the capture agent."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Config:
    """Agent configuration loaded from environment variables."""

    backend_url: str = "http://127.0.0.1:8000/ingest"
    interval_seconds: float = 30.0
    monitor_index: int = 1


def load_config() -> Config:
    """Load configuration from environment variables.

    Environment variables:
        BACKEND_URL: Backend URL to POST screenshots to (default: http://127.0.0.1:8000/ingest)
        CAPTURE_INTERVAL_SECONDS: Seconds between captures (default: 30.0)
        CAPTURE_MONITOR_INDEX: Monitor index to capture (default: 1)
    """
    return Config(
        backend_url=os.getenv("BACKEND_URL", "http://127.0.0.1:8000/ingest"),
        interval_seconds=float(os.getenv("CAPTURE_INTERVAL_SECONDS", "30.0")),
        monitor_index=int(os.getenv("CAPTURE_MONITOR_INDEX", "1")),
    )