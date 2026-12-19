# Product Requirements Document (PRD)
## The Policy City
**Version:** 1.0 | **Status:** Project baseline

## 1. Product overview
The Policy City is an interactive 3D urban-policy simulation prototype. It allows a user to change selected policies in a small virtual neighbourhood and observe simulated effects on citizens with different socioeconomic profiles, routines and transportation preferences. The initial scenario focuses on a bus-fare change from Rs. 50 to Rs. 80.

The system combines a React 3D frontend, Python/FastAPI backend, Scikit-learn models, LLM-based citizen agents, a rule-based safety/fairness gate and a self-improvement workflow for prompts and decision rules.

## 2. Problem statement
Urban policy changes can affect population groups differently. A bus-fare increase, for example, may affect students and lower-income workers differently from higher-income citizens. The Policy City provides a controlled virtual environment to explore possible outcomes before discussing a policy decision.

## 3. Vision and objectives
- Demonstrate how AI, ML and interactive simulation can support policy exploration.
- Represent approximately 100–200 synthetic citizens.
- Give citizens different occupations, incomes, personalities, family situations, routines and transport preferences.
- Allow users to change the bus fare and run a simulation.
- Predict transport choices, group citizens and estimate monthly transport expenses.
- Generate citizen reactions through LLM-based agents.
- Check affordability, accessibility and fairness constraints.
- Compare baseline and self-improved agent behaviour.
- Present results through a 3D city and impact dashboard.

## 4. Target users
- Students and instructors demonstrating AI and urban-policy concepts.
- Project evaluators exploring the prototype.
- Users interested in understanding possible effects on simulated citizen groups.

## 5. Scope
### In scope
- A small virtual neighbourhood with roads, houses, shops, schools, bus stops and vehicles.
- Synthetic citizen profiles and basic simulated activities.
- Bus-fare policy controls, initially using Rs. 50 and Rs. 80 as the reference example.
- K-Means clustering, transport-choice classification and expense regression.
- LLM-generated Urdu/English reactions where supported by the selected model.
- Rule-based affordability, accessibility and fairness validation.
- Prompt/rule self-improvement without retraining the underlying LLM.
- Impact dashboard and baseline/improved/CSP-disabled experiment comparison.

### Out of scope and limitations
- Representing an entire real city.
- Claiming synthetic citizens are actual residents or survey respondents.
- Guaranteeing real-world policy outcomes.
- Replacing professional policy, transport or economic research.
- Supporting every urban policy in the initial release.

## 6. Core product requirements
| ID | Requirement |
|---|---|
| PR-01 | Display an interactive 3D neighbourhood and simulated citizens. |
| PR-02 | Allow users to inspect a citizen profile. |
| PR-03 | Allow users to change the bus fare and apply a scenario. |
| PR-04 | Predict transportation choices using ML. |
| PR-05 | Group citizens using K-Means clustering. |
| PR-06 | Estimate monthly transportation expenses. |
| PR-07 | Generate profile-aware citizen reactions using LLM agents. |
| PR-08 | Validate outcomes against configured safety/fairness constraints. |
| PR-09 | Evaluate candidate prompt/rule improvements and save an eligible winner. |
| PR-10 | Display transport, expense and group-level impacts. |
| PR-11 | Compare baseline, improved and CSP-disabled experiments. |
| PR-12 | Clearly label synthetic data and simulated outcomes. |

## 7. Success criteria
The prototype can load citizens, apply the bus-fare scenario, produce ML predictions and expense estimates, generate agent reactions for configured citizens, report CSP validation, and display aggregate and experiment results in the frontend.

## 8. Dependencies and assumptions
Member 1 owns dataset and ML; Member 2 owns LLM agents and self-improvement; Member 3 owns React and 3D frontend; Member 4 owns backend, API, simulation and CSP. All modules depend on an agreed shared citizen schema and documented interfaces.

## 9. Risks
| Risk | Mitigation |
|---|---|
| Synthetic results mistaken for real evidence | Label all data and outputs as simulated. |
| Inconsistent data fields | Agree and freeze the common schema. |
| ML limitations | Evaluate models and document assumptions. |
| LLM variability | Validate outputs and apply safety rules. |
| Integration delays | Develop against shared contracts and integrate incrementally. |
