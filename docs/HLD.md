# High-Level Design (HLD)
## The Policy City
**Version:** 1.0

## 1. Purpose
Describe the architecture, major modules, technology stack and high-level data flow.

## 2. Architecture
```text
User
 |
v
React Frontend + 3D City
(CityScene, Citizen, PolicyPanel, CitizenProfile, ImpactDashboard)
 |
 | REST / JSON
 v
Python FastAPI Backend
(schemas, API routes, simulation coordinator)
 |-------------------|-------------------|
 v                   v                   v
ML Models         LLM Agents          CSP Gate
Member 1          Member 2            Member 4
                     |
                     v
             Reflector / Evaluator
                     |
             Prompt/rule candidates
                     |
             ML + CSP evaluation
                     v
               playbook.json
```
The backend owns orchestration and validates module outputs before returning results.

## 3. Components and responsibilities
### Frontend — Member 3
React.js, Three.js and React Three Fiber. Renders the neighbourhood, citizens, policy controls, profiles and impact dashboard; communicates with backend REST APIs.

### Backend and simulation — Member 4
Python and FastAPI. Defines schemas, exposes endpoints, loads citizen data, receives policy changes, coordinates ML and agents, applies CSP validation and returns structured results.

### Machine Learning — Member 1
Scikit-learn, Pandas, NumPy and Joblib. Generates synthetic profiles/scenarios, trains K-Means, classification and regression pipelines, evaluates/saves models and exposes reusable inference methods.

### Agents and self-improvement — Member 2
Implements citizen agents, prompts, memory, Reflector, candidate generation/evaluation and `playbook.json`. The improvement loop modifies prompts/rules and does not retrain the underlying LLM.

### CSP gate — Member 4
Checks configured affordability, group-impact/fairness and accessibility conditions. Returns structured findings and flags or rejects according to agreed rules.

## 4. Technology stack
| Layer | Technology |
|---|---|
| Frontend | React.js |
| 3D | Three.js, React Three Fiber |
| Backend | Python, FastAPI |
| ML | Scikit-learn |
| Data processing | Pandas, NumPy |
| Model persistence | Joblib |
| LLM | Small pretrained model selected by team |
| Prototype storage | CSV and JSON |
| Communication | REST/JSON |

## 5. Data architecture
Shared citizen core fields: `citizen_id`, `name`, `age`, `occupation`, `monthly_income`, `personality`, `transport`, `daily_budget`. Agreed extended fields may include `family_status`, `daily_routine`, `preferred_transport`, `commute_distance_km`, `commute_days_per_month` and `accessibility_need`.

ML files include `dataset/citizens.csv`, `dataset/training_scenarios.csv`, `models/clustering.pkl`, `models/classifier.pkl`, `models/regressor.pkl` and `reports/model_metrics.json`. JSON files store simulation/experiment results and the agent improvement playbook.

## 6. High-level workflow
1. Frontend loads citizen data.
2. User selects a citizen or changes bus fare.
3. Frontend sends the policy request to the backend.
4. Backend loads relevant citizen profiles.
5. ML predicts transport choices and estimates expenses.
6. Agents generate reactions for configured main AI citizens; other citizens may use predefined behavioural rules.
7. CSP validates proposed outcomes.
8. Backend aggregates transport, expense, group-impact and violation results.
9. Frontend updates the city and dashboard.
10. Improvement experiments evaluate candidate prompts/rules and save an eligible winner.

## 7. Integration boundaries
| Provider | Consumer | Contract |
|---|---|---|
| Member 1 ML | Member 4 backend | Python inference interface and citizen fields |
| Member 1 dataset | Members 2 and 4 | Shared citizen schema |
| Member 2 agents | Member 4 backend | Agreed agent input/output interface |
| Member 4 backend | Member 3 frontend | REST API and JSON schemas |
| Member 4 CSP | Member 2 improvement | Structured validation result |

## 8. Deployment and open decisions
Frontend and backend may run as separate local processes during development. Store environment-specific URLs and secrets in environment configuration, not committed credentials. The exact LLM runtime, CSP thresholds and final API payloads remain team decisions and must be recorded in the implementation contracts.
