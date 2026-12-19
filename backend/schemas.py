"""Common data formats of The Policy City (Member 4 owns this file).

These pydantic models are the single source of truth for the citizen record,
the policy request and every API response.  Members 1, 2 and 3 must follow
these field names exactly.
"""
from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.transport import normalize_mode

# Columns every row of dataset/citizens.csv must have (extra columns are allowed).
REQUIRED_CITIZEN_COLUMNS: tuple[str, ...] = (
    "citizen_id",
    "name",
    "age",
    "occupation",
    "monthly_income",
    "personality",
    "transport",
    "daily_budget",
)

# Optional columns: may be absent from the CSV or blank in a row.  When a value IS
# supplied it is validated; an invalid value is an error, never silently dropped.
OPTIONAL_CITIZEN_COLUMNS: tuple[str, ...] = (
    "family_situation",
    "daily_routine",
    "commute_distance_km",
    "is_llm_agent",
)

_TRUE_TEXT = {"true", "yes", "1"}
_FALSE_TEXT = {"false", "no", "0"}


# --------------------------------------------------------------------------- #
# Citizen
# --------------------------------------------------------------------------- #
class Citizen(BaseModel):
    """One row of dataset/citizens.csv.

    ``daily_budget`` is the citizen's TOTAL daily transport budget in PKR (it is
    compared with fare x trips per day, never with the one-way fare).
    ``transport`` is one of the canonical labels (Bus, Walking, Rickshaw,
    RideShare, Car) at the baseline bus fare.

    The four optional fields are passed unchanged to Member 1's ML functions and
    Member 2's agent functions; the backend itself does not use them in any
    calculation.  Extra dataset columns are kept and passed through as well.
    """

    model_config = ConfigDict(extra="allow", str_strip_whitespace=True)

    citizen_id: int = Field(ge=0)
    name: str = Field(min_length=1)
    age: int = Field(ge=0, le=120)
    occupation: str = Field(min_length=1)
    # allow_inf_nan=False: "inf" / "nan" in the CSV must be rejected, not accepted as numbers
    monthly_income: float = Field(ge=0, allow_inf_nan=False)
    personality: str = Field(min_length=1)
    transport: str = Field(min_length=1)
    daily_budget: float = Field(ge=0, allow_inf_nan=False)
    # optional fields (None = not supplied)
    family_situation: Optional[str] = None
    daily_routine: Optional[str] = None
    commute_distance_km: Optional[float] = Field(default=None, ge=0, allow_inf_nan=False)
    is_llm_agent: Optional[bool] = None

    @field_validator("family_situation", "daily_routine", mode="before")
    @classmethod
    def _blank_text_is_none(cls, value: Any) -> Any:
        if isinstance(value, str) and value.strip() == "":
            return None
        return value

    @field_validator("commute_distance_km", mode="before")
    @classmethod
    def _distance(cls, value: Any) -> Any:
        if value is None or (isinstance(value, str) and value.strip() == ""):
            return None
        if isinstance(value, bool):
            raise ValueError("commute_distance_km must be a number, not true/false")
        if isinstance(value, str):
            try:
                return float(value.strip())
            except ValueError:
                raise ValueError(f"commute_distance_km {value!r} is not a number") from None
        return value

    @field_validator("is_llm_agent", mode="before")
    @classmethod
    def _boolean(cls, value: Any) -> Any:
        if value is None or isinstance(value, bool):
            return value
        if isinstance(value, str):
            text = value.strip().lower()
            if text == "":
                return None
            if text in _TRUE_TEXT:
                return True
            if text in _FALSE_TEXT:
                return False
        elif isinstance(value, int) and value in (0, 1):
            return bool(value)
        raise ValueError(
            f"is_llm_agent {value!r} is not a boolean; use true/false, yes/no or 1/0"
        )

    @field_validator("citizen_id", "age", mode="before")
    @classmethod
    def _int_like(cls, value: Any) -> Any:
        if isinstance(value, str):
            text = value.strip()
            try:
                number = float(text)
            except ValueError as exc:
                raise ValueError(f"{value!r} is not a whole number") from exc
            if not number.is_integer():
                raise ValueError(f"{value!r} is not a whole number")
            return int(number)
        return value

    @field_validator("transport")
    @classmethod
    def _normalize_transport(cls, value: str) -> str:
        return normalize_mode(value)


class CitizenView(Citizen):
    """A citizen as the frontend sees it: ``transport`` is the CURRENT mode."""

    baseline_transport: str
    # Daily transport expense (PKR) of the citizen's CURRENT mode at the CURRENT fare,
    # from the active engine (rule-based fare x trips, or Member 1's regressor).
    daily_transport_cost: Optional[float] = None


class CitizenChange(BaseModel):
    """A citizen whose transport mode changed because of a policy."""

    citizen_id: int
    name: str
    from_mode: str
    to_mode: str
    daily_cost_before: Optional[float] = None
    daily_cost_after: Optional[float] = None
    reason: str
    source: Literal["rule", "ml", "csp_repair"]


class CitizenProfile(CitizenView):
    """Response of GET /api/citizens/{id}."""

    cluster: Optional[int] = None
    last_change: Optional[CitizenChange] = None
    reaction: Optional[dict[str, Any]] = None
    reaction_error: Optional[str] = None


# --------------------------------------------------------------------------- #
# Policy
# --------------------------------------------------------------------------- #
class PolicyRequest(BaseModel):
    """Body of POST /api/policy/apply."""

    policy_type: Literal["bus_fare"] = "bus_fare"
    old_fare: float = Field(ge=0, le=100_000, allow_inf_nan=False)
    new_fare: float = Field(ge=0, le=100_000, allow_inf_nan=False)
    # None/true -> CSP gate ON.  false is refused with HTTP 403 unless the server
    # was started with POLICY_CITY_ALLOW_CSP_BYPASS=true (experiments only).
    csp_enabled: Optional[bool] = None


class CustomPolicyRequest(BaseModel):
    """Body of POST /api/policy/custom for user-created urban policies."""

    policy_name: str = Field(min_length=1, max_length=120)
    category: Literal["Transportation", "Environment", "Education", "Safety", "Other"] = "Other"
    description: str = Field(default="", max_length=1000)
    old_value: float = Field(ge=0, le=100_000, allow_inf_nan=False)
    new_value: float = Field(ge=0, le=100_000, allow_inf_nan=False)
    direction: Literal["auto", "lower_is_better", "higher_is_better"] = "auto"


class ConstraintViolation(BaseModel):
    constraint: str
    scope: Literal["policy", "citizen", "group"]
    message: str
    count: int
    citizen_ids: list[int] = Field(default_factory=list)
    # "violation": a rule was actually broken.  "insufficient_evidence": the rule could not
    # be judged (too few citizens) so the policy cannot be certified - this is NOT a violation.
    kind: Literal["violation", "insufficient_evidence"] = "violation"


class PolicyApplyResponse(BaseModel):
    """Result of applying (or being refused to apply) a policy."""

    policy: str
    status: Literal["applied", "rejected"]
    message: str
    old_fare: float
    new_fare: float
    current_fare: float
    total_citizens: int
    affected_citizens: int
    switched_citizens: int
    bus_users: int
    walking_users: int
    rickshaw_users: int
    other_users: int
    csp_enabled: bool
    csp_violations: int          # real violations that remain in the final city state
    csp_detected: int            # real violations the gate detected before enforcing it
    csp_interventions: int       # citizens repaired + policy blocks by the gate
    csp_insufficient_evidence: int = 0   # fairness checks that could not be judged (not violations)
    csp_details: list[ConstraintViolation] = Field(default_factory=list)
    engine: str                  # "rule_based_fallback" or "ml_models"
    transport_before: dict[str, int]
    transport_after: dict[str, int]
    proposed_transport: Optional[dict[str, int]] = None
    avg_daily_cost_before: Optional[float] = None
    avg_daily_cost_after: Optional[float] = None
    fairness: dict[str, Any] = Field(default_factory=dict)
    citizen_changes: list[CitizenChange] = Field(default_factory=list)


class SimulationResults(BaseModel):
    """Response of GET /api/simulation/results."""

    policy_applied: bool
    policies_applied: int
    baseline_fare: float
    current_fare: float
    total_citizens: int
    bus_users: int
    walking_users: int
    rickshaw_users: int
    other_users: int
    transport_baseline: dict[str, int]
    transport_current: dict[str, int]
    avg_daily_cost_baseline: Optional[float] = None
    avg_daily_cost_current: Optional[float] = None
    engine: str
    last_policy: Optional[PolicyApplyResponse] = None


# --------------------------------------------------------------------------- #
# Agent chat / improvement / experiments
# --------------------------------------------------------------------------- #
class ChatTurn(BaseModel):
    role: Literal["user", "citizen"]
    content: str


class ChatRequest(BaseModel):
    citizen_id: int = Field(ge=0)
    message: str = Field(min_length=1, max_length=2000)
    history: list[ChatTurn] = Field(default_factory=list)


class ChatResponse(BaseModel):
    citizen_id: int
    reply: str
    details: dict[str, Any] = Field(default_factory=dict)


class ImprovementRunResponse(BaseModel):
    status: Literal["completed"]
    result: dict[str, Any]


class CSPExperimentResponse(BaseModel):
    policy: str
    csp_on: PolicyApplyResponse
    csp_off: PolicyApplyResponse
    summary: dict[str, Any]
    saved_files: list[str]


class HealthResponse(BaseModel):
    status: Literal["ok"]
    version: str
    dataset_path: str
    dataset_loaded: bool
    dataset_error: Optional[str] = None
    total_citizens: int
    baseline_fare: float
    current_fare: float
    engine: str
    modules: dict[str, bool]
    module_details: dict[str, dict[str, Any]] = Field(default_factory=dict)
    csp_bypass_allowed: bool = False
    csp_default_enabled: bool
    csp_constraints: list[dict[str, Any]]
    csp_pending_decisions: list[dict[str, Any]] = Field(default_factory=list)
    transport_modes: dict[str, Any] = Field(default_factory=dict)
    fare_convention: dict[str, Any] = Field(default_factory=dict)
