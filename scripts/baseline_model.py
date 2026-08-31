"""Fit reference models so anyone using the dataset has a number to beat.

Feature blocks are added in nested order - demographics, questionnaire, body
measures, blood pressure, laboratory - and each is scored with stratified
5-fold cross-validation, so the incremental value of the clinical measurements
can be read off directly.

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


# Predictors grouped by what it costs to collect them, cheapest first. The
# blocks are added cumulatively so each step shows what the extra collection buys.
BLOCKS = {
    "demographics": [
        "age_years", "age_group", "sex", "race_ethnicity", "education_level", "education_code",
        "marital_status", "born_in_us", "family_income_poverty_ratio", "income_poverty_category",
        "pregnant", "work_status",
    ],
    "questionnaire": [
        "tried_to_lose_weight_past_year", "hypertension_diagnosed", "bp_medication",
        "high_cholesterol_diagnosed", "cholesterol_medication", "moderate_ltp_minutes_week",
        "vigorous_ltp_minutes_week", "total_ltp_met_minutes_week", "meets_activity_guidelines",
        "sedentary_minutes_day", "smoked_100_cigarettes", "smoking_status",
        "alcohol_drinks_per_week", "heavy_alcohol_use", "sleep_hours_weekday",
        "sleep_hours_weekend", "phq9_score", "depression_screen_positive", "general_health",
        "general_health_label", "has_health_insurance", "routine_healthcare_place",
        "mental_health_care_past_year", "asthma", "congestive_heart_failure",
        "coronary_heart_disease", "angina", "heart_attack", "stroke", "liver_condition",
        "thyroid_problem", "cancer_any", "weak_or_failing_kidneys", "heart_disease_or_attack",
    ],
    "body measures": [
        "bmi_kg_m2", "bmi_category", "weight_kg", "height_cm", "waist_circumference_cm",
        "hip_circumference_cm", "arm_circumference_cm", "waist_to_height_ratio",
        "waist_to_hip_ratio", "weight_change_1yr_kg",
    ],
    "blood pressure": [
        "avg_systolic_bp_mmhg", "avg_diastolic_bp_mmhg", "avg_pulse_bpm",
        "pulse_pressure_mmhg", "hypertension_measured",
    ],
    "laboratory": [
        "hdl_cholesterol_mg_dl", "total_cholesterol_mg_dl", "ldl_cholesterol_mg_dl",
        "triglycerides_mg_dl", "non_hdl_cholesterol_mg_dl", "triglyceride_hdl_ratio",
        "alt_u_l", "ast_u_l", "ggt_u_l", "uric_acid_mg_dl", "creatinine_mg_dl", "albumin_g_dl",
        "egfr_ml_min_1_73m2", "white_blood_cell_count_1000_ul", "hemoglobin_g_dl",
        "platelet_count_1000_ul",
    ],
}


def cumulative_blocks(columns: pd.Index) -> dict[str, list[str]]:
    """Expand BLOCKS into cumulative feature sets, checking nothing was missed."""
    assigned = [c for block in BLOCKS.values() for c in block]
    if sorted(assigned) != sorted(columns):
        missing = sorted(set(columns) - set(assigned))
        extra = sorted(set(assigned) - set(columns))
        raise SystemExit(f"block definitions are stale. unassigned: {missing}; unknown: {extra}")

    sets, running = {}, []
    for name, block in BLOCKS.items():
        running = running + block
        sets[f"+ {name}" if running != block else name] = list(running)
    return sets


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
    features = model_table.drop(columns=DROP)
    target = model_table[TARGET]

    rows, previous = [], None
    for name, columns in cumulative_blocks(features.columns).items():
        subset = features[columns]
        for model in ["logistic_regression", "gradient_boosting"]:
            scores = cross_validate(subset, target, model)
            gain = scores["roc_auc"] - previous if model == "gradient_boosting" and previous else None
            rows.append({"feature_set": name, "n_features": subset.shape[1], "model": model,
                         **scores, "roc_auc_gain": gain})
            print(f"{name:20s} {model:20s} ROC-AUC={scores['roc_auc']:.3f}  "
                  f"PR-AUC={scores['pr_auc']:.3f}  recall={scores['recall']:.3f}"
                  + (f"  (+{gain:.3f})" if gain else ""))
            if model == "gradient_boosting":
                previous = scores["roc_auc"]

    metrics = pd.DataFrame(rows).round(4)
    importance = permutation_importance_top(features, target).round(4)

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
