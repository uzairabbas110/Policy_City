"""Stable inference interface used by Member 4's simulation/backend module."""
from pathlib import Path
from functools import lru_cache
import joblib
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
MODEL_DIR = ROOT / "models"

class PolicyCityModels:
    """Loads trained artifacts once and exposes small backend-friendly methods."""
    def __init__(self, model_dir=None):
        directory = Path(model_dir) if model_dir else MODEL_DIR
        required = {
            "clustering": directory / "clustering.pkl",
            "classifier": directory / "classifier.pkl",
            "regressor": directory / "regressor.pkl",
        }
        missing = [str(path) for path in required.values() if not path.exists()]
        if missing:
            raise FileNotFoundError(
                "Trained model files are missing. Run `python ml/train_models.py` first. "
                + ", ".join(missing)
            )
        self.clustering = joblib.load(required["clustering"])
        self.classifier = joblib.load(required["classifier"])
        self.regressor = joblib.load(required["regressor"])
        # Avoid per-call threadpool overhead on single-row API predictions
        if hasattr(self.classifier, "named_steps") and "model" in self.classifier.named_steps:
            self.classifier.named_steps["model"].n_jobs = 1
        if hasattr(self.regressor, "named_steps") and "model" in self.regressor.named_steps:
            self.regressor.named_steps["model"].n_jobs = 1

    @staticmethod
    def _normalise_profile(citizen, bus_fare=50):
        """Accept the agreed shared citizen schema plus optional extended fields."""
        profile = dict(citizen)
        transport = profile.get("transport", profile.get("preferred_transport", "Bus"))
        profile.setdefault("preferred_transport", transport)
        profile.setdefault("transport", transport)
        profile.setdefault("personality", "Budget conscious")
        profile.setdefault("family_status", "Single")
        profile.setdefault("daily_routine", "Fixed morning schedule")
        profile.setdefault("age", 25)
        profile.setdefault("monthly_income", 25000)
        profile.setdefault("daily_budget", 100)
        profile.setdefault("commute_distance_km", 3.0)
        profile.setdefault("commute_days_per_month", 22)
        raw_access = profile.get("accessibility_need", False)
        if isinstance(raw_access, str):
            profile["accessibility_need"] = raw_access.strip().lower() in ("true", "1", "yes")
        else:
            profile["accessibility_need"] = bool(raw_access)
        profile["policy_bus_fare"] = float(bus_fare)
        return profile

    def predict_transport(self, citizen, bus_fare=80):
        """Predict likely mode after a fare change; returns label and probabilities."""
        row = self._normalise_profile(citizen, bus_fare)
        frame = pd.DataFrame([row])
        label = str(self.classifier.predict(frame)[0])
        probabilities = self.classifier.predict_proba(frame)[0]
        return {
            "predicted_transport": label,
            "probabilities": {
                str(name): round(float(prob), 4)
                for name, prob in zip(self.classifier.classes_, probabilities)
            }
        }

    def estimate_transport_expense(self, citizen, bus_fare=80, transport_choice=None):
        """Estimate monthly expense in PKR; classifier supplies mode if omitted."""
        row = self._normalise_profile(citizen, bus_fare)
        if transport_choice is None:
            transport_choice = self.predict_transport(citizen, bus_fare)["predicted_transport"]
        row["transport_choice_after_policy"] = transport_choice
        prediction = float(self.regressor.predict(pd.DataFrame([row]))[0])
        return round(max(0.0, prediction), 2)

    def assign_clusters(self, citizens):
        """Return a cluster ID for each citizen profile."""
        rows = [self._normalise_profile(c, 50) for c in citizens]
        frame = pd.DataFrame(rows)
        labels = self.clustering.predict(frame)
        return [{"citizen_id": c.get("citizen_id"), "cluster_id": int(label)}
                for c, label in zip(citizens, labels)]

    def analyze_citizen(self, citizen, bus_fare=80):
        """Combined result convenient for a policy simulation."""
        prediction = self.predict_transport(citizen, bus_fare)
        expense = self.estimate_transport_expense(
            citizen, bus_fare, prediction["predicted_transport"]
        )
        return {**prediction, "estimated_monthly_transport_expense": expense}

@lru_cache(maxsize=1)
def get_models():
    """Cached singleton for API/backend use."""
    return PolicyCityModels()


def models_available() -> bool:
    """Check whether the trained ML models are available."""
    try:
        get_models()
        return True
    except Exception:
        return False


def predict_transport(citizen, bus_fare):
    """Backend adapter for transport prediction."""
    res = get_models().predict_transport(citizen, bus_fare)

    return {
        "transport": res["predicted_transport"],
        **res
    }


def predict_daily_expense(citizen, transport, bus_fare) -> float:
    """Return estimated daily transport expense in PKR."""
    monthly_expense = get_models().estimate_transport_expense(
        citizen,
        bus_fare,
        transport_choice=transport
    )

    commute_days = citizen.get("commute_days_per_month", 22) or 22

    return float(monthly_expense) / float(commute_days)


def predict_cluster(citizen) -> int:
    """Return the citizen's assigned cluster ID."""
    result = get_models().assign_clusters([citizen])

    return int(result[0]["cluster_id"])


def predict_transport_batch(citizens, bus_fare) -> list:
    """Vectorized batch transport prediction (50x faster than looping predict_transport)."""
    if not citizens:
        return []
    models = get_models()
    rows = [models._normalise_profile(c, bus_fare) for c in citizens]
    frame = pd.DataFrame(rows)
    labels = models.classifier.predict(frame)
    return [str(label) for label in labels]


def predict_daily_expense_batch(citizens, transports, bus_fare) -> list:
    """Vectorized batch daily expense prediction in PKR."""
    if not citizens:
        return []
    models = get_models()
    rows = []
    days_list = []
    for citizen, mode in zip(citizens, transports):
        row = models._normalise_profile(citizen, bus_fare)
        row["transport_choice_after_policy"] = mode
        rows.append(row)
        days_list.append(float(citizen.get("commute_days_per_month", 22) or 22))
    frame = pd.DataFrame(rows)
    monthly_preds = models.regressor.predict(frame)
    return [
        round(max(0.0, float(m)), 2) / d
        for m, d in zip(monthly_preds, days_list)
    ]

