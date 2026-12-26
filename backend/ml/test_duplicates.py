"""Step 4: how good is the duplicate search? Compares it with the old way (same words, TF-IDF).

40 pairs describe the same problem in other words. The other 40 pairs belong to the same category, but the problem is another
one. The first half of the pairs chooses the limit, the second half is the test.

    python -m ml.test_duplicates
"""

import json

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import roc_auc_score

from app.ml.sentences import embed

FILE = "app/ml/artifacts/duplicate_metrics.json"


def compare_words(first: list[str], second: list[str]) -> np.ndarray:
    tfidf = TfidfVectorizer().fit(first + second)
    return np.asarray(tfidf.transform(first).multiply(tfidf.transform(second)).sum(axis=1)).ravel()


def measure(similar: np.ndarray, same: np.ndarray) -> dict:
    choose = np.arange(len(same)) % 2 == 0
    limits = np.arange(0.05, 0.95, 0.01)
    right = [((similar[choose] >= limit) == same[choose]).mean() for limit in limits]
    limit = float(np.median(limits[np.array(right) == max(right)]))
    answer, truth = similar[~choose] >= limit, same[~choose]
    return {
        "limit": round(limit, 2),
        "right": round(float((answer == truth).mean()), 3),
        "found": round(float(answer[truth].mean()), 3),
        "false_alarms": round(float(answer[~truth].mean()), 3),
        "roc_auc": round(float(roc_auc_score(truth, similar[~choose])), 3),
    }


def main() -> None:
    pairs = pd.read_csv("ml/data/duplicate_pairs.csv").sample(frac=1, random_state=1)
    first, second = pairs["first"].tolist(), pairs["second"].tolist()
    same = pairs["same"].to_numpy() == 1
    result = {
        "pairs": len(pairs),
        "sentences": measure((embed(first) * embed(second)).sum(axis=1), same),
        "same_words": measure(compare_words(first, second), same),
    }
    print(json.dumps(result, indent=2))
    with open(FILE, "w") as file:
        json.dump(result, file, indent=2)


if __name__ == "__main__":
    main()
