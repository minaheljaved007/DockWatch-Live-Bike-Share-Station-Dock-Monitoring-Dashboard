"""Unit tests for validation, unit conversion, UTC normalization, and batch deduplication."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.cleaning import MILES_TO_KM, clean_batch, clean_record
from app.parsers import RawStationRecord
from app.status import STATUS_BALANCED, STATUS_EMPTY_ALERT, STATUS_OFFLINE


def _raw(**overrides: object) -> RawStationRecord:
    base = dict(
        source="campus_csv",
        station_id="ST-1",
        station_name="Central Plaza",
        observed_at="2026-12-15T08:00:00Z",
        bikes_available=4,
        ebikes_available=1,
        docks_available=6,
        ebike_range=10.0,
        range_unit="km",
        is_active=True,
    )
    base.update(overrides)
    return RawStationRecord(**base)  # type: ignore[arg-type]


def test_miles_to_km_conversion() -> None:
    cleaned = clean_record(_raw(ebike_range="10", range_unit="miles"))
    assert cleaned.ebike_range_km == pytest.approx(10.0 * MILES_TO_KM, rel=1e-6)

    cleaned_mi = clean_record(_raw(ebike_range=5, range_unit="MI"))
    assert cleaned_mi.ebike_range_km == pytest.approx(5.0 * MILES_TO_KM, rel=1e-6)


def test_utc_timestamp_normalization() -> None:
    from_unix = clean_record(_raw(observed_at=1765785600))
    assert from_unix.observed_at.tzinfo == timezone.utc
    assert from_unix.observed_at == datetime(2025, 12, 15, 8, 0, 0, tzinfo=timezone.utc)

    from_offset = clean_record(_raw(observed_at="2026-12-15T13:00:00+05:00"))
    assert from_offset.observed_at == datetime(2026, 12, 15, 8, 0, 0, tzinfo=timezone.utc)


def test_missing_optional_fields_become_none() -> None:
    cleaned = clean_record(
        _raw(station_name="   ", ebikes_available=None, ebike_range="", range_unit="")
    )
    assert cleaned.station_name is None
    assert cleaned.ebikes_available is None
    assert cleaned.ebike_range_km is None


@pytest.mark.parametrize(
    "bad_overrides",
    [
        {"station_id": ""},
        {"station_id": None},
        {"observed_at": None},
        {"observed_at": "invalid-date"},
        {"bikes_available": None},
        {"bikes_available": ""},
        {"bikes_available": -1},
        {"docks_available": -2},
        {"bikes_available": "abc"},
        {"bikes_available": 1.5},
        {"ebikes_available": -1},
        {"ebike_range": -3.0},
        {"ebike_range": 5.0, "range_unit": "parsecs"},
    ],
)
def test_bad_rows_are_rejected_and_counted(bad_overrides: dict[str, object]) -> None:
    result = clean_batch([_raw(**bad_overrides), _raw(station_id="ST-OK")])
    assert result.rows_rejected == 1
    assert len(result.records) == 1
    assert result.records[0].station_id == "ST-OK"


def test_deduplication_keeps_last_inside_one_batch() -> None:
    first = _raw(station_id="ST-DUP", bikes_available=1, docks_available=9)
    second = _raw(station_id="ST-DUP", bikes_available=5, docks_available=5)
    other = _raw(station_id="ST-OTHER", bikes_available=0, docks_available=8)

    result = clean_batch([first, other, second])

    assert result.rows_rejected == 0
    assert result.duplicates_removed == 1
    assert len(result.records) == 2

    by_id = {rec.station_id: rec for rec in result.records}
    assert by_id["ST-DUP"].bikes_available == 5
    assert by_id["ST-DUP"].docks_available == 5
    assert by_id["ST-DUP"].status_label == STATUS_BALANCED
    assert by_id["ST-OTHER"].status_label == STATUS_EMPTY_ALERT


def test_inactive_station_marked_offline() -> None:
    cleaned = clean_record(_raw(bikes_available=0, docks_available=0, is_active=False))
    assert cleaned.is_active is False
    assert cleaned.occupancy_pct is None
    assert cleaned.status_label == STATUS_OFFLINE


def test_citybikes_offset_and_trailing_z_timestamp() -> None:
    record = RawStationRecord(
        source="santander_cycles",
        station_id="001420f03e8b4f08f1bcc9bdc0260651",
        station_name="300073 - Prince of Wales Drive, Battersea Park",
        observed_at="2026-12-15T09:16:35.516883+00:00Z",
        bikes_available=5,
        ebikes_available=None,
        docks_available=14,
        ebike_range=None,
        range_unit=None,
        is_active=True,
    )
    cleaned = clean_record(record)
    assert cleaned.observed_at == datetime(2026, 12, 15, 9, 16, 35, 516883, tzinfo=timezone.utc)
    assert cleaned.bikes_available == 5
    assert cleaned.docks_available == 14
    assert cleaned.ebikes_available is None
    assert cleaned.ebike_range_km is None
