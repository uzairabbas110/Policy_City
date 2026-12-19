# Software Requirements Specification (SRS)
## The Policy City
**Version:** 1.0 | **Status:** Project baseline

## 1. Purpose and scope
This document defines functional and non-functional requirements for The Policy City, an interactive 3D urban-policy simulation prototype. The initial scenario is a bus-fare change in a small virtual neighbourhood of approximately 100–200 synthetic citizens.

## 2. System overview
The React frontend communicates with a Python/FastAPI backend through REST/JSON. The backend coordinates citizen data, ML inference, LLM reactions, policy simulation and CSP validation. CSV and JSON are the proposed prototype data formats.

## 3. Users
- Simulation user: applies a policy and views results.
- Developer/administrator: configures datasets, models, prompts, rules and services.
- Evaluator: reviews outputs, experiments and limitations.

## 4. Functional requirements
### Citizen data
- **FR-01:** Load citizen records from the agreed dataset.
- **FR-02:** Each citizen shall have a unique `citizen_id`.
- **FR-03:** The shared core profile shall support `citizen_id`, `name`, `age`, `occupation`, `monthly_income`, `personality`, `transport` and `daily_budget`.
- **FR-04:** Agreed optional fields may include family status, daily routine, preferred transport, commute distance, commute days and accessibility need.

### Policy simulation
- **FR-05:** The user shall submit a bus-fare policy value.
- **FR-06:** The simulation shall retain old and new fare values.
- **FR-07:** The backend shall evaluate citizen profiles under the selected policy.
- **FR-08:** Aggregate transport and expense outcomes shall be calculated from simulation results.

### Machine learning
- **FR-09:** Provide K-Means citizen cluster assignments.
- **FR-10:** Predict a likely transport mode from profile and policy fare.
- **FR-11:** Provide class probabilities when supported by the classifier.
- **FR-12:** Estimate monthly transportation expense.
- **FR-13:** Expose reusable Python inference methods for backend integration.
- **FR-14:** Identify the dataset as synthetic in documentation and reports.

### Agents, CSP and improvement
- **FR-15:** Agents shall receive citizen and policy context.
- **FR-16:** Agents shall generate simulated citizen reactions.
- **FR-17:** Urdu and English responses shall be supported where the selected LLM allows.
- **FR-18:** Agent reactions shall be labelled as generated simulation content.
- **FR-19:** CSP shall check configured affordability constraints.
- **FR-20:** CSP shall check configured group-impact/fairness conditions.
- **FR-21:** CSP shall check configured accessibility conditions.
- **FR-22:** CSP shall return structured findings and flag/reject according to configured rules.
- **FR-23:** The Reflector shall identify weaknesses or missing considerations.
- **FR-24:** The improvement workflow shall create two candidate prompt/rule versions.
- **FR-25:** Candidates shall be evaluated using ML and CSP components.
- **FR-26:** An eligible better-performing candidate with zero CSP violations shall be selected and saved in `playbook.json`.
- **FR-27:** The workflow shall not claim to retrain the underlying LLM.

### Dashboard and experiments
- **FR-28:** Show citizen reactions and transport-choice changes.
- **FR-29:** Show estimated transport expenses and effects by income group.
- **FR-30:** Show before/after policy comparisons and CSP findings.
- **FR-31:** Support baseline, improved-agent and CSP-disabled experiment comparisons.

## 5. External interfaces
| Endpoint | Method | Purpose |
|---|---|---|
| `/api/citizens` | GET | Retrieve all citizens |
| `/api/citizens/{id}` | GET | Retrieve one citizen |
| `/api/policy/apply` | POST | Apply bus-fare policy |
| `/api/simulation/results` | GET | Retrieve simulation results |
| `/api/agent/chat` | POST | Ask selected citizen agent |
| `/api/improvement/run` | POST | Run self-improvement workflow |
| `/api/experiment/compare` | GET | Compare experiments |

Exact request/response validation must follow Member 4's implemented `schemas.py` and API documentation.

## 6. Non-functional requirements
- **NFR-01 Usability:** Main actions shall be understandable without editing code.
- **NFR-02 Responsiveness:** Show a loading state while simulation runs.
- **NFR-03 Reliability:** Invalid requests shall return clear validation errors.
- **NFR-04 Maintainability:** Keep frontend, backend, ML, agent and CSP modules separated.
- **NFR-05 Reproducibility:** Use controlled random seeds where applicable.
- **NFR-06 Transparency:** Document synthetic data, assumptions and model limitations.
- **NFR-07 Data integrity:** Validate required fields and unique citizen IDs.
- **NFR-08 Integration:** Modules shall follow agreed schemas and API contracts.
- **NFR-09 Security:** Validate inputs and do not commit secrets.
- **NFR-10 Accessibility:** Keep text and controls readable and usable.
- **NFR-11 Testability:** Provide repeatable tests for core behaviour.
- **NFR-12 Performance:** Support the planned 100–200 citizen prototype on the team's target machine; measure actual performance.

## 7. Acceptance criteria
The system can load citizens, apply the bus-fare scenario, obtain ML estimates and agent reactions, validate outcomes through CSP, and display results and experiment comparisons.

## 8. Limitations
Outputs are based on synthetic profiles and configured assumptions. They are not empirical findings or guaranteed predictions of actual citizen behaviour.
