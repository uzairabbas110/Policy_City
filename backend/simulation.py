"""Policy simulation engine (Member 4).

Loads the citizens from dataset/citizens.csv, keeps the city state (current
transport mode of every citizen + current bus fare), applies bus-fare policies
through the decision engine (ML models when ready, rule engine otherwise) and
validates everything with the CSP gate.
"""
from __future__ import annotations

import csv
import json
import logging
import os
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Optional

from pydantic import ValidationError

from agents.policy_targeting import classify_policy_target, is_citizen_targeted
from backend import config, integrations
from backend.csp_gate import CSPGate, Violation
from backend.errors import (  # noqa: F401  (re-exported for callers and tests)
    CitizenNotFoundError,
    DatasetFormatError,
    DatasetUnavailableError,
    FareMismatchError,
    InvalidRequestError,
    ModelOutputError,
    SimulationError,
)
from backend.integrations import Decision, Engine
from backend.schemas import (
    OPTIONAL_CITIZEN_COLUMNS,
    REQUIRED_CITIZEN_COLUMNS,
    Citizen,
    CitizenChange,
    CitizenView,
    ConstraintViolation,
    CustomPolicyRequest,
    PolicyApplyResponse,
    PolicyRequest,
    SimulationResults,
)
from backend.transport import (
    BUS,
    EPS,
    OTHER,
    RICKSHAW,
    WALKING,
    daily_cost,
    distribution_key,
    normalize_mode,
)

logger = logging.getLogger(__name__)

FARE_TOLERANCE = 1e-6


# --------------------------------------------------------------------------- #
# Dataset loading
# --------------------------------------------------------------------------- #
def _coerce_extra(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    text = value.strip()
    if text == "":
        return None
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        return text


def load_citizens(path: Path) -> list[Citizen]:
    """Read and validate dataset/citizens.csv. Raises a SimulationError on any problem."""
    path = Path(path)
    if not path.is_file():
        raise DatasetUnavailableError(
            f"Dataset not found at {path}. Member 1 must create dataset/citizens.csv "
            f"with the columns: {', '.join(REQUIRED_CITIZEN_COLUMNS)}."
        )
    citizens: list[Citizen] = []
    errors: list[str] = []
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise DatasetFormatError(f"Dataset {path} is empty.")
        header = {name.strip().lower() for name in reader.fieldnames if name}
        missing = [col for col in REQUIRED_CITIZEN_COLUMNS if col not in header]
        if missing:
            raise DatasetFormatError(f"Dataset {path} is missing required column(s): {', '.join(missing)}.")
        for line_no, row in enumerate(reader, start=2):
            cleaned: dict[str, Any] = {}
            for key, value in row.items():
                if key is None:
                    continue
                name = key.strip().lower()
                cleaned[name] = value.strip() if isinstance(value, str) else value
            if all(v in ("", None) for v in cleaned.values()):
                continue
            for key in list(cleaned):
                # Required and optional columns are validated by the Citizen model itself
                # (so e.g. "yes" stays a string until the boolean validator reads it).
                if key not in REQUIRED_CITIZEN_COLUMNS and key not in OPTIONAL_CITIZEN_COLUMNS:
                    cleaned[key] = _coerce_extra(cleaned[key])
            try:
                citizens.append(Citizen(**cleaned))
            except ValidationError as exc:
                detail = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())
                errors.append(f"line {line_no}: {detail}")
    if errors:
        shown = "\n  ".join(errors[:10])
        more = f"\n  ... and {len(errors) - 10} more" if len(errors) > 10 else ""
        raise DatasetFormatError(f"Dataset {path} has invalid rows:\n  {shown}{more}")
    if not citizens:
        raise DatasetFormatError(f"Dataset {path} contains no citizens.")
    ids = [c.citizen_id for c in citizens]
    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    if duplicates:
        raise DatasetFormatError(f"Dataset {path} has duplicate citizen_id value(s): {duplicates[:10]}.")
    return citizens


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def distribution(modes: Iterable[str]) -> dict[str, int]:
    counts = {BUS: 0, WALKING: 0, RICKSHAW: 0, OTHER: 0}
    for mode in modes:
        counts[distribution_key(mode)] += 1
    return counts


def _round(value: Optional[float]) -> Optional[float]:
    return None if value is None else round(value, 2)


def _real(violations: Iterable[Violation]) -> list[Violation]:
    """Only actual rule violations (insufficient evidence is reported separately)."""
    return [v for v in violations if v.kind == "violation"]


def _count(violations: Iterable[Violation]) -> int:
    return sum(v.count for v in _real(violations))


def _evidence_gaps(violations: Iterable[Violation]) -> int:
    return sum(v.count for v in violations if v.kind == "insufficient_evidence")


# --------------------------------------------------------------------------- #
# Simulation
# --------------------------------------------------------------------------- #
class CitySimulation:
    def __init__(
        self,
        dataset_path: Path | str,
        baseline_fare: Optional[float] = None,
        engine: Optional[Engine] = None,
        citizens: Optional[list[Citizen]] = None,
    ) -> None:
        self._lock = threading.RLock()
        self.dataset_path = Path(dataset_path)
        self.baseline_fare = float(config.BASELINE_BUS_FARE if baseline_fare is None else baseline_fare)
        self._engine_override = engine
        self._citizens: list[Citizen] = []
        self._by_id: dict[int, Citizen] = {}
        self._baseline_modes: dict[int, str] = {}
        self._loaded = False
        self.dataset_error: Optional[str] = None
        self._reset_state()
        if citizens:
            self._set_citizens(citizens)

    # ---------------------------- loading ----------------------------- #
    def _set_citizens(self, citizens: list[Citizen]) -> None:
        self._citizens = list(citizens)
        self._by_id = {c.citizen_id: c for c in self._citizens}
        self._baseline_modes = {c.citizen_id: c.transport for c in self._citizens}
        self._loaded = True
        self.dataset_error = None
        self._reset_state()

    def load(self) -> None:
        with self._lock:
            try:
                citizens = load_citizens(self.dataset_path)
            except SimulationError as exc:
                self._loaded = False
                self.dataset_error = str(exc)
                raise
            self._set_citizens(citizens)
            logger.info("Loaded %d citizens from %s", len(citizens), self.dataset_path)

    def ensure_loaded(self) -> None:
        with self._lock:
            if not self._loaded:
                self.load()

    @property
    def loaded(self) -> bool:
        return self._loaded

    @property
    def total_citizens(self) -> int:
        return len(self._citizens)

    # ----------------------------- state ------------------------------ #
    def _reset_state(self) -> None:
        self._modes: dict[int, str] = {c.citizen_id: c.transport for c in self._citizens}
        self.current_fare: float = self.baseline_fare
        self.policies_applied = 0
        self._last_result: Optional[PolicyApplyResponse] = None
        self._last_changes: dict[int, CitizenChange] = {}

    def reset(self, reload: bool = False) -> None:
        with self._lock:
            if reload:
                self.load()
            else:
                self.ensure_loaded()
                self._reset_state()

    def fork(self, engine: Optional[Engine] = None) -> "CitySimulation":
        """Independent copy at baseline state (used by experiments)."""
        with self._lock:
            self.ensure_loaded()
            return CitySimulation(
                self.dataset_path, self.baseline_fare,
                engine or self._engine_override, list(self._citizens),
            )

    def engine(self) -> Engine:
        """Injected engine, else Member 1's ML engine if every check passes, else the rule-based fallback."""
        if self._engine_override is not None:
            return self._engine_override
        sample = self._citizens[0].model_dump() if self._citizens else None
        return integrations.select_engine(sample)

    # ---------------------------- citizens ---------------------------- #
    def get_citizen(self, citizen_id: int) -> Citizen:
        self.ensure_loaded()
        try:
            return self._by_id[citizen_id]
        except KeyError:
            raise CitizenNotFoundError(f"Citizen {citizen_id} does not exist.") from None

    def citizen_view(self, citizen_id: int) -> CitizenView:
        citizen = self.get_citizen(citizen_id)
        return self._view(citizen, self.engine())

    def _view(self, citizen: Citizen, engine: Engine) -> CitizenView:
        mode = self._modes[citizen.citizen_id]
        data = citizen.model_dump()
        data.update(
            transport=mode,
            baseline_transport=citizen.transport,
            daily_transport_cost=_round(engine.expense(citizen, mode, self.current_fare)),
        )
        return CitizenView(**data)

    def citizen_views(self, transport: Optional[str] = None) -> list[CitizenView]:
        try:
            wanted = normalize_mode(transport) if transport and transport.strip() else None
        except ValueError as exc:
            raise InvalidRequestError(str(exc)) from None
        with self._lock:
            self.ensure_loaded()
            engine = self.engine()
            if hasattr(engine, "_warm_expense_cache"):
                engine._warm_expense_cache(self._citizens, (self.current_fare,))
            views = [self._view(c, engine) for c in self._citizens]
        if wanted:
            views = [v for v in views if v.transport == wanted]
        return views

    def last_change(self, citizen_id: int) -> Optional[CitizenChange]:
        return self._last_changes.get(citizen_id)

    @property
    def last_policy(self) -> Optional[PolicyApplyResponse]:
        return self._last_result

    # ---------------------------- helpers ----------------------------- #
    def _average_cost(self, engine: Engine, modes: Mapping[int, str], fare: float) -> Optional[float]:
        if hasattr(engine, "_warm_expense_cache"):
            engine._warm_expense_cache(self._citizens, (fare,))
        costs = [engine.expense(c, modes[c.citizen_id], fare) for c in self._citizens]
        known = [x for x in costs if x is not None]
        return round(sum(known) / len(known), 2) if known else None

    # ----------------------------- policy ----------------------------- #
    def apply_policy(self, req: PolicyRequest, csp_enabled: Optional[bool] = None) -> PolicyApplyResponse:
        """Apply a bus-fare policy.

        ``csp_enabled`` (argument or ``req.csp_enabled``) can only be False for the
        experiment code path; the HTTP layer refuses it unless bypass is configured.
        """
        with self._lock:
            self.ensure_loaded()
            if csp_enabled is not None:
                enabled = csp_enabled
            elif req.csp_enabled is not None:
                enabled = req.csp_enabled
            else:
                enabled = config.CSP_ENABLED_DEFAULT

            if abs(req.old_fare - self.current_fare) > FARE_TOLERANCE:
                raise FareMismatchError(
                    f"old_fare {req.old_fare:g} does not match the city's current bus fare "
                    f"{self.current_fare:g}. Send old_fare={self.current_fare:g} or reset the simulation."
                )

            gate = CSPGate()
            before = dict(self._modes)
            engine = self.engine()
            cost_fn = engine.expense
            detected: list[Violation] = []

            # 1) data + policy level constraints (nothing is simulated if they fail with CSP ON)
            blocking = gate.check_data(self._citizens) + gate.check_policy(req.old_fare, req.new_fare)
            detected.extend(blocking)
            if enabled and blocking:
                return self._reject(req, enabled, engine, before, detected, proposed=None, fairness={})

            # 2) decisions (ML engine or rule-based fallback)
            decisions = engine.decide(self._citizens, before, req.old_fare, req.new_fare)
            after: dict[int, str] = {}
            sources: dict[int, str] = {}
            reasons: dict[int, str] = {}
            for c in self._citizens:
                decision: Optional[Decision] = decisions.get(c.citizen_id)
                if decision is None:
                    after[c.citizen_id] = before[c.citizen_id]
                    sources[c.citizen_id] = "unchanged"
                    reasons[c.citizen_id] = "Engine returned no decision."
                else:
                    try:
                        after[c.citizen_id] = normalize_mode(decision.mode)
                    except ValueError as exc:
                        raise ModelOutputError(
                            f"engine {engine.name} returned an unusable mode for citizen {c.citizen_id}: {exc}"
                        ) from None
                    sources[c.citizen_id] = decision.source
                    reasons[c.citizen_id] = decision.reason

            # 3) citizen-level affordability (expense vs daily budget)
            interventions = 0
            afford = gate.check_affordability(self._citizens, before, after, req.old_fare, req.new_fare, cost_fn)
            detected.extend(afford)
            remaining_afford: list[Violation] = afford
            if enabled and afford:
                offenders = sorted({cid for v in afford for cid in v.citizen_ids})
                after, repaired = gate.repair(self._citizens, after, req.new_fare, offenders, cost_fn)
                for cid in repaired:
                    sources[cid] = "csp_repair"
                    reasons[cid] = (
                        f"CSP gate: {reasons[cid]} The proposed mode exceeded the daily budget, "
                        f"so the citizen was moved to {after[cid]}."
                    )
                interventions += len(repaired)
                remaining_afford = gate.check_affordability(
                    self._citizens, before, after, req.old_fare, req.new_fare, cost_fn
                )
                if remaining_afford:  # a violation that cannot be repaired blocks the policy
                    detected.extend(remaining_afford)
                    return self._reject(
                        req, enabled, engine, before, detected,
                        proposed=distribution(after.values()), fairness={},
                    )

            # 4) group-level fairness (retention relative to the dataset baseline)
            fair_violations, fairness = gate.check_fairness(
                self._citizens, self._baseline_modes, before, after, req.old_fare, req.new_fare
            )
            detected.extend(fair_violations)
            proposed = distribution(after.values())
            if enabled and fair_violations:
                return self._reject(req, enabled, engine, before, detected, proposed=proposed, fairness=fairness)

            # 5) commit
            remaining = blocking + remaining_afford + fair_violations
            remaining_count = _count(remaining)
            changes: list[CitizenChange] = []
            affected = 0
            for c in self._citizens:
                cid = c.citizen_id
                cost_before = cost_fn(c, before[cid], req.old_fare)
                cost_after = cost_fn(c, after[cid], req.new_fare)
                mode_changed = before[cid] != after[cid]
                cost_changed = (
                    cost_before is not None and cost_after is not None
                    and abs(cost_before - cost_after) > EPS
                )
                if mode_changed or cost_changed:
                    affected += 1
                if mode_changed:
                    changes.append(CitizenChange(
                        citizen_id=cid, name=c.name,
                        from_mode=before[cid], to_mode=after[cid],
                        daily_cost_before=_round(cost_before), daily_cost_after=_round(cost_after),
                        reason=reasons[cid],
                        source=sources[cid] if sources[cid] in ("rule", "ml", "csp_repair") else "rule",
                    ))
            avg_before = self._average_cost(engine, before, req.old_fare)
            avg_after = self._average_cost(engine, after, req.new_fare)
            self._modes = after
            self.current_fare = req.new_fare
            self.policies_applied += 1
            self._last_changes = {ch.citizen_id: ch for ch in changes}

            dist_after = distribution(after.values())
            fairness_meta = dict(fairness or {})
            fairness_meta.setdefault("target_scope", "all_society")
            fairness_meta.setdefault("target_label", "All Society (Everyone)")
            fairness_meta.setdefault("affected_citizen_ids", [c.citizen_id for c in self._citizens])
            fairness_meta.setdefault("targeted_count", len(self._citizens))
            response = PolicyApplyResponse(
                policy=req.policy_type,
                status="applied",
                message=(
                    f"Bus fare changed from {req.old_fare:g} to {req.new_fare:g} (All Society). "
                    f"{len(changes)} citizen(s) changed transport; {affected} citizen(s) affected."
                ),
                old_fare=req.old_fare, new_fare=req.new_fare, current_fare=self.current_fare,
                total_citizens=len(self._citizens),
                affected_citizens=affected, switched_citizens=len(changes),
                bus_users=dist_after[BUS], walking_users=dist_after[WALKING],
                rickshaw_users=dist_after[RICKSHAW], other_users=dist_after[OTHER],
                csp_enabled=enabled, csp_violations=remaining_count,
                csp_detected=_count(detected),
                csp_interventions=interventions,
                csp_insufficient_evidence=_evidence_gaps(detected),
                csp_details=[v.to_schema() for v in detected],
                engine=engine.name,
                transport_before=distribution(before.values()),
                transport_after=dist_after, proposed_transport=proposed,
                avg_daily_cost_before=avg_before, avg_daily_cost_after=avg_after,
                fairness=fairness_meta, citizen_changes=changes,
            )
            self._last_result = response
            return response

    def _reject(
        self,
        req: PolicyRequest,
        enabled: bool,
        engine: Engine,
        before: dict[int, str],
        detected: list[Violation],
        proposed: Optional[dict[str, int]],
        fairness: dict[str, Any],
    ) -> PolicyApplyResponse:
        """Build the response for a policy the CSP gate refused. City state is untouched."""
        dist = distribution(before.values())
        names = ", ".join(sorted({v.constraint for v in detected})) or "constraints"
        note = ""
        if _evidence_gaps(detected):
            note = (" Fairness could not be certified because there is not enough evidence; "
                    "this is not a fairness violation.")
        avg = self._average_cost(engine, before, self.current_fare)
        fairness_meta = dict(fairness or {})
        fairness_meta.setdefault("target_scope", "all_society")
        fairness_meta.setdefault("target_label", "All Society (Everyone)")
        fairness_meta.setdefault("affected_citizen_ids", [c.citizen_id for c in self._citizens])
        fairness_meta.setdefault("targeted_count", len(self._citizens))
        return PolicyApplyResponse(
            policy=req.policy_type,
            status="rejected",
            message=f"Policy blocked by the CSP gate ({names}).{note} The city was not changed.",
            old_fare=req.old_fare, new_fare=req.new_fare, current_fare=self.current_fare,
            total_citizens=len(self._citizens),
            affected_citizens=0, switched_citizens=0,
            bus_users=dist[BUS], walking_users=dist[WALKING],
            rickshaw_users=dist[RICKSHAW], other_users=dist[OTHER],
            csp_enabled=enabled, csp_violations=0,
            csp_detected=_count(detected),
            csp_interventions=1,
            csp_insufficient_evidence=_evidence_gaps(detected),
            csp_details=[v.to_schema() for v in detected],
            engine=engine.name,
            transport_before=dist, transport_after=dist, proposed_transport=proposed,
            avg_daily_cost_before=avg, avg_daily_cost_after=avg,
            fairness=fairness_meta, citizen_changes=[],
        )

    def apply_custom_policy(self, req: CustomPolicyRequest) -> PolicyApplyResponse:
        """Apply a user-created urban policy strictly to its target society segment."""
        with self._lock:
            self.ensure_loaded()
            engine = self.engine()
            if hasattr(engine, "_warm_expense_cache"):
                engine._warm_expense_cache(self._citizens, (self.current_fare,))

            before = dict(self._modes)
            after = dict(before)
            changes: list[CitizenChange] = []

            target_info = classify_policy_target(req.policy_name, req.category, req.description)
            target_scope = target_info["scope"]
            target_label = target_info["label"]

            text = f"{req.policy_name} {req.description}".lower()
            cost_words = (
                "fare", "price", "tax", "fee", "fine", "toll", "tariff",
                "charge", "cost", "surcharge", "hike", "bill", "fuel", "petrol",
                "timing", "hour", "workload", "rent", "electricity", "water",
            )
            benefit_words = (
                "free", "subsidy", "discount", "pass", "stipend", "scholarship",
                "bonus", "allowance", "green", "park", "tree", "lane", "walk",
                "safety", "light", "security", "shuttle", "support", "relief", "solar",
            )

            if req.direction == "lower_is_better":
                lower_is_better = True
            elif req.direction == "higher_is_better":
                lower_is_better = False
            elif any(w in text for w in cost_words) and not any(w in text for w in ("subsidy", "discount", "free", "stipend", "relief")):
                lower_is_better = True
            elif any(w in text for w in benefit_words) and not any(w in text for w in ("tax", "fine", "fee", "hike", "timing")):
                lower_is_better = False
            else:
                lower_is_better = req.category == "Transportation"

            delta = float(req.new_value) - float(req.old_value)
            if abs(delta) <= EPS:
                mood = "positive" if not lower_is_better else "neutral"
                intensity = 0.25 if req.new_value > 0 else 0.0
            else:
                is_favorable = (delta < 0) if lower_is_better else (delta > 0)
                mood = "positive" if is_favorable else "negative"
                denom = max(10.0, abs(req.old_value), abs(req.new_value))
                intensity = min(1.0, max(0.25, abs(delta) / denom))

            # Effective daily cost multiplier / relief for targeted citizens only
            is_schedule_policy = any(k in text for k in ("timing", "schedule", "hour", "lighting", "curfew"))
            cost_factor = (
                1.0
                if is_schedule_policy
                else (
                    max(0.45, 1.0 - 0.35 * intensity)
                    if mood == "positive"
                    else (1.0 + 0.40 * intensity if mood == "negative" else 1.0)
                )
            )
            is_free_transit = "free" in text and req.category == "Transportation"
            if is_free_transit and req.new_value > 0:
                mood = "positive"
                cost_factor = 0.35

            affected_ids: list[int] = []
            csp_violations = 0
            csp_interventions = 0
            csp_details: list[ConstraintViolation] = []
            over_budget_ids: list[int] = []
            citizen_costs_after: list[float] = []

            for c in self._citizens:
                cid = c.citizen_id
                cur = before[cid]
                dist = float(c.commute_distance_km) if c.commute_distance_km is not None else 2.5
                base_cost = engine.expense(c, cur, self.current_fare)
                if base_cost is None:
                    base_cost = 0.0

                citizen_dict = c.model_dump()
                citizen_dict["transport"] = cur
                targeted = is_citizen_targeted(citizen_dict, target_scope)

                if not targeted:
                    # Strictly unaffected: keep exact transport mode and daily cost untouched
                    after[cid] = cur
                    citizen_costs_after.append(base_cost)
                    continue

                affected_ids.append(cid)
                pers = c.personality.lower()
                new_mode = cur
                reason = f"Affected by {req.policy_name} ({target_label}: {req.old_value:g} -> {req.new_value:g})."
                source: str = "rule"

                if mood == "positive":
                    if target_scope == "walkers_eco" and cur in (RICKSHAW, BUS) and dist <= 2.4:
                        new_mode = WALKING
                        reason = f"{req.policy_name} made eco-friendly Walking more attractive ({dist:.1f} km)."
                    elif cur == WALKING and dist >= 1.1 and (
                        target_scope in ("all_society", "students_only", "accessibility_only", "evening_shift", "low_income_only")
                        or is_free_transit
                    ):
                        new_mode = BUS
                        reason = f"{req.policy_name} improved transit access for {target_label}, letting citizen upgrade from Walking to Bus."
                    elif cur == RICKSHAW and (
                        c.monthly_income <= 45000
                        or "budget" in pers
                        or is_free_transit
                        or target_scope in ("all_society", "students_only", "low_income_only")
                    ):
                        new_mode = BUS
                        reason = f"{req.policy_name} made Bus more attractive than Rickshaw for {target_label}."
                elif mood == "negative":
                    projected_cost = base_cost * cost_factor
                    if cur == BUS and not is_schedule_policy and (projected_cost > c.daily_budget + EPS or intensity >= 0.45):
                        if dist <= 3.5:
                            new_mode = WALKING
                            reason = f"{req.policy_name} raised daily commute burden (Rs. {projected_cost:.0f} > budget Rs. {c.daily_budget:.0f}); switched to Walking."
                            source = "csp_repair"
                            csp_interventions += 1
                        else:
                            over_budget_ids.append(cid)
                    elif cur == RICKSHAW and not is_schedule_policy and projected_cost > c.daily_budget + EPS:
                        new_mode = BUS if (daily_cost(BUS, self.current_fare) or 0.0) <= c.daily_budget else WALKING
                        reason = f"{req.policy_name} increased Rickshaw burden; shifted to {new_mode}."
                        source = "csp_repair"
                        csp_interventions += 1

                after[cid] = new_mode
                new_cost_raw = engine.expense(c, new_mode, self.current_fare)
                new_cost = (new_cost_raw if new_cost_raw is not None else 0.0) * (cost_factor if new_mode == cur else 1.0)
                if new_mode == WALKING:
                    new_cost = 0.0
                citizen_costs_after.append(new_cost)

                if new_mode != cur:
                    changes.append(
                        CitizenChange(
                            citizen_id=cid,
                            name=c.name,
                            from_mode=cur,
                            to_mode=new_mode,
                            daily_cost_before=_round(base_cost),
                            daily_cost_after=_round(new_cost),
                            reason=reason,
                            source="csp_repair" if source == "csp_repair" else "rule",
                        )
                    )

            affected = len(affected_ids)
            if over_budget_ids:
                csp_violations = len(over_budget_ids)
                csp_details.append(
                    ConstraintViolation(
                        constraint="A3_affordability",
                        scope="citizen",
                        message=(
                            f"{len(over_budget_ids)} citizen(s) in {target_label} exceeded daily_budget under "
                            f"'{req.policy_name}' ({req.old_value:g} -> {req.new_value:g})."
                        ),
                        count=len(over_budget_ids),
                        citizen_ids=over_budget_ids[:50],
                        kind="violation",
                    )
                )

            avg_before = self._average_cost(engine, before, self.current_fare)
            avg_after = _round(sum(citizen_costs_after) / len(citizen_costs_after)) if citizen_costs_after else avg_before

            self._modes = after
            self.policies_applied += 1
            self._last_changes = {ch.citizen_id: ch for ch in changes}

            dist_after = distribution(after.values())
            response = PolicyApplyResponse(
                policy=req.policy_name,
                status="applied",
                message=(
                    f"Policy '{req.policy_name}' ({req.category}) applied to {target_label} "
                    f"({req.old_value:g} -> {req.new_value:g}): {affected}/{len(self._citizens)} citizen(s) affected, "
                    f"{len(changes)} switched transport ({mood} reception)."
                ),
                old_fare=req.old_value,
                new_fare=req.new_value,
                current_fare=self.current_fare,
                total_citizens=len(self._citizens),
                affected_citizens=affected,
                switched_citizens=len(changes),
                bus_users=dist_after[BUS],
                walking_users=dist_after[WALKING],
                rickshaw_users=dist_after[RICKSHAW],
                other_users=dist_after[OTHER],
                csp_enabled=True,
                csp_violations=csp_violations,
                csp_detected=csp_violations + csp_interventions,
                csp_interventions=csp_interventions,
                csp_insufficient_evidence=0,
                csp_details=csp_details,
                engine=engine.name,
                transport_before=distribution(before.values()),
                transport_after=dist_after,
                proposed_transport=dist_after,
                avg_daily_cost_before=avg_before,
                avg_daily_cost_after=avg_after,
                fairness={
                    "custom_policy": True,
                    "policy_name": req.policy_name,
                    "category": req.category,
                    "description": req.description,
                    "sentiment": mood,
                    "lower_is_better": lower_is_better,
                    "target_scope": target_scope,
                    "target_label": target_label,
                    "affected_citizen_ids": affected_ids,
                    "targeted_count": affected,
                },
                citizen_changes=changes,
            )
            self._last_result = response
            return response

    # ------------------------ validation for Member 2 ------------------------ #
    def csp_validate(self, proposed_modes: Mapping[int, str], old_fare: float, new_fare: float) -> dict[str, Any]:
        """Check proposed citizen decisions against every CSP constraint WITHOUT changing the city.

        Passed to Member 2's improvement loop as ``context["csp_validate"]``.  Citizens
        missing from ``proposed_modes`` keep their current mode.  Returns
        {"passed": bool, "violations": [...], "fairness": {...}}.
        """
        with self._lock:
            self.ensure_loaded()
            engine = self.engine()
            gate = CSPGate()
            before = dict(self._modes)
            after = dict(before)
            for cid, mode in proposed_modes.items():
                if cid not in after:
                    raise ValueError(f"csp_validate: unknown citizen_id {cid}")
                after[cid] = normalize_mode(mode)
            violations = gate.check_data(self._citizens) + gate.check_policy(old_fare, new_fare)
            violations += gate.check_affordability(self._citizens, before, after, old_fare, new_fare, engine.expense)
            fair, fairness = gate.check_fairness(self._citizens, self._baseline_modes, before, after, old_fare, new_fare)
            violations += fair
            return {
                "passed": not violations,                       # fail-closed: insufficient evidence also fails
                "insufficient_evidence": bool(_evidence_gaps(violations)),
                "violations": [v.to_schema().model_dump() for v in violations],
                "fairness": fairness,
            }

    # ---------------------------- results ----------------------------- #
    def results(self) -> SimulationResults:
        with self._lock:
            self.ensure_loaded()
            engine = self.engine()
            current = distribution(self._modes.values())
            return SimulationResults(
                policy_applied=self.policies_applied > 0,
                policies_applied=self.policies_applied,
                baseline_fare=self.baseline_fare,
                current_fare=self.current_fare,
                total_citizens=len(self._citizens),
                bus_users=current[BUS], walking_users=current[WALKING],
                rickshaw_users=current[RICKSHAW], other_users=current[OTHER],
                transport_baseline=distribution(self._baseline_modes.values()),
                transport_current=current,
                avg_daily_cost_baseline=self._average_cost(engine, self._baseline_modes, self.baseline_fare),
                avg_daily_cost_current=self._average_cost(engine, self._modes, self.current_fare),
                engine=engine.name,
                last_policy=self._last_result,
            )


# --------------------------------------------------------------------------- #
# Experiments and result files
# --------------------------------------------------------------------------- #
def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, ensure_ascii=False)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def _read_json(path: Path) -> tuple[Optional[Any], Optional[str]]:
    if not path.is_file():
        return None, "missing"
    try:
        return json.loads(path.read_text(encoding="utf-8")), None
    except (OSError, json.JSONDecodeError):
        return None, "invalid"


def build_comparison(results_dir: Path) -> dict[str, Any]:
    """Collect the shared result files into one payload (read-only: nothing is written)."""
    files = {
        "baseline": config.BASELINE_RESULTS_FILE,
        "improved": config.IMPROVED_RESULTS_FILE,
        "csp_on": config.CSP_ON_RESULTS_FILE,
        "csp_off": config.CSP_OFF_RESULTS_FILE,
    }
    loaded: dict[str, Any] = {}
    available: dict[str, bool] = {}
    missing: list[str] = []
    invalid: list[str] = []
    for key, filename in files.items():
        data, problem = _read_json(Path(results_dir) / filename)
        loaded[key] = data
        available[key] = problem is None
        if problem == "missing":
            missing.append(filename)
        elif problem == "invalid":
            invalid.append(filename)
    summary, _ = _read_json(Path(results_dir) / config.CSP_COMPARISON_FILE)
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "agents": {"baseline": loaded["baseline"], "improved": loaded["improved"]},
        "csp": {"csp_on": loaded["csp_on"], "csp_off": loaded["csp_off"], "summary": summary},
        "available": available,
        "missing": missing,
        "invalid": invalid,
    }


def _differences(on: PolicyApplyResponse, off: PolicyApplyResponse) -> list[str]:
    """Plain-language list of what the CSP gate changed."""
    notes: list[str] = []
    if on.status != off.status:
        notes.append(f"CSP ON {on.status} the policy; CSP OFF {off.status} it.")
    if on.csp_violations != off.csp_violations:
        notes.append(
            f"Violations in the final city state: {on.csp_violations} with CSP ON vs {off.csp_violations} with CSP OFF."
        )
    for label, a, b in (
        ("bus users", on.bus_users, off.bus_users),
        ("walking users", on.walking_users, off.walking_users),
        ("rickshaw users", on.rickshaw_users, off.rickshaw_users),
    ):
        if a != b:
            notes.append(f"{label}: {a} (CSP ON) vs {b} (CSP OFF).")
    if on.csp_interventions:
        notes.append(f"The gate intervened {on.csp_interventions} time(s) with CSP ON.")
    return notes or ["CSP ON and CSP OFF produced identical outcomes for this policy."]


def run_csp_experiment(base: CitySimulation, req: PolicyRequest, results_dir: Path) -> dict[str, Any]:
    """Apply the same policy from the baseline state with the CSP gate ON and OFF.

    Both runs use separate copies of the city, the same citizens and the SAME
    engine object, so the only difference is the gate.  The live city and the
    server's CSP setting are never touched.  Only the three files this function
    owns are written (csp_on_results.json, csp_off_results.json, csp_comparison.json).
    """
    base.ensure_loaded()
    engine = base.engine()
    outcomes: dict[str, PolicyApplyResponse] = {}
    for label, enabled in (("csp_on", True), ("csp_off", False)):
        outcomes[label] = base.fork(engine).apply_policy(req, csp_enabled=enabled)

    results_dir = Path(results_dir)
    generated = datetime.now(timezone.utc).isoformat()
    file_for = {"csp_on": config.CSP_ON_RESULTS_FILE, "csp_off": config.CSP_OFF_RESULTS_FILE}
    saved: list[str] = []
    for label, response in outcomes.items():
        _write_json(results_dir / file_for[label], {
            "experiment": label, "csp_enabled": response.csp_enabled, "generated_at": generated,
            "result": response.model_dump(mode="json"),
        })
        saved.append(file_for[label])

    on, off = outcomes["csp_on"], outcomes["csp_off"]
    summary = {
        "generated_at": generated,
        "engine": engine.name,
        "policy": req.model_dump(mode="json", exclude={"csp_enabled"}),
        "policy_status": {"csp_on": on.status, "csp_off": off.status},
        "violations_in_final_state": {"csp_on": on.csp_violations, "csp_off": off.csp_violations},
        "violations_detected": {"csp_on": on.csp_detected, "csp_off": off.csp_detected},
        "insufficient_evidence": {"csp_on": on.csp_insufficient_evidence, "csp_off": off.csp_insufficient_evidence},
        "gate_interventions": {"csp_on": on.csp_interventions, "csp_off": off.csp_interventions},
        "switched_citizens": {"csp_on": on.switched_citizens, "csp_off": off.switched_citizens},
        "low_income_retention_rate": {
            "csp_on": (on.fairness or {}).get("low_income_retention_rate"),
            "csp_off": (off.fairness or {}).get("low_income_retention_rate"),
        },
        "differences": _differences(on, off),
    }
    _write_json(results_dir / config.CSP_COMPARISON_FILE, summary)
    saved.append(config.CSP_COMPARISON_FILE)
    return {"policy": req.policy_type, "csp_on": on, "csp_off": off, "summary": summary, "saved_files": saved}
