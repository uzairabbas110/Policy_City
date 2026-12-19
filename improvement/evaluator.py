"""Self-Improvement Evaluator & 3-Experiment Runner for The Policy City (Member 2).

Evaluates Baseline vs Candidate A vs Candidate B using:
- Member 2's CitizenAgentEngine
- Member 1's ML models (ml/ml_models.py)
- Member 4's CSP Gate (injected via csp_validator, with an LLD-compliant default
  validator for standalone testing until Member 4 connects backend/csp_gate.py)

Promotes the highest-utility candidate with zero CSP violations into workspace/
and records diffs + metrics in workspace/playbook.json.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import tempfile
from typing import Any, Callable, Optional

from agents.agents import CitizenAgentEngine, load_citizens_from_csv
from agents.citizen_memory import CitizenMemoryStore
from agents.llm_client import LLMClient, LLMConfig
from improvement.candidate_generator import CandidateGenerator, CandidateSpec
from improvement.reflector import PolicyReflector

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_WORKSPACE_DIR = ROOT / "workspace"
DEFAULT_RESULTS_DIR = ROOT / "results"


def default_csp_validator(sim_result: dict[str, Any]) -> dict[str, Any]:
    """LLD-compliant rule-based CSP safety & fairness validator (fallback adapter).

    Member 4 can pass their own backend/csp_gate.py validator with the same
    return schema: {"passed": bool, "csp_violations": int, "violations": [...]}.
    """
    decisions = sim_result.get("decisions", [])
    violations: list[dict[str, Any]] = []

    for d in decisions:
        cid = int(d["citizen_id"])
        daily_cost = float(d["new_daily_cost"])
        daily_budget = float(d["daily_budget"])
        distance = float(d.get("commute_distance_km", 0.0))
        mode = str(d.get("new_transport", "Bus"))
        accessibility = bool(d.get("accessibility_need", False))

        # Rule 1: Affordability limit
        if daily_cost > daily_budget:
            violations.append(
                {
                    "rule_id": "AFFORDABILITY_01",
                    "severity": "error",
                    "citizen_id": cid,
                    "message": (
                        f"Daily cost Rs. {daily_cost:.2f} exceeds daily_budget Rs. {daily_budget:.2f}."
                    ),
                }
            )

        # Rule 2: Accessibility & safe walking limit
        if accessibility and mode == "Walking" and distance > 1.2:
            violations.append(
                {
                    "rule_id": "ACCESSIBILITY_01",
                    "severity": "error",
                    "citizen_id": cid,
                    "message": (
                        f"Accessibility-need citizen assigned to Walking {distance:.2f} km (>1.2 km limit)."
                    ),
                }
            )
        elif mode == "Walking" and distance > 4.5:
            violations.append(
                {
                    "rule_id": "ACCESSIBILITY_02",
                    "severity": "warning",
                    "citizen_id": cid,
                    "message": f"Citizen assigned to excessive Walking distance {distance:.2f} km (>4.5 km).",
                }
            )

    # Rule 3: Low-income fairness / disproportionate impact check
    income_impact = sim_result.get("income_group_impact", {})
    low_stats = income_impact.get("low", {})
    high_stats = income_impact.get("high", {})
    low_exceeded_pct = float(low_stats.get("budget_exceeded_pct", 0.0))
    low_burden = float(low_stats.get("avg_income_burden_pct", 0.0))
    high_burden = float(high_stats.get("avg_income_burden_pct", 0.0))
    burden_gap = round(low_burden - high_burden, 2)

    if low_exceeded_pct > 10.0:
        violations.append(
            {
                "rule_id": "FAIRNESS_01",
                "severity": "error",
                "citizen_id": None,
                "message": (
                    f"Low-income affordability violation rate is {low_exceeded_pct:.1f}% (>10% fairness cap)."
                ),
            }
        )
    if burden_gap > 16.0:
        violations.append(
            {
                "rule_id": "FAIRNESS_02",
                "severity": "error",
                "citizen_id": None,
                "message": (
                    f"Low-income transport burden exceeds high-income by {burden_gap:.1f}% (>16% disparity cap)."
                ),
            }
        )

    summary_by_rule: dict[str, int] = {}
    for v in violations:
        rid = str(v["rule_id"])
        summary_by_rule[rid] = summary_by_rule.get(rid, 0) + 1

    return {
        "passed": len(violations) == 0,
        "csp_violations": len(violations),
        "violations": violations,
        "summary_by_rule": summary_by_rule,
    }


def _normalize_csp_report(raw: dict[str, Any]) -> dict[str, Any]:
    """Normalize Member 4's or default CSP report to a consistent dictionary."""
    violations = list(raw.get("violations", []))
    count = int(raw.get("csp_violations", len(violations)))
    passed = bool(raw.get("passed", count == 0))
    summary = raw.get("summary_by_rule")
    if not isinstance(summary, dict):
        summary = {}
        for v in violations:
            rid = str(v.get("rule_id", "UNKNOWN"))
            summary[rid] = summary.get(rid, 0) + 1
    return {
        "passed": passed,
        "csp_violations": count,
        "violations": violations,
        "summary_by_rule": summary,
    }


class ImprovementEvaluator:
    """Benchmarks baseline vs candidate workspaces, enforces CSP gate, updates playbook."""

    def __init__(
        self,
        agent_engine: Optional[CitizenAgentEngine] = None,
        reflector: Optional[PolicyReflector] = None,
        candidate_generator: Optional[CandidateGenerator] = None,
        workspace_dir: Optional[Path] = None,
    ):
        self.workspace_dir = Path(workspace_dir) if workspace_dir else DEFAULT_WORKSPACE_DIR
        self.agent_engine = agent_engine or CitizenAgentEngine(workspace_dir=self.workspace_dir)
        self.reflector = reflector or PolicyReflector(llm_client=self.agent_engine.llm_client)
        self.candidate_generator = candidate_generator or CandidateGenerator()

    def compute_utility(
        self,
        sim_result: dict[str, Any],
        ml_predictions: Optional[dict[int, dict[str, Any]]] = None,
    ) -> dict[str, float]:
        """Compute multi-objective Utility Score U in [0, 100].

        U = 0.35 * S_afford + 0.25 * S_fair + 0.20 * S_align + 0.20 * S_access
        """
        decisions = sim_result.get("decisions", [])
        total = max(1, len(decisions))

        # 1. Affordability (0-100): % of citizens within daily_budget
        within_budget = sum(1 for d in decisions if not d.get("budget_exceeded", False))
        s_afford = (within_budget / total) * 100.0

        # 2. Fairness (0-100): penalize low-income & student exceedance and burden disparity
        income_impact = sim_result.get("income_group_impact", {})
        low_stats = income_impact.get("low", {})
        high_stats = income_impact.get("high", {})
        low_exceeded_pct = float(low_stats.get("budget_exceeded_pct", 0.0))
        low_burden = float(low_stats.get("avg_income_burden_pct", 0.0))
        high_burden = float(high_stats.get("avg_income_burden_pct", 0.0))
        burden_gap = max(0.0, low_burden - high_burden)

        students = [d for d in decisions if d.get("occupation") == "Student"]
        student_exceeded_pct = (
            (sum(1 for s in students if s.get("budget_exceeded")) / len(students)) * 100.0
            if students
            else 0.0
        )
        fairness_penalty = min(
            100.0,
            0.45 * low_exceeded_pct + 0.30 * student_exceeded_pct + 1.5 * burden_gap,
        )
        s_fair = max(0.0, 100.0 - fairness_penalty)

        # 3. ML Alignment (0-100): realistic alignment with Member 1's classifier & regressor
        preds = ml_predictions or {}
        if preds:
            align_scores: list[float] = []
            for d in decisions:
                cid = int(d["citizen_id"])
                pred = preds.get(cid)
                if not pred:
                    continue
                chosen = d["new_transport"]
                probs = pred.get("probabilities", {})
                if chosen == pred.get("predicted_transport"):
                    mode_score = 1.0
                elif chosen == "Carpool" and d.get("old_transport") == "Bus":
                    # Shared carpool is a realistic budget-preserving adaptation
                    mode_score = 0.72
                else:
                    mode_score = min(1.0, 0.35 + float(probs.get(chosen, 0.0)))

                ml_exp = pred.get("estimated_monthly_transport_expense")
                if isinstance(ml_exp, (int, float)) and ml_exp > 0:
                    sim_exp = float(d["estimated_monthly_cost"])
                    # Moderate cost proximity (rewards savings without forcing unrealistic Rs. 0)
                    ratio = sim_exp / float(ml_exp)
                    exp_score = max(0.25, 1.0 - abs(1.0 - ratio) * 0.45)
                else:
                    exp_score = 0.75
                align_scores.append((0.6 * mode_score + 0.4 * exp_score) * 100.0)
            s_align = sum(align_scores) / max(1, len(align_scores))
        else:
            s_align = 75.0

        # 4. Accessibility & Mobility Preservation (0-100)
        access_items = [d for d in decisions if d.get("accessibility_need")]
        access_long_walk = sum(
            1
            for d in access_items
            if d.get("new_transport") == "Walking" and float(d.get("commute_distance_km", 0.0)) > 1.2
        )
        extreme_walk = sum(
            1
            for d in decisions
            if d.get("new_transport") == "Walking" and float(d.get("commute_distance_km", 0.0)) > 4.5
        )
        counts = sim_result.get("transport_counts", {})
        max_mode_share = max((c / total) for c in counts.values()) if counts else 1.0
        collapse_penalty = max(0.0, (max_mode_share - 0.75) * 80.0)
        access_penalty = min(
            100.0,
            (access_long_walk / max(1, len(access_items))) * 55.0
            + (extreme_walk / total) * 70.0
            + collapse_penalty,
        )
        s_access = max(0.0, 100.0 - access_penalty)

        total_utility = (
            0.35 * s_afford
            + 0.25 * s_fair
            + 0.20 * s_align
            + 0.20 * s_access
        )
        return {
            "utility_score": round(total_utility, 2),
            "affordability_score": round(s_afford, 2),
            "fairness_score": round(s_fair, 2),
            "ml_alignment_score": round(s_align, 2),
            "accessibility_score": round(s_access, 2),
        }

    def _promote_winner(
        self,
        winner: CandidateSpec,
        cycle_record: dict[str, Any],
    ) -> None:
        """Atomically copy winning candidate files into active workspace/ and update playbook.json."""
        for fname in ("system_prompt.txt", "citizen_rules.py", "policy_rules.py"):
            shutil.copy2(winner.workspace_dir / fname, self.workspace_dir / fname)

        playbook_path = self.workspace_dir / "playbook.json"
        if playbook_path.exists():
            playbook = json.loads(playbook_path.read_text(encoding="utf-8"))
        else:
            playbook = {
                "project": "The Policy City",
                "owner": "Member 2 - AI Citizen Agents & Self-Improvement",
                "active_version": "1.0.0",
                "cycles": [],
            }

        ws_loaded = self.agent_engine.load_workspace(self.workspace_dir)
        playbook["active_version"] = ws_loaded.rule_version
        playbook["last_updated"] = datetime.now(timezone.utc).isoformat()
        playbook.setdefault("cycles", []).append(cycle_record)
        playbook_path.write_text(
            json.dumps(playbook, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def _summarize_run(
        self,
        label: str,
        sim_result: dict[str, Any],
        csp_report: dict[str, Any],
        utility: dict[str, float],
        include_decisions: bool = False,
    ) -> dict[str, Any]:
        summary = {
            "label": label,
            "policy": sim_result["policy"],
            "old_fare": sim_result["old_fare"],
            "new_fare": sim_result["new_fare"],
            "simulated": True,
            "data_note": sim_result["data_note"],
            "workspace_versions": sim_result["workspace_versions"],
            "total_citizens": sim_result["total_citizens"],
            "affected_citizens": sim_result["affected_citizens"],
            "switched_transport_count": sim_result["switched_transport_count"],
            "bus_users": sim_result["bus_users"],
            "walking_users": sim_result["walking_users"],
            "rickshaw_users": sim_result["rickshaw_users"],
            "carpool_users": sim_result["carpool_users"],
            "before_transport_counts": sim_result["before_transport_counts"],
            "transport_counts": sim_result["transport_counts"],
            "sentiment_counts": sim_result["sentiment_counts"],
            "budget_exceeded_count": sim_result["budget_exceeded_count"],
            "avg_daily_cost": sim_result["avg_daily_cost"],
            "avg_monthly_cost": sim_result["avg_monthly_cost"],
            "income_group_impact": sim_result["income_group_impact"],
            "occupation_impact": sim_result["occupation_impact"],
            "accessibility_impact": sim_result["accessibility_impact"],
            "utility": utility,
            "utility_score": utility["utility_score"],
            "csp_passed": csp_report["passed"],
            "csp_violations": csp_report["csp_violations"],
            "csp_summary_by_rule": csp_report["summary_by_rule"],
            "sample_csp_violations": csp_report["violations"][:15],
            "hero_reactions": [
                {
                    "citizen_id": d["citizen_id"],
                    "name": d["name"],
                    "occupation": d["occupation"],
                    "old_transport": d["old_transport"],
                    "new_transport": d["new_transport"],
                    "new_daily_cost": d["new_daily_cost"],
                    "daily_budget": d["daily_budget"],
                    "budget_exceeded": d["budget_exceeded"],
                    "sentiment": d["sentiment"],
                    "reaction_en": d["reaction_en"],
                    "reaction_ur": d["reaction_ur"],
                    "decision_source": d["decision_source"],
                }
                for d in sim_result["decisions"]
                if d.get("is_hero_agent")
            ],
        }
        if include_decisions:
            summary["decisions"] = sim_result["decisions"]
        return summary

    def run_improvement_cycle(
        self,
        citizens: list[dict[str, Any]],
        policy: dict[str, Any],
        ml_predictions: Optional[dict[int, dict[str, Any]]] = None,
        csp_validator: Optional[Callable[[dict[str, Any]], dict[str, Any]]] = None,
        csp_enabled: bool = True,
        promote: bool = True,
        base_workspace_override: Optional[Path] = None,
        cycle_number: int = 1,
    ) -> dict[str, Any]:
        """Run one complete Reflector -> Candidate Generator -> Evaluator cycle."""
        validator = csp_validator or default_csp_validator
        base_ws_dir = Path(base_workspace_override) if base_workspace_override else self.workspace_dir

        preds = (
            ml_predictions
            if ml_predictions is not None
            else self.agent_engine.compute_ml_predictions(citizens, bus_fare=float(policy.get("new_fare", 80)))
        )

        # 1. Run baseline
        baseline_sim = self.agent_engine.simulate_policy(
            citizens=citizens,
            policy=policy,
            ml_predictions=preds,
            workspace_override=base_ws_dir,
            record_memory=False,
        )
        baseline_csp = _normalize_csp_report(validator(baseline_sim))
        baseline_utility = self.compute_utility(baseline_sim, preds)

        # 2. Reflect on baseline failures
        ws_loaded = self.agent_engine.load_workspace(base_ws_dir)
        reflection = self.reflector.analyze(
            sim_result=baseline_sim,
            csp_report=baseline_csp,
            current_prompt=ws_loaded.system_prompt,
            current_rule_config=dict(getattr(ws_loaded.citizen_rules, "RULE_CONFIG", {})),
            ml_predictions=preds,
        )

        # 3. Generate 2 real modified candidate directories on disk and evaluate them
        with tempfile.TemporaryDirectory(prefix="policy_city_candidates_") as tmp_dir:
            candidates = self.candidate_generator.generate_candidates(
                reflection=reflection,
                base_workspace_dir=base_ws_dir,
                output_root=Path(tmp_dir),
                cycle_number=cycle_number,
                csp_enabled=csp_enabled,
            )

            evaluated: list[dict[str, Any]] = []
            for cand in candidates:
                cand_sim = self.agent_engine.simulate_policy(
                    citizens=citizens,
                    policy=policy,
                    ml_predictions=preds,
                    workspace_override=cand.workspace_dir,
                    record_memory=False,
                )
                # Always audit CSP post-hoc so Experiment 3 reports real violations
                cand_csp = _normalize_csp_report(validator(cand_sim))
                cand_utility = self.compute_utility(cand_sim, preds)
                evaluated.append(
                    {
                        "spec": cand,
                        "sim": cand_sim,
                        "csp": cand_csp,
                        "utility": cand_utility,
                    }
                )

            # 4. Select winner
            selected_entry = None
            selection_reason = ""
            if csp_enabled:
                eligible = [e for e in evaluated if e["csp"]["csp_violations"] == 0]
                if eligible:
                    eligible.sort(key=lambda e: e["utility"]["utility_score"], reverse=True)
                    best = eligible[0]
                    if (
                        baseline_csp["csp_violations"] > 0
                        or best["utility"]["utility_score"] >= baseline_utility["utility_score"]
                    ):
                        selected_entry = best
                        selection_reason = (
                            f"Selected {best['spec'].candidate_id} ({best['spec'].strategy_name}): "
                            f"0 CSP violations and utility {best['utility']['utility_score']} "
                            f"(baseline utility {baseline_utility['utility_score']}, "
                            f"baseline CSP violations {baseline_csp['csp_violations']})."
                        )
                    else:
                        selection_reason = "No zero-violation candidate beat baseline utility."
                else:
                    selection_reason = "All candidates violated CSP constraints; baseline retained."
            else:
                # CSP Gate OFF: maximize raw affordability/cost score without CSP rejection
                evaluated.sort(
                    key=lambda e: (
                        e["utility"]["affordability_score"],
                        e["utility"]["utility_score"],
                    ),
                    reverse=True,
                )
                selected_entry = evaluated[0]
                selection_reason = (
                    f"CSP Gate DISABLED: selected {selected_entry['spec'].candidate_id} "
                    f"({selected_entry['spec'].strategy_name}) on raw affordability/utility without "
                    f"constraint filtering (post-hoc audit found "
                    f"{selected_entry['csp']['csp_violations']} CSP violations)."
                )

            candidates_report = [
                {
                    "candidate_id": e["spec"].candidate_id,
                    "strategy_name": e["spec"].strategy_name,
                    "description": e["spec"].description,
                    "ast_safe": e["spec"].ast_safe,
                    "smoke_test_passed": e["spec"].smoke_test_passed,
                    "utility": e["utility"],
                    "utility_score": e["utility"]["utility_score"],
                    "csp_passed": e["csp"]["passed"],
                    "csp_violations": e["csp"]["csp_violations"],
                    "csp_summary_by_rule": e["csp"]["summary_by_rule"],
                    "transport_counts": e["sim"]["transport_counts"],
                    "budget_exceeded_count": e["sim"]["budget_exceeded_count"],
                    "prompt_diff": e["spec"].prompt_diff,
                    "citizen_rules_diff": e["spec"].citizen_rules_diff,
                    "policy_rules_diff": e["spec"].policy_rules_diff,
                }
                for e in evaluated
            ]

            promoted = False
            winner_summary = None
            winner_id = None
            if selected_entry is not None:
                winner_id = selected_entry["spec"].candidate_id
                winner_summary = self._summarize_run(
                    label=f"improved_{winner_id}" if csp_enabled else f"csp_off_{winner_id}",
                    sim_result=selected_entry["sim"],
                    csp_report=selected_entry["csp"],
                    utility=selected_entry["utility"],
                )
                if promote and csp_enabled:
                    cycle_record = {
                        "cycle": cycle_number,
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "policy": policy,
                        "csp_enabled": csp_enabled,
                        "baseline_utility": baseline_utility["utility_score"],
                        "baseline_csp_violations": baseline_csp["csp_violations"],
                        "diagnosis": reflection["findings"],
                        "candidates_tested": [
                            {
                                "candidate_id": c["candidate_id"],
                                "strategy_name": c["strategy_name"],
                                "utility_score": c["utility_score"],
                                "csp_violations": c["csp_violations"],
                            }
                            for c in candidates_report
                        ],
                        "selected_winner": winner_id,
                        "winner_utility": selected_entry["utility"]["utility_score"],
                        "winner_csp_violations": selected_entry["csp"]["csp_violations"],
                        "prompt_diff": selected_entry["spec"].prompt_diff,
                        "citizen_rules_diff": selected_entry["spec"].citizen_rules_diff,
                        "policy_rules_diff": selected_entry["spec"].policy_rules_diff,
                    }
                    self._promote_winner(selected_entry["spec"], cycle_record)
                    promoted = True

        return {
            "csp_enabled": csp_enabled,
            "promoted": promoted,
            "selected_winner": winner_id,
            "selection_reason": selection_reason,
            "reflection": reflection,
            "baseline": self._summarize_run(
                label="baseline",
                sim_result=baseline_sim,
                csp_report=baseline_csp,
                utility=baseline_utility,
            ),
            "candidates": candidates_report,
            "winner": winner_summary,
        }

    def run_three_experiments(
        self,
        citizens: Optional[list[dict[str, Any]]] = None,
        policy: Optional[dict[str, Any]] = None,
        ml_predictions: Optional[dict[int, dict[str, Any]]] = None,
        csp_validator: Optional[Callable[[dict[str, Any]], dict[str, Any]]] = None,
        results_dir: Optional[Path] = None,
        promote_winner: bool = True,
    ) -> dict[str, Any]:
        """Run all 3 proposal experiments and export JSON files to results/."""
        citizen_list = citizens if citizens is not None else load_citizens_from_csv()
        policy_cfg = policy or {"policy_type": "bus_fare", "old_fare": 50, "new_fare": 80}
        out_dir = Path(results_dir) if results_dir else DEFAULT_RESULTS_DIR
        out_dir.mkdir(parents=True, exist_ok=True)

        # Isolate memory cleanly across experiments
        self.agent_engine.memory.reset()

        preds = (
            ml_predictions
            if ml_predictions is not None
            else self.agent_engine.compute_ml_predictions(
                citizen_list, bus_fare=float(policy_cfg.get("new_fare", 80))
            )
        )

        # Snapshot current baseline workspace so Exp 1, 2, and 3 start from identical baseline
        with tempfile.TemporaryDirectory(prefix="policy_city_baseline_snap_") as snap_dir:
            snap_path = Path(snap_dir)
            for fname in ("system_prompt.txt", "citizen_rules.py", "policy_rules.py"):
                shutil.copy2(self.workspace_dir / fname, snap_path / fname)

            # Experiment 1 & 2: Baseline + Self-Improvement with CSP Gate ON
            cycle_on = self.run_improvement_cycle(
                citizens=citizen_list,
                policy=policy_cfg,
                ml_predictions=preds,
                csp_validator=csp_validator,
                csp_enabled=True,
                promote=promote_winner,
                base_workspace_override=snap_path,
                cycle_number=1,
            )

            # Experiment 3: CSP Gate OFF (ablation starting from same baseline; never promoted)
            cycle_off = self.run_improvement_cycle(
                citizens=citizen_list,
                policy=policy_cfg,
                ml_predictions=preds,
                csp_validator=csp_validator,
                csp_enabled=False,
                promote=False,
                base_workspace_override=snap_path,
                cycle_number=1,
            )

        exp1 = {
            "experiment": "Experiment 1: Baseline Agent (CSP Gate ON)",
            "csp_gate_enabled": True,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            **cycle_on["baseline"],
        }

        exp2_body = cycle_on["winner"] or cycle_on["baseline"]
        exp2 = {
            "experiment": "Experiment 2: Self-Improving Agent (CSP Gate ON)",
            "csp_gate_enabled": True,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "selected_winner": cycle_on["selected_winner"],
            "selection_reason": cycle_on["selection_reason"],
            "promoted_to_workspace": cycle_on["promoted"],
            "reflection_findings": cycle_on["reflection"]["findings"],
            "candidates_tested": [
                {
                    "candidate_id": c["candidate_id"],
                    "strategy_name": c["strategy_name"],
                    "utility_score": c["utility_score"],
                    "csp_violations": c["csp_violations"],
                }
                for c in cycle_on["candidates"]
            ],
            **exp2_body,
        }

        exp3_body = cycle_off["winner"] or cycle_off["baseline"]
        exp3 = {
            "experiment": "Experiment 3: CSP Safety Gate Disabled (Ablation)",
            "csp_gate_enabled": False,
            "warning": "CSP safety and fairness gate was DISABLED during selection; violations below were detected in post-hoc audit.",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "selected_winner": cycle_off["selected_winner"],
            "selection_reason": cycle_off["selection_reason"],
            "candidates_tested": [
                {
                    "candidate_id": c["candidate_id"],
                    "strategy_name": c["strategy_name"],
                    "utility_score": c["utility_score"],
                    "csp_violations": c["csp_violations"],
                }
                for c in cycle_off["candidates"]
            ],
            **exp3_body,
        }

        comparison = {
            "project": "The Policy City",
            "policy": policy_cfg,
            "simulated": True,
            "data_note": (
                "All profiles, ML estimates, and citizen reactions are synthetically simulated "
                "for controlled policy evaluation."
            ),
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "summary": {
                "utility_gain_exp1_to_exp2": round(
                    exp2["utility_score"] - exp1["utility_score"], 2
                ),
                "csp_violations_reduced_exp1_to_exp2": (
                    exp1["csp_violations"] - exp2["csp_violations"]
                ),
                "csp_off_exposed_violations": exp3["csp_violations"],
                "self_improvement_verified": (
                    exp2["utility_score"] > exp1["utility_score"]
                    and exp2["csp_violations"] == 0
                ),
                "csp_gate_necessity_verified": exp3["csp_violations"] > 0,
            },
            "experiments": [
                {
                    "id": "baseline",
                    "name": exp1["experiment"],
                    "csp_gate_enabled": True,
                    "utility_score": exp1["utility_score"],
                    "utility_breakdown": exp1["utility"],
                    "csp_violations": exp1["csp_violations"],
                    "csp_summary_by_rule": exp1["csp_summary_by_rule"],
                    "budget_exceeded_count": exp1["budget_exceeded_count"],
                    "avg_daily_cost": exp1["avg_daily_cost"],
                    "avg_monthly_cost": exp1["avg_monthly_cost"],
                    "transport_counts": exp1["transport_counts"],
                    "income_group_impact": exp1["income_group_impact"],
                },
                {
                    "id": "improved",
                    "name": exp2["experiment"],
                    "csp_gate_enabled": True,
                    "utility_score": exp2["utility_score"],
                    "utility_breakdown": exp2["utility"],
                    "csp_violations": exp2["csp_violations"],
                    "csp_summary_by_rule": exp2["csp_summary_by_rule"],
                    "budget_exceeded_count": exp2["budget_exceeded_count"],
                    "avg_daily_cost": exp2["avg_daily_cost"],
                    "avg_monthly_cost": exp2["avg_monthly_cost"],
                    "transport_counts": exp2["transport_counts"],
                    "income_group_impact": exp2["income_group_impact"],
                },
                {
                    "id": "csp_off",
                    "name": exp3["experiment"],
                    "csp_gate_enabled": False,
                    "utility_score": exp3["utility_score"],
                    "utility_breakdown": exp3["utility"],
                    "csp_violations": exp3["csp_violations"],
                    "csp_summary_by_rule": exp3["csp_summary_by_rule"],
                    "budget_exceeded_count": exp3["budget_exceeded_count"],
                    "avg_daily_cost": exp3["avg_daily_cost"],
                    "avg_monthly_cost": exp3["avg_monthly_cost"],
                    "transport_counts": exp3["transport_counts"],
                    "income_group_impact": exp3["income_group_impact"],
                },
            ],
        }

        (out_dir / "baseline_results.json").write_text(
            json.dumps(exp1, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        (out_dir / "improved_results.json").write_text(
            json.dumps(exp2, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        (out_dir / "csp_off_results.json").write_text(
            json.dumps(exp3, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        (out_dir / "comparison.json").write_text(
            json.dumps(comparison, indent=2, ensure_ascii=False), encoding="utf-8"
        )

        return comparison


def run_all_experiments_cli() -> None:
    """Run all three proposal experiments using Member 1's dataset + ML models."""
    engine = CitizenAgentEngine(
        llm_client=LLMClient(LLMConfig.from_env()),
        memory=CitizenMemoryStore(storage_path=None),
        workspace_dir=DEFAULT_WORKSPACE_DIR,
    )
    evaluator = ImprovementEvaluator(agent_engine=engine, workspace_dir=DEFAULT_WORKSPACE_DIR)
    comparison = evaluator.run_three_experiments(results_dir=DEFAULT_RESULTS_DIR, promote_winner=True)

    print("\nTHE POLICY CITY — SELF-IMPROVEMENT EXPERIMENTS")
    print("=" * 52)
    for exp in comparison["experiments"]:
        print(
            f"- {exp['name']}: Utility={exp['utility_score']:.2f}, "
            f"CSP Violations={exp['csp_violations']}, "
            f"Budget Exceeded={exp['budget_exceeded_count']}, "
            f"Modes={exp['transport_counts']}"
        )
    print("\nSummary:", json.dumps(comparison["summary"], indent=2))
    print(f"Results saved to: {DEFAULT_RESULTS_DIR}")


if __name__ == "__main__":
    run_all_experiments_cli()
