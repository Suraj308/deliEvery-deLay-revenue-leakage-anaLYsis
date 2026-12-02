"""Leakage-aware late-delivery risk model.

Usage:
    python python/train_risk_model.py --input outputs/model/order_risk_features.csv
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler


def top_decile_capture(y_true: pd.Series, scores: np.ndarray) -> float:
    n = max(1, int(np.ceil(0.10 * len(scores))))
    top_idx = np.argsort(scores)[::-1][:n]
    total_positives = float(np.sum(y_true))
    if total_positives == 0:
        return float("nan")
    return float(np.sum(y_true.iloc[top_idx]) / total_positives)


def build_preprocessor(num_cols, cat_cols):
    num_pipe = Pipeline([
        ("imputer", SimpleImputer(strategy="median")),
        ("scale", StandardScaler()),
    ])
    cat_pipe = Pipeline([
        ("imputer", SimpleImputer(strategy="most_frequent")),
        ("onehot", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
    ])
    return ColumnTransformer([
        ("num", num_pipe, num_cols),
        ("cat", cat_pipe, cat_cols),
    ], remainder="drop")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, default=Path("outputs/model"))
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(args.input, parse_dates=["order_purchase_timestamp", "order_estimated_delivery_date"])
    df = df.sort_values("order_purchase_timestamp").reset_index(drop=True)

    target = "late_order"
    id_cols = ["order_id", "order_purchase_timestamp", "order_estimated_delivery_date", target]
    features = [c for c in df.columns if c not in id_cols]
    numeric_cols = [
        c for c in features
        if pd.api.types.is_numeric_dtype(df[c])
    ]
    categorical_cols = [c for c in features if c not in numeric_cols]

    # Chronological split; last 20% of dates is the holdout.
    cutoff = df["order_purchase_timestamp"].quantile(0.80)
    train = df[df["order_purchase_timestamp"] < cutoff].copy()
    test = df[df["order_purchase_timestamp"] >= cutoff].copy()
    X_train, y_train = train[features], train[target]
    X_test, y_test = test[features], test[target]

    pre = build_preprocessor(numeric_cols, categorical_cols)
    models = {
        "logistic_regression": LogisticRegression(max_iter=1500, class_weight="balanced", random_state=42),
        "hist_gradient_boosting": HistGradientBoostingClassifier(
            max_iter=250,
            learning_rate=0.06,
            max_leaf_nodes=31,
            l2_regularization=1.0,
            random_state=42,
        ),
    }

    results = []
    for name, model in models.items():
        pipe = Pipeline([( "preprocess", pre), ("model", model)])
        pipe.fit(X_train, y_train)
        scores = pipe.predict_proba(X_test)[:, 1]
        result = {
            "model": name,
            "train_rows": int(len(train)),
            "test_rows": int(len(test)),
            "test_late_rate_pct": float(y_test.mean() * 100),
            "roc_auc": float(roc_auc_score(y_test, scores)),
            "pr_auc": float(average_precision_score(y_test, scores)),
            "top_10pct_late_capture": top_decile_capture(y_test.reset_index(drop=True), scores),
        }
        results.append(result)
        joblib.dump(pipe, args.output_dir / f"{name}.joblib")

        if name == "hist_gradient_boosting":
            predictions = test[["order_id", "order_purchase_timestamp", target]].copy()
            predictions["risk_score"] = scores
            predictions["risk_decile"] = pd.qcut(predictions["risk_score"].rank(method="first", ascending=False), 10, labels=list(range(1, 11)))
            predictions.to_csv(args.output_dir / "test_predictions.csv", index=False)

    with open(args.output_dir / "model_metrics.json", "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)

    print(pd.DataFrame(results).to_string(index=False))
    print(f"Saved artifacts to {args.output_dir}")


if __name__ == "__main__":
    main()
