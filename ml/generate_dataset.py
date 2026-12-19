"""Generate reproducible synthetic citizens and bus-fare policy scenarios.

All records are simulated for this academic project. They are not real people
or survey observations. Run from any working directory:
    python ml/generate_dataset.py
"""
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "dataset"
RANDOM_SEED = 42
N_CITIZENS = 200
FARE_SCENARIOS = [40, 50, 60, 70, 80, 90]
TRANSPORT_MODES = ["Bus", "Walking", "Rickshaw", "Carpool"]

def _choice_for_row(row, rng):
    """Create a plausible synthetic response, with affordability and context effects."""
    fare = float(row["policy_bus_fare"])
    income = float(row["monthly_income"])
    distance = float(row["commute_distance_km"])
    baseline = row["transport"]
    occupation = row["occupation"]
    budget = float(row["daily_budget"])

    # Utilities are deliberately transparent and documented, not empirical claims.
    bus_utility = 2.1 - 0.025 * (fare - 50) + 0.000025 * income
    if baseline == "Bus":
        bus_utility += 1.15
    if occupation == "Student":
        bus_utility -= 0.25
    if fare > budget * 0.75:
        bus_utility -= 0.9

    walk_utility = 0.15 + (1.8 if distance <= 1.8 else -0.8 * (distance - 1.8))
    if occupation == "Student":
        walk_utility += 0.2

    rickshaw_utility = 0.15 + 0.32 * distance - 0.000018 * income
    if baseline == "Rickshaw":
        rickshaw_utility += 0.65

    carpool_utility = 0.15 + 0.000012 * income
    if row["family_status"] in ("Married", "With family"):
        carpool_utility += 0.25
    if baseline == "Carpool":
        carpool_utility += 0.55

    utilities = np.array([bus_utility, walk_utility, rickshaw_utility, carpool_utility])
    # Gumbel noise gives varied but reproducible choices rather than fixed thresholds.
    utilities += rng.gumbel(0, 0.48, size=len(utilities))
    return TRANSPORT_MODES[int(np.argmax(utilities))]

def generate_dataset():
    rng = np.random.default_rng(RANDOM_SEED)
    occupations = ["Student", "Teacher", "Office Worker", "Shopkeeper",
                   "Healthcare Worker", "Driver", "Freelancer", "Unemployed"]
    occupation_probs = [0.22, 0.10, 0.23, 0.12, 0.09, 0.08, 0.09, 0.07]
    personalities = ["Budget conscious", "Convenience oriented",
                     "Environment conscious", "Routine driven", "Flexible"]
    family_statuses = ["Single", "Married", "With family"]
    routines = ["Fixed morning schedule", "Flexible schedule",
                "Evening schedule", "Shift-based schedule"]
    baseline_modes = TRANSPORT_MODES

    citizens = []
    for i in range(1, N_CITIZENS + 1):
        occupation = rng.choice(occupations, p=occupation_probs)
        income_ranges = {
            "Student": (5000, 25000), "Teacher": (25000, 75000),
            "Office Worker": (25000, 110000), "Shopkeeper": (18000, 90000),
            "Healthcare Worker": (30000, 120000), "Driver": (18000, 65000),
            "Freelancer": (15000, 130000), "Unemployed": (0, 25000)
        }
        low, high = income_ranges[occupation]
        income = int(rng.integers(low, high + 1))
        distance = round(float(np.clip(rng.gamma(2.0, 1.25), 0.4, 12.0)), 2)
        daily_budget = int(max(50, rng.normal(150 if income > 40000 else 90, 35)))
        baseline = rng.choice(baseline_modes, p=[0.52, 0.17, 0.19, 0.12])
        citizens.append({
            "citizen_id": i,
            "name": f"Citizen_{i:03d}",
            "age": int(rng.integers(18, 66)),
            "occupation": occupation,
            "monthly_income": income,
            "personality": rng.choice(personalities),
            "family_status": rng.choice(family_statuses),
            "daily_routine": rng.choice(routines),
            "transport": baseline,
            "preferred_transport": baseline,
            "daily_budget": daily_budget,
            "commute_distance_km": distance,
            "commute_days_per_month": int(rng.choice([18, 20, 22, 24, 26])),
            "accessibility_need": bool(rng.choice([False, True], p=[0.92, 0.08])),
        })

    citizen_df = pd.DataFrame(citizens)
    scenarios = []
    for _, citizen in citizen_df.iterrows():
        for fare in FARE_SCENARIOS:
            row = citizen.to_dict()
            row["policy_bus_fare"] = fare
            row["transport_choice_after_policy"] = _choice_for_row(row, rng)
            scenarios.append(row)

    scenario_df = pd.DataFrame(scenarios)
    # Monthly expense is based on the simulated selected mode and a return commute.
    fare_per_trip = scenario_df["policy_bus_fare"].astype(float)
    distance = scenario_df["commute_distance_km"].astype(float)
    days = scenario_df["commute_days_per_month"].astype(float)
    mode = scenario_df["transport_choice_after_policy"]
    expense_per_day = np.select(
        [mode.eq("Bus"), mode.eq("Walking"), mode.eq("Rickshaw"), mode.eq("Carpool")],
        [fare_per_trip * 2, np.maximum(8, distance * 1.5),
         (55 + distance * 18) * 2, (fare_per_trip * 1.25) * 2],
        default=fare_per_trip * 2
    )
    noise = rng.normal(0, 35, size=len(scenario_df))
    scenario_df["estimated_monthly_transport_expense"] = np.maximum(
        0, np.round(expense_per_day * days + noise, 2)
    )

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    citizen_df.to_csv(DATA_DIR / "citizens.csv", index=False)
    scenario_df.to_csv(DATA_DIR / "training_scenarios.csv", index=False)
    print(f"Generated {len(citizen_df)} citizens and {len(scenario_df)} policy scenarios.")
    print(f"Saved to: {DATA_DIR}")

if __name__ == "__main__":
    generate_dataset()
