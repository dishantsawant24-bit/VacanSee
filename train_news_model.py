"""Train a reproducible baseline on the separately sourced news corpus."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import SGDClassifier
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "news_data" / "RealFakeNews.csv"
OUT = ROOT / "news_artifacts"


def normalized_hash(text: str) -> str:
    normalized = " ".join(str(text).lower().split())
    return hashlib.sha256(normalized.encode("utf-8", errors="ignore")).hexdigest()


def main() -> None:
    OUT.mkdir(exist_ok=True)
    df = pd.read_csv(DATA, usecols=["text", "label"])
    # Cap unusually long copies so training remains practical on a laptop.
    df["text"] = df["text"].fillna("").astype(str).str.strip().str.slice(0, 6000)
    df["label"] = df["label"].astype(str).str.upper().str.strip()
    df = df[df["label"].isin(["FAKE", "REAL"]) & (df["text"].str.len() >= 40)].copy()
    df["content_hash"] = df["text"].map(normalized_hash)
    # Keep one copy of normalized duplicates to reduce train/test contamination.
    df = df.drop_duplicates("content_hash").reset_index(drop=True)
    x_train, x_test, y_train, y_test = train_test_split(
        df["text"], df["label"], test_size=0.2, random_state=42, stratify=df["label"]
    )
    model = Pipeline([
        ("features", TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_features=20_000,
                                     strip_accents="unicode", sublinear_tf=True,
                                     stop_words="english")),
        ("classifier", SGDClassifier(loss="log_loss", max_iter=3, tol=1e-3,
                                      class_weight="balanced", alpha=1e-5,
                                      random_state=42, n_jobs=-1)),
    ])
    model.fit(x_train, y_train)
    predicted = model.predict(x_test)
    metrics = {
        "dataset": "RealFakeNews",
        "dataset_card_rows": 108032,
        "usable_unique_rows": int(len(df)),
        "train_rows": int(len(x_train)),
        "test_rows": int(len(x_test)),
        "label_counts": {str(k): int(v) for k, v in df["label"].value_counts().items()},
        "accuracy": float(accuracy_score(y_test, predicted)),
        "macro_f1": float(f1_score(y_test, predicted, average="macro")),
        "classification_report": classification_report(y_test, predicted, output_dict=True),
        "confusion_matrix_labels": list(model.classes_),
        "confusion_matrix": confusion_matrix(y_test, predicted, labels=model.classes_).tolist(),
        "split": "stratified random 80/20 after normalized exact deduplication; source-held-out evaluation unavailable because source IDs are absent",
        "seed": 42,
        "caveat": "Dataset-provided labels are proxies, not claim-level independent fact-checks; scores are not truth probabilities or deployment accuracy.",
    }
    import joblib
    joblib.dump(model, OUT / "news_text_model.joblib", compress=3)
    (OUT / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print(json.dumps({k: metrics[k] for k in ("usable_unique_rows", "train_rows", "test_rows", "label_counts", "accuracy", "macro_f1", "confusion_matrix")}, indent=2))


if __name__ == "__main__":
    main()
