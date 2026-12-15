"""Occupancy calculation and status label classification."""

from __future__ import annotations

STATUS_EMPTY_ALERT = "Empty Alert"
STATUS_FULL_DOCK_ALERT = "Full Dock Alert"
STATUS_LOW_BIKES = "Low Bikes"
STATUS_NEARLY_FULL = "Nearly Full"
STATUS_BALANCED = "Balanced"
STATUS_OFFLINE = "OFFLINE"

LOW_BIKES_THRESHOLD = 20.0
NEARLY_FULL_THRESHOLD = 80.0


def compute_occupancy_pct(bikes_available: int, docks_available: int) -> float | None:
    """Compute dock occupancy percentage in [0, 100], or None if total capacity is 0."""
    if isinstance(bikes_available, bool) or isinstance(docks_available, bool):
        raise ValueError("Bike and dock counts must be integers, not booleans.")
    if bikes_available < 0 or docks_available < 0:
        raise ValueError("Bike and dock counts cannot be negative.")

    total = bikes_available + docks_available
    if total == 0:
        return None

    pct = round((bikes_available / total) * 100.0, 2)
    if pct < 0.0 or pct > 100.0:
        raise ValueError(f"Computed occupancy out of bounds: {pct}")
    return pct


def determine_status_label(
    bikes_available: int,
    docks_available: int,
    occupancy_pct: float | None,
    is_active: bool = True,
) -> str:
    """Classify station status in the exact priority order defined in the PRD."""
    if not is_active:
        return STATUS_OFFLINE
    if bikes_available == 0:
        return STATUS_EMPTY_ALERT
    if docks_available == 0:
        return STATUS_FULL_DOCK_ALERT
    if occupancy_pct is not None and occupancy_pct <= LOW_BIKES_THRESHOLD:
        return STATUS_LOW_BIKES
    if occupancy_pct is not None and occupancy_pct >= NEARLY_FULL_THRESHOLD:
        return STATUS_NEARLY_FULL
    return STATUS_BALANCED
