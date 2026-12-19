"""Transport modes and the daily-cost rule used everywhere in the backend.

Keeping this in one tiny module avoids circular imports between the CSP gate,
the decision engines and the simulation.

CANONICAL LABELS (agreed by the team - exact spelling and capitalisation)
    Bus, Walking, Rickshaw, RideShare, Car

MODELLED vs OTHER
    Bus, Walking and Rickshaw are modelled: they have a cost rule here and a
    decision rule in the engines.  RideShare and Car are valid labels but stay in
    the "Other" category: no price and no decision rule is defined for them, so
    the backend never invents one (their cost is None and the engines never move
    a citizen into or out of them).

FARE CONVENTION (locked)
    The bus fare is a ONE-WAY fare.  Daily bus cost = fare x TRIPS_PER_DAY
    (TRIPS_PER_DAY = 2), so Rs. 50 one-way = Rs. 100/day and Rs. 80 = Rs. 160/day.
    The rickshaw fare is also per one-way trip.  ``daily_budget`` in the dataset is
    the citizen's TOTAL daily transport budget in PKR and is compared with the
    daily cost, never with the one-way fare.
"""
from __future__ import annotations

from typing import Optional

from backend import config

BUS = "Bus"
WALKING = "Walking"
RICKSHAW = "Rickshaw"
RIDESHARE = "RideShare"
CAR = "Car"
OTHER = "Other"          # distribution bucket for every non-modelled label

CANONICAL_MODES = (BUS, WALKING, RICKSHAW, RIDESHARE, CAR)
MODELED_MODES = (BUS, WALKING, RICKSHAW)
OTHER_MODES = (RIDESHARE, CAR)

# Numeric tolerance used for every money comparison.
EPS = 1e-9

# canonical label -> accepted spellings (matching ignores case and surrounding spaces).
# The canonical spelling itself is always accepted.
MODE_ALIASES: dict[str, tuple[str, ...]] = {
    BUS: ("bus",),
    WALKING: ("walk", "walking", "on foot", "on_foot", "onfoot"),
    RICKSHAW: ("rickshaw", "auto rickshaw", "auto-rickshaw", "auto_rickshaw", "autorickshaw"),
    RIDESHARE: ("rideshare", "ride share", "ride-share", "ride_share", "carpool"),
    CAR: ("car",),
}
_LOOKUP = {alias: label for label, aliases in MODE_ALIASES.items() for alias in aliases}


def normalize_mode(raw: object) -> str:
    """Return the canonical label for ``raw``.

    Raises ValueError for an empty or unknown label.  Unknown labels are NOT
    kept: a typo such as "Rikshaw" must be fixed in the dataset, not silently
    become a new category.
    """
    text = str(raw).strip()
    if not text:
        raise ValueError("transport must not be empty")
    try:
        return _LOOKUP[text.lower()]
    except KeyError:
        raise ValueError(
            f"unknown transport label {text!r}; allowed: {', '.join(CANONICAL_MODES)} "
            f"(aliases such as walk/walking/bus are accepted)"
        ) from None


def is_modeled(mode: str) -> bool:
    return mode in MODELED_MODES


def distribution_key(mode: str) -> str:
    return mode if is_modeled(mode) else OTHER


def daily_cost(mode: str, bus_fare: float) -> Optional[float]:
    """Money a citizen spends per day on ``mode`` (None if the mode is not modelled).

    ``bus_fare`` is the ONE-WAY fare; the result is fare x TRIPS_PER_DAY.
    """
    if mode == BUS:
        return float(bus_fare) * config.TRIPS_PER_DAY
    if mode == RICKSHAW:
        return float(config.RICKSHAW_FARE_PER_TRIP) * config.TRIPS_PER_DAY
    if mode == WALKING:
        return 0.0
    return None
