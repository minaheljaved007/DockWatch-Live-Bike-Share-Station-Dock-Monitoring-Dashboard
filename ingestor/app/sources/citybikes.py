"""CityBikes collector preserving the raw network JSON and capturing rate-limit headers."""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import httpx

from app.config import IngestorSettings
from app.sources import StagedBatch, fetch_json_with_retries
from app.staging import write_staged_bytes

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class CityBikesCollectResult:
    """Staged CityBikes batch paired with any rate-limit headers returned by the API."""

    batch: StagedBatch
    rate_limit_headers: dict[str, str]
    remaining_hour: int | None


def _extract_rate_limit_headers(headers: httpx.Headers) -> tuple[dict[str, str], int | None]:
    rate_headers = {
        key.lower(): value
        for key, value in headers.items()
        if key.lower().startswith("x-ratelimit")
    }
    remaining_raw = rate_headers.get("x-ratelimit-remaining-hour")
    remaining_hour: int | None = None
    if remaining_raw is not None:
        try:
            remaining_hour = int(remaining_raw.strip(), 10)
        except ValueError:
            logger.warning("Non-integer x-ratelimit-remaining-hour header: %r", remaining_raw)
    return rate_headers, remaining_hour


def collect_citybikes(settings: IngestorSettings) -> CityBikesCollectResult:
    """Fetch CityBikes network JSON, log rate-limit headers, and stage raw bytes unmodified."""
    now = datetime.now(timezone.utc)
    fetched_at = now.isoformat()
    batch_id = str(uuid.uuid4())
    ts_slug = now.strftime("%Y%m%dT%H%M%SZ")
    filename = f"{settings.citybikes_source_id}_{ts_slug}_{batch_id[:8]}.json"

    with httpx.Client(follow_redirects=True) as client:
        response, _ = fetch_json_with_retries(
            client=client,
            url=settings.citybikes_api_url,
            timeout_seconds=settings.http_timeout_seconds,
            max_attempts=3,
        )

    rate_headers, remaining_hour = _extract_rate_limit_headers(response.headers)
    if rate_headers:
        logger.info("CityBikes rate-limit headers: %s", rate_headers)

    staged_path = write_staged_bytes(Path(settings.staging_dir), filename, response.content)
    batch = StagedBatch(
        batch_id=batch_id,
        source=settings.citybikes_source_id,
        file_path=str(staged_path),
        fetched_at=fetched_at,
    )
    return CityBikesCollectResult(
        batch=batch,
        rate_limit_headers=rate_headers,
        remaining_hour=remaining_hour,
    )
