"""Print a concise summary of the saved training evaluation report."""
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[1]
report_path = ROOT / "reports" / "model_metrics.json"

def main():
    if not report_path.exists():
        raise FileNotFoundError("Run `python ml/train_models.py` before evaluation.")
    metrics = json.loads(report_path.read_text(encoding="utf-8"))
    print("\nTHE POLICY CITY — MODEL EVALUATION")
    print("=" * 45)
    print(f"Citizen profiles: {metrics['citizens']}")
    print(f"Policy scenarios: {metrics['policy_scenarios']}")
    print("\nK-Means clustering")
    print(f"  Clusters: {metrics['clustering']['clusters']}")
    print(f"  Silhouette score: {metrics['clustering']['silhouette_score']:.3f}")
    print("\nTransportation classification")
    print(f"  Accuracy: {metrics['classification']['accuracy']:.3f}")
    print("\nMonthly expense regression")
    print(f"  MAE: Rs. {metrics['regression']['mae_rupees']:.2f}")
    print(f"  RMSE: Rs. {metrics['regression']['rmse_rupees']:.2f}")
    print(f"  R²: {metrics['regression']['r2']:.3f}")
    print("\nImportant: these scores evaluate synthetic simulated data, not real citizens.")

if __name__ == "__main__":
    main()
