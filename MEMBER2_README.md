# The Policy City — Member 2: AI Citizen Agents & Self-Improvement Loop

This module implements the bilingual AI citizen agents, per-citizen episodic memory,
editable prompt/rule workspace, AST-verified candidate generation, and CSP-gated
self-improvement loop for **The Policy City**.

## Scope & Owned Files (Branch: `feature/ai-agents`)

```text
Policy_City/
├── agents/
│   ├── __init__.py
│   ├── llm_client.py            # Provider-agnostic LLM client (Ollama / OpenAI-compat / Mock)
│   ├── citizen_memory.py        # Per-citizen rolling policy & chat memory
│   └── agents.py                # Two-tier Hero LLM + Rule/ML Crowd engine + live chat
├── improvement/
│   ├── __init__.py
│   ├── reflector.py             # Deterministic telemetry audit + optional LLM root-cause notes
│   ├── candidate_generator.py   # Writes 2 real candidate dirs (cand_A/, cand_B/) + AST safety gate
│   └── evaluator.py             # Benchmarks Baseline vs Cand A vs Cand B + promotes winner
├── workspace/
│   ├── system_prompt.txt        # Versioned bilingual Urdu + English LLM system prompt
│   ├── citizen_rules.py         # Declarative RULE_CONFIG + deterministic crowd rules
│   ├── policy_rules.py          # Bus-fare return-commute cost math (aligned with Member 1)
│   └── playbook.json            # Versioned ledger of winning prompt/rule diffs & scores
├── results/
│   ├── baseline_results.json    # Experiment 1: Baseline Agent (CSP Gate ON)
│   ├── improved_results.json    # Experiment 2: Self-Improved Agent (CSP Gate ON)
│   ├── csp_off_results.json     # Experiment 3: CSP Gate Disabled (Ablation)
│   └── comparison.json          # Side-by-side summary for Member 3 ImpactDashboard.jsx
├── tests/
│   └── test_agents.py           # Offline unit, AST-safety, and 3-experiment E2E tests
└── MEMBER2_README.md            # Integration guide for Member 4 & Member 3
```

No files belonging to Member 1 (`dataset/`, `ml/`, `models/`, `reports/`, `docs/`,
`requirements.txt`, `tests/test_ml_models.py`), Member 3 (`frontend/`), or Member 4
(`backend/`) are modified.

## Alignment with Member 1 & Member 4 (`seharbuilds`) Contracts

- **Transport mode normalization:** Handles both Member 1's labels (`Bus`, `Walking`, `Rickshaw`,
  `Carpool`) and Member 4's `transport.py` labels (`Bus`, `Walking`, `Rickshaw`, `RideShare`, `Car`).
  When calling Member 4's `context["csp_validate"]`, `"Carpool"` is mapped cleanly to `"RideShare"`.
- **Citizen schema fields:** Accepts both Member 1's extended columns (`family_status`,
  `preferred_transport`, `accessibility_need`, `commute_days_per_month`) and Member 4's
  `schemas.Citizen` / `CitizenView` fields (`family_situation`, `baseline_transport`,
  `daily_transport_cost`, `is_llm_agent`, nullable `commute_distance_km` / `daily_routine`).
- **Fare convention:** `old_fare` / `new_fare` are one-way bus fares (`fare * 2` daily return cost),
  matching both `ml/generate_dataset.py` and Member 4's `TRIPS_PER_DAY = 2`.
- **Direct ML integration:** `CitizenAgentEngine.compute_ml_predictions()` loads Member 1's
  `ml.ml_models.get_models()` automatically using vectorized batch inference.

## Member 4 (`integrations.py`) Direct Module Contract

Member 2 exports the exact top-level functions checked by Member 4's `integrations.py`:

### `agents/agents.py` (`AGENTS_CONTRACT`)
```python
agents_available() -> bool
react(citizen: dict, policy: dict | None, outcome: dict) -> dict   # includes "reaction", "reaction_en", "reaction_ur"
chat(citizen: dict, message: str, context: dict) -> dict           # includes non-empty "reply", "reply_en", "reply_ur"
```

### `improvement/reflector.py` (`IMPROVEMENT_CONTRACT`)
```python
improvement_available() -> bool
run_improvement(context: dict) -> dict
# Calls context["csp_validate"](proposed_modes, old_fare, new_fare), enforces winner["csp_passed"] is True
# (or returns winner=None fail-closed), and writes only Member 2's owned files
# (baseline_results.json, improved_results.json) into context["results_dir"].
```

> **Note for Member 4 (`seharbuilds`):** `integrations.py` currently sets
> `AGENTS_MODULE = "backend.agents.agents"` and `IMPROVEMENT_MODULE = "backend.improvement.reflector"`.
> Since Member 1 & Member 2 follow the repo-root package layout (`ml/`, `agents/`, `improvement/`),
> updating those two constants in `integrations.py` to `"agents.agents"` and `"improvement.reflector"`
> (once Member 4's 10 backend files are placed inside `backend/`) connects Member 2 immediately with
> zero file movement or merge conflicts.

## Environment Configuration (`.env`)

Member 2 requires **no extra Python packages** beyond Member 1's `requirements.txt`.
Switch LLM providers cleanly via environment variables:

```env
# Option 1 (default): Deterministic offline mock (fast CI & offline demos)
LLM_PROVIDER=mock

# Option 2: Local small pretrained multilingual LLM via Ollama
LLM_PROVIDER=ollama
LLM_MODEL=qwen2.5:3b
OLLAMA_BASE_URL=http://localhost:11434

# Option 3: OpenAI-compatible API (Groq / Gemini / OpenRouter)
LLM_PROVIDER=openai_compat
LLM_API_BASE=https://api.groq.com/openai/v1
LLM_API_KEY=your_api_key_here
LLM_MODEL=llama-3.1-8b-instant
```

## Integration Interface for Member 4 (`backend/simulation.py` & `api_routes.py`)

### 1. Simulate a Policy (`POST /api/policy/apply`)
```python
from agents.agents import get_agent_engine, load_citizens_from_csv

engine = get_agent_engine()
citizens = load_citizens_from_csv()  # or Member 4's loaded citizen list
result = engine.simulate_policy(
    citizens=citizens,
    policy={"policy_type": "bus_fare", "old_fare": 50, "new_fare": 80},
    ml_predictions=None,  # Optional: pass precomputed M1 dict {citizen_id: {...}}
)
```

### 2. Live Citizen Chat (`POST /api/agent/chat`)
```python
reply = engine.chat_with_citizen(
    citizen=selected_citizen_dict,
    message="How does the Rs. 80 bus fare affect your commute?",
    latest_policy={"policy_type": "bus_fare", "old_fare": 50, "new_fare": 80},
)
# Returns: {"citizen_id", "name", "occupation", "reply_en", "reply_ur", "sentiment", "simulated": True}
```

### 3. Run Self-Improvement Cycle (`POST /api/improvement/run`)
```python
from improvement.evaluator import ImprovementEvaluator

evaluator = ImprovementEvaluator(agent_engine=engine)
report = evaluator.run_improvement_cycle(
    citizens=citizens,
    policy={"policy_type": "bus_fare", "old_fare": 50, "new_fare": 80},
    csp_validator=member4_csp_gate_fn,  # Optional; defaults to LLD-compliant validator
    csp_enabled=True,
    promote=True,
)
```

### 4. Compare All 3 Experiments (`GET /api/experiment/compare`)
Serve `results/comparison.json` directly or regenerate via:
```bash
python -m improvement.evaluator
```

## Running Tests

```bash
python -m unittest discover -s tests -v
```

## Scientific & Simulation Note

The self-improvement loop modifies editable prompt and rule files in `workspace/` and
records verified diffs in `workspace/playbook.json`. It **does not retrain** the underlying
LLM. All citizen profiles and reactions are synthetic simulation outputs.
