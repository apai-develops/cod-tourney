"""Screen capture using mss."""

from __future__ import annotations

from typing import Any, Dict, List

import mss
from mss.tools import to_png


def list_monitors() -> List[Dict[str, Any]]:
    """Return the monitor dicts mss knows about.

    Index 0 is the bounding box of every monitor combined; index 1 and above
    are the individual monitors.
    """
    with mss.mss() as sct:
        return list(sct.monitors)


def grab_frame(monitor_index: int) -> bytes:
    """Screenshot one monitor and return it as PNG bytes.

    Raises ValueError if the index is out of range, and RuntimeError if the
    frame cannot be encoded.
    """
    with mss.mss() as sct:
        monitors = sct.monitors
        if not 0 <= monitor_index < len(monitors):
            raise ValueError(
                f"monitor index {monitor_index} is out of range "
                f"(valid: 0..{len(monitors) - 1})"
            )
        shot = sct.grab(monitors[monitor_index])
        png = to_png(shot.rgb, shot.size)

    if png is None:
        raise RuntimeError("could not encode the screenshot as PNG")
    return png