"""Policy Target-Society Classification for The Policy City.

Ensures targeted policies (e.g. School Timing -> Students Only, Rickshaw Fare Cap
-> Rickshaw Commuters & Drivers, Accessible Bus Support -> Accessibility-Need
Citizens) only affect their intended segment of society, while citywide policies
(e.g. Public Bus Fare, Free Public Transport, Fuel Tax Surcharge, Electricity
Peak Tariff) directly affect all 200 citizens across society.
"""

from __future__ import annotations

from typing import Any, Mapping


POLICY_TARGET_LABELS: dict[str, str] = {
    "all_society": "All Society (Everyone)",
    "students_only": "Students Only",
    "teachers_only": "Teachers Only",
    "healthcare_only": "Healthcare Workers",
    "evening_shift": "Evening & Shift Commuters",
    "accessibility_only": "Accessibility-Need Citizens",
    "rickshaw_drivers": "Rickshaw Commuters & Drivers",
    "shopkeepers_market": "Shopkeepers & Local Businesses",
    "office_workers": "Office Workers",
    "freelancers": "Freelancers & Remote Workers",
    "low_income_only": "Low-Income & Unemployed",
    "walkers_eco": "Walkers & Short-Distance Commuters",
    "road_commuters": "Road & Vehicle Commuters",
}


def _to_bool(val: Any) -> bool:
    if isinstance(val, bool):
        return val
    return str(val).strip().lower() in ("true", "1", "yes")


def classify_policy_target(
    policy_name: str,
    category: str = "Other",
    description: str = "",
) -> dict[str, str]:
    """Return {'scope': <scope_key>, 'label': <human_label>} for any policy."""
    name = (policy_name or "").strip().lower()
    cat = (category or "Other").strip().lower()
    desc = (description or "").strip().lower()
    full = f"{name} {desc}"

    # 1. Explicit citywide / public-bus policies (unless narrowed by a demographic word in name)
    if name in ("bus_fare", "public bus fare", "free public transport", "fuel tax surcharge", "electricity peak tariff"):
        return {"scope": "all_society", "label": POLICY_TARGET_LABELS["all_society"]}

    # 2. Specific demographic / occupation / mode cohorts (check policy name first, then description)
    # Teachers specifically (not general school timing / students)
    if any(k in name for k in ("teacher", "faculty", "educator", "professor")) and not any(
        k in name for k in ("student", "school timing", "tuition", "scholarship")
    ):
        return {"scope": "teachers_only", "label": POLICY_TARGET_LABELS["teachers_only"]}

    # Students only (School timing, student subsidy, tuition, exam, campus, Education category)
    if any(
        k in name
        for k in ("student", "school", "college", "university", "campus", "tuition", "exam", "scholarship", "homework")
    ) or cat == "education":
        return {"scope": "students_only", "label": POLICY_TARGET_LABELS["students_only"]}

    # Accessibility-need citizens
    if any(k in full for k in ("accessible", "accessibility", "wheelchair", "disability", "disabled", "ramp")):
        return {"scope": "accessibility_only", "label": POLICY_TARGET_LABELS["accessibility_only"]}

    # Healthcare workers specifically
    if any(k in name for k in ("doctor", "nurse", "hospital", "healthcare", "medical", "clinic")):
        return {"scope": "healthcare_only", "label": POLICY_TARGET_LABELS["healthcare_only"]}

    # Evening / night / shift safety & street lighting
    if any(k in name for k in ("evening", "night", "street light", "lighting", "shift", "curfew")):
        return {"scope": "evening_shift", "label": POLICY_TARGET_LABELS["evening_shift"]}

    # Rickshaw commuters & drivers
    if any(k in name for k in ("rickshaw", "driver", "taxi", "auto-rickshaw", "cab")):
        return {"scope": "rickshaw_drivers", "label": POLICY_TARGET_LABELS["rickshaw_drivers"]}

    # Low-income & unemployed welfare / stipends
    if any(k in full for k in ("low-income", "low income", "unemployed", "stipend", "welfare", "poverty", "ration")):
        return {"scope": "low_income_only", "label": POLICY_TARGET_LABELS["low_income_only"]}

    # Shopkeepers & commercial markets
    if any(k in name for k in ("shop", "market", "vendor", "bazaar", "retail", "store", "business")):
        return {"scope": "shopkeepers_market", "label": POLICY_TARGET_LABELS["shopkeepers_market"]}

    # Office workers
    if any(k in name for k in ("office", "corporate", "workplace")):
        return {"scope": "office_workers", "label": POLICY_TARGET_LABELS["office_workers"]}

    # Freelancers / remote workers
    if any(k in name for k in ("freelanc", "remote", "internet", "broadband", "coworking")):
        return {"scope": "freelancers", "label": POLICY_TARGET_LABELS["freelancers"]}

    # Walkers & short-distance pedestrian / green lanes
    if any(k in name for k in ("walking", "pedestrian", "footpath", "sidewalk", "bike", "cycling", "green lane")):
        return {"scope": "walkers_eco", "label": POLICY_TARGET_LABELS["walkers_eco"]}

    # Road / vehicle congestion & pollution fees (non-walkers)
    if any(k in name for k in ("congestion", "pollution", "parking", "toll", "car tax", "highway", "vehicle")):
        return {"scope": "road_commuters", "label": POLICY_TARGET_LABELS["road_commuters"]}

    # Safety category fallback -> evening & accessibility commuters
    if cat == "safety":
        return {"scope": "evening_shift", "label": POLICY_TARGET_LABELS["evening_shift"]}

    # Environment category fallback -> walkers & eco commuters
    if cat == "environment":
        return {"scope": "walkers_eco", "label": POLICY_TARGET_LABELS["walkers_eco"]}

    # Default: citywide policy affecting all society (bus fare, fuel, electricity, general tax, etc.)
    return {"scope": "all_society", "label": POLICY_TARGET_LABELS["all_society"]}


def is_citizen_targeted(citizen: Mapping[str, Any], target_scope: str) -> bool:
    """Return True if this citizen belongs to the policy's affected target society."""
    scope = (target_scope or "all_society").strip().lower()
    if scope == "all_society":
        return True

    occ = str(citizen.get("occupation", "")).strip().lower()
    transport = str(citizen.get("transport", citizen.get("baseline_transport", ""))).strip().lower()
    routine = str(citizen.get("daily_routine", "")).strip().lower()
    personality = str(citizen.get("personality", "")).strip().lower()
    income = float(citizen.get("monthly_income", 25000.0))
    dist_raw = citizen.get("commute_distance_km")
    dist = float(dist_raw) if dist_raw is not None and str(dist_raw).strip() != "" else 2.5
    acc_need = _to_bool(citizen.get("accessibility_need", False))

    if scope == "students_only":
        return occ == "student"
    if scope == "teachers_only":
        return occ == "teacher"
    if scope == "healthcare_only":
        return occ == "healthcare worker"
    if scope == "evening_shift":
        return occ == "healthcare worker" or "evening" in routine or "shift" in routine or "night" in routine
    if scope == "accessibility_only":
        return acc_need
    if scope == "rickshaw_drivers":
        return transport == "rickshaw" or occ == "driver"
    if scope == "shopkeepers_market":
        return occ == "shopkeeper"
    if scope == "office_workers":
        return occ == "office worker"
    if scope == "freelancers":
        return occ == "freelancer"
    if scope == "low_income_only":
        return income <= 25000.0 or occ == "unemployed"
    if scope == "walkers_eco":
        return transport == "walking" or dist <= 2.2 or "environment" in personality
    if scope == "road_commuters":
        return transport != "walking"

    return True
