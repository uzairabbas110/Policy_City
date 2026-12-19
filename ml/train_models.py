"""Train clustering, classification, and regression models for The Policy City."""
from pathlib import Path
import json
import joblib
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.metrics import (accuracy_score, classification_report, confusion_matrix,
                             mean_absolute_error, mean_squared_error, r2_score,
                             silhouette_score)
from sklearn.model_selection import train_test_split, StratifiedGroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR, MODEL_DIR, REPORT_DIR = ROOT / "dataset", ROOT / "models", ROOT / "reports"
RANDOM_STATE = 42

CLASS_CATEGORICAL = ["occupation", "personality", "family_status", "daily_routine",
                     "transport", "preferred_transport"]
CLASS_NUMERIC = ["age", "monthly_income", "daily_budget", "commute_distance_km",
                 "commute_days_per_month", "policy_bus_fare", "accessibility_need"]
CLASS_FEATURES = CLASS_CATEGORICAL + CLASS_NUMERIC
REG_CATEGORICAL = CLASS_CATEGORICAL + ["transport_choice_after_policy"]
REG_NUMERIC = ["age", "monthly_income", "daily_budget", "commute_distance_km",
               "commute_days_per_month", "policy_bus_fare", "accessibility_need"]
REG_FEATURES = REG_CATEGORICAL + REG_NUMERIC
CLUSTER_CATEGORICAL = ["occupation", "transport", "personality"]
CLUSTER_NUMERIC = ["monthly_income", "daily_budget", "commute_distance_km", "age"]

def make_preprocessor(numeric, categorical):
    return ColumnTransformer([
        ("numeric", Pipeline([("imputer", SimpleImputer(strategy="median")),
                              ("scale", StandardScaler())]), numeric),
        ("categorical", Pipeline([("imputer", SimpleImputer(strategy="most_frequent")),
                                  ("onehot", OneHotEncoder(handle_unknown="ignore"))]), categorical)
    ])

def train():
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    citizens = pd.read_csv(DATA_DIR / "citizens.csv")
    scenarios = pd.read_csv(DATA_DIR / "training_scenarios.csv")

    print("\nTRANSPORT DISTRIBUTION BY BUS FARE:")
    print(pd.crosstab(
        scenarios["policy_bus_fare"],
        scenarios["transport_choice_after_policy"]
    ))

    # Clustering: fit on citizen profiles, not repeated policy rows.
    cluster_pre = make_preprocessor(CLUSTER_NUMERIC, CLUSTER_CATEGORICAL)
    cluster_pipeline = Pipeline([
        ("preprocess", cluster_pre),
        ("model", KMeans(n_clusters=4, random_state=RANDOM_STATE, n_init=20))
    ])
    cluster_labels = cluster_pipeline.fit_predict(citizens)
    transformed = cluster_pipeline.named_steps["preprocess"].transform(citizens)
    silhouette = float(silhouette_score(transformed, cluster_labels))
    joblib.dump(cluster_pipeline, MODEL_DIR / "clustering.pkl")

    # Classification: hold out citizens, so scenarios from one citizen do not leak
    # across train/test. This is a more conservative test than random row splitting.
    train_ids, test_ids = train_test_split(
        citizens["citizen_id"], test_size=0.20, random_state=RANDOM_STATE
    )
    train_df = scenarios[scenarios.citizen_id.isin(train_ids)].copy()
    test_df = scenarios[scenarios.citizen_id.isin(test_ids)].copy()
    
    print("\nTRAINING CLASS DISTRIBUTION:")
    print(train_df["transport_choice_after_policy"].value_counts())

    print("\nTESTING CLASS DISTRIBUTION:")
    print(test_df["transport_choice_after_policy"].value_counts())
    
    X_train, y_train = train_df[CLASS_FEATURES], train_df["transport_choice_after_policy"]
    X_test, y_test = test_df[CLASS_FEATURES], test_df["transport_choice_after_policy"]

    classifier = Pipeline([("preprocess", make_preprocessor(CLASS_NUMERIC, CLASS_CATEGORICAL)),
        ("model", RandomForestClassifier(
            n_estimators=500,
            max_depth=None,
            min_samples_leaf=1,
            min_samples_split=2,
            class_weight="balanced",
            random_state=RANDOM_STATE,
            n_jobs=-1
        ))
    ])
    print("\nRUNNING GROUP CROSS-VALIDATION...")

    cv = StratifiedGroupKFold(
        n_splits=5,
        shuffle=True,
        random_state=RANDOM_STATE
    )

    cv_scores = []

    for fold, (train_idx, val_idx) in enumerate(
        cv.split(X_train, y_train, groups=train_df["citizen_id"]), start=1
    ):
        fold_model = Pipeline([
            ("preprocess", make_preprocessor(CLASS_NUMERIC, CLASS_CATEGORICAL)),
            ("model", RandomForestClassifier(
                n_estimators=500,
                max_depth=None,
                min_samples_leaf=1,
                min_samples_split=2,
                class_weight="balanced",
                random_state=RANDOM_STATE,
                n_jobs=-1
            ))
        ])

        fold_model.fit(X_train.iloc[train_idx], y_train.iloc[train_idx])

        fold_pred = fold_model.predict(X_train.iloc[val_idx])

        fold_accuracy = accuracy_score(y_train.iloc[val_idx], fold_pred)
        cv_scores.append(fold_accuracy)

        print(f"Fold {fold}: Accuracy = {fold_accuracy:.3f}")

    print(f"Average CV Accuracy: {np.mean(cv_scores):.3f}")
    cv_accuracy = float(np.mean(cv_scores))
    classifier.fit(X_train, y_train)
    class_pred = classifier.predict(X_test)
    class_metrics = {
        "accuracy": float(accuracy_score(y_test, class_pred)),
        "cross_validation_accuracy": cv_accuracy,
        "cross_validation_fold_scores": cv_scores,
        "classification_report": classification_report(y_test, class_pred, labels=classifier.classes_, output_dict=True, zero_division=0),
        "confusion_matrix": confusion_matrix(y_test, class_pred,
                              labels=classifier.classes_).tolist(),
        "class_labels": classifier.classes_.tolist(),
        "test_citizen_count": int(test_df.citizen_id.nunique()),
        "test_scenario_count": int(len(test_df))
    }
    joblib.dump(classifier, MODEL_DIR / "classifier.pkl")

    # Regression estimates monthly transport expense conditional on the selected mode.
    Xr = scenarios[REG_FEATURES]
    yr = scenarios["estimated_monthly_transport_expense"]
    train_r, test_r = train_test_split(
        citizens["citizen_id"], test_size=0.20, random_state=RANDOM_STATE
    )
    reg_train = scenarios[scenarios.citizen_id.isin(train_r)]
    reg_test = scenarios[scenarios.citizen_id.isin(test_r)]
    regressor = Pipeline([
        ("preprocess", make_preprocessor(REG_NUMERIC, REG_CATEGORICAL)),
        ("model", RandomForestRegressor(n_estimators=350, max_depth=16,
                 min_samples_leaf=2, random_state=RANDOM_STATE, n_jobs=-1))
    ])
    regressor.fit(reg_train[REG_FEATURES], reg_train["estimated_monthly_transport_expense"])
    reg_pred = regressor.predict(reg_test[REG_FEATURES])
    reg_metrics = {
        "mae_rupees": float(mean_absolute_error(reg_test["estimated_monthly_transport_expense"], reg_pred)),
        "rmse_rupees": float(np.sqrt(mean_squared_error(reg_test["estimated_monthly_transport_expense"], reg_pred))),
        "r2": float(r2_score(reg_test["estimated_monthly_transport_expense"], reg_pred)),
        "test_citizen_count": int(reg_test.citizen_id.nunique()),
        "test_scenario_count": int(len(reg_test))
    }
    joblib.dump(regressor, MODEL_DIR / "regressor.pkl")

    metrics = {
        "project": "The Policy City",
        "data_note": "Synthetic simulated data; metrics measure fit to the simulation generator, not real-world accuracy.",
        "random_state": RANDOM_STATE,
        "citizens": int(len(citizens)),
        "policy_scenarios": int(len(scenarios)),
        "clustering": {"clusters": 4, "silhouette_score": silhouette,
                       "cluster_sizes": pd.Series(cluster_labels).value_counts().sort_index().to_dict()},
        "classification": class_metrics,
        "regression": reg_metrics
    }
    with open(REPORT_DIR / "model_metrics.json", "w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=2)
    with open(MODEL_DIR / "model_metadata.json", "w", encoding="utf-8") as f:
        json.dump({"version": "1.0.0", "random_state": RANDOM_STATE,
                   "classification_features": CLASS_FEATURES,
                   "regression_features": REG_FEATURES,
                   "clustering_features": CLUSTER_NUMERIC + CLUSTER_CATEGORICAL,
                   "artifacts": ["clustering.pkl", "classifier.pkl", "regressor.pkl"]}, f, indent=2)
    print("Training complete.")
    print(f"Clustering silhouette score: {silhouette:.3f}")
    print(f"Classification accuracy: {class_metrics['accuracy']:.3f}")
    print(f"Regression MAE: Rs. {reg_metrics['mae_rupees']:.2f}")
    print(f"Metrics saved to {REPORT_DIR / 'model_metrics.json'}")

if __name__ == "__main__":
    train()
