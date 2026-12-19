# The Policy City — Member 1: Dataset & Machine Learning

This module provides the synthetic citizen dataset and three trained ML models
used by The Policy City urban-policy simulation.

## Scope

| Model | Technique | Purpose |
|---|---|---|
| Citizen segmentation | K-Means | Groups citizens using income, occupation, transport preference and profile attributes |
| Transport choice | Random Forest Classifier | Predicts likely transport mode under a selected bus fare |
| Monthly expense | Random Forest Regressor | Estimates monthly transport expense in PKR |

## Repository layout

```text
The-Policy-City/
├── dataset/
│   ├── citizens.csv
│   └── training_scenarios.csv
├── ml/
│   ├── generate_dataset.py
│   ├── train_models.py
│   ├── ml_models.py
│   └── evaluate_models.py
├── models/
│   ├── clustering.pkl
│   ├── classifier.pkl
│   ├── regressor.pkl
│   └── model_metadata.json
├── reports/
│   └── model_metrics.json
└── tests/
    └── test_ml_models.py
```

## Setup

Use Python 3.10 or later.

```bash
python -m venv .venv
```

Windows:
```bash
.venv\Scripts\activate
```

macOS/Linux:
```bash
source .venv/bin/activate
```

Install dependencies from the project root:

```bash
pip install -r requirements.txt
```

Generate data and train all models:

```bash
python ml/generate_dataset.py
python ml/train_models.py
python ml/evaluate_models.py
```

Run tests:

```bash
python -m unittest discover -s tests -v
```

## Shared citizen data contract

The common fields agreed in the team contribution document are preserved:

- `citizen_id`
- `name`
- `age`
- `occupation`
- `monthly_income`
- `personality`
- `transport`
- `daily_budget`

Additional profile fields support the proposal's family situation, routine,
transportation and affordability analysis. `transport` is the citizen's
baseline/current transport mode; `preferred_transport` is retained as an
explicit equivalent field for clarity.

## Backend integration

Member 4 can import the interface:

```python
from ml.ml_models import get_models

models = get_models()
result = models.analyze_citizen(citizen_dict, bus_fare=80)
# {
#   "predicted_transport": "...",
#   "probabilities": {...},
#   "estimated_monthly_transport_expense": ...
# }
```

Other available methods:

```python
models.predict_transport(citizen_dict, bus_fare=80)
models.estimate_transport_expense(citizen_dict, bus_fare=80)
models.assign_clusters(list_of_citizen_dicts)
```

The model loader expects trained artifacts in the repository's `models/`
directory. Train models before starting the backend.

## Data and scientific limitations

All citizens, policy scenarios, labels and expense values are synthetically
generated using a documented simulation rule and a fixed random seed. They
are not real survey data, and model metrics measure how well the models learn
the synthetic generator. They must not be presented as validated real-world
predictions. The generated data are appropriate for demonstrating the
end-to-end software architecture and controlled policy experiments.

The train/test split is performed by citizen ID, so scenarios belonging to a
citizen are kept together and do not leak across training and test partitions.
