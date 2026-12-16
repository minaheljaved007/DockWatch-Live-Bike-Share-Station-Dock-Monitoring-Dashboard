"""GBFS (Lyft Bike) collector fetching station_information and station_status into one envelope."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path

import httpx

from app.config import IngestorSettings
from app.sources import StagedBatch, fetch_json_with_retries
from app.staging import write_staged_json


def collect_gbfs(settings: IngestorSettings) -> StagedBatch:
    """Fetch both GBFS feeds and stage them as one raw JSON envelope with fetched_at."""
    now = datetime.now(timezone.utc)
    fetched_at = now.isoformat()
    batch_id = str(uuid.uuid4())
    ts_slug = now.strftime("%Y%m%dT%H%M%SZ")
    filename = f"{settings.gbfs_source_id}_{ts_slug}_{batch_id[:8]}.json"

    with httpx.Client(follow_redirects=True) as client:
        _, info_payload = fetch_json_with_retries(
            client=client,
            url=settings.gbfs_station_info_url,
            timeout_seconds=settings.http_timeout_seconds,
            max_attempts=3,
        )
        _, status_payload = fetch_json_with_retries(
            client=client,
            url=settings.gbfs_station_status_url,
            timeout_seconds=settings.http_timeout_seconds,
            max_attempts=3,
        )

    envelope = {
        "fetched_at": fetched_at,
        "source": settings.gbfs_source_id,
        "station_information": info_payload,
        "station_status": status_payload,
    }
    staged_path = write_staged_json(Path(settings.staging_dir), filename, envelope)
    return StagedBatch(
        batch_id=batch_id,
        source=settings.gbfs_source_id,
        file_path=str(staged_path),
        fetched_at=fetched_at,
    )
