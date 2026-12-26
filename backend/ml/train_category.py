"""Step 2: train the model that suggests a category from the complaint text.

Training data:
  * the unique descriptions from the 86,678 real 311 complaints (official wording);
  * 260 short phrases we wrote ourselves in everyday language (citizen_training.csv).

A small transformer (MiniLM) turns each text into 384 numbers that describe its meaning. Then a logistic regression
learns the categories from these numbers. The old way (counting words with TF-IDF) is trained too, for the comparison.

The settings are compared on everyday phrases that were left out of training. The final test uses 104 other sentences
(citizen_sentences.csv) that are never used for training or for choosing the model.

    python -m ml.train_category
"""

import json

import joblib
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score
from sklearn.model_selection import StratifiedKFold

from app.ml.categories import CATEGORIES
from app.ml.sentences import embed

ARTIFACTS = "app/ml/artifacts"


def load_descriptions() -> pd.DataFrame:
    data = pd.read_csv("ml/data/complaints.csv.gz", usecols=["complaint_type", "descriptor",
                                                             "category"])  # fmt: skip
    data["descriptor"] = data["descriptor"].fillna("")
    data["text"] = data["complaint_type"] + " " + data["descriptor"]
    return data.drop_duplicates(["text", "category"]).reset_index(drop=True)


def train(features, labels, strength: float) -> LogisticRegression:
    model = LogisticRegression(C=strength, max_iter=2000, class_weight="balanced")
    return model.fit(features, labels)


def cross_validate(official, everyday, labels, everyday_labels, strength: float) -> float:
    """Train on all official text and 4/5 of the everyday phrases, test on the other 1/5."""
    predictions = np.empty(len(everyday_labels), dtype=object)
    folds = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    for part, test in folds.split(everyday, everyday_labels):
        features = np.concatenate([official, everyday[part]])
        model = train(features, [*labels, *everyday_labels[part]], strength)
        predictions[test] = model.predict(everyday[test])
    return round(f1_score(everyday_labels, predictions, average="macro"), 4)


def main() -> None:
    official = load_descriptions()
    everyday = pd.read_csv("ml/data/citizen_training.csv")
    sentences = pd.read_csv("ml/data/citizen_sentences.csv")
    truth = sentences["category"].to_numpy()
    print(f"{len(official)} official descriptions + {len(everyday)} everyday phrases")

    texts = pd.concat([official["text"], everyday["text"]])
    tfidf = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True).fit(texts)
    ways = {
        "words": lambda column: tfidf.transform(column).toarray(),
        "sentences": lambda column: embed(column.tolist()),
    }
    results, tests = {}, {}
    for way, features in ways.items():
        a, b, c = (
            features(official["text"]),
            features(everyday["text"]),
            features(sentences["text"]),
        )
        old, new = official["category"].to_numpy(), everyday["category"].to_numpy()
        scores = {s: cross_validate(a, b, old, new, s) for s in (1, 3, 10, 30)}
        best = max(scores, key=scores.get)
        model = train(np.concatenate([a, b]), [*old, *new], best)
        results[way] = scores
        tests[way] = (model, model.predict_proba(c), train(a, old, best).predict(c))
        print(f"  {way:10} cross-validation macro F1 {scores}")

    model, chances, official_only = tests["sentences"]
    order = np.argsort(-chances, axis=1)
    predicted = model.classes_[order[:, 0]]
    words_model, words_chances, _ = tests["words"]
    words_predicted = words_model.classes_[words_chances.argmax(axis=1)]
    top3 = [t in model.classes_[o[:3]] for t, o in zip(truth, order, strict=True)]
    report = classification_report(truth, predicted, output_dict=True, zero_division=0)
    labels = list(CATEGORIES)
    metrics = {
        "model": "MiniLM sentence embeddings + logistic regression",
        "training_texts": {"official": len(official), "everyday": len(everyday)},
        "cross_validation_macro_f1": results,
        "citizen_test": {
            "sentences": len(sentences),
            "accuracy": round(accuracy_score(truth, predicted), 4),
            "macro_f1": round(f1_score(truth, predicted, average="macro"), 4),
            "top3_accuracy": round(float(np.mean(top3)), 4),
            "accuracy_without_everyday_phrases": round(accuracy_score(truth, official_only), 4),
            "accuracy_only_words": round(accuracy_score(truth, words_predicted), 4),
            "random_guess": round(1 / len(labels), 4),
            "f1_per_category": {name: round(report[name]["f1-score"], 3) for name in labels},
            "confusion_matrix": confusion_matrix(truth, predicted, labels=labels).tolist(),
            "labels": labels,
        },
    }
    print(json.dumps({k: v for k, v in metrics["citizen_test"].items()
                      if k not in ("confusion_matrix", "labels")}, indent=2))  # fmt: skip
    joblib.dump(model, f"{ARTIFACTS}/category_model.joblib", compress=3)
    with open(f"{ARTIFACTS}/category_metrics.json", "w") as file:
        json.dump(metrics, file, indent=2)


if __name__ == "__main__":
    main()
