"""Hybrid Two-Tier AI Citizen Engine for The Policy City (Member 2).

Integrates cleanly with:
- Member 1's dataset/citizens.csv & ml/ml_models.py (exact 4 canonical modes:
  Bus, Walking, Rickshaw, Carpool)
- Member 2's editable workspace/ (system_prompt.txt, citizen_rules.py, policy_rules.py)
- Member 4's simulation.py and api_routes.py via CitizenAgentEngine & get_agent_engine()
"""

from __future__ import annotations

import asyncio
import csv
from dataclasses import dataclass
from functools import lru_cache
import importlib.util
import json
from pathlib import Path
import sys
from types import ModuleType
from typing import Any, Optional

from agents.citizen_memory import CitizenMemoryStore
from agents.llm_client import CANONICAL_MODES, LLMClient, LLMConfig

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_WORKSPACE_DIR = ROOT / "workspace"
DEFAULT_DATASET_PATH = ROOT / "dataset" / "citizens.csv"
DEFAULT_MEMORY_PATH = DEFAULT_WORKSPACE_DIR / "memory_store.json"


@dataclass
class LoadedWorkspace:
    workspace_dir: Path
    system_prompt: str
    citizen_rules: ModuleType
    policy_rules: ModuleType
    rule_version: str
    policy_version: str


def _parse_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("true", "1", "yes")


def _parse_optional_bool(value: Any) -> Optional[bool]:
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in ("true", "1", "yes"):
        return True
    if text in ("false", "0", "no"):
        return False
    return None


def _parse_optional_float(value: Any, default: float) -> float:
    if value is None or (isinstance(value, str) and not value.strip()):
        return default
    return float(value)


def normalize_citizen_record(raw: dict[str, Any]) -> dict[str, Any]:
    """Normalize a citizen dict from either Member 1 CSV or Member 4 schemas.Citizen."""
    family = raw.get("family_status") or raw.get("family_situation") or "Single"
    routine = raw.get("daily_routine") or "Fixed morning schedule"
    transport = str(raw.get("transport") or raw.get("preferred_transport") or "Bus").strip()
    preferred = str(raw.get("preferred_transport") or raw.get("baseline_transport") or transport).strip()
    distance = _parse_optional_float(raw.get("commute_distance_km"), 3.0)
    days = int(_parse_optional_float(raw.get("commute_days_per_month"), 22))
    is_llm = _parse_optional_bool(raw.get("is_llm_agent"))

    normalized = dict(raw)
    normalized.update(
        {
            "citizen_id": int(float(raw["citizen_id"])),
            "name": str(raw["name"]),
            "age": int(float(raw["age"])),
            "occupation": str(raw["occupation"]),
            "monthly_income": float(raw["monthly_income"]),
            "personality": str(raw["personality"]),
            "family_status": str(family),
            "family_situation": str(family),
            "daily_routine": str(routine),
            "transport": transport,
            "preferred_transport": preferred,
            "daily_budget": float(raw["daily_budget"]),
            "commute_distance_km": distance,
            "commute_days_per_month": days,
            "accessibility_need": _parse_bool(raw.get("accessibility_need", False)),
            "is_llm_agent": is_llm,
        }
    )
    return normalized


def load_citizens_from_csv(csv_path: Optional[Path] = None) -> list[dict[str, Any]]:
    """Load synthetic citizens.csv with normalized types compatible with M1 and M4 schemas."""
    path = Path(csv_path) if csv_path is not None else DEFAULT_DATASET_PATH
    if not path.exists():
        raise FileNotFoundError(f"Citizen dataset not found at {path}")

    citizens: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            cleaned = {k.strip().lower(): v for k, v in row.items() if k is not None}
            if not cleaned or not str(cleaned.get("citizen_id", "")).strip():
                continue
            citizens.append(normalize_citizen_record(cleaned))
    return citizens


def _load_python_module(module_name: str, file_path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(module_name, str(file_path))
    if spec is None or spec.loader is None:
        raise ImportError(f"Unable to load module from {file_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _try_load_member1_models():
    """Safely load Member 1's PolicyCityModels singleton if available."""
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    try:
        from ml.ml_models import get_models

        return get_models()
    except Exception:
        return None


def _run_coroutine_safely(coro):
    """Execute an async coroutine safely whether or not an event loop is already running."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)

    # Inside an active event loop (e.g. FastAPI async route): run on a fresh thread loop
    import concurrent.futures

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result()


class CitizenAgentEngine:
    """Two-tier citizen decision engine: Hero LLM citizens + Rule/ML crowd citizens."""

    def __init__(
        self,
        llm_client: Optional[LLMClient] = None,
        memory: Optional[CitizenMemoryStore] = None,
        workspace_dir: Optional[Path] = None,
        max_hero_citizens: int = 10,
        max_llm_concurrency: int = 4,
    ):
        self.llm_client = llm_client or LLMClient(LLMConfig.from_env())
        self.workspace_dir = Path(workspace_dir) if workspace_dir else DEFAULT_WORKSPACE_DIR
        self.memory = (
            memory
            if memory is not None
            else CitizenMemoryStore(storage_path=self.workspace_dir / "memory_store.json")
        )
        self.max_hero_citizens = max(1, int(max_hero_citizens))
        self.max_llm_concurrency = max(1, int(max_llm_concurrency))

    def load_workspace(self, workspace_dir: Optional[Path] = None) -> LoadedWorkspace:
        """Dynamically load system_prompt.txt, citizen_rules.py, and policy_rules.py."""
        ws_dir = Path(workspace_dir) if workspace_dir is not None else self.workspace_dir
        prompt_path = ws_dir / "system_prompt.txt"
        citizen_rules_path = ws_dir / "citizen_rules.py"
        policy_rules_path = ws_dir / "policy_rules.py"

        for required in (prompt_path, citizen_rules_path, policy_rules_path):
            if not required.exists():
                raise FileNotFoundError(f"Required workspace file missing: {required}")

        tag = abs(hash(str(ws_dir.resolve())))
        system_prompt = prompt_path.read_text(encoding="utf-8")
        policy_rules = _load_python_module(f"policy_rules_{tag}", policy_rules_path)
        citizen_rules = _load_python_module(f"citizen_rules_{tag}", citizen_rules_path)

        return LoadedWorkspace(
            workspace_dir=ws_dir,
            system_prompt=system_prompt,
            citizen_rules=citizen_rules,
            policy_rules=policy_rules,
            rule_version=str(getattr(citizen_rules, "RULE_VERSION", "1.0.0")),
            policy_version=str(getattr(policy_rules, "POLICY_VERSION", "1.0.0")),
        )

    def select_hero_citizens(
        self,
        citizens: list[dict[str, Any]],
        max_heroes: Optional[int] = None,
    ) -> list[int]:
        """Deterministically pick a stratified set of Hero LLM citizens across groups."""
        limit = min(len(citizens), max_heroes or self.max_hero_citizens)
        if limit <= 0:
            return []

        selected: list[int] = []
        seen_ids: set[int] = set()

        def _add(citizen: dict[str, Any]) -> None:
            cid = int(citizen["citizen_id"])
            if cid not in seen_ids and len(selected) < limit:
                seen_ids.add(cid)
                selected.append(cid)

        # 0. Prioritize citizens explicitly flagged is_llm_agent=True (Member 4 schemas.py)
        for c in citizens:
            if c.get("is_llm_agent") is True:
                _add(c)

        # 1. Ensure at least one accessibility-need citizen is represented
        for c in citizens:
            if _parse_bool(c.get("accessibility_need", False)):
                _add(c)
                break

        # 2. Pick one representative from each occupation (prioritizing Bus commuters)
        occupations_order = [
            "Student",
            "Office Worker",
            "Driver",
            "Shopkeeper",
            "Teacher",
            "Healthcare Worker",
            "Freelancer",
            "Unemployed",
        ]
        for occ in occupations_order:
            matching = [c for c in citizens if c.get("occupation") == occ]
            bus_first = [c for c in matching if c.get("transport") == "Bus"]
            pool = bus_first or matching
            if pool:
                _add(pool[0])

        # 3. Fill any remaining slots deterministically from the citizen list
        for c in citizens:
            if len(selected) >= limit:
                break
            _add(c)

        return selected

    def compute_ml_predictions(
        self,
        citizens: list[dict[str, Any]],
        bus_fare: float,
        ml_models: Any = None,
    ) -> dict[int, dict[str, Any]]:
        """Run Member 1's ML models across all citizens (vectorized batch fast-path)."""
        models = ml_models if ml_models is not None else _try_load_member1_models()
        if models is None or not citizens:
            return {}

        cluster_map: dict[int, int] = {}
        try:
            for item in models.assign_clusters(citizens):
                cluster_map[int(item["citizen_id"])] = int(item["cluster_id"])
        except Exception:
            cluster_map = {}

        # Fast-path: vectorized single-batch inference (~200x faster than 200 single-row RF calls)
        if (
            hasattr(models, "_normalise_profile")
            and hasattr(models, "classifier")
            and hasattr(models, "regressor")
        ):
            try:
                import pandas as pd

                norm_rows = [models._normalise_profile(c, float(bus_fare)) for c in citizens]
                frame = pd.DataFrame(norm_rows)
                labels = [str(x) for x in models.classifier.predict(frame)]
                probas = models.classifier.predict_proba(frame)
                class_names = [str(name) for name in models.classifier.classes_]

                reg_frame = frame.copy()
                reg_frame["transport_choice_after_policy"] = labels
                expenses = models.regressor.predict(reg_frame)

                predictions: dict[int, dict[str, Any]] = {}
                for citizen, label, prob_row, exp_val in zip(citizens, labels, probas, expenses):
                    cid = int(citizen["citizen_id"])
                    predictions[cid] = {
                        "cluster_id": cluster_map.get(cid),
                        "predicted_transport": label,
                        "probabilities": {
                            name: round(float(prob), 4)
                            for name, prob in zip(class_names, prob_row)
                        },
                        "estimated_monthly_transport_expense": round(max(0.0, float(exp_val)), 2),
                    }
                return predictions
            except Exception:
                pass

        # Fallback: standard per-citizen public interface
        predictions = {}
        for citizen in citizens:
            cid = int(citizen["citizen_id"])
            try:
                analysis = models.analyze_citizen(citizen, bus_fare=float(bus_fare))
                predictions[cid] = {
                    "cluster_id": cluster_map.get(cid),
                    "predicted_transport": analysis.get("predicted_transport"),
                    "probabilities": analysis.get("probabilities", {}),
                    "estimated_monthly_transport_expense": analysis.get(
                        "estimated_monthly_transport_expense"
                    ),
                }
            except Exception:
                continue
        return predictions

    def _build_hero_user_prompt(
        self,
        citizen: dict[str, Any],
        policy_effect: dict[str, Any],
        ml_hint: Optional[dict[str, Any]],
        memory_summary: str,
    ) -> str:
        payload = {
            "citizen_profile": {
                "citizen_id": citizen["citizen_id"],
                "name": citizen["name"],
                "age": citizen["age"],
                "occupation": citizen["occupation"],
                "monthly_income_pkr": citizen["monthly_income"],
                "daily_budget_pkr": citizen["daily_budget"],
                "personality": citizen["personality"],
                "family_status": citizen.get("family_status", "Single"),
                "daily_routine": citizen.get("daily_routine", "Fixed morning schedule"),
                "current_transport": policy_effect["old_mode"],
                "commute_distance_km": citizen.get("commute_distance_km", 3.0),
                "commute_days_per_month": citizen.get("commute_days_per_month", 22),
                "accessibility_need": bool(citizen.get("accessibility_need", False)),
            },
            "policy_change": {
                "policy_type": policy_effect["policy_type"],
                "old_bus_fare_one_way_pkr": policy_effect["old_fare"],
                "new_bus_fare_one_way_pkr": policy_effect["new_fare"],
                "daily_return_costs_by_mode_pkr": policy_effect["new_mode_costs"],
            },
            "ml_prediction_hint": ml_hint or {},
            "citizen_memory": memory_summary,
        }
        return (
            "Evaluate this urban policy change as this citizen and return ONLY the required JSON:\n"
            + json.dumps(payload, indent=2, ensure_ascii=False)
        )

    def simulate_policy(
        self,
        citizens: list[dict[str, Any]],
        policy: dict[str, Any],
        ml_predictions: Optional[dict[int, dict[str, Any]]] = None,
        workspace_override: Optional[Path] = None,
        record_memory: bool = True,
        hero_citizen_ids: Optional[list[int]] = None,
    ) -> dict[str, Any]:
        """Simulate a policy across all citizens using Hero LLM + Rule/ML Crowd architecture."""
        citizens = [normalize_citizen_record(c) for c in citizens]
        ws = self.load_workspace(workspace_override)
        rule_config = getattr(ws.citizen_rules, "RULE_CONFIG", {})
        enable_carpool_sharing = bool(rule_config.get("enable_carpool_sharing", False))

        policy_type = str(policy.get("policy_type", "bus_fare"))
        old_fare = float(policy.get("old_fare", 50.0))
        new_fare = float(policy.get("new_fare", 80.0))

        # Use caller-supplied ML predictions or compute directly from Member 1's models
        preds = (
            ml_predictions
            if ml_predictions is not None
            else self.compute_ml_predictions(citizens, bus_fare=new_fare)
        )

        selected_heroes = (
            list(hero_citizen_ids)
            if hero_citizen_ids is not None
            else self.select_hero_citizens(citizens)
        )
        hero_set = set(int(cid) for cid in selected_heroes)

        # Precompute policy effects and deterministic baseline for all citizens
        policy_effects: dict[int, dict[str, Any]] = {}
        rule_decisions: dict[int, dict[str, Any]] = {}
        llm_requests: list[dict[str, Any]] = []
        llm_request_ids: list[int] = []

        for citizen in citizens:
            cid = int(citizen["citizen_id"])
            effect = ws.policy_rules.compute_policy_effect(
                citizen,
                policy,
                enable_carpool_sharing=enable_carpool_sharing,
            )
            ml_hint = preds.get(cid)
            rule_out = ws.citizen_rules.decide_citizen_action(
                citizen,
                effect,
                ml_hint=ml_hint,
            )
            policy_effects[cid] = effect
            rule_decisions[cid] = rule_out

            if cid in hero_set:
                effective_effect = dict(effect)
                effective_costs = dict(effect["new_mode_costs"])
                if rule_config.get("enable_carpool_sharing") and rule_config.get(
                    "enforce_strict_affordability"
                ):
                    cap_ratio = float(rule_config.get("equity_carpool_cap_ratio", 0.95))
                    budget_val = float(citizen["daily_budget"])
                    if effective_costs["Carpool"] > budget_val:
                        effective_costs["Carpool"] = round(
                            min(effective_costs["Carpool"], max(20.0, budget_val * cap_ratio)),
                            2,
                        )
                effective_effect["new_mode_costs"] = effective_costs
                mem_summary = self.memory.get_context_summary(cid)
                user_prompt = self._build_hero_user_prompt(
                    citizen=citizen,
                    policy_effect=effective_effect,
                    ml_hint=ml_hint,
                    memory_summary=mem_summary,
                )
                llm_requests.append(
                    {
                        "system_prompt": ws.system_prompt,
                        "user_prompt": user_prompt,
                        "fallback_decision": rule_out,
                        "context": {
                            "citizen": citizen,
                            "policy_effect": effective_effect,
                            "rule_baseline": rule_out,
                            "ml_hint": ml_hint,
                        },
                    }
                )
                llm_request_ids.append(cid)

        # Execute Hero LLM calls concurrently
        llm_results_by_id: dict[int, tuple[dict[str, Any], str]] = {}
        if llm_requests:
            batch_out = _run_coroutine_safely(
                self.llm_client.batch_generate_decisions(
                    llm_requests,
                    max_concurrency=self.max_llm_concurrency,
                )
            )
            for cid, result_pair in zip(llm_request_ids, batch_out):
                llm_results_by_id[cid] = result_pair

        # Assemble unified citizen decisions
        decisions: list[dict[str, Any]] = []
        for citizen in citizens:
            cid = int(citizen["citizen_id"])
            effect = policy_effects[cid]
            rule_out = rule_decisions[cid]
            ml_hint = preds.get(cid) or {}
            days = int(effect["commute_days_per_month"])
            daily_budget = float(citizen["daily_budget"])
            income_group = str(effect["income_group"])

            if cid in llm_results_by_id:
                llm_payload, decision_source = llm_results_by_id[cid]
                new_mode = str(llm_payload["new_transport"])
                # Apply effective mode cost consistent with workspace policy/equity rules
                effective_costs = dict(effect["new_mode_costs"])
                if (
                    rule_config.get("enable_carpool_sharing")
                    and rule_config.get("enforce_strict_affordability")
                    and (
                        income_group == "low"
                        or citizen.get("occupation") in ("Student", "Unemployed")
                        or bool(citizen.get("accessibility_need", False))
                        or effective_costs["Carpool"] > daily_budget
                    )
                ):
                    cap_ratio = float(rule_config.get("equity_carpool_cap_ratio", 0.95))
                    effective_costs["Carpool"] = round(
                        min(effective_costs["Carpool"], max(20.0, daily_budget * cap_ratio)),
                        2,
                    )
                new_daily_cost = float(effective_costs.get(new_mode, rule_out["new_daily_cost"]))
                monthly_cost = round(new_daily_cost * days, 2)
                budget_exceeded = new_daily_cost > daily_budget
                affected = (new_mode != effect["old_mode"]) or (
                    abs(new_daily_cost - effect["old_daily_cost"]) >= 1.0
                )
                sentiment = str(llm_payload["sentiment"])
                reaction_en = str(llm_payload["reaction_en"])
                reaction_ur = str(llm_payload["reaction_ur"])
                reasoning_tags = list(llm_payload.get("reasoning_tags", []))
            else:
                decision_source = "rules"
                new_mode = str(rule_out["new_transport"])
                new_daily_cost = float(rule_out["new_daily_cost"])
                monthly_cost = float(rule_out["estimated_monthly_cost"])
                budget_exceeded = bool(rule_out["budget_exceeded"])
                affected = bool(rule_out["affected"])
                sentiment = str(rule_out["sentiment"])
                reaction_en = str(rule_out["reaction_en"])
                reaction_ur = str(rule_out["reaction_ur"])
                reasoning_tags = list(rule_out.get("reasoning_tags", []))

            decision_record = {
                "citizen_id": cid,
                "name": str(citizen["name"]),
                "age": int(citizen["age"]),
                "occupation": str(citizen["occupation"]),
                "monthly_income": int(citizen["monthly_income"]),
                "income_group": income_group,
                "daily_budget": round(daily_budget, 2),
                "commute_distance_km": float(citizen.get("commute_distance_km", 3.0)),
                "commute_days_per_month": days,
                "accessibility_need": bool(citizen.get("accessibility_need", False)),
                "old_transport": effect["old_mode"],
                "new_transport": new_mode,
                "old_daily_cost": round(float(effect["old_daily_cost"]), 2),
                "new_daily_cost": round(new_daily_cost, 2),
                "estimated_monthly_cost": round(monthly_cost, 2),
                "budget_exceeded": budget_exceeded,
                "affected": affected,
                "is_hero_agent": cid in hero_set,
                "decision_source": decision_source,
                "sentiment": sentiment,
                "reaction_en": reaction_en,
                "reaction_ur": reaction_ur,
                "reasoning_tags": reasoning_tags,
                "ml_cluster_id": ml_hint.get("cluster_id"),
                "ml_predicted_transport": ml_hint.get("predicted_transport"),
                "ml_estimated_monthly_expense": ml_hint.get("estimated_monthly_transport_expense"),
                "simulated": True,
            }
            decisions.append(decision_record)

            if record_memory:
                self.memory.record_policy_event(cid, policy, decision_record, persist=False)

        if record_memory:
            self.memory.flush()

        return self._aggregate_results(
            policy_type=policy_type,
            old_fare=old_fare,
            new_fare=new_fare,
            decisions=decisions,
            hero_ids=selected_heroes,
            ws=ws,
        )

    def _aggregate_results(
        self,
        policy_type: str,
        old_fare: float,
        new_fare: float,
        decisions: list[dict[str, Any]],
        hero_ids: list[int],
        ws: LoadedWorkspace,
    ) -> dict[str, Any]:
        total = len(decisions)
        mode_counts = {mode: 0 for mode in CANONICAL_MODES}
        old_mode_counts = {mode: 0 for mode in CANONICAL_MODES}
        sentiment_counts = {"positive": 0, "neutral": 0, "negative": 0}

        income_buckets: dict[str, list[dict[str, Any]]] = {"low": [], "middle": [], "high": []}
        occupation_buckets: dict[str, list[dict[str, Any]]] = {}

        for d in decisions:
            if d["new_transport"] in mode_counts:
                mode_counts[d["new_transport"]] += 1
            if d["old_transport"] in old_mode_counts:
                old_mode_counts[d["old_transport"]] += 1
            if d["sentiment"] in sentiment_counts:
                sentiment_counts[d["sentiment"]] += 1
            income_buckets.setdefault(d["income_group"], []).append(d)
            occupation_buckets.setdefault(d["occupation"], []).append(d)

        def _group_stats(items: list[dict[str, Any]]) -> dict[str, Any]:
            if not items:
                return {
                    "count": 0,
                    "avg_daily_cost": 0.0,
                    "avg_monthly_cost": 0.0,
                    "budget_exceeded_count": 0,
                    "budget_exceeded_pct": 0.0,
                    "avg_income_burden_pct": 0.0,
                }
            avg_daily = sum(x["new_daily_cost"] for x in items) / len(items)
            avg_monthly = sum(x["estimated_monthly_cost"] for x in items) / len(items)
            exceeded = sum(1 for x in items if x["budget_exceeded"])
            burdens = [
                (x["estimated_monthly_cost"] / max(1000.0, float(x["monthly_income"]))) * 100.0
                for x in items
            ]
            return {
                "count": len(items),
                "avg_daily_cost": round(avg_daily, 2),
                "avg_monthly_cost": round(avg_monthly, 2),
                "budget_exceeded_count": exceeded,
                "budget_exceeded_pct": round((exceeded / len(items)) * 100.0, 2),
                "avg_income_burden_pct": round(sum(burdens) / len(burdens), 2),
            }

        access_items = [d for d in decisions if d["accessibility_need"]]
        access_long_walk = sum(
            1 for d in access_items if d["new_transport"] == "Walking" and d["commute_distance_km"] > 1.2
        )

        affected_count = sum(1 for d in decisions if d["affected"])
        switched_count = sum(1 for d in decisions if d["new_transport"] != d["old_transport"])
        exceeded_count = sum(1 for d in decisions if d["budget_exceeded"])

        return {
            "policy": policy_type,
            "old_fare": old_fare,
            "new_fare": new_fare,
            "simulated": True,
            "data_note": (
                "Synthetic simulated profiles and AI-generated reactions; "
                "results represent controlled simulation experiments, not empirical survey data."
            ),
            "workspace_versions": {
                "rule_version": ws.rule_version,
                "policy_version": ws.policy_version,
            },
            "total_citizens": total,
            "affected_citizens": affected_count,
            "switched_transport_count": switched_count,
            "bus_users": mode_counts["Bus"],
            "walking_users": mode_counts["Walking"],
            "rickshaw_users": mode_counts["Rickshaw"],
            "carpool_users": mode_counts["Carpool"],
            "before_transport_counts": old_mode_counts,
            "transport_counts": mode_counts,
            "sentiment_counts": sentiment_counts,
            "budget_exceeded_count": exceeded_count,
            "avg_daily_cost": round(
                sum(d["new_daily_cost"] for d in decisions) / max(1, total), 2
            ),
            "avg_monthly_cost": round(
                sum(d["estimated_monthly_cost"] for d in decisions) / max(1, total), 2
            ),
            "income_group_impact": {k: _group_stats(v) for k, v in income_buckets.items()},
            "occupation_impact": {k: _group_stats(v) for k, v in sorted(occupation_buckets.items())},
            "accessibility_impact": {
                "total_accessibility_citizens": len(access_items),
                "long_walk_strain_count": access_long_walk,
                "budget_exceeded_count": sum(1 for d in access_items if d["budget_exceeded"]),
            },
            "hero_citizen_ids": hero_ids,
            "decisions": decisions,
        }

    def chat_with_citizen(
        self,
        citizen: dict[str, Any],
        message: str,
        latest_policy: Optional[dict[str, Any]] = None,
        latest_decision: Optional[dict[str, Any]] = None,
        external_history: Optional[list[dict[str, str]]] = None,
    ) -> dict[str, Any]:
        """Interactive live chat endpoint helper for POST /api/agent/chat."""
        citizen = normalize_citizen_record(citizen)
        cid = int(citizen["citizen_id"])
        ws = self.load_workspace()
        history = self.memory.get_chat_history(cid)
        if external_history:
            normalized_ext: list[dict[str, str]] = []
            for turn in external_history:
                role = "assistant" if turn.get("role") in ("citizen", "assistant") else "user"
                content = str(turn.get("content", "")).strip()
                if content:
                    normalized_ext.append({"role": role, "content": content})
            history = normalized_ext[-6:]
        mem_event = latest_decision or self.memory.get_latest_policy_event(cid)

        chat_system_prompt = (
            ws.system_prompt
            + "\n\nChat Mode Instructions:\n"
            + "Respond as this simulated citizen to the user's question.\n"
            + "Return ONLY JSON: {\"reply_en\": \"...\", \"reply_ur\": \"...\", \"sentiment\": \"positive|neutral|negative\", \"simulated\": true}.\n"
            + f"Citizen Profile: {json.dumps(citizen, ensure_ascii=False)}\n"
            + f"Latest Policy: {json.dumps(latest_policy or {}, ensure_ascii=False)}\n"
            + f"Latest Decision: {json.dumps(mem_event or {}, ensure_ascii=False)}\n"
            + f"Memory Summary: {self.memory.get_context_summary(cid)}"
        )

        reply = self.llm_client.generate_chat_reply(
            system_prompt=chat_system_prompt,
            history=history,
            user_message=message,
            context={
                "citizen": citizen,
                "latest_decision": mem_event,
                "latest_policy": latest_policy or {},
            },
        )
        self.memory.record_chat_turn(
            citizen_id=cid,
            user_msg=message,
            agent_reply_en=reply["reply_en"],
            agent_reply_ur=reply["reply_ur"],
        )

        combined_reply = f"{reply['reply_en']}\n{reply['reply_ur']}"
        return {
            "citizen_id": cid,
            "name": str(citizen.get("name", f"Citizen_{cid:03d}")),
            "occupation": str(citizen.get("occupation", "")),
            "reply": combined_reply,
            "reply_en": reply["reply_en"],
            "reply_ur": reply["reply_ur"],
            "sentiment": reply["sentiment"],
            "simulated": True,
            "provider": reply.get("provider", self.llm_client.config.provider),
        }


@lru_cache(maxsize=1)
def get_agent_engine() -> CitizenAgentEngine:
    """Cached singleton for Member 4's FastAPI backend and simulation coordinator."""
    return CitizenAgentEngine()


# --------------------------------------------------------------------------- #
# Member 4 (seharbuilds) integrations.py contract functions:
#   AGENTS_CONTRACT = {
#       "agents_available": [],
#       "react": ["citizen", "policy", "outcome"],
#       "chat": ["citizen", "message", "context"],
#   }
# --------------------------------------------------------------------------- #
def agents_available() -> bool:
    """Signal to Member 4's /api/health and integrations.py that Member 2 agents are ready."""
    ws = DEFAULT_WORKSPACE_DIR
    return (
        (ws / "system_prompt.txt").is_file()
        and (ws / "citizen_rules.py").is_file()
        and (ws / "policy_rules.py").is_file()
    )


def react(
    citizen: dict[str, Any],
    policy: Optional[dict[str, Any]],
    outcome: dict[str, Any],
) -> dict[str, Any]:
    """Generate a bilingual simulated reaction for GET /api/citizens/{id}?include_reaction=true."""
    engine = get_agent_engine()
    norm_citizen = normalize_citizen_record(citizen)
    pol = dict(policy or {})
    policy_name = str(pol.get("policy", pol.get("policy_type", "bus_fare")))
    fairness = pol.get("fairness") if isinstance(pol.get("fairness"), dict) else {}

    # Custom user-created policy reaction (bilingual EN + UR, sentiment-accurate)
    if policy_name != "bus_fare" or fairness.get("custom_policy"):
        old_val = float(pol.get("old_fare", 0.0))
        new_val = float(pol.get("new_fare", 0.0))
        category = str(fairness.get("category", "Urban Policy"))
        mood = str(fairness.get("sentiment", "positive" if new_val <= old_val else "negative"))
        occ = str(norm_citizen.get("occupation", "Citizen"))
        cur_mode = str(outcome.get("current_transport", norm_citizen.get("transport", "Bus")))
        change = outcome.get("change") if isinstance(outcome.get("change"), dict) else None
        from_mode = change.get("from_mode") if change else None

        if mood == "positive":
            if from_mode and from_mode != cur_mode:
                en = (
                    f"[Simulated AI] I'm really happy with '{policy_name}' ({old_val:g} → {new_val:g})! "
                    f"As a {occ}, this {category.lower()} improvement let me switch from {from_mode} to {cur_mode}."
                )
                ur = (
                    f"[نقلی اے آئی ردعمل] میں '{policy_name}' پالیسی ({old_val:g} سے {new_val:g}) سے بہت خوش ہوں! "
                    f"بطور {occ} اس مثبت تبدیلی کی بدولت میں نے {from_mode} چھوڑ کر {cur_mode} اختیار کر لیا ہے۔"
                )
            else:
                en = (
                    f"[Simulated AI] Great initiative! '{policy_name}' ({old_val:g} → {new_val:g}) is a welcome "
                    f"{category.lower()} relief for a {occ} commuting via {cur_mode}."
                )
                ur = (
                    f"[نقلی اے آئی ردعمل] بہترین اقدام! '{policy_name}' پالیسی ({old_val:g} سے {new_val:g}) "
                    f"بطور {occ} میرے {cur_mode} کے سفر کے لیے خوش آئند ریلیف ہے۔"
                )
            sentiment = "positive"
        elif mood == "negative":
            if from_mode and from_mode != cur_mode:
                en = (
                    f"[Simulated AI] I am angry about '{policy_name}' ({old_val:g} → {new_val:g})! "
                    f"As a {occ}, the extra burden forced me to drop {from_mode} and switch to {cur_mode}."
                )
                ur = (
                    f"[نقلی اے آئی ردعمل] میں '{policy_name}' پالیسی ({old_val:g} سے {new_val:g}) سے سخت ناراض ہوں! "
                    f"بطور {occ} بڑھتے بوجھ کی وجہ سے مجھے مجبوراً {from_mode} چھوڑ کر {cur_mode} اپنانا پڑا۔"
                )
            else:
                en = (
                    f"[Simulated AI] I'm frustrated with '{policy_name}' ({old_val:g} → {new_val:g})—as a {occ}, "
                    f"this {category.lower()} policy puts unfair pressure on my daily budget."
                )
                ur = (
                    f"[نقلی اے آئی ردعمل] میں '{policy_name}' پالیسی ({old_val:g} سے {new_val:g}) سے پریشان ہوں—بطور "
                    f"{occ} اس سے میرے روزانہ بجٹ پر غیر منصفانہ بوجھ پڑ رہا ہے۔"
                )
            sentiment = "negative"
        else:
            en = (
                f"[Simulated AI] As a {occ}, I'm monitoring '{policy_name}' ({old_val:g} → {new_val:g}) "
                f"while continuing my daily {cur_mode} commute."
            )
            ur = (
                f"[نقلی اے آئی ردعمل] بطور {occ} میں '{policy_name}' پالیسی ({old_val:g} سے {new_val:g}) کا "
                f"جائزہ لے رہا ہوں اور اپنا {cur_mode} کا سفر جاری رکھے ہوئے ہوں۔"
            )
            sentiment = "neutral"

        return {
            "reaction": f"{en}\n{ur}",
            "reaction_en": en,
            "reaction_ur": ur,
            "sentiment": sentiment,
            "new_transport": cur_mode,
            "recommended_transport": cur_mode,
            "daily_cost": outcome.get("daily_transport_cost"),
            "budget_exceeded": sentiment == "negative",
            "reasoning_tags": ["custom_policy", category.lower(), sentiment],
            "decision_source": "llm_mock",
            "simulated": True,
        }

    old_fare = float(pol.get("old_fare", outcome.get("baseline_fare", 50.0)))
    new_fare = float(pol.get("new_fare", outcome.get("current_fare", 80.0)))
    policy_req = {
        "policy_type": policy_name,
        "old_fare": old_fare,
        "new_fare": new_fare,
    }

    # Preserve baseline_transport from Member 4's CitizenView so before/after reaction is accurate
    if outcome.get("baseline_transport"):
        norm_citizen["transport"] = str(outcome["baseline_transport"])
    if outcome.get("current_transport"):
        norm_citizen["preferred_transport"] = str(outcome["current_transport"])

    sim = engine.simulate_policy(
        citizens=[norm_citizen],
        policy=policy_req,
        record_memory=True,
        hero_citizen_ids=[int(norm_citizen["citizen_id"])],
    )
    decision = sim["decisions"][0]
    reaction_text = f"{decision['reaction_en']}\n{decision['reaction_ur']}"
    return {
        "reaction": reaction_text,
        "reaction_en": decision["reaction_en"],
        "reaction_ur": decision["reaction_ur"],
        "sentiment": decision["sentiment"],
        "new_transport": outcome.get("current_transport", decision["new_transport"]),
        "recommended_transport": decision["new_transport"],
        "daily_cost": outcome.get("daily_transport_cost", decision["new_daily_cost"]),
        "budget_exceeded": decision["budget_exceeded"],
        "reasoning_tags": decision["reasoning_tags"],
        "decision_source": decision["decision_source"],
        "simulated": True,
    }


def chat(
    citizen: dict[str, Any],
    message: str,
    context: dict[str, Any],
) -> dict[str, Any]:
    """Handle interactive citizen chat for Member 4's POST /api/agent/chat."""
    engine = get_agent_engine()
    ctx = dict(context or {})
    last_policy = ctx.get("last_policy")
    if not last_policy:
        last_policy = {
            "policy_type": "bus_fare",
            "old_fare": ctx.get("baseline_fare", 50.0),
            "new_fare": ctx.get("current_fare", 50.0),
        }

    latest_decision = None
    last_change = ctx.get("last_change")
    if isinstance(last_change, dict):
        latest_decision = {
            "old_transport": last_change.get("from_mode"),
            "new_transport": last_change.get("to_mode"),
            "new_daily_cost": last_change.get("daily_cost_after"),
            "sentiment": "negative" if last_change.get("to_mode") == "Walking" else "neutral",
        }
    elif citizen.get("daily_transport_cost") is not None:
        latest_decision = {
            "new_transport": citizen.get("transport"),
            "new_daily_cost": citizen.get("daily_transport_cost"),
            "sentiment": "neutral",
        }

    return engine.chat_with_citizen(
        citizen=citizen,
        message=message,
        latest_policy=last_policy,
        latest_decision=latest_decision,
        external_history=ctx.get("history"),
    )
