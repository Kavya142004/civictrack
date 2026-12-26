"""Step 3: train the model that predicts if a complaint will be solved within 7 days.

The data ends on 31 October 2013. A complaint from 30 October that is still open tells
us nothing about "within 7 days", so only complaints created before 24 October are used.
The split is by time: we train on the first two weeks and test on the week after.

    python -m ml.train_resolution
"""

import json

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, average_precision_score, brier_score_loss, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder

ARTIFACTS = "app/ml/artifacts"
FEATURES = ["category", "borough", "weekday", "hour_block"]


def load() -> pd.DataFrame:
    data = pd.read_csv("ml/data/complaints.csv.gz", parse_dates=["created_at", "closed_at"])
    data = data[data["created_at"] < "2013-10-24"].copy()
    days = (data["closed_at"] - data["created_at"]).dt.total_seconds() / 86400
    data = data[~(days < 0)]  # a few rows were closed before they were created
    data["solved_in_7_days"] = (days <= 7).astype(int)  # open complaints have NaN, so 0
    data["weekday"] = data["created_at"].dt.day_of_week.astype(str)
    data["hour_block"] = (data["created_at"].dt.hour // 6).astype(str)  # 4 parts of the day
    return data


def evaluate(truth: pd.Series, probability: np.ndarray) -> dict:
    return {
        "roc_auc": round(roc_auc_score(truth, probability), 4),
        "average_precision": round(average_precision_score(truth, probability), 4),
        "accuracy": round(accuracy_score(truth, probability >= 0.5), 4),
        "brier": round(brier_score_loss(truth, probability), 4),
    }


def build_models() -> dict:
    encoder = OneHotEncoder(handle_unknown="ignore")
    dense = OneHotEncoder(handle_unknown="ignore", sparse_output=False)
    return {
        "logistic regression": make_pipeline(encoder, LogisticRegression(max_iter=1000)),
        "gradient boosting": make_pipeline(
            dense, HistGradientBoostingClassifier(max_iter=100, learning_rate=0.05, random_state=42)
        ),
    }


def main() -> None:
    data = load()
    train = data[data["created_at"] < "2013-10-18"]
    test = data[data["created_at"] >= "2013-10-18"]
    # The last three training days choose the model, so the test week stays untouched.
    fit_part = train[train["created_at"] < "2013-10-15"]
    validation = train[train["created_at"] >= "2013-10-15"]
    print(
        f"train {len(train):,}, test {len(test):,}, solved: {test['solved_in_7_days'].mean():.1%}"
    )

    validation_scores = {}
    for name, model in build_models().items():
        model.fit(fit_part[FEATURES], fit_part["solved_in_7_days"])
        probability = model.predict_proba(validation[FEATURES])[:, 1]
        validation_scores[name] = evaluate(validation["solved_in_7_days"], probability)
        print(" validation", name, validation_scores[name])
    best = max(validation_scores, key=lambda name: validation_scores[name]["roc_auc"])

    model = build_models()[best].fit(train[FEATURES], train["solved_in_7_days"])
    probability = model.predict_proba(test[FEATURES])[:, 1]
    # Simple baseline: always answer with the past rate of the category.
    rates = train.groupby("category")["solved_in_7_days"].mean()
    metrics = {
        "model": best,
        "train_rows": len(train),
        "test_rows": len(test),
        "test_solved_rate": round(float(test["solved_in_7_days"].mean()), 4),
        "validation": validation_scores,
        "test": evaluate(test["solved_in_7_days"], probability),
        "category_rate_baseline": evaluate(test["solved_in_7_days"], test["category"].map(rates)),
        "calibration": [],
    }
    for part in np.array_split(np.argsort(probability), 8):
        metrics["calibration"].append(
            {
                "predicted": round(float(probability[part].mean()), 4),
                "actual": round(float(test["solved_in_7_days"].to_numpy()[part].mean()), 4),
            }
        )
    print(json.dumps(metrics, indent=2))

    final = build_models()[best].fit(data[FEATURES], data["solved_in_7_days"])
    joblib.dump(final, f"{ARTIFACTS}/resolution_model.joblib", compress=3)
    with open(f"{ARTIFACTS}/resolution_metrics.json", "w") as file:
        json.dump(metrics, file, indent=2)


if __name__ == "__main__":
    main()
