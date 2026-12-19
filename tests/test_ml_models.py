import sys
from pathlib import Path
import unittest
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ml"))
from ml_models import PolicyCityModels

class TestPolicyCityModels(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.models = PolicyCityModels()

    def sample_citizen(self):
        return {
            "citizen_id": 1, "name": "Citizen_001", "age": 21,
            "occupation": "Student", "monthly_income": 15000,
            "personality": "Budget conscious", "family_status": "With family",
            "daily_routine": "Fixed morning schedule", "transport": "Bus",
            "preferred_transport": "Bus", "daily_budget": 100,
            "commute_distance_km": 2.5, "commute_days_per_month": 22,
            "accessibility_need": False
        }

    def test_transport_prediction_has_known_mode(self):
        result = self.models.predict_transport(self.sample_citizen(), 80)
        self.assertIn(result["predicted_transport"], ["Bus", "Walking", "Rickshaw", "Carpool"])
        self.assertAlmostEqual(sum(result["probabilities"].values()), 1.0, places=3)

    def test_expense_is_non_negative(self):
        value = self.models.estimate_transport_expense(self.sample_citizen(), 80)
        self.assertGreaterEqual(value, 0)

    def test_cluster_assignment(self):
        result = self.models.assign_clusters([self.sample_citizen()])
        self.assertEqual(len(result), 1)
        self.assertIsInstance(result[0]["cluster_id"], int)

if __name__ == "__main__":
    unittest.main()
