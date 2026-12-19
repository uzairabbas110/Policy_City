"""Automated test suite for Member 2: AI Citizen Agents & Self-Improvement Loop.

Runs offline using the deterministic Mock LLM provider and Member 1's actual
dataset/citizens.csv (plus Member 1's trained ML models when installed).
Execute from repository root:
    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agents.agents import CANONICAL_MODES, CitizenAgentEngine, load_citizens_from_csv
from agents.citizen_memory import CitizenMemoryStore
from agents.llm_client import LLMClient, LLMConfig
from improvement.candidate_generator import CandidateGenerator, validate_python_safety
from improvement.evaluator import ImprovementEvaluator, default_csp_validator
from improvement.reflector import PolicyReflector

WORKSPACE_DIR = ROOT / "workspace"
DATASET_PATH = ROOT / "dataset" / "citizens.csv"


def _copy_baseline_workspace(dst: Path) -> Path:
    """Create an isolated baseline v1.0 workspace copy for tests."""
    dst.mkdir(parents=True, exist_ok=True)
    for fname in ("system_prompt.txt", "citizen_rules.py", "policy_rules.py", "playbook.json"):
        shutil.copy2(WORKSPACE_DIR / fname, dst / fname)
    # Ensure baseline v1.0 rule config even after experiments have promoted workspace/
    citizen_path = dst / "citizen_rules.py"
    citizen_src = citizen_path.read_text(encoding="utf-8")
    if '"enable_carpool_sharing": True' in citizen_src or '"enforce_strict_affordability": True' in citizen_src:
        # Reset baseline flags cleanly for repeatable unit testing
        import re

        resets = {
            "max_budget_ratio": 1.45,
            "low_income_budget_ratio": 1.40,
            "student_walk_max_km": 2.2,
            "general_walk_max_km": 2.0,
            "accessible_walk_max_km": 2.5,
            "protect_accessibility": False,
            "enable_carpool_sharing": False,
            "enforce_strict_affordability": False,
            "student_bus_inertia_fare": 95.0,
        }
        for key, val in resets.items():
            citizen_src = re.sub(
                rf'("{key}"\s*:\s*)([^,\n]+)',
                rf"\g<1>{val!r}",
                citizen_src,
                count=1,
            )
        citizen_src = re.sub(
            r'^(RULE_VERSION\s*=\s*)"[^"]*"',
            r'\1"1.0.0"',
            citizen_src,
            count=1,
            flags=re.MULTILINE,
        )
        citizen_path.write_text(citizen_src, encoding="utf-8")

        prompt_path = dst / "system_prompt.txt"
        prompt_text = prompt_path.read_text(encoding="utf-8")
        marker = "\n\n[Reflector Update"
        if marker in prompt_text:
            prompt_path.write_text(prompt_text.split(marker)[0] + "\n", encoding="utf-8")

    return dst


class TestMember2AgentsAndImprovement(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.citizens = load_citizens_from_csv(DATASET_PATH)
        cls.policy = {"policy_type": "bus_fare", "old_fare": 50, "new_fare": 80}

    def test_1_schema_and_bilingual_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_baseline_workspace(Path(tmp) / "workspace")
            engine = CitizenAgentEngine(
                llm_client=LLMClient(LLMConfig(provider="mock")),
                memory=CitizenMemoryStore(storage_path=None),
                workspace_dir=ws,
                max_hero_citizens=10,
            )
            result = engine.simulate_policy(self.citizens, self.policy, record_memory=False)

            self.assertEqual(result["total_citizens"], 200)
            self.assertTrue(result["simulated"])
            self.assertEqual(len(result["hero_citizen_ids"]), 10)
            self.assertEqual(
                sum(result["transport_counts"].values()),
                result["total_citizens"],
            )

            for d in result["decisions"]:
                self.assertIn(d["new_transport"], CANONICAL_MODES)
                self.assertIn(d["sentiment"], ("positive", "neutral", "negative"))
                self.assertTrue(d["reaction_en"].strip())
                self.assertTrue(d["reaction_ur"].strip())
                # Verify Urdu Unicode characters exist in reaction_ur
                self.assertTrue(any("\u0600" <= ch <= "\u06FF" for ch in d["reaction_ur"]))

    def test_2_memory_persistence_and_reset(self):
        with tempfile.TemporaryDirectory() as tmp:
            mem_path = Path(tmp) / "memory_store.json"
            store = CitizenMemoryStore(storage_path=mem_path, max_events=3, max_chat_turns=3)
            store.record_policy_event(
                1,
                self.policy,
                {
                    "old_transport": "Bus",
                    "new_transport": "Carpool",
                    "new_daily_cost": 75.0,
                    "budget_exceeded": False,
                    "sentiment": "neutral",
                    "reaction_en": "[Simulated] Switched to Carpool.",
                },
            )
            store.record_chat_turn(1, "How is the fare hike?", "It is tough.", "یہ مشکل ہے۔")

            reloaded = CitizenMemoryStore(storage_path=mem_path)
            self.assertIn("Carpool", reloaded.get_context_summary(1))
            self.assertEqual(len(reloaded.get_chat_history(1)), 2)

            reloaded.reset()
            self.assertFalse(mem_path.exists())
            self.assertEqual(reloaded.get_chat_history(1), [])

    def test_3_live_citizen_chat(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_baseline_workspace(Path(tmp) / "workspace")
            engine = CitizenAgentEngine(
                llm_client=LLMClient(LLMConfig(provider="mock")),
                memory=CitizenMemoryStore(storage_path=Path(tmp) / "mem.json"),
                workspace_dir=ws,
            )
            reply = engine.chat_with_citizen(
                self.citizens[3],
                "Why did you change how you travel after the bus fare went to Rs. 80?",
                latest_policy=self.policy,
            )
            self.assertTrue(reply["simulated"])
            self.assertTrue(reply["reply_en"].strip())
            self.assertTrue(any("\u0600" <= ch <= "\u06FF" for ch in reply["reply_ur"]))
            self.assertEqual(len(engine.memory.get_chat_history(self.citizens[3]["citizen_id"])), 2)

    def test_4_ast_safety_gate(self):
        ok_c, errs_c = validate_python_safety(WORKSPACE_DIR / "citizen_rules.py")
        ok_p, errs_p = validate_python_safety(WORKSPACE_DIR / "policy_rules.py")
        self.assertTrue(ok_c, f"workspace/citizen_rules.py failed AST gate: {errs_c}")
        self.assertTrue(ok_p, f"workspace/policy_rules.py failed AST gate: {errs_p}")

        with tempfile.TemporaryDirectory() as tmp:
            bad_import = Path(tmp) / "bad_import.py"
            bad_import.write_text("import os\nx = 1\n", encoding="utf-8")
            safe, errs = validate_python_safety(bad_import)
            self.assertFalse(safe)
            self.assertTrue(any("Forbidden import" in e for e in errs))

            bad_call = Path(tmp) / "bad_call.py"
            bad_call.write_text("def f():\n    return eval('1+1')\n", encoding="utf-8")
            safe, errs = validate_python_safety(bad_call)
            self.assertFalse(safe)
            self.assertTrue(any("Forbidden call" in e for e in errs))

            bad_syntax = Path(tmp) / "bad_syntax.py"
            bad_syntax.write_text("def broken(:\n", encoding="utf-8")
            safe, errs = validate_python_safety(bad_syntax)
            self.assertFalse(safe)
            self.assertTrue(any("SyntaxError" in e for e in errs))

    def test_5_genuine_candidate_file_mutations(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_baseline_workspace(Path(tmp) / "workspace")
            engine = CitizenAgentEngine(
                llm_client=LLMClient(LLMConfig(provider="mock")),
                memory=CitizenMemoryStore(storage_path=None),
                workspace_dir=ws,
            )
            sim = engine.simulate_policy(self.citizens, self.policy, record_memory=False)
            csp = default_csp_validator(sim)
            loaded = engine.load_workspace(ws)
            reflection = PolicyReflector().analyze(
                sim,
                csp,
                loaded.system_prompt,
                dict(loaded.citizen_rules.RULE_CONFIG),
            )
            candidates = CandidateGenerator().generate_candidates(
                reflection=reflection,
                base_workspace_dir=ws,
                output_root=Path(tmp) / "candidates",
                csp_enabled=True,
            )
            self.assertEqual(len(candidates), 2)
            for cand in candidates:
                self.assertTrue(cand.workspace_dir.exists())
                self.assertTrue((cand.workspace_dir / "system_prompt.txt").exists())
                self.assertTrue((cand.workspace_dir / "citizen_rules.py").exists())
                self.assertTrue(cand.ast_safe)
                self.assertTrue(cand.smoke_test_passed)
                self.assertTrue(cand.prompt_diff.strip())
                self.assertTrue(cand.citizen_rules_diff.strip())

    def test_6_self_improvement_gain_and_csp_off_ablation(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_baseline_workspace(Path(tmp) / "workspace")
            results_dir = Path(tmp) / "results"
            engine = CitizenAgentEngine(
                llm_client=LLMClient(LLMConfig(provider="mock")),
                memory=CitizenMemoryStore(storage_path=None),
                workspace_dir=ws,
            )
            evaluator = ImprovementEvaluator(agent_engine=engine, workspace_dir=ws)
            comparison = evaluator.run_three_experiments(
                citizens=self.citizens,
                policy=self.policy,
                results_dir=results_dir,
                promote_winner=True,
            )

            # Verify all 4 result JSON artifacts exist
            for fname in (
                "baseline_results.json",
                "improved_results.json",
                "csp_off_results.json",
                "comparison.json",
            ):
                self.assertTrue((results_dir / fname).exists(), f"Missing {fname}")

            exp_by_id = {e["id"]: e for e in comparison["experiments"]}
            self.assertGreater(exp_by_id["baseline"]["csp_violations"], 0)
            self.assertEqual(exp_by_id["improved"]["csp_violations"], 0)
            self.assertGreater(
                exp_by_id["improved"]["utility_score"],
                exp_by_id["baseline"]["utility_score"],
            )
            self.assertGreater(exp_by_id["csp_off"]["csp_violations"], 0)
            self.assertTrue(comparison["summary"]["self_improvement_verified"])
            self.assertTrue(comparison["summary"]["csp_gate_necessity_verified"])

            # Verify playbook.json updated with winning cycle and real diffs
            playbook = json.loads((ws / "playbook.json").read_text(encoding="utf-8"))
            self.assertGreaterEqual(len(playbook["cycles"]), 1)
            self.assertEqual(playbook["cycles"][-1]["winner_csp_violations"], 0)
            self.assertTrue(playbook["cycles"][-1]["prompt_diff"].strip())

    def test_7_llm_malformed_json_graceful_fallback(self):
        class BrokenLLMClient(LLMClient):
            def _dispatch(self, messages, force_json=True, mock_fn=None):
                return "not valid json at all"

        client = BrokenLLMClient(LLMConfig(provider="ollama"))
        fallback = {
            "new_transport": "Carpool",
            "sentiment": "neutral",
            "reaction_en": "[Simulated] Fallback EN",
            "reaction_ur": "[نقلی] متبادل اردو",
            "reasoning_tags": ["fallback"],
        }
        payload, source = client.generate_decision_json("sys", "user", fallback)
        self.assertEqual(source, "rules_fallback")
        self.assertEqual(payload["new_transport"], "Carpool")
        self.assertGreaterEqual(client.fallback_count, 1)

    def test_8_member4_integrations_contract_and_schemas(self):
        """Verify 100% compatibility with seharbuilds's integrations.py & schemas.py."""
        import inspect
        import agents.agents as agents_mod
        import improvement.reflector as reflector_mod

        # 1. Exact function signatures expected by seharbuilds's integrations.py
        expected_agents = {
            "agents_available": [],
            "react": ["citizen", "policy", "outcome"],
            "chat": ["citizen", "message", "context"],
        }
        for fn_name, params in expected_agents.items():
            fn = getattr(agents_mod, fn_name, None)
            self.assertTrue(callable(fn), f"Missing agents.{fn_name}")
            sig = inspect.signature(fn)
            for p in params:
                self.assertIn(p, sig.parameters)

        expected_improvement = {
            "improvement_available": [],
            "run_improvement": ["context"],
        }
        for fn_name, params in expected_improvement.items():
            fn = getattr(reflector_mod, fn_name, None)
            self.assertTrue(callable(fn), f"Missing reflector.{fn_name}")
            sig = inspect.signature(fn)
            for p in params:
                self.assertIn(p, sig.parameters)

        self.assertTrue(agents_mod.agents_available())
        self.assertTrue(reflector_mod.improvement_available())

        # 2. Citizen matching Member 4's schemas.CitizenView (optional None fields, RideShare, Car, is_llm_agent)
        m4_citizen = {
            "citizen_id": 999,
            "name": "Ali",
            "age": 22,
            "occupation": "Student",
            "monthly_income": 15000.0,
            "personality": "Budget conscious",
            "transport": "RideShare",
            "baseline_transport": "Bus",
            "daily_budget": 100.0,
            "daily_transport_cost": 80.0,
            "family_situation": "With family",
            "daily_routine": None,
            "commute_distance_km": None,
            "is_llm_agent": True,
        }
        reaction = agents_mod.react(
            citizen=m4_citizen,
            policy={"policy": "bus_fare", "old_fare": 50.0, "new_fare": 80.0},
            outcome={
                "current_transport": "RideShare",
                "baseline_transport": "Bus",
                "daily_transport_cost": 80.0,
                "current_fare": 80.0,
                "change": None,
            },
        )
        self.assertIsInstance(reaction, dict)
        self.assertTrue(isinstance(reaction.get("reaction"), str) and reaction["reaction"].strip())
        self.assertTrue(reaction.get("reaction_en"))
        self.assertTrue(reaction.get("reaction_ur"))

        chat_out = agents_mod.chat(
            citizen=m4_citizen,
            message="How did the Rs. 80 bus fare affect you?",
            context={
                "history": [{"role": "user", "content": "Hello"}, {"role": "citizen", "content": "Hi"}],
                "current_fare": 80.0,
                "baseline_fare": 50.0,
                "last_policy": {"policy": "bus_fare", "old_fare": 50.0, "new_fare": 80.0},
                "last_change": None,
            },
        )
        self.assertIsInstance(chat_out, dict)
        self.assertTrue(isinstance(chat_out.get("reply"), str) and chat_out["reply"].strip())

        # 3. run_improvement() must call context["csp_validate"](proposed_modes, old_fare, new_fare)
        #    and enforce winner is None or winner["csp_passed"] is True
        csp_calls = []

        def fake_m4_csp_validate(proposed_modes, old_fare, new_fare):
            csp_calls.append((len(proposed_modes), old_fare, new_fare))
            # Verify no raw "Carpool" leaks into Member 4's normalize_mode()
            self.assertNotIn("Carpool", proposed_modes.values())
            # Pass only when RideShare is present (simulating Candidate B passing CSP)
            has_rideshare = "RideShare" in proposed_modes.values()
            if has_rideshare:
                return {"passed": True, "insufficient_evidence": False, "violations": [], "fairness": {}}
            return {
                "passed": False,
                "insufficient_evidence": False,
                "violations": [{"constraint": "A3_affordability", "scope": "citizen", "message": "Over budget", "count": 5}],
                "fairness": {},
            }

        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_baseline_workspace(Path(tmp) / "workspace")
            res_dir = Path(tmp) / "results"
            imp_out = reflector_mod.run_improvement(
                context={
                    "dataset_path": str(DATASET_PATH),
                    "current_fare": 80.0,
                    "baseline_fare": 50.0,
                    "last_policy": {"policy": "bus_fare", "old_fare": 50.0, "new_fare": 80.0},
                    "results_dir": str(res_dir),
                    "workspace_dir": str(ws),
                    "csp_validate": fake_m4_csp_validate,
                }
            )
            self.assertGreaterEqual(len(csp_calls), 3)  # baseline + cand_A + cand_B
            self.assertIsInstance(imp_out["winner"], dict)
            self.assertTrue(imp_out["winner"]["csp_passed"])
            # Member 2 writes only baseline_results.json & improved_results.json in API mode
            self.assertTrue((res_dir / "baseline_results.json").exists())
            self.assertTrue((res_dir / "improved_results.json").exists())
            self.assertFalse((res_dir / "csp_off_results.json").exists())

        # 4. Fail-closed check: if Member 4's csp_validate rejects all candidates, winner MUST be None
        def strict_reject_csp(proposed_modes, old_fare, new_fare):
            return {
                "passed": False,
                "insufficient_evidence": False,
                "violations": [{"constraint": "F1_low_income_retention", "scope": "group", "message": "Low retention", "count": 1}],
                "fairness": {},
            }

        with tempfile.TemporaryDirectory() as tmp:
            ws = _copy_baseline_workspace(Path(tmp) / "workspace")
            res_dir = Path(tmp) / "results"
            imp_rejected = reflector_mod.run_improvement(
                context={
                    "dataset_path": str(DATASET_PATH),
                    "current_fare": 80.0,
                    "baseline_fare": 50.0,
                    "results_dir": str(res_dir),
                    "workspace_dir": str(ws),
                    "csp_validate": strict_reject_csp,
                }
            )
            self.assertIsNone(imp_rejected["winner"])


if __name__ == "__main__":
    unittest.main()
