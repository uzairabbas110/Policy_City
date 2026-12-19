"""CSP safety and fairness gate (Member 4).

The gate checks a proposed policy and the citizen decisions it produces
against a fixed set of hard constraints:

    D1_valid_citizen_data        every citizen has a finite, non-negative
                                 daily_budget and monthly_income
    A1_fare_bounds               new fare inside [MIN_BUS_FARE, MAX_BUS_FARE]
    A2_max_fare_increase         one policy may raise the fare by at most
                                 MAX_FARE_INCREASE_RATIO (a rise from a free bus
                                 has no defined percentage and is refused)
    A3_affordability             a citizen whose daily transport expense RISES
                                 because of the policy must not end up above
                                 their daily_budget; an invalid expense
                                 (NaN, negative) is also a violation
    F0_insufficient_evidence     a group has too few baseline bus users to judge
                                 fairness -> the policy is NOT certified fair
    F1_low_income_retention      low-income baseline bus users who still use the
                                 bus must be at least 1 - MAX_LOW_INCOME_DISPLACEMENT
    F2_retention_gap             other-income retention minus low-income
                                 retention must not exceed MAX_DISPLACEMENT_GAP

With the gate ON the simulation repairs A3 violations (and rejects the policy if
a repair is impossible) and rejects policies that break D1, A1, A2, F0, F1 or F2.
With the gate OFF (experiments only) the same checks run but are only counted.
The rules themselves are identical in both modes.

All thresholds are experimental assumptions - see backend/config.py.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, Optional, Sequence

from backend import config
from backend.schemas import Citizen, ConstraintViolation
from backend.transport import BUS, EPS, RICKSHAW, WALKING, daily_cost

MAX_IDS_IN_REPORT = 50

# cost_fn(citizen, mode, bus_fare) -> daily expense in PKR, or None if the mode is not modelled
CostFn = Callable[[Citizen, str, float], Optional[float]]


def default_cost_fn(_citizen: Citizen, mode: str, bus_fare: float) -> Optional[float]:
    """Fare-based expense (used by the rule-based fallback and in unit tests)."""
    return daily_cost(mode, bus_fare)


@dataclass
class Violation:
    constraint: str
    scope: str            # "policy" | "citizen" | "group"
    message: str
    count: int = 1
    citizen_ids: list[int] = field(default_factory=list)
    kind: str = "violation"   # "violation" | "insufficient_evidence" (a rule that could not be judged)

    def to_schema(self) -> ConstraintViolation:
        return ConstraintViolation(
            constraint=self.constraint,
            scope=self.scope,  # type: ignore[arg-type]
            message=self.message,
            count=self.count,
            citizen_ids=self.citizen_ids[:MAX_IDS_IN_REPORT],
            kind=self.kind,  # type: ignore[arg-type]
        )


# Rules the project documents do NOT define.  They are deliberately not implemented and are
# reported by /api/health so nobody believes they are enforced.
PENDING_TEAM_DECISIONS: list[dict[str, Any]] = [
    {
        "id": "ACCESSIBILITY", "status": "team_decision_required", "implemented": False,
        "reason": "No accessibility definition or threshold exists in the project documents "
                  "(e.g. maximum walking distance, minimum service coverage). No accessibility "
                  "constraint is enforced until the team defines one.",
    },
    {
        "id": "RIDESHARE_CAR_COSTS", "status": "team_decision_required", "implemented": False,
        "reason": "RideShare and Car have no agreed price or decision rule, so they stay in the "
                  "'Other' category: never moved by the engines and never judged by A3.",
    },
    {
        "id": "F2_COMPARISON_GROUP", "status": "team_confirmation_requested", "implemented": True,
        "reason": "F2 compares low-income retention with ALL other citizens, not only the top "
                  "income quartile. Confirm this is the intended comparison group.",
    },
]


def percentile(values: Sequence[float], pct: float) -> float:
    """Linear-interpolation percentile (same method as numpy's default)."""
    xs = sorted(values)
    if not xs:
        raise ValueError("percentile of an empty sequence")
    k = (len(xs) - 1) * pct / 100.0
    lower = math.floor(k)
    upper = min(lower + 1, len(xs) - 1)
    return xs[lower] + (xs[upper] - xs[lower]) * (k - lower)


def _valid_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value >= 0


class CSPGate:
    """Stateless checker; thresholds are read from ``backend.config`` on creation."""

    def __init__(self) -> None:
        self.min_fare = config.MIN_BUS_FARE
        self.max_fare = config.MAX_BUS_FARE
        self.max_increase_ratio = config.MAX_FARE_INCREASE_RATIO
        self.low_pct = config.LOW_INCOME_PERCENTILE
        self.min_low_retention = 1.0 - config.MAX_LOW_INCOME_DISPLACEMENT
        self.max_gap = config.MAX_DISPLACEMENT_GAP
        self.min_group_bus_users = config.MIN_GROUP_BUS_USERS

    # ------------------------------------------------------------------ #
    def describe(self) -> list[dict[str, Any]]:
        """Human-readable list of constraints (shown by /api/health)."""
        return [
            {"id": "D1_valid_citizen_data", "type": "citizen",
             "rule": "daily_budget and monthly_income must be finite numbers >= 0"},
            {"id": "A1_fare_bounds", "type": "policy",
             "rule": f"{self.min_fare:g} <= new_fare <= {self.max_fare:g}"},
            {"id": "A2_max_fare_increase", "type": "policy",
             "rule": f"fare increase <= {self.max_increase_ratio * 100:g}% per policy"},
            {"id": "A3_affordability", "type": "citizen",
             "rule": "citizens whose daily transport expense rises must stay within daily_budget"},
            {"id": "F0_insufficient_evidence", "type": "group",
             "rule": f"low-income and other-income groups each need >= {self.min_group_bus_users} "
                     f"baseline bus users, otherwise the policy is not certified fair"},
            {"id": "F1_low_income_retention", "type": "group",
             "rule": f"low-income (<= p{self.low_pct:g} of income) baseline bus users still on the bus "
                     f">= {self.min_low_retention * 100:g}%"},
            {"id": "F2_retention_gap", "type": "group",
             "rule": f"other-income retention minus low-income retention <= {self.max_gap * 100:g} "
                     f"percentage points"},
        ]

    # ------------------------------------------------------------------ #
    # Data level
    # ------------------------------------------------------------------ #
    def check_data(self, citizens: Sequence[Citizen]) -> list[Violation]:
        """Defensive check: invalid budgets/incomes must never pass the gate."""
        bad = [
            c.citizen_id for c in citizens
            if not _valid_number(c.daily_budget) or not _valid_number(c.monthly_income)
        ]
        if not bad:
            return []
        return [Violation(
            "D1_valid_citizen_data", "citizen",
            f"{len(bad)} citizen(s) have a missing, negative or non-finite daily_budget/monthly_income.",
            count=len(bad), citizen_ids=bad,
        )]

    # ------------------------------------------------------------------ #
    # Policy level
    # ------------------------------------------------------------------ #
    def check_policy(self, old_fare: float, new_fare: float) -> list[Violation]:
        violations: list[Violation] = []
        if not (math.isfinite(old_fare) and math.isfinite(new_fare)) or old_fare < 0 or new_fare < 0:
            return [Violation("A1_fare_bounds", "policy", "Fares must be finite numbers >= 0.")]
        if new_fare < self.min_fare - EPS or new_fare > self.max_fare + EPS:
            violations.append(Violation(
                "A1_fare_bounds", "policy",
                f"New fare {new_fare:g} is outside the allowed range "
                f"[{self.min_fare:g}, {self.max_fare:g}].",
            ))
        if old_fare > EPS:
            ratio = (new_fare - old_fare) / old_fare
            if ratio > self.max_increase_ratio + EPS:
                violations.append(Violation(
                    "A2_max_fare_increase", "policy",
                    f"Fare increase of {ratio * 100:.1f}% exceeds the maximum of "
                    f"{self.max_increase_ratio * 100:g}% per policy.",
                ))
        elif new_fare > EPS:
            violations.append(Violation(
                "A2_max_fare_increase", "policy",
                f"Raising a free bus (old fare {old_fare:g}) to {new_fare:g} is an unbounded "
                f"percentage increase and is not allowed.",
            ))
        return violations

    # ------------------------------------------------------------------ #
    # Citizen level
    # ------------------------------------------------------------------ #
    def check_affordability(
        self,
        citizens: Sequence[Citizen],
        before: Mapping[int, str],
        after: Mapping[int, str],
        old_fare: float,
        new_fare: float,
        cost_fn: CostFn = default_cost_fn,
    ) -> list[Violation]:
        over_budget: list[int] = []
        invalid: list[int] = []
        for c in citizens:
            cost_after = cost_fn(c, after[c.citizen_id], new_fare)
            if cost_after is None:
                continue                       # mode not modelled (e.g. Car): cannot be judged
            if not _valid_number(cost_after):
                invalid.append(c.citizen_id)   # NaN / inf / negative expense never passes
                continue
            cost_before = cost_fn(c, before[c.citizen_id], old_fare)
            rose = cost_before is None or not _valid_number(cost_before) or cost_after > cost_before + EPS
            if rose and cost_after > c.daily_budget + EPS:
                over_budget.append(c.citizen_id)
        violations: list[Violation] = []
        if over_budget:
            violations.append(Violation(
                "A3_affordability", "citizen",
                f"{len(over_budget)} citizen(s) would pay more than their daily transport budget "
                f"after the policy.",
                count=len(over_budget), citizen_ids=over_budget,
            ))
        if invalid:
            violations.append(Violation(
                "A3_affordability", "citizen",
                f"{len(invalid)} citizen(s) have an invalid (missing, negative or non-finite) "
                f"daily transport expense.",
                count=len(invalid), citizen_ids=invalid,
            ))
        return violations

    def repair(
        self,
        citizens: Sequence[Citizen],
        after: Mapping[int, str],
        new_fare: float,
        citizen_ids: Sequence[int],
        cost_fn: CostFn = default_cost_fn,
    ) -> tuple[dict[int, str], list[int]]:
        """Move each offending citizen to the most comfortable affordable mode.

        Order: Rickshaw, then Walking.  If neither is affordable the citizen is left
        unchanged, so the re-check reports the violation and the policy is rejected.
        """
        by_id = {c.citizen_id: c for c in citizens}
        fixed = dict(after)
        repaired: list[int] = []
        for cid in citizen_ids:
            citizen = by_id[cid]
            for candidate in (RICKSHAW, WALKING):
                if fixed[cid] == candidate:
                    continue
                cost = cost_fn(citizen, candidate, new_fare)
                if _valid_number(cost) and cost <= citizen.daily_budget + EPS:
                    fixed[cid] = candidate
                    repaired.append(cid)
                    break
        return fixed, repaired

    # ------------------------------------------------------------------ #
    # Group level (fairness)
    # ------------------------------------------------------------------ #
    def check_fairness(
        self,
        citizens: Sequence[Citizen],
        baseline: Mapping[int, str],
        before: Mapping[int, str],
        after: Mapping[int, str],
        old_fare: float,
        new_fare: float,
    ) -> tuple[list[Violation], dict[str, Any]]:
        """Judge bus-user retention relative to the DATASET baseline.

        ``before`` is the city state just before this policy, ``after`` the proposed
        state.  Fairness is *not applicable* when the fare did not rise and nobody
        was moved off the bus by this policy (e.g. a fare cut).
        """
        incomes = [c.monthly_income for c in citizens]
        low_threshold = percentile(incomes, self.low_pct)
        low_ids = {c.citizen_id for c in citizens if c.monthly_income <= low_threshold + EPS}
        other_ids = {c.citizen_id for c in citizens} - low_ids

        def stats(group: set[int]) -> dict[str, Any]:
            bus_users = [i for i in group if baseline[i] == BUS]
            lost = sorted(i for i in bus_users if after[i] != BUS)
            retained = len(bus_users) - len(lost)
            return {
                "size": len(group), "bus_users": len(bus_users), "lost": lost, "retained": retained,
                "rate": retained / len(bus_users) if bus_users else None,
                "evaluable": len(bus_users) >= self.min_group_bus_users,
            }

        low, other = stats(low_ids), stats(other_ids)
        gap = (other["rate"] - low["rate"]) if low["rate"] is not None and other["rate"] is not None else None

        def pct(rate: Optional[float]) -> Optional[float]:
            return None if rate is None else round(rate, 4)

        moved_off_bus_now = any(before[i] == BUS and after[i] != BUS for i in after)
        applicable = new_fare > old_fare + EPS or moved_off_bus_now

        violations: list[Violation] = []
        if not applicable:
            status = "not_applicable"
        elif not (low["evaluable"] and other["evaluable"]):
            status = "insufficient_evidence"
            violations.append(Violation(
                "F0_insufficient_evidence", "group",
                f"Not enough baseline bus users to judge fairness (low-income: {low['bus_users']}, "
                f"other-income: {other['bus_users']}; at least {self.min_group_bus_users} needed in "
                f"each group). The policy cannot be certified fair.",
                kind="insufficient_evidence",
            ))
        else:
            if low["rate"] < self.min_low_retention - EPS:
                violations.append(Violation(
                    "F1_low_income_retention", "group",
                    f"Only {low['rate'] * 100:.1f}% of low-income baseline bus users would stay on the "
                    f"bus (minimum {self.min_low_retention * 100:g}%).",
                    citizen_ids=low["lost"],
                ))
            if gap > self.max_gap + EPS:
                violations.append(Violation(
                    "F2_retention_gap", "group",
                    f"Other-income retention ({other['rate'] * 100:.1f}%) exceeds low-income retention "
                    f"({low['rate'] * 100:.1f}%) by {gap * 100:.1f} percentage points "
                    f"(limit {self.max_gap * 100:g}).",
                    citizen_ids=low["lost"],
                ))
            status = "unfair" if violations else "fair"

        insufficient_groups = [
            name for name, group in (("low_income", low), ("other_income", other)) if not group["evaluable"]
        ]
        metrics = {
            "status": status,
            "evidence_required": applicable,
            "evidence_sufficient": not insufficient_groups,
            "insufficient_groups": insufficient_groups,
            "low_income_evaluable": low["evaluable"],
            "other_income_evaluable": other["evaluable"],
            "low_income_threshold": round(low_threshold, 2),
            "low_income_group_size": low["size"],
            "low_income_bus_users": low["bus_users"],
            "low_income_retained": low["retained"],
            "low_income_retention_rate": pct(low["rate"]),
            "other_income_group_size": other["size"],
            "other_income_bus_users": other["bus_users"],
            "other_income_retained": other["retained"],
            "other_income_retention_rate": pct(other["rate"]),
            "retention_gap": pct(gap),
            "min_group_bus_users": self.min_group_bus_users,
        }
        return violations, metrics
