"""Policy shock math for The Policy City (Member 2 editable workspace).

This file is dynamically loaded by agents/agents.py and may be safely mutated
by improvement/candidate_generator.py after AST safety verification.
All transport mode labels strictly match Member 1's dataset and ML models:
    "Bus", "Walking", "Rickshaw", "Carpool"
"""

POLICY_VERSION = "2.1.0-candB"

POLICY_CONFIG = {
    "return_trips_per_day": 2,
    "walking_min_daily_cost": 8.0,
    "walking_cost_per_km": 1.5,
    "rickshaw_base_fare": 55.0,
    "rickshaw_per_km_rate": 18.0,
    "carpool_standard_multiplier": 1.25,
    "carpool_shared_riders": 3.5,
    "carpool_min_shared_daily_cost": 38.0,
    "low_income_threshold_pkr": 25000,
    "mid_income_threshold_pkr": 65000,
    "subsidized_carpool_discount": 0.15,
}


def get_income_group(monthly_income: float) -> str:
    """Classify citizen into low / middle / high income bracket."""
    if monthly_income <= POLICY_CONFIG["low_income_threshold_pkr"]:
        return "low"
    if monthly_income <= POLICY_CONFIG["mid_income_threshold_pkr"]:
        return "middle"
    return "high"


def compute_mode_daily_costs(
    distance_km: float,
    bus_fare: float,
    enable_carpool_sharing: bool = False,
    subsidy_eligible: bool = False,
) -> dict:
    """Return daily return-commute cost (PKR) for each canonical transport mode.

    Matches Member 1's generate_dataset.py return-commute convention:
    - Bus: fare_per_trip * 2
    - Walking: max(8.0, distance_km * 1.5)
    - Rickshaw: (55 + distance_km * 18) * 2
    - Carpool: standard (fare * 1.25 * 2), or cooperative shared ride when enabled
    """
    trips = float(POLICY_CONFIG["return_trips_per_day"])
    dist = max(0.2, float(distance_km))
    fare = max(0.0, float(bus_fare))

    bus_cost = round(fare * trips, 2)
    walk_cost = round(
        max(
            float(POLICY_CONFIG["walking_min_daily_cost"]),
            dist * float(POLICY_CONFIG["walking_cost_per_km"]),
        ),
        2,
    )
    rickshaw_cost = round(
        (
            float(POLICY_CONFIG["rickshaw_base_fare"])
            + dist * float(POLICY_CONFIG["rickshaw_per_km_rate"])
        )
        * trips,
        2,
    )

    if enable_carpool_sharing:
        # Community ride-sharing splits a rickshaw/car commute across riders.
        riders = max(2.0, float(POLICY_CONFIG["carpool_shared_riders"]))
        raw_shared = rickshaw_cost / riders
        if subsidy_eligible and POLICY_CONFIG["subsidized_carpool_discount"] > 0:
            raw_shared = raw_shared * (1.0 - float(POLICY_CONFIG["subsidized_carpool_discount"]))
        carpool_cost = round(
            max(float(POLICY_CONFIG["carpool_min_shared_daily_cost"]), raw_shared),
            2,
        )
    else:
        carpool_cost = round(
            fare * float(POLICY_CONFIG["carpool_standard_multiplier"]) * trips,
            2,
        )

    return {
        "Bus": bus_cost,
        "Walking": walk_cost,
        "Rickshaw": rickshaw_cost,
        "Carpool": carpool_cost,
    }


def normalize_transport_mode(raw_mode: str) -> str:
    """Normalize transport aliases across Member 1 (Carpool) and Member 4 (RideShare/Car)."""
    text = str(raw_mode or "").strip().lower()
    mapping = {
        "bus": "Bus",
        "walk": "Walking",
        "walking": "Walking",
        "on foot": "Walking",
        "on_foot": "Walking",
        "onfoot": "Walking",
        "rickshaw": "Rickshaw",
        "auto rickshaw": "Rickshaw",
        "auto-rickshaw": "Rickshaw",
        "auto_rickshaw": "Rickshaw",
        "autorickshaw": "Rickshaw",
        "carpool": "Carpool",
        "rideshare": "Carpool",
        "ride share": "Carpool",
        "ride-share": "Carpool",
        "ride_share": "Carpool",
        "car": "Car",
    }
    return mapping.get(text, "Bus")


def compute_policy_effect(
    citizen: dict,
    policy: dict,
    enable_carpool_sharing: bool = False,
) -> dict:
    """Compute pre- and post-policy commute costs and shock metrics for one citizen."""
    policy_type = str(policy.get("policy_type", "bus_fare"))
    old_fare = float(policy.get("old_fare", 50.0))
    new_fare = float(policy.get("new_fare", 80.0))
    raw_distance = citizen.get("commute_distance_km")
    distance = float(raw_distance) if raw_distance is not None else 3.0
    raw_days = citizen.get("commute_days_per_month")
    days = int(raw_days) if raw_days is not None else 22
    income = float(citizen.get("monthly_income", 25000.0))
    income_group = get_income_group(income)
    occupation = str(citizen.get("occupation", "Office Worker"))
    subsidy_eligible = income_group == "low" or occupation in ("Student", "Unemployed")

    old_costs = compute_mode_daily_costs(
        distance_km=distance,
        bus_fare=old_fare,
        enable_carpool_sharing=False,
        subsidy_eligible=False,
    )
    new_costs = compute_mode_daily_costs(
        distance_km=distance,
        bus_fare=new_fare,
        enable_carpool_sharing=enable_carpool_sharing,
        subsidy_eligible=subsidy_eligible,
    )

    raw_old_mode = citizen.get("transport") or citizen.get("preferred_transport") or "Bus"
    old_mode = normalize_transport_mode(str(raw_old_mode))
    if old_mode == "Car":
        # Member 4 keeps Car unmodeled (cost = 0 delta, commuter stays on Car)
        old_costs["Car"] = 0.0
        new_costs["Car"] = 0.0
    elif old_mode not in old_costs:
        old_mode = "Bus"

    fare_delta = round(new_fare - old_fare, 2)
    fare_pct_change = round((fare_delta / old_fare) * 100.0, 2) if old_fare > 0 else 0.0

    # Extensible policy hooks for future scenarios mentioned in proposal
    schedule_pressure = 0.0
    if policy_type == "school_timing":
        schedule_pressure = 0.25 if occupation in ("Student", "Teacher") else 0.05
    elif policy_type == "electricity_schedule":
        schedule_pressure = 0.20 if occupation in ("Shopkeeper", "Freelancer") else 0.10

    return {
        "policy_type": policy_type,
        "old_fare": old_fare,
        "new_fare": new_fare,
        "fare_delta": fare_delta,
        "fare_pct_change": fare_pct_change,
        "income_group": income_group,
        "commute_days_per_month": days,
        "old_mode": old_mode,
        "old_daily_cost": old_costs[old_mode],
        "old_mode_costs": old_costs,
        "new_mode_costs": new_costs,
        "schedule_pressure": schedule_pressure,
    }
