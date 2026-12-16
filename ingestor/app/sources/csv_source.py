"""Campus CSV collector processing each new CSV file once without altering originals."""

from __future__ import annotations

import json
import logging
import os
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from app.config import IngestorSettings
from app.sources import StagedBatch
from app.staging import write_staged_bytes

logger = logging.getLogger(__name__)

STATE_DIR_NAME = ".state"
HANDLED_FILES_NAME = "handled_csv_files.json"


@dataclass(frozen=True)
class CsvStagedItem:
    """Staged CSV batch paired with the original filename to mark handled after publish."""

    batch: StagedBatch
    original_filename: str


def _state_file_path(staging_dir: Path) -> Path:
    return staging_dir / STATE_DIR_NAME / HANDLED_FILES_NAME


def load_handled_filenames(staging_dir: Path) -> set[str]:
    """Load the persistent set of already-published CSV filenames from the staging volume."""
    state_path = _state_file_path(staging_dir)
    if not state_path.exists():
        return set()
    raw = state_path.read_text(encoding="utf-8")
    data = json.loads(raw)
    if not isinstance(data, list):
        raise ValueError(f"Expected JSON list in {state_path}, got {type(data).__name__}")
    return {str(name) for name in data}


def mark_csv_handled(staging_dir: Path, filename: str) -> None:
    """Atomically record filename as handled on the staging volume after publish succeeds."""
    state_path = _state_file_path(staging_dir)
    state_path.parent.mkdir(parents=True, exist_ok=True)

    handled = load_handled_filenames(staging_dir)
    if filename in handled:
        return
    handled.add(filename)

    temp_path = state_path.parent / f".{HANDLED_FILES_NAME}.{uuid.uuid4().hex}.tmp"
    serialized = json.dumps(sorted(handled), indent=2)
    try:
        with temp_path.open("w", encoding="utf-8") as handle:
            handle.write(serialized)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, state_path)
    except Exception:
        temp_path.unlink(missing_ok=True)
        raise


def collect_csv_files(settings: IngestorSettings) -> list[CsvStagedItem]:
    """Stage each unseen CSV file from CSV_INPUT_DIR once without modifying original files."""
    input_dir = Path(settings.csv_input_dir)
    staging_dir = Path(settings.staging_dir)

    if not input_dir.exists():
        logger.warning("CSV input directory does not exist: %s", input_dir)
        return []

    handled = load_handled_filenames(staging_dir)
    staged_items: list[CsvStagedItem] = []

    candidates = sorted(
        (
            path
            for path in input_dir.iterdir()
            if path.is_file() and path.suffix.lower() == ".csv" and not path.name.startswith(".")
        ),
        key=lambda p: p.name,
    )

    for csv_path in candidates:
        if csv_path.name in handled:
            continue

        now = datetime.now(timezone.utc)
        fetched_at = now.isoformat()
        batch_id = str(uuid.uuid4())
        ts_slug = now.strftime("%Y%m%dT%H%M%SZ")
        staged_name = f"{settings.csv_source_id}_{ts_slug}_{batch_id[:8]}_{csv_path.name}"

        raw_bytes = csv_path.read_bytes()
        staged_path = write_staged_bytes(staging_dir, staged_name, raw_bytes)
        staged_items.append(
            CsvStagedItem(
                batch=StagedBatch(
                    batch_id=batch_id,
                    source=settings.csv_source_id,
                    file_path=str(staged_path),
                    fetched_at=fetched_at,
                ),
                original_filename=csv_path.name,
            )
        )

    return staged_items
