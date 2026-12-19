# Low-Level Design (LLD)
## The Policy City
**Version:** 1.0

## 1. Purpose
Describe module logic, shared data structures, API plan, workflows, validation and tests. The backend's implemented `schemas.py` remains the authoritative contract if implementation details differ from these illustrative examples.

## 2. Logical module layout
```text
frontend/src/components/  # Member 3 UI components
backend/                  # Member 4 FastAPI, schemas, simulation, CSP
ml/                       # Member 1 dataset and ML code
agents/                   # Member 2 citizen agents and memory
improvement/              # Member 2 Reflector and evaluation
 dataset/ models/ results/ workspace/ docs/
```
Follow the team's existing directory structure; do not move or overwrite another member's files without agreement.

## 3. Shared citizen profile
Core example:
```json
{
  "citizen_id": 1,
  "name": "Ali",
  "age": 20,
  "occupation": "Student",
  "monthly_income": 15000,
  "personality": "Budget conscious",
  "transport": "Bus",
  "daily_budget": 100
}
```
Optional agreed fields may include `family_status`, `daily_routine`, `preferred_transport`, `commute_distance_km`, `commute_days_per_month` and `accessibility_need`. Example values are illustrative synthetic data. The team must confirm field types and nullability in backend schemas.

## 4. Policy request and result examples
Policy request:
```json
{
  "policy_type": "bus_fare",
  "old_fare": 50,
  "new_fare": 80
}
```
Illustrative result shape (counts are placeholders, not expected outputs):
```json
{
  "policy": "bus_fare",
  "old_fare": 50,
  "new_fare": 80,
  "affected_citizens": 0,
  "bus_users": 0,
  "walking_users": 0,
  "rickshaw_users": 0,
  "csp_violations": 0
}
```

## 5. ML module
### Dataset generation
Input: configured citizen count, random seed and documented generation assumptions. Output: `citizens.csv` and `training_scenarios.csv`. Records are synthetic.

### K-Means
Load citizen profiles; impute missing values if needed; scale numeric features; encode categorical features; fit K-Means; assign cluster IDs; persist the preprocessing/model pipeline.

### Classification
Receive citizen profile and policy fare; build feature row; apply saved preprocessing; predict likely transport mode; return label and class probabilities where supported.

### Regression
Receive citizen profile, policy fare and selected/predicted transport mode; apply saved preprocessing; estimate monthly transportation expense in PKR.

### Inference interface
```python
models.predict_transport(citizen_dict, bus_fare=80)
models.estimate_transport_expense(citizen_dict, bus_fare=80, transport_choice=None)
models.assign_clusters(list_of_citizen_dicts)
models.analyze_citizen(citizen_dict, bus_fare=80)
```
Backend should use this shared interface rather than independently loading model files in multiple modules.

## 6. API plan
| Endpoint | Method | Purpose |
|---|---|---|
| `/api/citizens` | GET | Return citizen records |
| `/api/citizens/{id}` | GET | Return one citizen profile |
| `/api/policy/apply` | POST | Validate and apply bus-fare scenario |
| `/api/simulation/results` | GET | Return latest simulation results |
| `/api/agent/chat` | POST | Ask a selected citizen agent |
| `/api/improvement/run` | POST | Run self-improvement workflow |
| `/api/experiment/compare` | GET | Compare experiment results |

Exact payloads, status codes and error schemas are to be finalized in Member 4's API documentation and `schemas.py`.

## 7. Simulation workflow
1. Validate policy request.
2. Load citizen profiles.
3. Obtain ML predictions and expense estimates.
4. Obtain LLM reactions for configured main AI citizens; use documented predefined rules for other simulated citizens where applicable.
5. Validate proposed outcomes with CSP.
6. Record accepted, flagged or rejected outcomes according to configured gate behaviour.
7. Aggregate transport counts, expense estimates, group impacts and violations.
8. Save/return structured results.

## 8. CSP gate
Check configured affordability limits, disproportionate impact on low-income groups and accessibility/fairness conditions. Exact thresholds, group definitions, baseline comparison and reject-versus-flag behaviour must be approved and documented by Member 4.

Illustrative validation response:
```json
{
  "passed": false,
  "violations": [
    {
      "rule_id": "AFFORDABILITY_01",
      "severity": "warning",
      "citizen_id": 1,
      "message": "Configured affordability threshold exceeded."
    }
  ]
}
```
This is an example format, not a claim that the named rule is already implemented.

## 9. Self-improvement workflow
1. Run baseline agent.
2. Evaluate output against configured criteria.
3. Reflector identifies omissions or weaknesses.
4. Candidate generator creates two prompt/rule alternatives.
5. Evaluator tests candidates using ML and CSP.
6. Select the better eligible candidate only if it has zero CSP violations.
7. Save selected version and metadata in `playbook.json`.
8. Compare improved-agent results with baseline.

The underlying LLM is not retrained by this workflow.

## 10. Error handling and tests
Validate required fields, supported policy type, numeric fare values and citizen IDs. Handle missing model artifacts and LLM/API failures with clear errors; do not silently fabricate results or expose secrets. Test dataset schema/reproducibility, ML inference, invalid requests, CSP pass/fail cases, agent failures, API routes and end-to-end policy application.
