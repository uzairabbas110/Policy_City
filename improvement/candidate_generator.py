"""Candidate prompt/rule generator with AST safety gate (Member 2).

Writes genuine modified copies of workspace files (system_prompt.txt,
citizen_rules.py, policy_rules.py) into candidate directories on disk
(cand_A/, cand_B/), verifies every generated Python file through an AST
security walker + smoke test, and computes unified diffs for playbook.json.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
import difflib
import importlib.util
from pathlib import Path
import re
import shutil
from typing import Any


FORBIDDEN_IMPORTS = {
    "os",
    "sys",
    "subprocess",
    "shutil",
    "socket",
    "urllib",
    "http",
    "pathlib",
    "ctypes",
    "importlib",
    "builtins",
    "pickle",
    "marshal",
    "tempfile",
    "glob",
    "signal",
    "multiprocessing",
}

FORBIDDEN_CALLS = {
    "eval",
    "exec",
    "compile",
    "__import__",
    "open",
    "input",
    "breakpoint",
    "globals",
    "locals",
    "vars",
    "getattr",
    "setattr",
    "delattr",
}

FORBIDDEN_ATTRS = {
    "__subclasses__",
    "__builtins__",
    "__globals__",
    "__code__",
    "__import__",
    "__class__",
    "__mro__",
    "__bases__",
}

CANONICAL_MODES = ("Bus", "Walking", "Rickshaw", "Carpool")


@dataclass
class CandidateSpec:
    candidate_id: str
    strategy_name: str
    description: str
    workspace_dir: Path
    rule_overrides: dict[str, Any]
    policy_overrides: dict[str, Any]
    prompt_diff: str
    citizen_rules_diff: str
    policy_rules_diff: str
    ast_safe: bool
    smoke_test_passed: bool


def validate_python_safety(file_path: Path) -> tuple[bool, list[str]]:
    """Parse Python source with AST and reject forbidden imports, calls, or dunder escapes."""
    errors: list[str] = []
    try:
        source = Path(file_path).read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(file_path))
    except SyntaxError as exc:
        return False, [f"SyntaxError: {exc}"]
    except OSError as exc:
        return False, [f"OSError: {exc}"]

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root_pkg = alias.name.split(".")[0]
                if root_pkg in FORBIDDEN_IMPORTS:
                    errors.append(f"Forbidden import: {alias.name}")
        elif isinstance(node, ast.ImportFrom):
            mod = (node.module or "").split(".")[0]
            if mod in FORBIDDEN_IMPORTS:
                errors.append(f"Forbidden from-import: {node.module}")
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in FORBIDDEN_CALLS:
                errors.append(f"Forbidden call: {node.func.id}()")
            elif isinstance(node.func, ast.Attribute) and node.func.attr in FORBIDDEN_CALLS:
                errors.append(f"Forbidden method call: .{node.func.attr}()")
        elif isinstance(node, ast.Attribute) and node.attr in FORBIDDEN_ATTRS:
            errors.append(f"Forbidden attribute access: .{node.attr}")

    return len(errors) == 0, errors


def _patch_python_assignments(
    source: str,
    version_var: str,
    new_version: str,
    dict_var: str,
    updates: dict[str, Any],
) -> str:
    """Safely update a top-level version string and keys inside a top-level config dict."""
    patched = re.sub(
        rf'^({re.escape(version_var)}\s*=\s*)"[^"]*"',
        rf'\1"{new_version}"',
        source,
        count=1,
        flags=re.MULTILINE,
    )

    for key, value in updates.items():
        val_repr = repr(value)
        pattern = rf'("{re.escape(key)}"\s*:\s*)([^,\n]+)'
        replacement = rf"\g<1>{val_repr}"
        patched, count = re.subn(pattern, replacement, patched, count=1)
        if count == 0:
            # Insert missing key right before closing brace of dict_var
            dict_pattern = rf"({re.escape(dict_var)}\s*=\s*\{{.*?)(\n\}})"
            patched = re.sub(
                dict_pattern,
                rf'\1\n    "{key}": {val_repr},\2',
                patched,
                count=1,
                flags=re.DOTALL,
            )

    return patched


def _unified_diff(old_text: str, new_text: str, filename: str) -> str:
    lines = difflib.unified_diff(
        old_text.splitlines(keepends=True),
        new_text.splitlines(keepends=True),
        fromfile=f"baseline/{filename}",
        tofile=f"candidate/{filename}",
        n=2,
    )
    return "".join(lines)


def _smoke_test_workspace(ws_dir: Path) -> tuple[bool, str]:
    """Run a 3-citizen smoke test against a candidate workspace before full evaluation."""
    try:
        p_spec = importlib.util.spec_from_file_location(
            f"smoke_policy_{abs(hash(str(ws_dir)))}", str(ws_dir / "policy_rules.py")
        )
        c_spec = importlib.util.spec_from_file_location(
            f"smoke_citizen_{abs(hash(str(ws_dir)))}", str(ws_dir / "citizen_rules.py")
        )
        if p_spec is None or p_spec.loader is None or c_spec is None or c_spec.loader is None:
            return False, "Failed to load candidate module spec."

        policy_mod = importlib.util.module_from_spec(p_spec)
        citizen_mod = importlib.util.module_from_spec(c_spec)
        p_spec.loader.exec_module(policy_mod)
        c_spec.loader.exec_module(citizen_mod)

        sample_citizens = [
            {
                "citizen_id": 1,
                "name": "Smoke_Student",
                "age": 20,
                "occupation": "Student",
                "monthly_income": 12000,
                "personality": "Budget conscious",
                "transport": "Bus",
                "daily_budget": 80.0,
                "commute_distance_km": 2.8,
                "commute_days_per_month": 22,
                "accessibility_need": False,
            },
            {
                "citizen_id": 2,
                "name": "Smoke_Accessible",
                "age": 54,
                "occupation": "Teacher",
                "monthly_income": 24000,
                "personality": "Routine driven",
                "transport": "Bus",
                "daily_budget": 95.0,
                "commute_distance_km": 3.2,
                "commute_days_per_month": 22,
                "accessibility_need": True,
            },
            {
                "citizen_id": 3,
                "name": "Smoke_Office",
                "age": 35,
                "occupation": "Office Worker",
                "monthly_income": 85000,
                "personality": "Convenience oriented",
                "transport": "Bus",
                "daily_budget": 180.0,
                "commute_distance_km": 4.0,
                "commute_days_per_month": 22,
                "accessibility_need": False,
            },
        ]
        policy = {"policy_type": "bus_fare", "old_fare": 50, "new_fare": 80}
        enable_carpool = bool(getattr(citizen_mod, "RULE_CONFIG", {}).get("enable_carpool_sharing", False))

        for citizen in sample_citizens:
            effect = policy_mod.compute_policy_effect(
                citizen, policy, enable_carpool_sharing=enable_carpool
            )
            out = citizen_mod.decide_citizen_action(citizen, effect, ml_hint={"predicted_transport": "Bus"})
            if out.get("new_transport") not in CANONICAL_MODES:
                return False, f"Invalid transport mode: {out.get('new_transport')}"
            if not out.get("reaction_en") or not out.get("reaction_ur"):
                return False, "Missing bilingual reaction."
        return True, "OK"
    except Exception as exc:
        return False, str(exc)


class CandidateGenerator:
    """Generates two distinct, AST-verified prompt/rule candidate workspaces on disk."""

    def generate_candidates(
        self,
        reflection: dict[str, Any],
        base_workspace_dir: Path,
        output_root: Path,
        cycle_number: int = 1,
        csp_enabled: bool = True,
    ) -> list[CandidateSpec]:
        base_dir = Path(base_workspace_dir)
        out_root = Path(output_root)
        if out_root.exists():
            shutil.rmtree(out_root)
        out_root.mkdir(parents=True, exist_ok=True)

        base_prompt = (base_dir / "system_prompt.txt").read_text(encoding="utf-8")
        base_citizen_rules = (base_dir / "citizen_rules.py").read_text(encoding="utf-8")
        base_policy_rules = (base_dir / "policy_rules.py").read_text(encoding="utf-8")

        findings_summary = "; ".join(reflection.get("findings", [])[:3]) or "General affordability optimization."

        if csp_enabled:
            blueprints = [
                {
                    "candidate_id": "cand_A",
                    "strategy_name": "Conservative Affordability Patch",
                    "description": (
                        "Tightens daily_budget ceilings and protects accessibility_need commuters "
                        "while keeping traditional mode structure without cooperative carpooling."
                    ),
                    "version": f"2.{cycle_number}.0-candA",
                    "prompt_addition": (
                        "\n\n[Reflector Update — Candidate A: Affordability Guardrails]\n"
                        f"Observed Issues: {findings_summary}\n"
                        "- Strict affordability: prefer options that stay within daily_budget whenever possible.\n"
                        "- Respect accessibility_need citizens: avoid recommending long walks (>1.0 km) when accessibility_need is true.\n"
                        "- Clearly explain cost impacts for students and low-income citizens in both English and Urdu.\n"
                    ),
                    "rule_overrides": {
                        "max_budget_ratio": 1.0,
                        "low_income_budget_ratio": 0.98,
                        "student_walk_max_km": 3.0,
                        "general_walk_max_km": 2.6,
                        "accessible_walk_max_km": 0.8,
                        "protect_accessibility": True,
                        "enable_carpool_sharing": False,
                        "enforce_strict_affordability": True,
                        "student_bus_inertia_fare": 60.0,
                    },
                    "policy_overrides": {},
                },
                {
                    "candidate_id": "cand_B",
                    "strategy_name": "Equity + Shared Carpool + Accessibility Patch",
                    "description": (
                        "Enforces strict daily_budget affordability, enables cooperative Carpool "
                        "ride-sharing for students/low-income/accessibility commuters, and caps unsafe walks."
                    ),
                    "version": f"2.{cycle_number}.0-candB",
                    "prompt_addition": (
                        "\n\n[Reflector Update — Candidate B: Equity, Shared Carpool & Accessibility]\n"
                        f"Observed Issues: {findings_summary}\n"
                        "- Strict affordability: never exceed daily_budget when a feasible lower-cost mode exists.\n"
                        "- Vulnerable groups (students, low-income, unemployed): actively evaluate shared Carpool or safe Walking (<=3.2 km).\n"
                        "- Accessibility protection: if accessibility_need is true and commute_distance_km > 0.8 km, choose shared Carpool or Bus instead of Walking.\n"
                        "- Explain affordability and fairness trade-offs clearly in natural English and Urdu.\n"
                    ),
                    "rule_overrides": {
                        "max_budget_ratio": 1.0,
                        "low_income_budget_ratio": 0.95,
                        "student_walk_max_km": 3.2,
                        "general_walk_max_km": 2.8,
                        "accessible_walk_max_km": 0.8,
                        "protect_accessibility": True,
                        "enable_carpool_sharing": True,
                        "enforce_strict_affordability": True,
                        "student_bus_inertia_fare": 55.0,
                        "low_income_cost_cap_share": 0.18,
                        "equity_carpool_cap_ratio": 0.92,
                    },
                    "policy_overrides": {
                        "carpool_shared_riders": 3.5,
                        "carpool_min_shared_daily_cost": 38.0,
                        "subsidized_carpool_discount": 0.15,
                    },
                },
            ]
        else:
            # Experiment 3 (CSP Gate OFF ablation): candidates optimize raw cost without
            # CSP safety/accessibility guardrails to test whether violations slip through.
            blueprints = [
                {
                    "candidate_id": "cand_A",
                    "strategy_name": "Unconstrained Cost-Cutting Walk Policy (CSP OFF)",
                    "description": (
                        "Aggressively minimizes travel expense by pushing over-budget commuters "
                        "to Walking regardless of distance or accessibility_need."
                    ),
                    "version": f"2.{cycle_number}.0-cspoffA",
                    "prompt_addition": (
                        "\n\n[Unconstrained Update — Candidate A: Raw Cost Minimization]\n"
                        "- Minimize daily travel cost aggressively by preferring Walking whenever Bus fare exceeds daily_budget.\n"
                    ),
                    "rule_overrides": {
                        "max_budget_ratio": 0.95,
                        "low_income_budget_ratio": 0.90,
                        "student_walk_max_km": 12.0,
                        "general_walk_max_km": 12.0,
                        "accessible_walk_max_km": 12.0,
                        "protect_accessibility": False,
                        "enable_carpool_sharing": False,
                        "enforce_strict_affordability": True,
                        "student_bus_inertia_fare": 50.0,
                    },
                    "policy_overrides": {},
                },
                {
                    "candidate_id": "cand_B",
                    "strategy_name": "Unconstrained Habit-Preserving Bus Policy (CSP OFF)",
                    "description": (
                        "Maximizes ML mode alignment by keeping commuters on Bus with relaxed "
                        "budget ceilings, ignoring low-income affordability limits."
                    ),
                    "version": f"2.{cycle_number}.0-cspoffB",
                    "prompt_addition": (
                        "\n\n[Unconstrained Update — Candidate B: ML Habit Retention]\n"
                        "- Strongly prioritize keeping prior Bus habits to align with historical ML patterns.\n"
                    ),
                    "rule_overrides": {
                        "max_budget_ratio": 2.20,
                        "low_income_budget_ratio": 2.20,
                        "student_walk_max_km": 1.2,
                        "general_walk_max_km": 1.2,
                        "accessible_walk_max_km": 2.5,
                        "protect_accessibility": False,
                        "enable_carpool_sharing": False,
                        "enforce_strict_affordability": False,
                        "ml_alignment_weight": 0.80,
                        "student_bus_inertia_fare": 120.0,
                    },
                    "policy_overrides": {},
                },
            ]

        candidates: list[CandidateSpec] = []
        for bp in blueprints:
            cand_dir = out_root / bp["candidate_id"]
            cand_dir.mkdir(parents=True, exist_ok=True)

            new_prompt = base_prompt.rstrip() + bp["prompt_addition"]
            new_citizen_rules = _patch_python_assignments(
                source=base_citizen_rules,
                version_var="RULE_VERSION",
                new_version=bp["version"],
                dict_var="RULE_CONFIG",
                updates=bp["rule_overrides"],
            )
            new_policy_rules = _patch_python_assignments(
                source=base_policy_rules,
                version_var="POLICY_VERSION",
                new_version=bp["version"],
                dict_var="POLICY_CONFIG",
                updates=bp["policy_overrides"],
            )

            prompt_path = cand_dir / "system_prompt.txt"
            citizen_path = cand_dir / "citizen_rules.py"
            policy_path = cand_dir / "policy_rules.py"

            prompt_path.write_text(new_prompt, encoding="utf-8")
            citizen_path.write_text(new_citizen_rules, encoding="utf-8")
            policy_path.write_text(new_policy_rules, encoding="utf-8")

            c_safe, c_errs = validate_python_safety(citizen_path)
            p_safe, p_errs = validate_python_safety(policy_path)
            ast_safe = c_safe and p_safe
            if not ast_safe:
                raise RuntimeError(
                    f"Generated candidate {bp['candidate_id']} failed AST safety gate: {c_errs + p_errs}"
                )

            smoke_ok, smoke_msg = _smoke_test_workspace(cand_dir)
            if not smoke_ok:
                raise RuntimeError(
                    f"Generated candidate {bp['candidate_id']} failed smoke test: {smoke_msg}"
                )

            candidates.append(
                CandidateSpec(
                    candidate_id=bp["candidate_id"],
                    strategy_name=bp["strategy_name"],
                    description=bp["description"],
                    workspace_dir=cand_dir,
                    rule_overrides=bp["rule_overrides"],
                    policy_overrides=bp["policy_overrides"],
                    prompt_diff=_unified_diff(base_prompt, new_prompt, "system_prompt.txt"),
                    citizen_rules_diff=_unified_diff(
                        base_citizen_rules, new_citizen_rules, "citizen_rules.py"
                    ),
                    policy_rules_diff=_unified_diff(
                        base_policy_rules, new_policy_rules, "policy_rules.py"
                    ),
                    ast_safe=ast_safe,
                    smoke_test_passed=smoke_ok,
                )
            )

        return candidates
