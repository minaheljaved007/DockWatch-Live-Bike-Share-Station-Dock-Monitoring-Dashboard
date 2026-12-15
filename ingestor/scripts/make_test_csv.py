"""Generate campus CSV files with valid rows, miles, duplicates, and deliberate bad rows."""

from __future__ import annotations

import argparse
import csv
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

CSV_HEADERS = [
    "station_id",
    "observed_at",
    "station_name",
    "bikes_available",
    "docks_available",
    "ebike_range",
    "range_unit",
]

BAD_CSV_HEADERS = [
    "wrong_id",
    "timestamp_col",
    "title",
    "count_a",
    "count_b",
]


def build_sample_rows(base_time: datetime | None = None) -> list[list[str]]:
    """Build deterministic campus CSV rows exercising all cleaning and status rules."""
    ts = (base_time or datetime.now(timezone.utc)).replace(microsecond=0)
    ts_iso = ts.strftime("%Y-%m-%dT%H:%M:%SZ")
    ts_offset = (ts + timedelta(hours=5)).strftime("%Y-%m-%dT%H:%M:%S+05:00")
    ts_earlier = (ts - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%SZ")

    return [
        # Valid balanced station (km)
        ["CAMPUS-01", ts_iso, "Main Library Quad", "6", "6", "18.5", "km"],
        # Empty Alert with miles unit -> converts 10.0 mi to 16.09344 km
        ["CAMPUS-02", ts_iso, "Engineering North", "0", "12", "10.0", "miles"],
        # Full Dock Alert with mi unit -> converts 5.0 mi to 8.04672 km
        ["CAMPUS-03", ts_iso, "Student Center", "14", "0", "5.0", "mi"],
        # Low Bikes (2/10 = 20.0%) with missing optional station_name and ebike_range (become NULL)
        ["CAMPUS-04", ts_offset, "", "2", "8", "", ""],
        # Nearly Full (9/10 = 90.0%)
        ["CAMPUS-05", ts_iso, "Science Hall", "9", "1", "22.0", "km"],
        # Both bikes and docks = 0 -> occupancy NULL, status Empty Alert
        ["CAMPUS-06", ts_earlier, "Dormitory East", "0", "0", "0", "km"],
        # Duplicate key (CAMPUS-01, ts_iso): worker must keep this LAST row (8 bikes, 4 docks)
        ["CAMPUS-01", ts_iso, "Main Library Quad", "8", "4", "19.0", "km"],
        # Deliberate bad rows (dropped and counted as rows_rejected)
        ["CAMPUS-ERR-1", ts_iso, "Missing Bikes", "", "5", "12.0", "km"],
        ["CAMPUS-ERR-2", ts_iso, "Missing Docks", "4", "", "12.0", "km"],
        ["", ts_iso, "Missing Station ID", "3", "7", "10.0", "km"],
        ["CAMPUS-ERR-4", ts_iso, "Negative Bikes", "-2", "8", "10.0", "km"],
        ["CAMPUS-ERR-5", ts_iso, "Negative Docks", "4", "-1", "10.0", "km"],
        ["CAMPUS-ERR-6", ts_iso, "Non-Numeric Bikes", "N/A", "6", "10.0", "km"],
        ["CAMPUS-ERR-7", "not-a-timestamp", "Bad Timestamp", "4", "6", "10.0", "km"],
        ["CAMPUS-ERR-8", ts_iso, "Negative Range", "4", "6", "-5.0", "km"],
    ]


def write_test_csv(
    output_dir: Path,
    filename: str | None = None,
    bad_header: bool = False,
    base_time: datetime | None = None,
) -> Path:
    """Write a test CSV file atomically to output_dir and return its path."""
    output_dir.mkdir(parents=True, exist_ok=True)
    ts = (base_time or datetime.now(timezone.utc)).strftime("%Y%m%dT%H%M%SZ")
    target_name = filename or (f"campus_bad_header_{ts}.csv" if bad_header else f"campus_{ts}.csv")
    target_path = output_dir / target_name
    temp_path = output_dir / f".{target_name}.tmp"

    with temp_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        if bad_header:
            writer.writerow(BAD_CSV_HEADERS)
            writer.writerow(["bad-1", ts, "Wrong Header Row", "3", "4"])
        else:
            writer.writerow(CSV_HEADERS)
            writer.writerows(build_sample_rows(base_time=base_time))

    os.replace(temp_path, target_path)
    return target_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate a DockWatch campus CSV file.")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("data/csv"),
        help="Directory where the CSV file will be written (default: data/csv).",
    )
    parser.add_argument(
        "--filename",
        type=str,
        default=None,
        help="Optional output filename.",
    )
    parser.add_argument(
        "--bad-header",
        action="store_true",
        help="Generate a CSV with invalid headers for dead-letter testing.",
    )
    args = parser.parse_args()
    created = write_test_csv(
        output_dir=args.output_dir,
        filename=args.filename,
        bad_header=args.bad_header,
    )
    print(f"Generated {created}")


if __name__ == "__main__":
    main()
