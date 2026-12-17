"""Capture agent: takes screenshots on an interval and POSTs them to the backend.

Runs on the gamer's machine. It only captures and forwards — no OCR or
kill-detection logic here. The backend (FastAPI at BACKEND_URL) receives the
PNG, runs Tesseract OCR over the top-right region, and logs kill detections.
"""

from __future__ import annotations

import logging
import time

import httpx
import mss
from mss.tools import to_png

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

# Backend endpoint that receives the multipart file upload.
BACKEND_URL = "http://100.86.214.65:8000/ingest"
# Seconds between screenshots (configurable).
CAPTURE_INTERVAL_SECONDS = 30.0

# Top-right crop region for game UI icons (configurable).
# These values define the crop area as fractions of screen dimensions.
CROP_TOP_FRACTION = 0.20      # Top 20% of screen height
CROP_RIGHT_FRACTION = 0.20    # Right 20% of screen width


def capture_and_post() -> bool:
    """Capture a screenshot and POST it to the backend.

    Returns True if the upload succeeded, False otherwise.
    """
    try:
        with mss.mss() as sct:
            monitor = sct.monitors[1]  # primary monitor
            shot = sct.grab(monitor)
            png_bytes = to_png(shot.rgb, shot.size)
    except Exception as exc:
        logger.error("Failed to capture screenshot: %s", exc)
        return False

    if not png_bytes:
        logger.error("Screenshot conversion produced no PNG bytes")
        return False

    logger.info(
        "Captured %d-byte screenshot from monitor %s",
        len(png_bytes),
        monitor["left"],
    )

    try:
        with httpx.Client(timeout=30.0) as client:
            response = client.post(
                BACKEND_URL,
                files={"file": ("screenshot.png", png_bytes, "image/png")},
            )
            response.raise_for_status()
    except httpx.HTTPError as exc:
        logger.error("HTTP error posting screenshot: %s", exc)
        return False
    except Exception as exc:
        logger.exception("Failed to post screenshot: %s", exc)
        return False

    logger.info("Successfully sent screenshot to backend (%d bytes)", len(png_bytes))
    return True


def run_forever() -> None:
    """Capture and POST screenshots until interrupted."""
    logger.info(
        "Starting capture agent: backend=%s interval=%.1fs",
        BACKEND_URL,
        CAPTURE_INTERVAL_SECONDS,
    )
    capture_count = 0
    success_count = 0
    while True:
        success = capture_and_post()
        capture_count += 1
        if success:
            success_count += 1
        rate = (success_count / capture_count * 100) if capture_count else 0.0
        logger.info(
            "Stats: %d/%d successful captures (%.1f%%)",
            success_count,
            capture_count,
            rate,
        )
        time.sleep(CAPTURE_INTERVAL_SECONDS)


if __name__ == "__main__":
    try:
        run_forever()
    except KeyboardInterrupt:
        logger.info("Goodbye!")
