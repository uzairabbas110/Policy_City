# UI/UX Design Specification
## The Policy City
**Version:** 1.0 | **Status:** Proposed frontend specification

## 1. UX objectives
- Keep the 3D neighbourhood as the primary visual focus.
- Make policy controls easy to find and operate.
- Allow citizen inspection without losing the city context.
- Present estimates, generated reactions and validation findings clearly.
- Identify synthetic data and simulated outcomes.

## 2. Information architecture
```text
The Policy City
├── Main City View
│   ├── 3D Neighbourhood
│   ├── Citizen Selection
│   └── Citizen Profile Panel
├── Policy Controls
│   └── Bus Fare Scenario
├── Impact Dashboard
│   ├── Transport Choices
│   ├── Expense Estimates
│   ├── Income Group Impact
│   └── Safety/Fairness Results
└── Experiment Comparison
    ├── Baseline Agent
    ├── Improved Agent
    └── CSP-Disabled Experiment
```

## 3. Screens
### Main city screen
Show application title, simulation status, 3D neighbourhood, roads/buildings/bus stops/vehicles, selectable citizens, policy controls and dashboard navigation. Keep a visible notice that the environment is simulated.

### Policy control panel
Show policy name, current/reference fare, numeric input or slider for new fare, example Rs. 50 → Rs. 80, Apply Policy action, validation and loading state. After submission, update the city and dashboard on success; on failure, show a readable error and preserve the previous result context.

### Citizen profile panel
Display available citizen ID/name, age, occupation, monthly income, personality, family situation, routine, transport, daily budget, predicted transport choice, estimated monthly expense and generated reaction. Label the reaction as simulated. Do not invent missing profile values.

### Impact dashboard
Show total citizens evaluated, transport-choice distribution, estimated expenses, old/new scenario comparison, income-group impact and CSP findings. Charts need titles, units, legends and text summaries. Do not present synthetic estimates as measured city statistics.

### Experiment comparison
Compare baseline agent, improved agent and CSP-disabled experiment using implemented metrics such as utility score, CSP violations and policy-impact measurements. Mark unavailable metrics rather than inventing values. Clearly label the CSP-disabled experiment.

## 4. User journeys
### Apply policy
1. Open city view.
2. Open Policy Controls.
3. Review old fare and enter new fare.
4. Apply policy.
5. Show progress while the API runs.
6. Update city and dashboard with returned results.

### Inspect citizen
1. Select a citizen in the 3D scene.
2. Retrieve/display the profile.
3. Review profile, prediction, expense estimate and available reaction.
4. Close panel or select another citizen.

### Compare experiments
1. Open Experiment Comparison.
2. Select/view available experiment results.
3. Display comparable metrics and validation findings.
4. Review limitations.

## 5. Layout and interaction guidelines
- Use a clear hierarchy with the city as primary content.
- Keep policy controls in a consistent side panel or modal.
- Use a distinct citizen profile panel and dashboard summary cards.
- Avoid panels obscuring essential 3D interactions.
- Provide loading, loaded, selected, running, completed, warning, error and no-results states.
- Prevent or safely handle repeated policy submissions while a request is running.

## 6. Visual accessibility
Use readable contrast, consistent labels and PKR/Rs units, visible keyboard focus, meaningful button labels and text alternatives for chart summaries. Do not communicate safety status through colour alone. Avoid distracting animation and support the team's target desktop sizes.

## 7. Data presentation rules
Label ML outputs as predictions/estimates, LLM responses as generated simulated reactions, and profiles/results as synthetic. Show the fare used for each result and clearly indicate unavailable data or service failures.

## 8. Component mapping
| UI area | Planned component |
|---|---|
| Main city | `CityScene.jsx` |
| Citizen entity | `Citizen.jsx` |
| Policy controls | `PolicyPanel.jsx` |
| Citizen details | `CitizenProfile.jsx` |
| Impact dashboard | `ImpactDashboard.jsx` |
| API communication | `api.js` |

Exact component hierarchy and styling are Member 3's implementation decisions, provided agreed user journeys and API contracts are maintained.
