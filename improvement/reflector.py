"""Reflector module for The Policy City self-improvement loop (Member 2).

Performs a two-stage diagnosis without retraining any LLM:
1. Deterministic telemetry audit of simulation results & CSP violations across
   occupations, income groups, and accessibility needs.
2. Optional LLM root-cause synthesis when running with a live LLM provider.
"""

from __future__ import annotations

import json
from typing import Any, Optional

from agents.llm_client import LLMClient


class PolicyReflector:
    """Identifies affordability, fairness, and accessibility failures in agent decisions."""

    def __init__(self, llm_client: Optional[LLMClient] = None):
        self.llm_client = llm_client

    def analyze(
        self,
        sim_result: dict[str, Any],
        csp_report: dict[str, Any],
        current_prompt: str,
        current_rule_config: dict[str, Any],
        ml_predictions: Optional[dict[int, dict[str, Any]]] = None,
    ) -> dict[str, Any]:
        decisions = sim_result.get("decisions", [])
        total = max(1, len(decisions))

        exceeded = [d for d in decisions if d.get("budget_exceeded")]
        students = [d for d in decisions if d.get("occupation") == "Student"]
        students_exceeded = [d for d in students if d.get("budget_exceeded")]
        low_income = [d for d in decisions if d.get("income_group") == "low"]
        low_income_exceeded = [d for d in low_income if d.get("budget_exceeded")]
        accessibility_citizens = [d for d in decisions if d.get("accessibility_need")]
        accessibility_long_walk = [
            d
            for d in accessibility_citizens
            if d.get("new_transport") == "Walking" and float(d.get("commute_distance_km", 0.0)) > 1.2
        ]
        accessibility_exceeded = [d for d in accessibility_citizens if d.get("budget_exceeded")]
        extreme_walk = [
            d
            for d in decisions
            if d.get("new_transport") == "Walking" and float(d.get("commute_distance_km", 0.0)) > 4.5
        ]

        income_impact = sim_result.get("income_group_impact", {})
        low_burden = float(income_impact.get("low", {}).get("avg_income_burden_pct", 0.0))
        high_burden = float(income_impact.get("high", {}).get("avg_income_burden_pct", 0.0))
        burden_gap = round(low_burden - high_burden, 2)

        violations = csp_report.get("violations", [])
        violation_by_rule: dict[str, int] = {}
        for v in violations:
            rid = str(v.get("rule_id", "UNKNOWN"))
            violation_by_rule[rid] = violation_by_rule.get(rid, 0) + 1

        transport_counts = sim_result.get("transport_counts", {})
        mode_shares = {
            mode: round((count / total) * 100.0, 2)
            for mode, count in transport_counts.items()
        }

        findings: list[str] = []
        recommended_actions: list[str] = []

        if exceeded:
            pct = round((len(exceeded) / total) * 100.0, 1)
            findings.append(
                f"{len(exceeded)}/{total} citizens ({pct}%) exceeded their daily_budget under "
                f"the Rs. {sim_result.get('new_fare')} bus fare."
            )
            recommended_actions.append("enforce_strict_affordability")

        if students_exceeded:
            findings.append(
                f"{len(students_exceeded)}/{len(students)} students exceeded daily_budget "
                "(likely due to bus habit inertia and lack of affordable shared alternatives)."
            )
            recommended_actions.append("lower_student_switching_threshold")

        if low_income_exceeded or burden_gap > 10.0:
            findings.append(
                f"Low-income disparity detected: {len(low_income_exceeded)}/{len(low_income)} "
                f"low-income citizens exceeded budget and income-burden gap vs high-income is {burden_gap}%."
            )
            recommended_actions.append("enable_shared_carpool")

        if accessibility_long_walk or accessibility_exceeded:
            findings.append(
                f"Accessibility risk: {len(accessibility_long_walk)} accessibility-need citizens "
                f"assigned to long walks (>1.2 km) and {len(accessibility_exceeded)} exceeded budget."
            )
            recommended_actions.append("protect_accessibility_mobility")

        if extreme_walk:
            findings.append(
                f"{len(extreme_walk)} citizens were assigned to walk over 4.5 km."
            )
            recommended_actions.append("cap_maximum_walk_distance")

        if not current_rule_config.get("enable_carpool_sharing", False):
            recommended_actions.append("enable_shared_carpool")

        if "accessibility_need" not in current_prompt.lower() or "daily_budget" not in current_prompt.lower():
            findings.append(
                "Current system_prompt.txt lacks explicit daily_budget and accessibility_need guardrails."
            )
            recommended_actions.append("strengthen_system_prompt_guardrails")

        # Deduplicate recommended actions while preserving order
        dedup_actions = list(dict.fromkeys(recommended_actions))

        telemetry = {
            "total_citizens": total,
            "budget_exceeded_count": len(exceeded),
            "budget_exceeded_pct": round((len(exceeded) / total) * 100.0, 2),
            "student_exceeded_count": len(students_exceeded),
            "low_income_exceeded_count": len(low_income_exceeded),
            "low_income_burden_pct": low_burden,
            "high_income_burden_pct": high_burden,
            "income_burden_gap_pct": burden_gap,
            "accessibility_long_walk_count": len(accessibility_long_walk),
            "accessibility_exceeded_count": len(accessibility_exceeded),
            "extreme_walk_count": len(extreme_walk),
            "csp_violations": len(violations),
            "violations_by_rule": violation_by_rule,
            "mode_shares_pct": mode_shares,
        }

        llm_notes = None
        if self.llm_client is not None:
            llm_resp = self.llm_client.generate_reflection_notes(
                system_prompt=(
                    "You are a policy simulation Reflector. Summarize root causes of citizen "
                    "affordability, fairness, and accessibility failures in JSON: "
                    "{\"root_causes\": [...], \"prompt_suggestions\": [...]}."
                ),
                telemetry_prompt=json.dumps(
                    {
                        "telemetry": telemetry,
                        "findings": findings,
                        "current_rule_config": current_rule_config,
                    },
                    indent=2,
                ),
            )
            llm_notes = llm_resp.get("llm_summary")

        return {
            "telemetry": telemetry,
            "findings": findings,
            "recommended_actions": dedup_actions,
            "llm_notes": llm_notes,
            "ml_prediction_count": len(ml_predictions) if ml_predictions else 0,
        }


# --------------------------------------------------------------------------- #
# Member 4 (seharbuilds) integrations.py contract functions:
#   IMPROVEMENT_CONTRACT = {
#       "improvement_available": [],
#       "run_improvement": ["context"],
#   }
# --------------------------------------------------------------------------- #
def _map_mode_for_member4(mode: str) -> str:
    """Translate Member 1's 'Carpool' to Member 4's canonical 'RideShare' label."""
    return "RideShare" if mode == "Carpool" else mode


def improvement_available() -> bool:
    """Signal to Member 4's /api/health and integrations.py that Member 2 improvement is ready."""
    from pathlib import Path

    ws = Path(__file__).resolve().parents[1] / "workspace"
    return (
        (ws / "system_prompt.txt").is_file()
        and (ws / "citizen_rules.py").is_file()
        and (ws / "policy_rules.py").is_file()
    )


def run_improvement(context: dict[str, Any]) -> dict[str, Any]:
    """Entry point for Member 4's POST /api/improvement/run.

    Strictly honors Member 4's contract in backend/api_routes.py:
    - Calls context["csp_validate"](proposed_modes, old_fare, new_fare) when provided.
    - Only returns a non-None "winner" dict if winner["csp_passed"] is True.
    - Writes only Member 2's owned result files (baseline_results.json,
      improved_results.json) into context["results_dir"].
    """
    from datetime import datetime, timezone
    from pathlib import Path

    from agents.agents import CitizenAgentEngine, load_citizens_from_csv
    from agents.citizen_memory import CitizenMemoryStore
    from agents.llm_client import LLMClient, LLMConfig
    from improvement.evaluator import ImprovementEvaluator, default_csp_validator

    ctx = dict(context or {})
    root = Path(__file__).resolve().parents[1]
    dataset_path = Path(ctx.get("dataset_path") or (root / "dataset" / "citizens.csv"))
    results_dir = Path(ctx.get("results_dir") or (root / "results"))
    workspace_dir = Path(ctx.get("workspace_dir") or (root / "workspace"))

    last_policy = ctx.get("last_policy") or {}
    old_fare = float(last_policy.get("old_fare", ctx.get("baseline_fare", 50.0)))
    new_fare = float(last_policy.get("new_fare", ctx.get("current_fare", 80.0)))
    if abs(new_fare - old_fare) < 1e-9:
        new_fare = old_fare + 30.0
    policy = {
        "policy_type": str(last_policy.get("policy", last_policy.get("policy_type", "bus_fare"))),
        "old_fare": old_fare,
        "new_fare": new_fare,
    }

    citizens = load_citizens_from_csv(dataset_path)
    engine = CitizenAgentEngine(
        llm_client=LLMClient(LLMConfig.from_env()),
        memory=CitizenMemoryStore(storage_path=None),
        workspace_dir=workspace_dir,
    )
    evaluator = ImprovementEvaluator(agent_engine=engine, workspace_dir=workspace_dir)

    m4_csp_validate = ctx.get("csp_validate")
    if callable(m4_csp_validate):
        def _member4_csp_adapter(sim_result: dict[str, Any]) -> dict[str, Any]:
            proposed_modes = {
                int(d["citizen_id"]): _map_mode_for_member4(str(d["new_transport"]))
                for d in sim_result.get("decisions", [])
            }
            raw = m4_csp_validate(proposed_modes, old_fare, new_fare)
            violations = list(raw.get("violations", []))
            passed = bool(raw.get("passed", False))
            # Normalize violation objects to include rule_id alongside Member 4's constraint key
            norm_violations = []
            for v in violations:
                item = dict(v)
                item.setdefault("rule_id", item.get("constraint", "CSP_RULE"))
                norm_violations.append(item)
            return {
                "passed": passed,
                "csp_violations": 0 if passed else max(1, len(norm_violations)),
                "violations": norm_violations,
                "fairness": raw.get("fairness", {}),
                "insufficient_evidence": bool(raw.get("insufficient_evidence", False)),
            }

        csp_validator = _member4_csp_adapter
    else:
        csp_validator = default_csp_validator

    cycle = evaluator.run_improvement_cycle(
        citizens=citizens,
        policy=policy,
        csp_validator=csp_validator,
        csp_enabled=True,
        promote=True,
    )

    # Enforce Member 4's strict API contract: winner MUST have csp_passed=True or be None
    winner = cycle.get("winner")
    if not (isinstance(winner, dict) and winner.get("csp_passed") is True):
        winner = None

    # Persist ONLY Member 2's owned files (never overwrite Member 4's csp_*_results.json)
    results_dir.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc).isoformat()
    (results_dir / "baseline_results.json").write_text(
        json.dumps(
            {
                "experiment": "Experiment 1: Baseline Agent (CSP Gate ON)",
                "csp_gate_enabled": True,
                "generated_at": now,
                **cycle["baseline"],
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    if winner is not None:
        (results_dir / "improved_results.json").write_text(
            json.dumps(
                {
                    "experiment": "Experiment 2: Self-Improving Agent (CSP Gate ON)",
                    "csp_gate_enabled": True,
                    "generated_at": now,
                    "selected_winner": cycle["selected_winner"],
                    "selection_reason": cycle["selection_reason"],
                    "promoted_to_workspace": cycle["promoted"],
                    **winner,
                },
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

    return {
        "policy": policy,
        "csp_enabled": True,
        "promoted": cycle["promoted"],
        "selected_winner": cycle["selected_winner"] if winner is not None else None,
        "selection_reason": cycle["selection_reason"],
        "baseline": cycle["baseline"],
        "candidates": [
            {
                "candidate_id": c["candidate_id"],
                "strategy_name": c["strategy_name"],
                "utility_score": c["utility_score"],
                "csp_passed": c["csp_passed"],
                "csp_violations": c["csp_violations"],
            }
            for c in cycle["candidates"]
        ],
        "winner": winner,
        "reflection_findings": cycle["reflection"]["findings"],
    }
