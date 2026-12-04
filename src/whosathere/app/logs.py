"""File logging for the packaged app.

The windowed exe has no console, so before this existed every warning
(trigger failures, camera loss, notifier errors) vanished — a field problem
could not be diagnosed at all. This attaches a rotating file handler at
%LOCALAPPDATA%\\WhoSatHere\\logs\\whosathere.log to the root logger.
"""

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from whosathere.config import app_data_dir

LOG_NAME = "whosathere.log"
MAX_BYTES = 1_000_000
BACKUPS = 3


def setup_file_logging(data_dir: Path | None = None) -> Path:
    """Attach a rotating file handler to the root logger (idempotent).
    Returns the log file path."""
    base = data_dir if data_dir is not None else app_data_dir()
    log_dir = base / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    path = log_dir / LOG_NAME

    root = logging.getLogger()
    for h in root.handlers:
        if getattr(h, "baseFilename", None) == str(path):
            return path

    handler = RotatingFileHandler(
        path, maxBytes=MAX_BYTES, backupCount=BACKUPS, encoding="utf-8"
    )
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    )
    root.addHandler(handler)
    if root.level > logging.INFO or root.level == logging.NOTSET:
        root.setLevel(logging.INFO)
    # httpx logs every request URL at INFO, and bot tokens live in the URL.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    return path
