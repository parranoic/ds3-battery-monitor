"""Scan reporting and local rotating logs."""

import json
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from . import __version__


def diagnostics_text(snapshot) -> str:
    return json.dumps({"version": __version__, **snapshot.to_dict()}, indent=2, ensure_ascii=False)


def configure_logging(profile: Path) -> None:
    try:
        profile.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(profile / "monitor.log", maxBytes=256_000, backupCount=2, encoding="utf-8")
    except OSError:
        logging.basicConfig(level=logging.INFO)
    else:
        logging.basicConfig(
            level=logging.INFO, handlers=[handler],
            format="%(asctime)s %(levelname)s %(name)s %(message)s",
        )
