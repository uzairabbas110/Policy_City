# The Policy City

**An Interactive 3D AI-Based Urban Policy Simulation System**

The Policy City is a virtual urban-policy simulation prototype where users test policy changes—starting with a public bus-fare increase (Rs. 50 → Rs. 80 one-way)—across 200 synthetic citizens with diverse occupations, incomes, routines, and accessibility needs. It combines **Machine Learning (Scikit-learn)**, **bilingual (English + Urdu) AI Citizen Agents**, a **Constraint Satisfaction (CSP) Safety & Fairness Gate**, a **Prompt/Rule Self-Improvement Loop** (without retraining the underlying LLM), a **FastAPI backend**, and an interactive **React + Three.js 3D city**.

---

## System Architecture

```text
React + Three.js / React Three Fiber 3D City  (Member 3 — Frontend)
                    │  REST / JSON
                    ▼
        FastAPI Backend & Simulation Engine   (Member 4 — backend/)
       ┌────────────┼────────────┐
       ▼            ▼            ▼
  ML Models     AI Agents     CSP Safety &
 (Member 1)     (Member 2)    Fairness Gate
  ml/           agents/       backend/csp_gate.py
                improvement/
                workspace/
```

---

## Team Contributions & Module Ownership

| Member | Role | Owned Modules | Status |
| :--- | :--- | :--- | :--- |
| **Member 1 (`rija`)** | Synthetic Dataset, ML Models & Project Docs | `dataset/`, `ml/`, `models/`, `reports/`, `docs/`, `tests/test_ml_models.py`, `rija_MEMBER1_README.md` | Integrated on `main` |
| **Member 2** | Bilingual AI Citizen Agents, Memory & Self-Improvement Loop | `agents/`, `improvement/`, `workspace/`, `results/`, `tests/test_agents.py`, `MEMBER2_README.md` | Integrated on `main` |
| **Member 3** | React Frontend & 3D Neighbourhood Visualization | `frontend/` (`src/App.jsx`, `src/App.css`, `src/api/api.js`, `public/models/*.glb`) | Integrated on `main` |
| **Member 4 (`seharbuilds`)** | FastAPI Backend, Shared Schemas, Simulation & CSP Gate | `backend/` (`main.py`, `schemas.py`, `api_routes.py`, `simulation.py`, `csp_gate.py`, `integrations.py`, `config.py`, `transport.py`, `errors.py`) | Integrated on `main` |

---

## Repository Structure

```text
Policy_City/
├── backend/                  # FastAPI API, Pydantic schemas, simulation engine & CSP gate (Member 4)
├── ml/                       # Synthetic dataset generator, ML training, evaluation & inference (Member 1)
├── agents/                   # Provider-agnostic LLM client, citizen memory & hybrid agent engine (Member 2)
├── improvement/              # Reflector, AST-verified candidate generator & evaluator (Member 2)
├── workspace/                # Editable system prompt, citizen/policy rules & playbook.json (Member 2)
├── dataset/                  # Synthetic citizens.csv (200 rows) & training_scenarios.csv (1,200 rows)
├── models/                   # Trained clustering.pkl, classifier.pkl, regressor.pkl & metadata
├── reports/                  # ML evaluation report (model_metrics.json)
├── results/                  # Experiment outputs (baseline, improved, csp_off & comparison JSONs)
├── tests/                    # Unit & contract test suites (test_ml_models.py, test_agents.py)
├── docs/                     # PRD, SRS, HLD, LLD, UI/UX, and Project Plan
├── rija_MEMBER1_README.md    # Member 1 ML documentation
├── MEMBER2_README.md         # Member 2 AI Agents & Self-Improvement documentation
└── requirements.txt          # Core ML Python dependencies
```

---

## Quick Start

### 1. Prerequisites
- Python **3.10+**
- *(Optional)* [Ollama](https://ollama.com/) (`qwen2.5:3b`) or an OpenAI-compatible API key (Groq / Gemini / OpenRouter) for live LLM inference — works offline out of the box using the deterministic bilingual mock provider.

### 2. Setup Environment
```bash
git clone https://github.com/uzairabbas110/Policy_City.git
cd Policy_City

python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS / Linux:
source .venv/bin/activate

pip install -r requirements.txt
pip install fastapi uvicorn httpx
```

### 3. Run the Full-Stack Application

**Terminal 1 — Start the FastAPI Backend (from repository root):**
```bash
uvicorn backend.main:app --reload --port 8000
```
- Interactive Swagger docs: `http://127.0.0.1:8000/docs`
- Live integration health check: `http://127.0.0.1:8000/api/health` (confirms `dataset_loaded: true`, `engine: "ml_models"`, and all three modules `ml_models`, `agents`, `improvement` ready).

**Terminal 2 — Start the React + 3D City Frontend:**
```bash
cd frontend
npm install
npm run dev
```
- Open the 3D Policy City Dashboard at: `http://127.0.0.1:5173/` (automatically proxies `/api/*` to `http://127.0.0.1:8000`).

### 4. Optional LLM Configuration (`.env`)
```env
# Default (fast offline mode):
LLM_PROVIDER=mock

# Local Ollama multilingual small LLM:
# LLM_PROVIDER=ollama
# LLM_MODEL=qwen2.5:3b
# OLLAMA_BASE_URL=http://localhost:11434

# OpenAI-compatible API (Groq / Gemini / OpenRouter):
# LLM_PROVIDER=openai_compat
# LLM_API_BASE=https://api.groq.com/openai/v1
# LLM_API_KEY=your_api_key_here
# LLM_MODEL=llama-3.1-8b-instant
```

---

## Running Tests & Experiments

```bash
# Run full ML + Agent + Backend contract test suite (11 tests)
python -m unittest discover -s tests -v

# View ML model evaluation summary
python ml/evaluate_models.py

# Re-run the 3 self-improvement experiments (exports JSONs to results/)
python -m improvement.evaluator
```

---

## REST API Endpoints

| Endpoint | Method | Purpose |
| :--- | :---: | :--- |
| `/api/health` | `GET` | System status, active engine (`ml_models`), module readiness & fare/CSP config |
| `/api/citizens` | `GET` | List all 200 simulated citizens (optional `?transport=` filter) |
| `/api/citizens/{id}` | `GET` | Citizen profile, K-Means cluster & optional bilingual reaction (`?include_reaction=true`) |
| `/api/policy/apply` | `POST` | Apply a bus-fare policy (`{"policy_type": "bus_fare", "old_fare": 50, "new_fare": 80}`) |
| `/api/simulation/results` | `GET` | Latest city transport distribution, average daily costs & policy state |
| `/api/simulation/reset` | `POST` | Reset the city back to baseline fare and baseline transport modes |
| `/api/agent/chat` | `POST` | Chat live with any citizen in English + Urdu (`{"citizen_id": 4, "message": "..."}`) |
| `/api/improvement/run` | `POST` | Run the Reflector → Candidate Generator → CSP-gated Evaluator loop |
| `/api/experiment/csp` | `POST` | Run side-by-side CSP Gate ON vs. CSP Gate OFF experiment on isolated copies |
| `/api/experiment/compare` | `GET` | Retrieve combined comparison payload for the Impact Dashboard |

---

## Verified Experimental Results

### Machine Learning Models (`reports/model_metrics.json`)
Evaluated on 200 synthetic citizens and 1,200 policy scenarios (citizen-level train/test split to prevent leakage):
- **K-Means Clustering (4 clusters):** Silhouette score `0.144`
- **Random Forest Classifier (transport choice):** `82.5%` held-out accuracy (`87.2%` 5-fold CV accuracy)
- **Random Forest Regressor (monthly expense):** MAE `Rs. 56.95`, RMSE `Rs. 148.76`, R² = `0.988`

### Self-Improvement & CSP Gate Experiments (`results/comparison.json`, Rs. 50 → Rs. 80)

| Experiment | Utility Score | CSP Violations | Budget Exceeded | Key Observation |
| :--- | :---: | :---: | :---: | :--- |
| **Exp 1: Baseline Agent (CSP ON)** | `65.83` | `99` | `94` | Loose budget tolerance & habit lock-in cause widespread affordability violations |
| **Exp 2: Self-Improving Agent (CSP ON)** | **`92.51` (+26.68)** | **`0` (-99)** | **`0`** | Promoted Candidate B (`workspace/playbook.json`) enables shared carpooling & strict equity/accessibility protection |
| **Exp 3: CSP Gate Disabled (Ablation)** | `80.63` | `24` | `0` | Without CSP filtering, raw cost-cutting pushes 178/200 citizens to walking, causing accessibility & extreme-walk violations |

---

## Project Documentation
- [Product Requirements Document (PRD)](docs/PRD.md)
- [Software Requirements Specification (SRS)](docs/SRS.md)
- [High-Level Design (HLD)](docs/HLD.md)
- [Low-Level Design (LLD)](docs/LLD.md)
- [UI/UX Design Specification](docs/UI_UX.md)
- [Project Plan](docs/PROJECT_PLAN.md)
- [Member 1 ML Guide](rija_MEMBER1_README.md) · [Member 2 AI Agents Guide](MEMBER2_README.md)

---

## Scientific & Simulation Limitations
- All 200 citizen profiles, scenarios, ML predictions, and bilingual citizen reactions are **synthetically simulated** for controlled academic experimentation and must not be interpreted as real-world survey data or empirical policy forecasts.
- The self-improvement loop modifies editable prompt and rule files in `workspace/` and logs verified diffs in `workspace/playbook.json`; it **does not retrain** the underlying LLM.
