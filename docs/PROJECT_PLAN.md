# Project Plan
## The Policy City
**Version:** 1.0 | **Approach:** Dependency-led, parallel development

## 1. Objective
Coordinate development of an interactive 3D urban-policy simulation prototype combining synthetic citizen profiles, ML, LLM agents, CSP safety/fairness validation and a React frontend.

## 2. Team responsibilities
| Member | Responsibility | Main deliverables |
|---|---|---|
| Member 1 | Dataset and ML models | Dataset generator, citizen/scenario CSVs, clustering/classification/regression models and evaluation |
| Member 2 | LLM agents and self-improvement | Agents, prompts, memory, Reflector, candidate evaluation and playbook |
| Member 3 | React frontend and 3D city | React app, 3D scene, citizen components, policy panel and dashboard |
| Member 4 | Backend, API, simulation and CSP | Shared schemas, FastAPI backend, simulation coordinator, API routes and CSP gate |

## 3. Development strategy
Member 4 first establishes shared folder structure, citizen schema and API contracts. Members 1, 2 and 3 then develop in parallel. Member 3 may use mock data initially; Member 2 may build an initial agent while aligning with the agreed schema. Integration follows module validation.

## 4. Phases and milestones
| Phase | Activities | Owner(s) | Exit criteria |
|---|---|---|---|
| 1. Architecture/contracts | Folder structure, shared schema, API plan, backend skeleton | M4; all review | Shared fields and contracts communicated |
| 2. Parallel development | Dataset/ML, agents, frontend, backend/CSP | M1–M4 | Modules run independently against agreed interfaces |
| 3. Module validation | Test datasets, models, agents, UI and CSP | All | Tests and limitations documented |
| 4. Integration | Connect ML/agents to simulation and frontend to APIs | M3, M4; M1/M2 support | End-to-end policy request returns displayable results |
| 5. Experiments | Baseline, improved-agent and CSP-disabled runs | M2, M4 | Experiment outputs are comparable |
| 6. System testing | Main journeys, error cases and consistency | All | Critical workflows pass |
| 7. Finalization | Documentation, presentation and demonstration | All | Repository and demo ready |

## 5. Work breakdown
### Member 1
Agree fields with M4; generate synthetic citizens and policy scenarios; train K-Means, classifier and regressor; evaluate/save models; expose inference interface; share integration instructions.

### Member 2
Align agent input with shared schema; implement agents, prompts and memory; implement Reflector and candidate generation; evaluate candidates using ML/CSP; save selected improvement to `playbook.json`.

### Member 3
Build React structure and 3D neighbourhood; add citizen selection, policy controls, profile and dashboard; use mock data early; connect to backend APIs after contract agreement.

### Member 4
Define shared schemas and API docs; build FastAPI backend; implement policy routes and simulation; integrate ML and agents; implement affordability/fairness/accessibility validation; return structured frontend results.

## 6. Dependencies
| Dependency | Coordination required |
|---|---|
| Citizen schema | M1, M2 and M4 use same field names and meanings |
| ML interface | M1 and M4 agree inputs and outputs |
| Agent interface | M2 and M4 agree request/response formats |
| CSP result format | M2 and M4 agree candidate evaluation findings |
| API contract | M3 and M4 agree endpoint payloads and responses |
| Experiment metrics | M2 and M4 agree metric definitions and result format |

## 7. Git collaboration workflow
Suggested branches: `feature/ml-models` (M1), `feature/ai-agents` (M2), `feature/frontend-3d` (M3), `feature/backend-csp` (M4).
1. Pull latest relevant changes before work.
2. Work within the assigned module.
3. Do not overwrite another member's files without coordination.
4. Run tests before committing.
5. Commit with a descriptive message and push the feature branch.
6. Open a pull request against the team's agreed integration branch.
7. Review schema/API changes with dependent members before merging.
8. Resolve conflicts collaboratively.

## 8. Milestone tracking
Track each task as Not started, In progress, Blocked, Ready for integration, Integrated, or Tested and accepted. Calendar dates are intentionally not specified; the team should add dates after confirming course deadlines and availability.

## 9. Quality gates
Before integration: validate dataset schema/reproducibility, ML inference, agent output handling, CSP pass/fail examples, frontend mock-data behaviour and API contracts. Before final demo: verify policy application end-to-end, citizen profiles, ML predictions, agent reactions, CSP findings, experiment comparisons and visible synthetic-data limitations.

## 10. Risks
| Risk | Response |
|---|---|
| Late schema changes | Freeze core fields early and notify dependent members |
| Incompatible interfaces | Maintain API and Python contracts |
| Late integration | Integrate small workflows incrementally |
| Model/LLM unavailable | Document setup and clear failure states |
| Synthetic data over-interpreted | Label assumptions and results |
| Time constraints | Prioritize initial bus-fare scenario and required experiments |

## 11. Definition of done
A module is done when deliverables are in the repository, it runs in the documented environment, key behaviour is tested, limitations are documented and its integration contract is shared. The project is ready for demonstration when the core policy workflow and required experiment comparisons operate across the integrated frontend and backend.
