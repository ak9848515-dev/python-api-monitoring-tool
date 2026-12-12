from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path


def configure_logging(
    output_dir: Path,
    level: int = logging.INFO,
) -> Path:
    """Configure rotating file logging for the API monitoring application."""

    log_dir = Path(output_dir) / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)

    log_path = log_dir / "monitor.log"

    logger = logging.getLogger("api_monitor")
    logger.setLevel(level)
    logger.propagate = False

    # Remove previously configured handlers to prevent duplicate log entries.
    for handler in list(logger.handlers):
        if getattr(handler, "_api_monitor_managed", False):
            logger.removeHandler(handler)
            handler.close()

    handler = RotatingFileHandler(
        log_path,
        maxBytes=1_000_000,
        backupCount=5,
        encoding="utf-8",
    )

    handler.setFormatter(
        logging.Formatter(
            "%(asctime)s | %(levelname)s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
    )

    handler._api_monitor_managed = True
    logger.addHandler(handler)

    logger.info("Logging initialized")

    return log_path
