"""Central configuration for The Policy City backend (Member 4).

Every tunable value lives here so the whole team can see and change it in one
place.  Each value can be overridden with an environment variable (prefix
``POLICY_CITY_``) without touching the code.  Invalid values stop the server at
start-up with a clear message instead of failing later.

IMPORTANT - assumptions
-----------------------
docs/project_proposal.md does not define the numbers in the "Transport model"
and "CSP gate" sections below (rickshaw fare, fare range, maximum increase,
fairness thresholds, minimum sample size).  They are *configurable
experimental assumptions* chosen by Member 4, NOT real-world standards.  The
team must confirm or change them before the final experiments.
"""
from __future__ import annotations

import math
import os
from pathlib import Path


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = float(raw)
    except ValueError as exc:
        raise ValueError(f"Environment variable {name} must be a number, got {raw!r}") from exc
    if not math.isfinite(value):
        raise ValueError(f"Environment variable {name} must be a finite number, got {raw!r}")
    return value


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ValueError(f"Environment variable {name} must be an integer, got {raw!r}") from exc


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


# --------------------------------------------------------------------------- #
# Paths (project root = folder that contains backend/, frontend/, dataset/ ...)
# --------------------------------------------------------------------------- #
PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent
DATASET_PATH: Path = Path(
    os.getenv("POLICY_CITY_DATASET", str(PROJECT_ROOT / "dataset" / "citizens.csv"))
)
MODELS_DIR: Path = PROJECT_ROOT / "models"
# Model files Member 1 must save (names from the team plan).  The ML engine is
# only used when all of them exist.
REQUIRED_MODEL_FILES: tuple[str, ...] = ("clustering.pkl", "classifier.pkl", "regressor.pkl")
WORKSPACE_DIR: Path = PROJECT_ROOT / "workspace"
RESULTS_DIR: Path = Path(os.getenv("POLICY_CITY_RESULTS", str(PROJECT_ROOT / "results")))

# Result files in results/
BASELINE_RESULTS_FILE = "baseline_results.json"    # written by Member 2
IMPROVED_RESULTS_FILE = "improved_results.json"    # written by Member 2
CSP_ON_RESULTS_FILE = "csp_on_results.json"        # written by Member 4
CSP_OFF_RESULTS_FILE = "csp_off_results.json"      # written by Member 4
CSP_COMPARISON_FILE = "csp_comparison.json"        # written by Member 4
# comparison.json is reserved for the team's final report; the backend never writes it.

# --------------------------------------------------------------------------- #
# API / server
# --------------------------------------------------------------------------- #
API_TITLE = "The Policy City API"
API_VERSION = "1.2.0"
CORS_ORIGINS: list[str] = [
    origin.strip()
    for origin in os.getenv(
        "POLICY_CITY_CORS",
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000,http://127.0.0.1:3000",
    ).split(",")
    if origin.strip()
]

# --------------------------------------------------------------------------- #
# Transport model (all money values are in PKR)
# --------------------------------------------------------------------------- #
# City bus fare that the dataset's observed `transport` column was recorded at.
BASELINE_BUS_FARE: float = _env_float("POLICY_CITY_BASELINE_FARE", 50.0)
# FARE CONVENTION (locked): fares are ONE-WAY.  Daily cost = fare x TRIPS_PER_DAY, so
# Rs. 50 one-way = Rs. 100/day and Rs. 80 one-way = Rs. 160/day.  The dataset's
# daily_budget is the citizen's TOTAL daily transport budget in PKR.
# A commuter makes this many one-way trips per day (home->work and back).
TRIPS_PER_DAY: int = _env_int("POLICY_CITY_TRIPS_PER_DAY", 2)
# Fixed rickshaw fare per ONE-WAY trip (experimental assumption); daily rickshaw cost = fare x TRIPS_PER_DAY.
RICKSHAW_FARE_PER_TRIP: float = _env_float("POLICY_CITY_RICKSHAW_FARE", 120.0)

# --------------------------------------------------------------------------- #
# CSP gate (safety + fairness constraints) - experimental assumptions
# --------------------------------------------------------------------------- #
# In normal operation the gate is ALWAYS on.  It can only be bypassed per request
# when ALLOW_CSP_BYPASS is set, and the experiment endpoint (which runs the same
# policy with the gate ON and OFF on separate copies) never needs that flag.
CSP_ENABLED_DEFAULT: bool = True
ALLOW_CSP_BYPASS: bool = _env_bool("POLICY_CITY_ALLOW_CSP_BYPASS", False)

# A1 - allowed range of the bus fare
MIN_BUS_FARE: float = _env_float("POLICY_CITY_MIN_FARE", 10.0)
MAX_BUS_FARE: float = _env_float("POLICY_CITY_MAX_FARE", 300.0)
# A2 - a single policy may raise the fare by at most this ratio (1.0 = +100 %)
MAX_FARE_INCREASE_RATIO: float = _env_float("POLICY_CITY_MAX_INCREASE_RATIO", 1.0)
# F1/F2 - fairness, measured as bus-user RETENTION relative to the dataset baseline:
#   retention = (baseline bus users still on the bus) / (baseline bus users)
# Low-income = monthly_income <= this percentile of all citizens; "other income" = everyone else.
LOW_INCOME_PERCENTILE: float = _env_float("POLICY_CITY_LOW_INCOME_PCT", 25.0)
# Kept for backward compatibility; the comparison group is now "all other citizens".
HIGH_INCOME_PERCENTILE: float = _env_float("POLICY_CITY_HIGH_INCOME_PCT", 75.0)
# F1: low-income retention must be at least 1 - MAX_LOW_INCOME_DISPLACEMENT (default 50 %)
MAX_LOW_INCOME_DISPLACEMENT: float = _env_float("POLICY_CITY_MAX_LOW_DISPLACEMENT", 0.5)
# F2: other-income retention minus low-income retention must not exceed this (0.4 = 40 points)
MAX_DISPLACEMENT_GAP: float = _env_float("POLICY_CITY_MAX_DISPLACEMENT_GAP", 0.4)
# F0: each group needs at least this many baseline bus users, otherwise there is
# not enough evidence to certify the policy as fair.
MIN_GROUP_BUS_USERS: int = _env_int("POLICY_CITY_MIN_GROUP_BUS_USERS", 3)


def validate_config() -> None:
    """Fail fast on impossible settings."""
    problems: list[str] = []
    if BASELINE_BUS_FARE < 0:
        problems.append("POLICY_CITY_BASELINE_FARE must be >= 0")
    if TRIPS_PER_DAY < 1:
        problems.append("POLICY_CITY_TRIPS_PER_DAY must be >= 1")
    if RICKSHAW_FARE_PER_TRIP < 0:
        problems.append("POLICY_CITY_RICKSHAW_FARE must be >= 0")
    if not 0 <= MIN_BUS_FARE <= MAX_BUS_FARE:
        problems.append("POLICY_CITY_MIN_FARE must be >= 0 and <= POLICY_CITY_MAX_FARE")
    if MAX_FARE_INCREASE_RATIO < 0:
        problems.append("POLICY_CITY_MAX_INCREASE_RATIO must be >= 0")
    if not 0 < LOW_INCOME_PERCENTILE < 100:
        problems.append("POLICY_CITY_LOW_INCOME_PCT must be between 0 and 100 (exclusive)")
    if not 0 <= MAX_LOW_INCOME_DISPLACEMENT <= 1:
        problems.append("POLICY_CITY_MAX_LOW_DISPLACEMENT must be between 0 and 1")
    if not 0 <= MAX_DISPLACEMENT_GAP <= 1:
        problems.append("POLICY_CITY_MAX_DISPLACEMENT_GAP must be between 0 and 1")
    if MIN_GROUP_BUS_USERS < 1:
        problems.append("POLICY_CITY_MIN_GROUP_BUS_USERS must be >= 1")
    if problems:
        raise ValueError("Invalid configuration: " + "; ".join(problems))


validate_config()
