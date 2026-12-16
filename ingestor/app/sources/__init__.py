"""Shared models and HTTP retry helpers for DockWatch ingestor data sources."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Any

import httpx

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class StagedBatch:
    """Metadata for a raw source file written atomically to the staging volume."""

    batch_id: str
    source: str
    file_path: str
    fetched_at: str


def fetch_json_with_retries(
    client: httpx.Client,
    url: str,
    timeout_seconds: int,
    max_attempts: int = 3,
    base_backoff: float = 1.0,
) -> tuple[httpx.Response, dict[str, Any]]:
    """Fetch a JSON object URL with timeout and exponential backoff retries."""
    last_exc: Exception | None = None

    for attempt in range(1, max_attempts + 1):
        try:
            response = client.get(url, timeout=timeout_seconds)
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, dict):
                raise ValueError(f"Expected JSON object from {url}, got {type(payload).__name__}")
            return response, payload
        except (httpx.HTTPError, ValueError) as exc:
            last_exc = exc
            logger.warning(
                "HTTP fetch attempt %d/%d failed for %s: %s",
                attempt,
                max_attempts,
                url,
                exc,
            )
            if attempt < max_attempts:
                time.sleep(base_backoff * (2 ** (attempt - 1)))

    raise RuntimeError(f"Failed to fetch {url} after {max_attempts} attempts.") from last_exc
