
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "dataset"

citizens_path = DATA_DIR / "citizens.csv"
scenarios_path = DATA_DIR / "training_scenarios.csv"

print("\n========== DATASET AUDIT ==========\n")

# Check whether files exist
for path in [citizens_path, scenarios_path]:
    if not path.exists():
        print(f"ERROR: File not found: {path}")
        raise SystemExit

citizens = pd.read_csv(citizens_path)
scenarios = pd.read_csv(scenarios_path)

# 1. Basic information
print("1. BASIC INFORMATION")
print("Citizens shape:", citizens.shape)
print("Scenarios shape:", scenarios.shape)

# 2. Missing values
print("\n2. MISSING VALUES")
print("Citizens:\n", citizens.isnull().sum())
print("\nScenarios:\n", scenarios.isnull().sum())

# 3. Duplicate records
print("\n3. DUPLICATES")
print("Duplicate citizen rows:", citizens.duplicated().sum())
print("Duplicate citizen IDs:", citizens["citizen_id"].duplicated().sum())
print("Duplicate scenario rows:", scenarios.duplicated().sum())

# 4. Required columns
citizen_columns = [
    "citizen_id", "name", "age", "occupation",
    "monthly_income", "personality", "family_status",
    "daily_routine", "transport", "preferred_transport",
    "daily_budget", "commute_distance_km",
    "commute_days_per_month", "accessibility_need"
]

scenario_columns = [
    "citizen_id", "policy_bus_fare",
    "transport_choice_after_policy",
    "estimated_monthly_transport_expense"
]

print("\n4. REQUIRED COLUMNS")
print("Missing citizen columns:",
      set(citizen_columns) - set(citizens.columns))
print("Missing scenario columns:",
      set(scenario_columns) - set(scenarios.columns))

# Stop if required columns are missing
if not set(citizen_columns).issubset(citizens.columns):
    raise SystemExit("Citizen CSV has missing required columns.")

if not set(scenario_columns).issubset(scenarios.columns):
    raise SystemExit("Scenario CSV has missing required columns.")

# 5. Valid ranges
print("\n5. VALUE RANGE CHECKS")

print("Invalid ages:",
      (~citizens["age"].between(18, 65)).sum())

print("Negative income:",
      (citizens["monthly_income"] < 0).sum())

print("Invalid daily budget:",
      (citizens["daily_budget"] < 50).sum())

print("Invalid commute distance:",
      (~citizens["commute_distance_km"].between(0.4, 12)).sum())

print("Invalid commute days:",
      (~citizens["commute_days_per_month"].isin(
          [18, 20, 22, 24, 26]
      )).sum())

# 6. Valid categories
print("\n6. CATEGORY CHECK")

valid_modes = {"Bus", "Walking", "Rickshaw", "Carpool"}

for column in [
    "transport",
    "preferred_transport"
]:
    invalid = set(citizens[column].dropna().unique()) - valid_modes
    print(f"Invalid values in {column}:", invalid)

invalid_scenario_modes = (
    set(scenarios["transport_choice_after_policy"].dropna().unique())
    - valid_modes
)

print("Invalid scenario transport choices:", invalid_scenario_modes)

# 7. Occupation-income consistency
income_ranges = {
    "Student": (5000, 25000),
    "Teacher": (25000, 75000),
    "Office Worker": (25000, 110000),
    "Shopkeeper": (18000, 90000),
    "Healthcare Worker": (30000, 120000),
    "Driver": (18000, 65000),
    "Freelancer": (15000, 130000),
    "Unemployed": (0, 25000)
}

invalid_income_profiles = []

for _, row in citizens.iterrows():
    occupation = row["occupation"]
    income = row["monthly_income"]

    if occupation not in income_ranges:
        invalid_income_profiles.append(row["citizen_id"])
        continue

    low, high = income_ranges[occupation]

    if not low <= income <= high:
        invalid_income_profiles.append(row["citizen_id"])

print("\n7. OCCUPATION-INCOME MISMATCHES:",
      len(invalid_income_profiles))

# 8. Accessibility data
print("\n8. ACCESSIBILITY VALUES")
print(citizens["accessibility_need"].value_counts(dropna=False))

# 9. Scenario checks
print("\n9. SCENARIO CHECKS")

expected_fares = {40, 50, 60, 70, 80, 90}

print("Scenario rows:", len(scenarios))
print("Fare values:", sorted(scenarios["policy_bus_fare"].unique()))
print("Unexpected fares:",
      set(scenarios["policy_bus_fare"].unique()) - expected_fares)

print("Negative monthly expenses:",
      (scenarios["estimated_monthly_transport_expense"] < 0).sum())

print("Citizens without scenarios:",
      len(set(citizens["citizen_id"]) -
          set(scenarios["citizen_id"])))

print("Unexpected scenario citizen IDs:",
      len(set(scenarios["citizen_id"]) -
          set(citizens["citizen_id"])))

print("\nScenario count per citizen:")
print(scenarios.groupby("citizen_id").size().value_counts().sort_index())

# 10. Transport distribution
print("\n10. CITIZEN TRANSPORT DISTRIBUTION")
print(citizens["transport"].value_counts())

print("\nSCENARIO TRANSPORT DISTRIBUTION")
print(scenarios["transport_choice_after_policy"].value_counts())

# 11. Same transport and preferred transport
print("\n11. TRANSPORT PREFERENCE")
print(
    "Same current and preferred transport:",
    (citizens["transport"] == citizens["preferred_transport"]).sum()
)

print("\n========== AUDIT COMPLETED ==========")
