"""Parsers turning GBFS, CityBikes, and Campus CSV payloads into raw station records."""

from __future__ import annotations

import csv
import io
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

REQUIRED_CSV_COLUMNS = {
    "station_id",
    "observed_at",
    "station_name",
    "bikes_available",
    "docks_available",
    "ebike_range",
    "range_unit",
}


class InvalidHeaderError(ValueError):
    """Raised when a CSV file is missing required columns."""


class InvalidPayloadError(ValueError):
    """Raised when a JSON payload does not match the expected structure."""


@dataclass(frozen=True)
class RawStationRecord:
    """Normalized unvalidated record emitted by source parsers before cleaning."""

    source: str
    station_id: Any
    station_name: Any
    observed_at: Any
    bikes_available: Any
    ebikes_available: Any
    docks_available: Any
    ebike_range: Any
    range_unit: Any
    is_active: bool = True


def _apply_station_cap(
    items: list[dict[str, Any]],
    key_fn: Callable[[dict[str, Any]], Any],
    station_limit: int,
) -> list[dict[str, Any]]:
    """Sort stations deterministically by station_id and keep the first N when limit > 0."""
    if station_limit < 0:
        raise ValueError("station_limit cannot be negative.")
    if station_limit == 0:
        return items
    ordered = sorted(items, key=lambda item: str(key_fn(item) or ""))
    return ordered[:station_limit]


def _to_active_flag(value: Any, default: bool = True) -> bool:
    """Interpret GBFS/CityBikes boolean or 0/1 flags safely."""
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"0", "false", "no"}:
            return False
        if normalized in {"1", "true", "yes"}:
            return True
    return default


def parse_gbfs_feeds(
    info_payload: dict[str, Any],
    status_payload: dict[str, Any],
    source: str = "lyft_bay",
    station_limit: int = 250,
) -> list[RawStationRecord]:
    """Join GBFS station_information and station_status feeds on station_id."""
    try:
        info_stations = info_payload["data"]["stations"]
        status_stations = status_payload["data"]["stations"]
    except (KeyError, TypeError) as exc:
        raise InvalidPayloadError("GBFS payload missing data.stations list.") from exc

    if not isinstance(info_stations, list) or not isinstance(status_stations, list):
        raise InvalidPayloadError("GBFS data.stations must be a list.")

    info_by_id = {
        str(item["station_id"]): item
        for item in info_stations
        if isinstance(item, dict) and item.get("station_id") is not None
    }

    valid_status_items = [item for item in status_stations if isinstance(item, dict)]
    capped_status = _apply_station_cap(
        valid_status_items,
        key_fn=lambda item: item.get("station_id"),
        station_limit=station_limit,
    )

    records: list[RawStationRecord] = []
    for st in capped_status:
        raw_id = st.get("station_id")
        info = info_by_id.get(str(raw_id), {}) if raw_id is not None else {}
        is_active = _to_active_flag(st.get("is_installed"), True) and _to_active_flag(
            st.get("is_renting"), True
        )
        records.append(
            RawStationRecord(
                source=source,
                station_id=raw_id,
                station_name=info.get("name"),
                observed_at=st.get("last_reported"),
                bikes_available=st.get("num_bikes_available"),
                ebikes_available=st.get("num_ebikes_available"),
                docks_available=st.get("num_docks_available"),
                ebike_range=None,
                range_unit=None,
                is_active=is_active,
            )
        )
    return records


def parse_gbfs_envelope(
    envelope_payload: dict[str, Any],
    source: str = "lyft_bay",
    station_limit: int = 250,
) -> list[RawStationRecord]:
    """Parse a staged GBFS JSON envelope containing both station_information and station_status."""
    if not isinstance(envelope_payload, dict):
        raise InvalidPayloadError("GBFS envelope must be a JSON object.")
    info_payload = envelope_payload.get("station_information")
    status_payload = envelope_payload.get("station_status")
    if not isinstance(info_payload, dict) or not isinstance(status_payload, dict):
        raise InvalidPayloadError(
            "GBFS envelope must contain 'station_information' and 'station_status' objects."
        )
    return parse_gbfs_feeds(
        info_payload=info_payload,
        status_payload=status_payload,
        source=source,
        station_limit=station_limit,
    )


def parse_citybikes(
    payload: dict[str, Any],
    source: str = "santander_cycles",
    station_limit: int = 250,
) -> list[RawStationRecord]:
    """Parse a CityBikes v2 network JSON payload into RawStationRecord items."""
    try:
        stations = payload["network"]["stations"]
    except (KeyError, TypeError) as exc:
        raise InvalidPayloadError("CityBikes payload missing network.stations list.") from exc

    if not isinstance(stations, list):
        raise InvalidPayloadError("CityBikes network.stations must be a list.")

    valid_items = [item for item in stations if isinstance(item, dict)]
    capped_stations = _apply_station_cap(
        valid_items,
        key_fn=lambda item: item.get("id"),
        station_limit=station_limit,
    )

    records: list[RawStationRecord] = []
    for st in capped_stations:
        extra = st.get("extra") if isinstance(st.get("extra"), dict) else {}
        is_active = _to_active_flag(extra.get("installed"), True) and _to_active_flag(
            extra.get("renting"), True
        )
        records.append(
            RawStationRecord(
                source=source,
                station_id=st.get("id"),
                station_name=st.get("name"),
                observed_at=st.get("timestamp"),
                bikes_available=st.get("free_bikes"),
                ebikes_available=extra.get("ebikes"),
                docks_available=st.get("empty_slots"),
                ebike_range=None,
                range_unit=None,
                is_active=is_active,
            )
        )
    return records


def parse_csv_text(csv_text: str, source: str = "campus_csv") -> list[RawStationRecord]:
    """Parse Campus CSV text into RawStationRecord items without applying any station cap."""
    reader = csv.DictReader(io.StringIO(csv_text))
    if reader.fieldnames is None:
        raise InvalidHeaderError("CSV file is empty or missing a header row.")

    normalized_headers = {col.strip() for col in reader.fieldnames if col is not None}
    missing = sorted(REQUIRED_CSV_COLUMNS - normalized_headers)
    if missing:
        raise InvalidHeaderError(f"CSV missing required columns: {', '.join(missing)}")

    records: list[RawStationRecord] = []
    for row in reader:
        # DictReader keys may have whitespace if header had spaces; normalize lookup
        clean_row = {
            (k.strip() if k is not None else ""): v for k, v in row.items()
        }
        records.append(
            RawStationRecord(
                source=source,
                station_id=clean_row.get("station_id"),
                station_name=clean_row.get("station_name"),
                observed_at=clean_row.get("observed_at"),
                bikes_available=clean_row.get("bikes_available"),
                ebikes_available=None,
                docks_available=clean_row.get("docks_available"),
                ebike_range=clean_row.get("ebike_range"),
                range_unit=clean_row.get("range_unit"),
                is_active=True,
            )
        )
    return records


def parse_staged_file(
    file_path: Path,
    source: str,
    station_limit: int = 250,
) -> list[RawStationRecord]:
    """Read and parse a staged JSON or CSV file based on format and source."""
    raw_text = file_path.read_text(encoding="utf-8")
    if file_path.suffix.lower() == ".csv":
        return parse_csv_text(raw_text, source=source)

    payload = json.loads(raw_text)
    if isinstance(payload, dict) and "station_information" in payload and "station_status" in payload:
        return parse_gbfs_envelope(payload, source=source, station_limit=station_limit)
    if isinstance(payload, dict) and "network" in payload:
        return parse_citybikes(payload, source=source, station_limit=station_limit)
    raise InvalidPayloadError(f"Unrecognized payload structure in {file_path}")
