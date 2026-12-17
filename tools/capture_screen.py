"""Capture the agent's HUD region and save it as a PNG.

Mirrors capture_agent.py exactly: grabs the monitor with mss, then crops to
the same top-right region the agent captures (right half of the width, top
45% of the height) so this one-shot capture lines up with the agent's
interval captures. No loop, no backend; never overwrites
captures/screenshot.png by default.

Usage:
    python3 tools/capture_screen.py [--monitor 1] [--out captures/capture.png]
"""

from __future__ import annotations

import argparse
from pathlib import Path

import mss
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]

# Same region constants as capture_agent.py (top-right HUD focus area).
CROP_TOP_FRACTION = 0.45      # top 45% of screen height
CROP_RIGHT_FRACTION = 0.50    # right 50% of screen width


def region(monitor_width: int, monitor_height: int) -> tuple[int, int, int, int]:
    """Return (left, top, right, bottom) of the agent's crop region."""
    left = int(monitor_width * (1.0 - CROP_RIGHT_FRACTION))
    top = 0
    right = monitor_width
    bottom = int(monitor_height * CROP_TOP_FRACTION)
    return left, top, right, bottom


def capture(monitor: int = 1, out: Path | None = None) -> Path:
    """Grab ``monitor`` (mss index, 1 = primary), crop to the agent region."""
    out = out or ROOT / "captures" / "capture.png"
    with mss.mss() as sct:
        if not 0 <= monitor < len(sct.monitors):
            raise SystemExit(f"monitor {monitor} not found (have {len(sct.monitors) - 1})")
        mon = sct.monitors[monitor]
        shot = sct.grab(mon)
        img = Image.frombytes("RGB", shot.size, shot.rgb)
    img = img.crop(region(img.width, img.height))
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="Capture the agent's top-right HUD region.")
    ap.add_argument("--monitor", type=int, default=1, help="mss monitor index (default 1)")
    ap.add_argument("--out", type=Path, default=None, help="output PNG path (default captures/capture.png)")
    args = ap.parse_args()

    out = capture(args.monitor, args.out)
    with Image.open(out) as img:
        w, h = img.size
    print(f"saved {out} ({w}x{h})")


if __name__ == "__main__":
    main()