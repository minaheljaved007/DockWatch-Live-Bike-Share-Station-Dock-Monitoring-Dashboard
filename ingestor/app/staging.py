"""Atomic raw-file staging and 24-hour retention cleanup on the shared staging volume."""

from __future__ import annotations

import json
import logging
import os
import time
import uuid
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


def ensure_staging_dir(staging_dir: Path) -> Path:
    """Create the staging root directory if it does not already exist."""
    staging_dir.mkdir(parents=True, exist_ok=True)
    return staging_dir


def write_staged_bytes(staging_dir: Path, filename: str, content: bytes) -> Path:
    """Write raw bytes to a hidden temp file on the same filesystem, fsync, and os.replace."""
    clean_name = Path(filename).name
    if not clean_name or clean_name != filename or clean_name.startswith("."):
        raise ValueError(f"Invalid staged filename: {filename!r}")

    ensure_staging_dir(staging_dir)
    target_path = staging_dir / clean_name
    temp_path = staging_dir / f".{clean_name}.{uuid.uuid4().hex}.tmp"

    try:
        with temp_path.open("wb") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, target_path)
    except Exception:
        logger.exception("Failed atomic staging write for %s", target_path)
        try:
            temp_path.unlink(missing_ok=True)
        except OSError:
            logger.exception("Failed removing temporary staging file %s", temp_path)
        raise

    return target_path


def write_staged_text(staging_dir: Path, filename: str, text: str) -> Path:
    """Write UTF-8 text atomically into staging_dir."""
    return write_staged_bytes(staging_dir, filename, text.encode("utf-8"))


def write_staged_json(staging_dir: Path, filename: str, payload: dict[str, Any]) -> Path:
    """Serialize payload as UTF-8 JSON and write it atomically into staging_dir."""
    serialized = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
    return write_staged_text(staging_dir, filename, serialized)


def cleanup_old_staged_files(staging_dir: Path, retention_hours: int) -> int:
    """Delete staged raw files older than retention_hours while preserving hidden state files."""
    if retention_hours <= 0:
        raise ValueError(f"retention_hours must be > 0, got {retention_hours}")
    if not staging_dir.exists():
        return 0

    cutoff = time.time() - (retention_hours * 3600)
    removed = 0

    for entry in staging_dir.iterdir():
        # Preserve hidden state directories/files (e.g. .state/handled_csv_files.json)
        if entry.name.startswith("."):
            continue
        try:
            if entry.is_file() and entry.stat().st_mtime < cutoff:
                entry.unlink()
                removed += 1
        except OSError:
            logger.exception("Failed deleting expired staged file %s", entry)

    return removed
