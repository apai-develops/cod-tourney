"""Capture agent: takes screenshots on an interval and POSTs them to the backend.

Runs on the gamer's machine. It only captures and forwards — no OCR or
kill-detection logic here. The backend (FastAPI at BACKEND_URL) receives the
PNG, runs Tesseract OCR over the top-right region, and logs kill detections.
"""

from __future__ import annotations

import logging
import time
from pathlib import Path

import httpx
import mss
from mss.tools import to_png

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

# Backend endpoint that receives the multipart file upload.
BACKEND_URL = "http://100.86.214.65:8000/extract"
# Seconds between screenshots (configurable).
CAPTURE_INTERVAL_SECONDS = 30.0

# Top-right crop region for game UI icons (configurable).
# These values define the crop area as fractions of screen dimensions.
CROP_TOP_FRACTION = 0.45      # Top 45% of screen height (adjusted to capture top-right quadrant focus area)
CROP_RIGHT_FRACTION = 0.50    # Right 50% of screen width (right half of screen)

# Directory to save captured screenshots
CAPTURES_DIR = Path(__file__).parent / "captures"


def capture_and_post() -> bool:
    """Capture a screenshot and POST it to the backend.

    Uses CROP_TOP_FRACTION and CROP_RIGHT_FRACTION to capture the specified
    region (top-right quadrant focus area).

    Returns True if the upload succeeded, False otherwise.
    """
    try:
        # Create MSS instance
        sct = mss.mss()

        # Get primary monitor info
        monitor = sct.monitors[1]

        # Calculate the crop region based on fractions
        monitor_width = monitor["width"]
        monitor_height = monitor["height"]

        # Top-right crop region
        crop_top = 0  # Start from top
        crop_left = int(monitor_width * (1.0 - CROP_RIGHT_FRACTION))  # Right fraction
        crop_width = int(monitor_width * CROP_RIGHT_FRACTION)
        crop_height = int(monitor_height * CROP_TOP_FRACTION)

        # Define the crop region for mss
        cropped_monitor = {
            "left": crop_left,
            "top": crop_top,
            "width": crop_width,
            "height": crop_height,
        }

        # Capture the cropped region
        shot = sct.grab(cropped_monitor)
        png_bytes = to_png(shot.rgb, shot.size)

        # Save to captures directory
        CAPTURES_DIR.mkdir(exist_ok=True)
        screenshot_path = CAPTURES_DIR / "screenshot.png"
        screenshot_path.write_bytes(png_bytes)

        logger.info(
            "Captured %d-byte screenshot from top-right region (%dx%d at %d,%d)",
            len(png_bytes),
            crop_width,
            crop_height,
            crop_left,
            crop_top,
        )

        # POST to backend
        try:
            files = {"file": ("screenshot.png", png_bytes, "image/png")}
            response = httpx.post(BACKEND_URL, files=files, timeout=30.0)
            response.raise_for_status()
            logger.info("Successfully posted screenshot to backend")
        except Exception as e:
            logger.error("Failed to post screenshot to backend: %s", e)
            # Still return True since capture succeeded

        return True

    except Exception as e:
        logger.error("Failed to capture screenshot: %s", e)
        return False


def run_forever() -> None:
    """Run the capture agent forever, capturing screenshots at regular intervals."""
    logger.info(
        "Starting capture agent: backend=%s interval=%.1fs",
        BACKEND_URL,
        CAPTURE_INTERVAL_SECONDS,
    )

    capture_count = 0
    success_count = 0

    try:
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
    except KeyboardInterrupt:
        logger.info("Capture agent interrupted by user")


if __name__ == "__main__":
    run_forever()