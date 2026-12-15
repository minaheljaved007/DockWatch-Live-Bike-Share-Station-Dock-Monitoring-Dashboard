"""Unit tests for occupancy calculation and status label classification."""

from __future__ import annotations

import pytest

from app.status import (
    STATUS_BALANCED,
    STATUS_EMPTY_ALERT,
    STATUS_FULL_DOCK_ALERT,
    STATUS_LOW_BIKES,
    STATUS_NEARLY_FULL,
    STATUS_OFFLINE,
    compute_occupancy_pct,
    determine_status_label,
)


def test_compute_occupancy_normal_and_zero_capacity() -> None:
    assert compute_occupancy_pct(5, 5) == 50.0
    assert compute_occupancy_pct(0, 10) == 0.0
    assert compute_occupancy_pct(10, 0) == 100.0
    assert compute_occupancy_pct(0, 0) is None


@pytest.mark.parametrize(
    ("bikes", "docks"),
    [(-1, 5), (5, -1), (-1, -1), (True, 5), (5, False)],
)
def test_compute_occupancy_rejects_negatives_and_booleans(bikes: int, docks: int) -> None:
    with pytest.raises(ValueError):
        compute_occupancy_pct(bikes, docks)


@pytest.mark.parametrize(
    ("bikes", "docks", "is_active", "expected"),
    [
        (0, 10, True, STATUS_EMPTY_ALERT),
        (0, 0, True, STATUS_EMPTY_ALERT),
        (10, 0, True, STATUS_FULL_DOCK_ALERT),
        (2, 8, True, STATUS_LOW_BIKES),      # 20.0%
        (1, 9, True, STATUS_LOW_BIKES),      # 10.0%
        (8, 2, True, STATUS_NEARLY_FULL),    # 80.0%
        (9, 1, True, STATUS_NEARLY_FULL),    # 90.0%
        (5, 5, True, STATUS_BALANCED),       # 50.0%
        (0, 10, False, STATUS_OFFLINE),      # inactive overrides Empty Alert
        (10, 0, False, STATUS_OFFLINE),      # inactive overrides Full Dock Alert
        (5, 5, False, STATUS_OFFLINE),       # inactive overrides Balanced
    ],
)
def test_determine_status_label_thresholds_and_order(
    bikes: int,
    docks: int,
    is_active: bool,
    expected: str,
) -> None:
    occ = compute_occupancy_pct(bikes, docks)
    assert determine_status_label(bikes, docks, occ, is_active=is_active) == expected
