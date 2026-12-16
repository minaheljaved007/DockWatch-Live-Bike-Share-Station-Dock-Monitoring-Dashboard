"""Pure cleaning, validation, unit conversion, UTC normalization, and deduplication."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Iterable

from app.parsers import RawStationRecord
from app.status import compute_occupancy_pct, determine_status_label

MILES_TO_KM = 1.609344
KM_UNITS = {"", "km", "kilometer", "kilometers"}
MILE_UNITS = {"mi", "mile", "miles"}


@dataclass(frozen=True)
class CleanedStationRecord:
    """Validated and enriched station reading ready for PostgreSQL upsert."""

    source: str
    station_id: str
    station_name: str | None
    observed_at: datetime
    bikes_available: int
    ebikes_available: int | None
    docks_available: int
    ebike_range_km: float | None
    occupancy_pct: float | None
    status_label: str
    is_active: bool


@dataclass(frozen=True)
class CleaningResult:
    """Result of cleaning a batch of raw records."""

    records: list[CleanedStationRecord]
    rows_rejected: int
    duplicates_removed: int


def parse_non_negative_int(value: Any, allow_none: bool = False) -> int | None:
    """Parse a non-negative integer, rejecting booleans, floats, blanks, and negatives."""
    if value is None:
        if allow_none:
            return None
        raise ValueError("Required integer value is missing.")

    if isinstance(value, bool):
        raise ValueError("Boolean is not a valid integer count.")

    if isinstance(value, int):
        if value < 0:
            raise ValueError(f"Negative count rejected: {value}")
        return value

    if isinstance(value, float):
        raise ValueError(f"Float is not a valid integer count: {value}")

    if isinstance(value, str):
        text = value.strip()
        if text == "":
            if allow_none:
                return None
            raise ValueError("Blank integer string rejected.")
        try:
            parsed = int(text, 10)
        except ValueError as exc:
            raise ValueError(f"Non-integer value rejected: {value!r}") from exc
        if parsed < 0:
            raise ValueError(f"Negative count rejected: {parsed}")
        return parsed

    raise ValueError(f"Unsupported integer type: {type(value).__name__}")


def parse_utc_timestamp(value: Any) -> datetime:
    """Parse Unix seconds or ISO 8601 string/datetime into a timezone-aware UTC datetime."""
    if value is None or isinstance(value, bool):
        raise ValueError("Observation timestamp is missing or invalid.")

    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

    if isinstance(value, (int, float)):
        if not math.isfinite(value) or value < 0:
            raise ValueError(f"Invalid Unix timestamp: {value}")
        return datetime.fromtimestamp(value, tz=timezone.utc)

    if isinstance(value, str):
        text = value.strip()
        if text == "":
            raise ValueError("Blank timestamp string rejected.")
        # Accept numeric Unix epoch strings as well as ISO 8601
        try:
            epoch = float(text)
        except ValueError:
            if text.endswith(("Z", "z")):
                without_z = text[:-1]
                # CityBikes emits timestamps with both "+00:00" and trailing "Z" (e.g. "...+00:00Z").
                if without_z.endswith(("+00:00", "-00:00", "+0000", "-0000")):
                    iso_text = without_z
                else:
                    iso_text = f"{without_z}+00:00"
            else:
                iso_text = text
            try:
                dt = datetime.fromisoformat(iso_text)
            except ValueError as exc:
                raise ValueError(f"Unparseable timestamp: {value!r}") from exc
            if dt.tzinfo is None:
                return dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc)
        else:
            if not math.isfinite(epoch) or epoch < 0:
                raise ValueError(f"Invalid Unix timestamp string: {value!r}")
            return datetime.fromtimestamp(epoch, tz=timezone.utc)

    raise ValueError(f"Unsupported timestamp type: {type(value).__name__}")


def convert_range_to_km(value: Any, unit: Any) -> float | None:
    """Convert ebike range to kilometers; returns None when missing."""
    if value is None or isinstance(value, bool):
        if isinstance(value, bool):
            raise ValueError("Boolean is not a valid range value.")
        return None

    if isinstance(value, str):
        text = value.strip()
        if text == "":
            return None
        try:
            numeric = float(text)
        except ValueError as exc:
            raise ValueError(f"Non-numeric range rejected: {value!r}") from exc
    elif isinstance(value, (int, float)):
        numeric = float(value)
    else:
        raise ValueError(f"Unsupported range type: {type(value).__name__}")

    if not math.isfinite(numeric) or numeric < 0:
        raise ValueError(f"Invalid negative or non-finite range: {numeric}")

    normalized_unit = str(unit).strip().lower() if unit is not None else ""
    if normalized_unit in KM_UNITS:
        return round(numeric, 6)
    if normalized_unit in MILE_UNITS:
        return round(numeric * MILES_TO_KM, 6)
    raise ValueError(f"Unsupported range unit: {unit!r}")


def _clean_optional_name(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


def clean_record(raw: RawStationRecord) -> CleanedStationRecord:
    """Validate and clean a single RawStationRecord, raising ValueError on bad required fields."""
    source = str(raw.source).strip() if raw.source is not None else ""
    if not source:
        raise ValueError("Source is required.")

    if raw.station_id is None or isinstance(raw.station_id, bool):
        raise ValueError("station_id is required.")
    station_id = str(raw.station_id).strip()
    if not station_id:
        raise ValueError("station_id cannot be blank.")

    observed_at = parse_utc_timestamp(raw.observed_at)
    bikes_available = parse_non_negative_int(raw.bikes_available, allow_none=False)
    docks_available = parse_non_negative_int(raw.docks_available, allow_none=False)
    ebikes_available = parse_non_negative_int(raw.ebikes_available, allow_none=True)
    ebike_range_km = convert_range_to_km(raw.ebike_range, raw.range_unit)
    station_name = _clean_optional_name(raw.station_name)

    assert bikes_available is not None
    assert docks_available is not None

    occupancy_pct = compute_occupancy_pct(bikes_available, docks_available)
    status_label = determine_status_label(
        bikes_available=bikes_available,
        docks_available=docks_available,
        occupancy_pct=occupancy_pct,
        is_active=bool(raw.is_active),
    )

    return CleanedStationRecord(
        source=source,
        station_id=station_id,
        station_name=station_name,
        observed_at=observed_at,
        bikes_available=bikes_available,
        ebikes_available=ebikes_available,
        docks_available=docks_available,
        ebike_range_km=ebike_range_km,
        occupancy_pct=occupancy_pct,
        status_label=status_label,
        is_active=bool(raw.is_active),
    )


def clean_batch(raw_records: Iterable[RawStationRecord]) -> CleaningResult:
    """Clean all records in a batch, count rejections, and deduplicate keeping the last row."""
    deduped: dict[tuple[str, str, datetime], CleanedStationRecord] = {}
    rows_rejected = 0
    duplicates_removed = 0

    for raw in raw_records:
        try:
            cleaned = clean_record(raw)
        except ValueError:
            rows_rejected += 1
            continue

        key = (cleaned.source, cleaned.station_id, cleaned.observed_at)
        if key in deduped:
            duplicates_removed += 1
        deduped[key] = cleaned

    return CleaningResult(
        records=list(deduped.values()),
        rows_rejected=rows_rejected,
        duplicates_removed=duplicates_removed,
    )
