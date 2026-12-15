"""Unit tests for GBFS, CityBikes, and Campus CSV parsers plus station cap."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.cleaning import MILES_TO_KM, clean_batch
from app.parsers import (
    InvalidHeaderError,
    parse_citybikes,
    parse_csv_text,
    parse_gbfs_envelope,
    parse_gbfs_feeds,
)
from app.status import STATUS_OFFLINE
from make_test_csv import write_test_csv

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


def _load_fixture_json(filename: str) -> dict:
    path = FIXTURES_DIR / filename
    raw = path.read_text(encoding="utf-8")
    assert raw.strip(), (
        f"Fixture {path} is blank. Fetch the real API response and save it into {path} "
        "before running fixture parser tests."
    )
    return json.loads(raw)


def test_parse_gbfs_real_fixtures() -> None:
    info_payload = _load_fixture_json("gbfs_station_information.json")
    status_payload = _load_fixture_json("gbfs_station_status.json")

    raw_records = parse_gbfs_feeds(
        info_payload=info_payload,
        status_payload=status_payload,
        source="lyft_bay",
        station_limit=250,
    )
    assert 0 < len(raw_records) <= 250

    cleaned = clean_batch(raw_records)
    assert len(cleaned.records) > 0


def test_parse_citybikes_real_fixture() -> None:
    payload = _load_fixture_json("citybikes_santander.json")

    raw_records = parse_citybikes(
        payload=payload,
        source="santander_cycles",
        station_limit=250,
    )
    assert 0 < len(raw_records) <= 250

    cleaned = clean_batch(raw_records)
    assert len(cleaned.records) > 0


def test_gbfs_envelope_join_and_station_cap() -> None:
    envelope = {
        "fetched_at": "2026-12-15T08:00:00Z",
        "station_information": {
            "data": {
                "stations": [
                    {"station_id": "30", "name": "Station Thirty"},
                    {"station_id": "10", "name": "Station Ten"},
                    {"station_id": "20", "name": "Station Twenty"},
                ]
            }
        },
        "station_status": {
            "data": {
                "stations": [
                    {
                        "station_id": "30",
                        "last_reported": 1765785600,
                        "num_bikes_available": 3,
                        "num_docks_available": 7,
                        "is_installed": 1,
                        "is_renting": 1,
                    },
                    {
                        "station_id": "10",
                        "last_reported": 1765785600,
                        "num_bikes_available": 0,
                        "num_docks_available": 10,
                        "is_installed": 1,
                        "is_renting": 0,
                    },
                    {
                        "station_id": "20",
                        "last_reported": 1765785600,
                        "num_bikes_available": 5,
                        "num_docks_available": 5,
                        "is_installed": 1,
                        "is_renting": 1,
                    },
                ]
            }
        },
    }

    capped = parse_gbfs_envelope(envelope, source="lyft_bay", station_limit=2)
    assert [r.station_id for r in capped] == ["10", "20"]
    assert [r.station_name for r in capped] == ["Station Ten", "Station Twenty"]

    cleaned = clean_batch(capped)
    assert cleaned.records[0].status_label == STATUS_OFFLINE

    uncapped = parse_gbfs_envelope(envelope, source="lyft_bay", station_limit=0)
    assert len(uncapped) == 3


def test_citybikes_station_cap_and_ebikes() -> None:
    payload = {
        "network": {
            "stations": [
                {
                    "id": "b",
                    "name": "B Station",
                    "timestamp": "2026-12-15T08:00:00Z",
                    "free_bikes": 4,
                    "empty_slots": 6,
                    "extra": {"ebikes": 2, "installed": True, "renting": True},
                },
                {
                    "id": "a",
                    "name": "A Station",
                    "timestamp": "2026-12-15T08:00:00Z",
                    "free_bikes": 1,
                    "empty_slots": 9,
                    "extra": {"ebikes": 0},
                },
                {
                    "id": "c",
                    "name": "C Station",
                    "timestamp": "2026-12-15T08:00:00Z",
                    "free_bikes": 8,
                    "empty_slots": 2,
                    "extra": {},
                },
            ]
        }
    }

    capped = parse_citybikes(payload, source="santander_cycles", station_limit=2)
    assert [r.station_id for r in capped] == ["a", "b"]
    assert capped[1].ebikes_available == 2

    uncapped = parse_citybikes(payload, source="santander_cycles", station_limit=0)
    assert len(uncapped) == 3


def test_campus_csv_generator_and_cleaning(tmp_path: Path) -> None:
    csv_path = write_test_csv(output_dir=tmp_path, filename="campus_test.csv")
    raw_records = parse_csv_text(csv_path.read_text(encoding="utf-8"), source="campus_csv")

    result = clean_batch(raw_records)
    # 7 valid input rows with 1 duplicate (CAMPUS-01) -> 6 unique clean rows; 8 bad rows rejected
    assert result.rows_rejected == 8
    assert result.duplicates_removed == 1
    assert len(result.records) == 6

    by_id = {rec.station_id: rec for rec in result.records}
    assert by_id["CAMPUS-01"].bikes_available == 8  # kept last duplicate
    assert by_id["CAMPUS-02"].ebike_range_km == pytest.approx(10.0 * MILES_TO_KM, rel=1e-6)
    assert by_id["CAMPUS-04"].station_name is None
    assert by_id["CAMPUS-04"].ebike_range_km is None


def test_csv_wrong_header_raises_invalid_header_error(tmp_path: Path) -> None:
    bad_csv_path = write_test_csv(output_dir=tmp_path, bad_header=True)
    with pytest.raises(InvalidHeaderError):
        parse_csv_text(bad_csv_path.read_text(encoding="utf-8"), source="campus_csv")
