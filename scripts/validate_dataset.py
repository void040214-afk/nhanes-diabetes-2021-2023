"""Check the published CSVs against the guarantees the README makes.

Run after build_dataset.py and make_metadata.py. Exits non-zero on the first
failing group of checks so it can be wired straight into CI.
"""

from __future__ import annotations

import sys

import pandas as pd

from nhanes_common import DATA

# Values outside these ranges are physiologically impossible rather than merely
# unusual, so anything caught here is a build error and not survey noise.
RANGES = {
    "age_years": (18, 80),
    "bmi_kg_m2": (10, 90),
    "weight_kg": (25, 300),
    "height_cm": (120, 220),
    "waist_circumference_cm": (50, 200),
    "avg_systolic_bp_mmhg": (60, 260),
    "avg_diastolic_bp_mmhg": (25, 160),
    "avg_pulse_bpm": (30, 200),
    "hdl_cholesterol_mg_dl": (5, 200),
    "total_cholesterol_mg_dl": (50, 700),
    "egfr_ml_min_1_73m2": (2, 200),
    "family_income_poverty_ratio": (0, 5),
    "sedentary_minutes_day": (0, 1380),
    "sleep_hours_weekday": (1, 24),
    "phq9_score": (0, 27),
    "general_health": (1, 5),
    "age_group_brfss": (1, 13),
}

BINARY = [
    "born_in_us", "pregnant", "tried_to_lose_weight_past_year", "hypertension_measured",
    "hypertension_diagnosed", "bp_medication", "high_cholesterol_diagnosed", "cholesterol_medication",
    "meets_activity_guidelines", "smoked_100_cigarettes", "heavy_alcohol_use",
    "depression_screen_positive", "has_health_insurance", "routine_healthcare_place",
    "mental_health_care_past_year", "asthma", "congestive_heart_failure", "coronary_heart_disease",
    "angina", "heart_attack", "stroke", "liver_condition", "thyroid_problem", "cancer_any",
    "weak_or_failing_kidneys", "heart_disease_or_attack", "diabetes", "diabetes_diagnosed",
    "diabetes_undiagnosed",
]

# Anything that goes into the outcome must never appear in a predictor table.
LABEL_SOURCE_TERMS = ["hba1c", "glucose", "insulin", "homa", "diq", "lbxgh", "lbxglu"]


def main() -> int:
    failures: list[str] = []

    def check(condition: bool, message: str) -> None:
        if not condition:
            failures.append(message)

    model = pd.read_csv(DATA / "nhanes_diabetes_2021_2023.csv")
    brfss = pd.read_csv(DATA / "nhanes_diabetes_brfss_harmonized.csv")
    audit = pd.read_csv(DATA / "label_audit_not_for_modeling.csv")
    dictionary = pd.read_csv(DATA / "data_dictionary.csv")
    quality = pd.read_csv(DATA / "data_quality_report.csv")

    # --- shape and keys ------------------------------------------------------
    check(len(model) == 6001, f"expected 6001 rows, found {len(model)}")
    check(model["participant_id"].is_unique, "participant_id is not unique")
    check(len(brfss) == len(model) == len(audit), "the three tables disagree on row count")
    check(set(brfss["ID"]) == set(model["participant_id"]) == set(audit["participant_id"]),
          "participant identifiers differ between tables")

    # --- documentation stays in step ----------------------------------------
    check(list(dictionary["variable"]) == list(model.columns),
          "data_dictionary.csv does not match the dataset columns, in order")
    check(list(quality["variable"]) == list(model.columns),
          "data_quality_report.csv does not match the dataset columns, in order")

    # --- target leakage ------------------------------------------------------
    for table, name in [(model, "full dataset"), (brfss, "BRFSS view")]:
        leaked = [c for c in table.columns if any(t in c.lower() for t in LABEL_SOURCE_TERMS)]
        check(not leaked, f"{name} exposes label source columns: {leaked}")

    # --- labels --------------------------------------------------------------
    check(set(model["diabetes"].unique()) == {0, 1}, "diabetes is not strictly 0/1")
    check(int(model["diabetes"].sum()) == 1053, f"diabetes positives changed: {int(model['diabetes'].sum())}")
    check(set(model["glycemic_status"].unique()) <= {0, 1, 2}, "glycemic_status is outside 0/1/2")
    check(model.loc[model["glycemic_status"].eq(2), "diabetes"].eq(1).all(),
          "glycemic_status 2 does not always imply diabetes 1")
    check(model.loc[model["diabetes"].eq(0), "diabetes_diagnosed"].eq(0).all(),
          "a diagnosed respondent is labelled non-diabetic")
    check(model["diabetes_undiagnosed"].le(model["diabetes"]).all(),
          "diabetes_undiagnosed is set where diabetes is 0")

    # --- label reproduces from the audit table ------------------------------
    merged = model[["participant_id", "diabetes"]].merge(audit, on="participant_id", suffixes=("", "_audit"))
    recomputed = ((merged["hba1c_percent"] >= 6.5)
                  | (merged["fasting_glucose_mg_dl"] >= 126)
                  | merged["doctor_diagnosed_diabetes_code"].eq(1)).astype(int)
    check(recomputed.equals(merged["diabetes"]), "the label cannot be reproduced from the audit table")
    check(audit["hba1c_percent"].notna().all(), "a cohort member has no HbA1c value")

    # --- value ranges and codings -------------------------------------------
    for column, (low, high) in RANGES.items():
        values = model[column].dropna()
        check(values.between(low, high).all(),
              f"{column} leaves [{low}, {high}]: min={values.min()}, max={values.max()}")
    for column in BINARY:
        values = set(model[column].dropna().unique())
        check(values <= {0, 1}, f"{column} is not binary, found {sorted(values)}")

    check(set(model["sex"].unique()) == {"male", "female"}, "unexpected sex categories")
    check(set(model["smoking_status"].dropna().unique()) == {"never", "former", "current"},
          "unexpected smoking_status categories")
    check(model["survey_weight_mec_2yr"].gt(0).all(), "an examined participant has a zero MEC weight")
    check(model["survey_psu"].isin([1, 2]).all(), "survey_psu is outside 1/2")

    # --- BRFSS view ----------------------------------------------------------
    check(brfss["Sex"].isin([0, 1]).all(), "BRFSS Sex is not 0/1")
    check(brfss["Age"].between(1, 13).all(), "BRFSS Age is outside 1-13")
    check(brfss["Education"].dropna().between(1, 6).all(), "BRFSS Education is outside 1-6")
    check(brfss["Income"].dropna().between(1, 8).all(), "BRFSS Income is outside 1-8")
    check(brfss["GenHlth"].dropna().between(1, 5).all(), "BRFSS GenHlth is outside 1-5")
    check(brfss["Diabetes_binary"].equals(model["diabetes"]), "the BRFSS view target differs from the dataset target")

    if failures:
        print(f"FAILED  {len(failures)} check(s):")
        for failure in failures:
            print(f"  - {failure}")
        return 1

    print(f"PASSED  {len(model):,} rows x {model.shape[1]} columns; "
          f"{int(model['diabetes'].sum()):,} positives ({model['diabetes'].mean():.1%}); "
          f"BRFSS view {brfss.shape[1]} columns; no label leakage")
    return 0


if __name__ == "__main__":
    sys.exit(main())
