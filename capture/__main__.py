"""Command-line entry point for the capture agent."""

from __future__ import annotations

import logging
import sys

from .agent import CaptureAgent
from .config import load_config


def main() -> int:
    """Run the capture agent."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )

    try:
        config = load_config()
        with CaptureAgent(config) as agent:
            agent.run_forever()
    except KeyboardInterrupt:
        logging.info("Interrupted by user")
        return 0
    except Exception as exc:
        logging.exception("Capture agent failed: %s", exc)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())