"""Fit reference models so anyone using the dataset has a number to beat.

Two feature sets are scored with stratified 5-fold cross-validation:

  full    every predictor in nhanes_diabetes_2021_2023.csv
  brfss   the harmonised view that mirrors CDC Diabetes Health Indicators

Results go to reports/baseline_metrics.csv and reports/baseline_metrics.md.
These are unweighted prediction benchmarks; see docs/METHODOLOGY.md for how to
run a survey-weighted prevalence analysis instead.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (average_precision_score, f1_score, precision_score,
                             recall_score, roc_auc_score)
from sklearn.model_selection import StratifiedKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from nhanes_common import DATA, REPORTS, write_csv

TARGET = "diabetes"
SEED = 20212023
FOLDS = 5
DROP = [
    "participant_id", "survey_cycle", "survey_weight_interview_2yr", "survey_weight_mec_2yr",
    "survey_weight_fasting_2yr", "survey_strata", "survey_psu",
    "diabetes", "diabetes_diagnosed", "diabetes_undiagnosed", "glycemic_status",
]


def make_pipeline(features: pd.DataFrame, model: str) -> Pipeline:
    categorical = features.select_dtypes(include=["object", "string"]).columns.tolist()
    numeric = [c for c in features.columns if c not in categorical]

    if model == "logistic_regression":
        # Left unweighted so the predicted probabilities stay calibrated and the
        # prevalence threshold below means the same thing for both models.
        estimator = LogisticRegression(max_iter=3000, random_state=SEED)
        numeric_steps = Pipeline([("impute", SimpleImputer(strategy="median")), ("scale", StandardScaler())])
    else:
        estimator = HistGradientBoostingClassifier(
            max_iter=300, learning_rate=0.06, max_leaf_nodes=31,
            l2_regularization=1.0, random_state=SEED)
        numeric_steps = Pipeline([("impute", SimpleImputer(strategy="median"))])

    encoder = OneHotEncoder(handle_unknown="ignore", min_frequency=20, sparse_output=False)
    preprocess = ColumnTransformer([
        ("numeric", numeric_steps, numeric),
        ("categorical", Pipeline([
            ("impute", SimpleImputer(strategy="most_frequent")),
            ("encode", encoder),
        ]), categorical),
    ])
    return Pipeline([("preprocess", preprocess), ("model", estimator)])


def cross_validate(features: pd.DataFrame, target: pd.Series, model: str) -> dict[str, float]:
    splitter = StratifiedKFold(n_splits=FOLDS, shuffle=True, random_state=SEED)
    predicted = np.zeros(len(target))
    for train_index, test_index in splitter.split(features, target):
        pipeline = make_pipeline(features, model)
        pipeline.fit(features.iloc[train_index], target.iloc[train_index])
        predicted[test_index] = pipeline.predict_proba(features.iloc[test_index])[:, 1]

    # Threshold at the observed prevalence rather than 0.5: the classes are
    # imbalanced, and a 0.5 cut would hide most of the recall the model has.
    labels = (predicted >= target.mean()).astype(int)
    return {
        "roc_auc": roc_auc_score(target, predicted),
        "pr_auc": average_precision_score(target, predicted),
        "precision": precision_score(target, labels, zero_division=0),
        "recall": recall_score(target, labels),
        "f1": f1_score(target, labels),
        "prevalence": target.mean(),
    }


def permutation_importance_top(features: pd.DataFrame, target: pd.Series, count: int = 12) -> pd.DataFrame:
    """Rank predictors by the ROC-AUC lost when a single column is shuffled."""
    splitter = StratifiedKFold(n_splits=FOLDS, shuffle=True, random_state=SEED)
    train_index, test_index = next(iter(splitter.split(features, target)))
    pipeline = make_pipeline(features, "gradient_boosting")
    pipeline.fit(features.iloc[train_index], target.iloc[train_index])

    holdout, truth = features.iloc[test_index], target.iloc[test_index]
    base = roc_auc_score(truth, pipeline.predict_proba(holdout)[:, 1])

    generator = np.random.default_rng(SEED)
    drops = {}
    for column in features.columns:
        shuffled = holdout.copy()
        shuffled[column] = generator.permutation(shuffled[column].to_numpy())
        drops[column] = base - roc_auc_score(truth, pipeline.predict_proba(shuffled)[:, 1])
    ranked = pd.Series(drops).sort_values(ascending=False).head(count)
    return pd.DataFrame({"feature": ranked.index, "roc_auc_drop": ranked.to_numpy()})


def markdown_table(frame: pd.DataFrame) -> str:
    """Render a small frame as a Markdown table without pulling in tabulate."""
    header = list(frame.columns)
    rows = [[str(value) for value in record] for record in frame.itertuples(index=False)]
    widths = [max(len(header[i]), *(len(row[i]) for row in rows)) for i in range(len(header))]
    line = lambda cells: "| " + " | ".join(c.ljust(w) for c, w in zip(cells, widths)) + " |"
    return "\n".join([line(header), "|" + "|".join("-" * (w + 2) for w in widths) + "|", *map(line, rows)])


def main() -> None:
    model_table = pd.read_csv(DATA / "nhanes_diabetes_2021_2023.csv")
    brfss_table = pd.read_csv(DATA / "nhanes_diabetes_brfss_harmonized.csv")

    datasets = {
        "full": (model_table.drop(columns=DROP), model_table[TARGET]),
        "brfss_harmonized": (brfss_table.drop(columns=["ID", "Diabetes_binary"]), brfss_table["Diabetes_binary"]),
    }

    rows = []
    for feature_set, (features, target) in datasets.items():
        for model in ["logistic_regression", "gradient_boosting"]:
            scores = cross_validate(features, target, model)
            rows.append({"feature_set": feature_set, "n_features": features.shape[1], "model": model, **scores})
            print(f"{feature_set:17s} {model:20s} "
                  f"ROC-AUC={scores['roc_auc']:.3f}  PR-AUC={scores['pr_auc']:.3f}  "
                  f"recall={scores['recall']:.3f}  precision={scores['precision']:.3f}")

    metrics = pd.DataFrame(rows).round(4)
    importance = permutation_importance_top(*datasets["full"]).round(4)

    REPORTS.mkdir(parents=True, exist_ok=True)
    write_csv(metrics, REPORTS / "baseline_metrics.csv")
    write_csv(importance, REPORTS / "feature_importance.csv")

    lines = [
        "# Baseline results",
        "",
        f"Stratified {FOLDS}-fold cross-validation, seed {SEED}, out-of-fold predictions pooled before scoring.",
        "Precision, recall and F1 use a decision threshold set at the observed prevalence "
        f"({model_table[TARGET].mean():.3f}) rather than 0.5.",
        "",
        markdown_table(metrics),
        "",
        "## Permutation importance, gradient boosting on the full feature set",
        "",
        "ROC-AUC lost on a held-out fold when a single column is shuffled.",
        "",
        markdown_table(importance),
        "",
        "Reproduce with `python scripts/baseline_model.py`.",
        "",
    ]
    # newline="\n" keeps the report byte-identical on Windows and Linux.
    (REPORTS / "baseline_metrics.md").write_text("\n".join(lines), encoding="utf-8", newline="\n")
    print(f"\nwrote {REPORTS / 'baseline_metrics.md'}")


if __name__ == "__main__":
    main()
