"""Logging helpers for consistent structured logs."""

from __future__ import annotations

import logging


LOG_FORMAT = "%(asctime)s | %(levelname)s | %(name)s | %(message)s"


def configure_logging(level: int = logging.INFO) -> None:
    """Configure root logging once for CLI and runner usage."""
    if logging.getLogger().handlers:
        return

    logging.basicConfig(level=level, format=LOG_FORMAT)
