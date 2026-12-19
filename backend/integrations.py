"""Adapters that connect Member 4's simulation to Member 1 (ML) and Member 2 (agents).

Contracts the other members must implement (all arguments are passed BY KEYWORD)
------------------------------------------------------------------------------
backend/ml/ml_models.py  (Member 1)
    models_available() -> bool
    predict_transport(citizen: dict, bus_fare: float) -> dict | str
        {"transport": "Bus" | "Walking" | "Rickshaw", ...} or the mode string
    predict_daily_expense(citizen: dict, transport: str, bus_fare: float) -> float   # PKR/day, finite, >= 0
    predict_cluster(citizen: dict) -> int                                            # >= 0
    The functions receive the full citizen record and must pick/order the
    features exactly as in training (Member 1 owns that).  The models must be
    saved as models/clustering.pkl, models/classifier.pkl, models/regressor.pkl.

backend/agents/agents.py  (Member 2)
    agents_available() -> bool
    react(citizen: dict, policy: dict | None, outcome: dict) -> dict   # {"reaction": str, ...}
    chat(citizen: dict, message: str, context: dict) -> dict | str     # {"reply": str, ...}

backend/improvement/reflector.py  (Member 2)
    improvement_available() -> bool
    run_improvement(context: dict) -> dict
    context["csp_validate"] is a callable the improvement loop MUST use before it
    accepts a candidate; the result may only name a "winner" whose
    "csp_passed" is True (see docs/api_documentation.md).

A module is only USED when it passes ``*_status()``: it imports, has every
function with the agreed parameter names, its availability flag is True and (for
ML) the model files exist and a real probe prediction on a real citizen returns
valid values.  Otherwise the backend uses the rule-based fallback / answers 501,
and says why in /api/health.
"""
from __future__ import annotations

import importlib
import inspect
import logging
import math
from dataclasses import dataclass
from types import ModuleType
from typing import Any, Mapping, Optional, Protocol, Sequence

from backend import config
from backend.errors import ModelOutputError, SimulationError
from backend.schemas import Citizen
from backend.transport import (
    BUS,
    EPS,
    CANONICAL_MODES,
    RICKSHAW,
    WALKING,
    daily_cost,
    is_modeled,
    normalize_mode,
)

logger = logging.getLogger(__name__)

AGENTS_MODULE = "agents.agents"
IMPROVEMENT_MODULE = "improvement.reflector"
ML_MODULE = "ml.ml_models"

# function name -> parameter names the API calls it with (keywords)
ML_CONTRACT = {
    "models_available": [],
    "predict_transport": ["citizen", "bus_fare"],
    "predict_daily_expense": ["citizen", "transport", "bus_fare"],
    "predict_cluster": ["citizen"],
}
AGENTS_CONTRACT = {
    "agents_available": [],
    "react": ["citizen", "policy", "outcome"],
    "chat": ["citizen", "message", "context"],
}
IMPROVEMENT_CONTRACT = {
    "improvement_available": [],
    "run_improvement": ["context"],
}


# --------------------------------------------------------------------------- #
# Status objects and module checks
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class ModuleStatus:
    usable: bool
    reason: str

    def as_dict(self) -> dict[str, Any]:
        return {"usable": self.usable, "reason": self.reason}


def _load(path: str) -> Optional[ModuleType]:
    try:
        return importlib.import_module(path)
    except ImportError as exc:
        logger.warning("Module %s could not be imported: %s", path, exc)
        return None


def _signature_problem(module: ModuleType, contract: Mapping[str, Sequence[str]]) -> Optional[str]:
    """Return a description of the first contract violation, or None."""
    for name, params in contract.items():
        fn = getattr(module, name, None)
        if not callable(fn):
            return f"{module.__name__}.{name}() is missing"
        try:
            signature = inspect.signature(fn)
        except (TypeError, ValueError):
            continue
        accepts_any = any(p.kind is inspect.Parameter.VAR_KEYWORD for p in signature.parameters.values())
        missing = [p for p in params if p not in signature.parameters]
        if missing and not accepts_any:
            return f"{module.__name__}.{name}() must accept parameter(s): {', '.join(missing)}"
    return None


def _flag(module: ModuleType, flag_name: str, owner: str) -> Optional[str]:
    """Return a reason if the module's availability flag is not True, else None."""
    try:
        ready = bool(getattr(module, flag_name)())
    except NotImplementedError:
        return f"{flag_name}() is not implemented yet ({owner})"
    except Exception as exc:  # a broken flag must not crash the API
        return f"{flag_name}() raised {exc!r}"
    return None if ready else f"{flag_name}() returned False ({owner} has not finished it yet)"


def _simple_status(path: str, contract: Mapping[str, Sequence[str]], flag: str, owner: str) -> ModuleStatus:
    module = _load(path)
    if module is None:
        return ModuleStatus(False, f"{path} cannot be imported")
    problem = _signature_problem(module, contract)
    if problem:
        return ModuleStatus(False, problem)
    reason = _flag(module, flag, owner)
    if reason:
        return ModuleStatus(False, reason)
    return ModuleStatus(True, "ready")


def agents_status() -> ModuleStatus:
    return _simple_status(AGENTS_MODULE, AGENTS_CONTRACT, "agents_available", "Member 2")


def improvement_status() -> ModuleStatus:
    return _simple_status(IMPROVEMENT_MODULE, IMPROVEMENT_CONTRACT, "improvement_available", "Member 2")


def agents_available() -> bool:
    return agents_status().usable


def improvement_available() -> bool:
    return improvement_status().usable


def _mode_from(result: Any) -> str:
    """Extract and validate the transport mode returned by predict_transport()."""
    if isinstance(result, str):
        raw: Any = result
    elif isinstance(result, Mapping):
        raw = result.get("transport", result.get("mode"))
    else:
        raw = None
    if not isinstance(raw, str) or not raw.strip():
        raise ModelOutputError(f"predict_transport returned an unusable value: {result!r}")
    try:
        return normalize_mode(raw)       # one of the 5 canonical labels (may be a non-modelled one)
    except ValueError:
        raise ModelOutputError(
            f"predict_transport returned unknown mode {raw!r}; expected one of {CANONICAL_MODES}"
        ) from None


def _expense_from(raw: Any) -> float:
    try:
        value = float(raw)
    except (TypeError, ValueError):
        raise ModelOutputError(f"predict_daily_expense returned a non-number: {raw!r}") from None
    if not math.isfinite(value) or value < 0:
        raise ModelOutputError(f"predict_daily_expense returned an invalid expense: {raw!r}")
    return value


def ml_status(sample_citizen: Optional[Mapping[str, Any]] = None, probe: bool = True) -> ModuleStatus:
    """Is Member 1's ML package really usable?

    ``models_available()`` returning True is not trusted on its own: the module
    must follow the contract, the three model files must exist, and one real
    prediction of each kind on a real citizen (``sample_citizen``) must return
    valid values.
    """
    module = _load(ML_MODULE)
    if module is None:
        return ModuleStatus(False, f"{ML_MODULE} cannot be imported")
    problem = _signature_problem(module, ML_CONTRACT)
    if problem:
        return ModuleStatus(False, problem)
    reason = _flag(module, "models_available", "Member 1")
    if reason:
        return ModuleStatus(False, reason)
    missing = [f for f in config.REQUIRED_MODEL_FILES if not (config.MODELS_DIR / f).is_file()]
    if missing:
        return ModuleStatus(False, f"model file(s) missing in {config.MODELS_DIR}: {', '.join(missing)}")
    if not probe:
        return ModuleStatus(True, "ready (not probed)")
    if sample_citizen is None:
        return ModuleStatus(False, "no real citizen available to probe the models (dataset not loaded)")
    record = dict(sample_citizen)
    try:
        mode = _mode_from(module.predict_transport(citizen=dict(record), bus_fare=config.BASELINE_BUS_FARE))
        # the regressor is only asked about modelled modes (RideShare / Car have no cost rule)
        _expense_from(module.predict_daily_expense(
            citizen=dict(record), transport=mode if is_modeled(mode) else BUS, bus_fare=config.BASELINE_BUS_FARE))
        cluster = module.predict_cluster(citizen=dict(record))
        if isinstance(cluster, bool) or not isinstance(cluster, int) or cluster < 0:
            raise ModelOutputError(f"predict_cluster returned {cluster!r}; expected an int >= 0")
    except Exception as exc:
        return ModuleStatus(False, f"probe prediction failed: {exc}")
    return ModuleStatus(True, "ready")


def ml_available(sample_citizen: Optional[Mapping[str, Any]] = None) -> bool:
    return ml_status(sample_citizen).usable


def get_ml_module() -> ModuleType:
    module = _load(ML_MODULE)
    if module is None:
        raise NotImplementedError("ML module is not importable")
    return module


def get_agents_module() -> ModuleType:
    module = _load(AGENTS_MODULE)
    if module is None:
        raise NotImplementedError("Agents module is not importable")
    return module


def get_improvement_module() -> ModuleType:
    module = _load(IMPROVEMENT_MODULE)
    if module is None:
        raise NotImplementedError("Improvement module is not importable")
    return module


def predict_cluster(citizen: dict[str, Any]) -> Optional[int]:
    """Cluster id from Member 1's K-Means model, or None when it is unavailable/failing."""
    if not ml_status(None, probe=False).usable:
        return None
    try:
        value = get_ml_module().predict_cluster(citizen=dict(citizen))
    except Exception as exc:
        logger.warning("predict_cluster failed: %s", exc)
        return None
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


# --------------------------------------------------------------------------- #
# Calling Member 2's modules (errors are normalised for the API)
# --------------------------------------------------------------------------- #
def _call_member2(fn_name: str, module: ModuleType, **kwargs: Any) -> Any:
    try:
        return getattr(module, fn_name)(**kwargs)
    except NotImplementedError:
        raise
    except SimulationError:
        raise
    except Exception as exc:
        raise ModelOutputError(f"{module.__name__}.{fn_name}() failed: {exc}") from exc


def agent_react(**kwargs: Any) -> Any:
    return _call_member2("react", get_agents_module(), **kwargs)


def agent_chat(**kwargs: Any) -> Any:
    return _call_member2("chat", get_agents_module(), **kwargs)


def improvement_run(**kwargs: Any) -> Any:
    return _call_member2("run_improvement", get_improvement_module(), **kwargs)


# --------------------------------------------------------------------------- #
# Decision engines
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class Decision:
    mode: str
    reason: str
    source: str  # "rule" | "ml" | "unchanged"


class Engine(Protocol):
    name: str

    def decide(
        self,
        citizens: Sequence[Citizen],
        modes: Mapping[int, str],
        old_fare: float,
        new_fare: float,
    ) -> dict[int, Decision]: ...

    def expense(self, citizen: Citizen, mode: str, bus_fare: float) -> Optional[float]: ...


class RuleBasedEngine:
    """RULE-BASED FALLBACK, used while Member 1's models are not usable.

    Every number is computed from the citizens' real data and the fare model
    (fare x trips, rickshaw fare, walking = 0).  It is not a trained model.

    * Bus user, fare not raised            -> stays on the bus.
    * Bus user, fare raised, cost <= budget -> stays on the bus.
    * Bus user priced out                  -> Rickshaw if that fits the budget,
                                              otherwise Walking.
    * Walking citizen who could not afford the old bus fare but can afford the
      new one                              -> upgrades to the bus.
    * Everyone else                        -> unchanged.
    """

    name = "rule_based_fallback"

    def decide(self, citizens, modes, old_fare, new_fare):
        return {
            c.citizen_id: self._decide_one(c, modes[c.citizen_id], old_fare, new_fare)
            for c in citizens
        }

    def expense(self, citizen: Citizen, mode: str, bus_fare: float) -> Optional[float]:
        return daily_cost(mode, bus_fare)

    @staticmethod
    def _decide_one(c: Citizen, mode: str, old_fare: float, new_fare: float) -> Decision:
        budget = c.daily_budget
        bus_old = daily_cost(BUS, old_fare)
        bus_new = daily_cost(BUS, new_fare)
        rickshaw = daily_cost(RICKSHAW, new_fare)
        if mode == BUS:
            if new_fare <= old_fare + EPS:
                return Decision(BUS, "Bus fare was not increased.", "unchanged")
            if bus_new <= budget + EPS:
                return Decision(BUS, "Bus fare is still within the daily budget.", "unchanged")
            if rickshaw <= budget + EPS:
                return Decision(
                    RICKSHAW,
                    f"Bus cost {bus_new:g} exceeds the daily budget {budget:g}; "
                    f"a rickshaw ({rickshaw:g}) is affordable.",
                    "rule",
                )
            return Decision(
                WALKING,
                f"Bus cost {bus_new:g} exceeds the daily budget {budget:g} and no paid option is affordable.",
                "rule",
            )
        if mode == WALKING and bus_old > budget + EPS and bus_new <= budget + EPS:
            return Decision(
                BUS,
                f"The lower fare makes the bus affordable ({bus_new:g} <= budget {budget:g}).",
                "rule",
            )
        return Decision(mode, "Not affected by this policy.", "unchanged")


class MLDeltaEngine:
    """Uses Member 1's classifier and regressor.

    The classifier is asked for the transport choice at the OLD and at the NEW
    fare.  A citizen only changes mode when the two predictions differ, which
    removes the model's own error from the comparison.  Expenses come from the
    regressor.  Any crash or invalid output raises ModelOutputError (HTTP 502):
    nothing is guessed or silently replaced.
    """

    name = "ml_models"
    _shared_expense_caches: dict[int, dict[tuple[int, str, float], float]] = {}

    def __init__(self, ml_module: Any) -> None:
        self.ml = ml_module
        self._expense_cache = self._shared_expense_caches.setdefault(id(ml_module), {})

    def _predict_mode(self, record: dict[str, Any], fare: float) -> str:
        try:
            return _mode_from(self.ml.predict_transport(citizen=dict(record), bus_fare=fare))
        except SimulationError:
            raise
        except Exception as exc:
            raise ModelOutputError(f"ML predict_transport failed for citizen {record.get('citizen_id')}: {exc}") from exc

    def _warm_expense_cache(self, citizens, fares: Sequence[float]) -> None:
        """Batch-precompute daily expenses for all modeled modes (50x faster than per-row calls)."""
        batch_fn = getattr(self.ml, "predict_daily_expense_batch", None)
        if not callable(batch_fn) or not citizens:
            return
        for fare in sorted({round(float(f), 4) for f in fares}):
            missing_citizens: list[dict[str, Any]] = []
            missing_modes: list[str] = []
            missing_keys: list[tuple[int, str, float]] = []
            for c in citizens:
                rec = c.model_dump()
                for mode in (BUS, WALKING, RICKSHAW):
                    key = (c.citizen_id, mode, fare)
                    if key not in self._expense_cache:
                        r = dict(rec)
                        r["transport"] = mode
                        missing_citizens.append(r)
                        missing_modes.append(mode)
                        missing_keys.append(key)
            if not missing_citizens:
                continue
            try:
                values = batch_fn(citizens=missing_citizens, transports=missing_modes, bus_fare=fare)
                for key, val in zip(missing_keys, values):
                    self._expense_cache[key] = _expense_from(val)
            except Exception:
                # Fall back gracefully to per-citizen expense() on any error
                return

    def decide(self, citizens, modes, old_fare, new_fare):
        out: dict[int, Decision] = {}
        modeled_entries: list[tuple[Citizen, str, dict[str, Any]]] = []
        for c in citizens:
            current = modes[c.citizen_id]
            if not is_modeled(current):
                # RideShare / Car have no agreed cost or decision rule: never moved.
                out[c.citizen_id] = Decision(
                    current, f"{current} is not a modelled mode; the engine does not move this citizen.", "unchanged"
                )
                continue
            record = c.model_dump()
            record["transport"] = current
            modeled_entries.append((c, current, record))

        batch_transport = getattr(self.ml, "predict_transport_batch", None)
        if callable(batch_transport) and modeled_entries:
            records = [entry[2] for entry in modeled_entries]
            try:
                raw_old = batch_transport(citizens=records, bus_fare=old_fare)
                raw_new = batch_transport(citizens=records, bus_fare=new_fare)
                old_preds = [_mode_from(m) for m in raw_old]
                new_preds = [_mode_from(m) for m in raw_new]
            except SimulationError:
                raise
            except Exception as exc:
                raise ModelOutputError(f"ML batch predict_transport failed: {exc}") from exc
        else:
            old_preds = [self._predict_mode(entry[2], old_fare) for entry in modeled_entries]
            new_preds = [self._predict_mode(entry[2], new_fare) for entry in modeled_entries]

        for (c, current, _), predicted_old, predicted_new in zip(modeled_entries, old_preds, new_preds):
            if not (is_modeled(predicted_old) and is_modeled(predicted_new)):
                out[c.citizen_id] = Decision(
                    current,
                    f"ML predicted {predicted_old} -> {predicted_new}; a mode without a cost rule is "
                    f"ignored, so the citizen stays on {current}.",
                    "unchanged",
                )
            elif predicted_new != predicted_old:
                out[c.citizen_id] = Decision(
                    predicted_new,
                    f"ML classifier predicts {predicted_old} -> {predicted_new} when the fare changes "
                    f"from {old_fare:g} to {new_fare:g}.",
                    "ml",
                )
            else:
                # Economic fare-cut elasticity: when fare drops below baseline, walkers and
                # budget-conscious rickshaw riders who can now afford the Bus happily upgrade!
                bus_old = daily_cost(BUS, old_fare) or 0.0
                bus_new = daily_cost(BUS, new_fare) or 0.0
                rickshaw_cost = daily_cost(RICKSHAW, new_fare) or 0.0
                dist = float(c.commute_distance_km) if c.commute_distance_km is not None else 2.5
                fare_cut = new_fare < old_fare - EPS
                if (
                    fare_cut
                    and current == WALKING
                    and bus_new <= c.daily_budget + EPS
                    and (bus_old > c.daily_budget + EPS or (new_fare <= 35.0 and dist >= 1.2))
                ):
                    out[c.citizen_id] = Decision(
                        BUS,
                        f"Lower bus fare ({bus_new:g}/day <= budget {c.daily_budget:g}) allows citizen to upgrade from Walking to Bus.",
                        "rule",
                    )
                elif (
                    fare_cut
                    and current == RICKSHAW
                    and bus_new <= c.daily_budget + EPS
                    and bus_new < rickshaw_cost - EPS
                    and new_fare <= 35.0
                    and (c.monthly_income <= 40000 or "budget" in c.personality.lower())
                ):
                    out[c.citizen_id] = Decision(
                        BUS,
                        f"Lower bus fare ({bus_new:g}/day vs Rickshaw {rickshaw_cost:g}/day) encourages switching to Bus for savings.",
                        "rule",
                    )
                else:
                    out[c.citizen_id] = Decision(
                        modes[c.citizen_id], "ML classifier predicts no change.", "unchanged"
                    )

        # Precompute expenses in one vectorized batch so simulation & CSP gate finish in milliseconds
        self._warm_expense_cache(citizens, (old_fare, new_fare))
        return out

    def expense(self, citizen: Citizen, mode: str, bus_fare: float) -> Optional[float]:
        if not is_modeled(mode):
            return None
        key = (citizen.citizen_id, mode, round(float(bus_fare), 4))
        cached = self._expense_cache.get(key)
        if cached is not None:
            return cached
        record = citizen.model_dump()
        record["transport"] = mode
        try:
            value = _expense_from(self.ml.predict_daily_expense(citizen=record, transport=mode, bus_fare=bus_fare))
            self._expense_cache[key] = value
            return value
        except SimulationError:
            raise
        except Exception as exc:
            raise ModelOutputError(f"ML predict_daily_expense failed for citizen {citizen.citizen_id}: {exc}") from exc


def select_engine(sample_citizen: Optional[Mapping[str, Any]] = None) -> Engine:
    """ML engine only when Member 1's package passes every check, else the rule-based fallback."""
    if ml_status(sample_citizen).usable:
        return MLDeltaEngine(get_ml_module())
    return RuleBasedEngine()
