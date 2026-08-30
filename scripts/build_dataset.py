"""Build the NHANES August 2021 - August 2023 diabetes classification dataset.

Official NHANES component files are downloaded from CDC/NCHS, merged on SEQN and
recoded into analysis-ready variables. Three tables are produced:

  data/nhanes_diabetes_2021_2023.csv          full predictor set + survey design
  data/nhanes_diabetes_brfss_harmonized.csv   BRFSS-compatible view (UCI id 891)
  data/label_audit_not_for_modeling.csv       label provenance, never a predictor

Every variable used to define the outcome (HbA1c, fasting and serum glucose,
insulin, the diabetes questionnaire and diabetes medication) is confined to the
audit table so the predictor tables cannot leak the target.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from nhanes_common import CYCLE, DATA, clean, download, load, write_csv, yes_no

MIN_AGE = 18

RACE_LABELS = {
    1: "Mexican American", 2: "Other Hispanic", 3: "Non-Hispanic White",
    4: "Non-Hispanic Black", 6: "Non-Hispanic Asian", 7: "Other or multiracial",
}
EDUCATION_LABELS = {
    1: "Less than 9th grade", 2: "9th-11th grade", 3: "High school/GED",
    4: "Some college/AA", 5: "College graduate or above",
}
MARITAL_LABELS = {1: "Married or living with partner", 2: "Widowed, divorced or separated", 3: "Never married"}
WORK_LABELS = {1: "Working", 2: "With a job but not at work", 3: "Looking for work", 4: "Not working"}
GENERAL_HEALTH_LABELS = {1: "Excellent", 2: "Very good", 3: "Good", 4: "Fair", 5: "Poor"}

# ALQ121: usual drinking frequency in the past 12 months -> drinking days per week.
DRINK_DAYS_PER_WEEK = {
    0: 0.0,             # never in the last year
    1: 7.0,             # every day
    2: 6.0,             # nearly every day
    3: 3.5,             # 3 to 4 times a week
    4: 2.0,             # 2 times a week
    5: 1.0,             # once a week
    6: 2.5 * 12 / 52,   # 2 to 3 times a month
    7: 1.0 * 12 / 52,   # once a month
    8: 9.0 / 52,        # 7 to 11 times in the last year
    9: 4.5 / 52,        # 3 to 6 times in the last year
    10: 1.5 / 52,       # 1 to 2 times in the last year
}

# BRFSS _AGEG5YR bands, reproduced from exact age so the harmonised view lines up
# with the CDC Diabetes Health Indicators dataset (UCI id 891).
BRFSS_AGE_EDGES = [18, 25, 30, 35, 40, 45, 50, 55, 60, 65, 70, 75, 80, np.inf]


def weekly_minutes(frequency: pd.Series, unit: pd.Series, duration: pd.Series) -> pd.Series:
    """Convert an NHANES frequency/unit/duration triple to minutes per week."""
    factor = unit.astype("string").str.strip().map({"D": 7.0, "W": 1.0, "M": 12.0 / 52.0, "Y": 1.0 / 52.0})
    frequency = clean(frequency, "xlarge")
    duration = clean(duration, "xlarge").mask(lambda s: s > 1440)  # more than a full day is implausible
    minutes = frequency * factor * duration
    # NHANES skips unit and duration whenever the reported frequency is zero.
    minutes = minutes.mask(frequency.eq(0), 0.0)
    return minutes.mask(minutes > 7 * 1440)


def egfr_ckd_epi_2021(creatinine: pd.Series, age: pd.Series, is_female: pd.Series) -> pd.Series:
    """Race-free CKD-EPI 2021 estimated glomerular filtration rate (mL/min/1.73m2)."""
    kappa = np.where(is_female, 0.7, 0.9)
    alpha = np.where(is_female, -0.241, -0.302)
    ratio = creatinine / kappa
    value = (142
             * np.minimum(ratio, 1) ** alpha
             * np.maximum(ratio, 1) ** -1.200
             * 0.9938 ** age
             * np.where(is_female, 1.012, 1.0))
    return pd.Series(value, index=creatinine.index).where(creatinine.notna())


def merge_components() -> pd.DataFrame:
    demo = load("DEMO_L")[[
        "SEQN", "RIDAGEYR", "RIAGENDR", "RIDRETH3", "DMDEDUC2", "DMDMARTZ", "DMDBORN4",
        "RIDEXPRG", "INDFMPIR", "WTINT2YR", "WTMEC2YR", "SDMVSTRA", "SDMVPSU",
    ]]
    bmx = load("BMX_L")[["SEQN", "BMXWT", "BMXHT", "BMXBMI", "BMXWAIST", "BMXHIP", "BMXARMC"]]

    bpx = load("BPXO_L")
    bpx["avg_systolic_bp_mmhg"] = bpx[["BPXOSY1", "BPXOSY2", "BPXOSY3"]].mean(axis=1)
    bpx["avg_diastolic_bp_mmhg"] = bpx[["BPXODI1", "BPXODI2", "BPXODI3"]].mean(axis=1)
    bpx["avg_pulse_bpm"] = bpx[["BPXOPLS1", "BPXOPLS2", "BPXOPLS3"]].mean(axis=1)
    # A diastolic reading of zero means the device could not detect the phase.
    bpx["avg_diastolic_bp_mmhg"] = bpx["avg_diastolic_bp_mmhg"].mask(bpx["avg_diastolic_bp_mmhg"] <= 0)
    bpx = bpx[["SEQN", "avg_systolic_bp_mmhg", "avg_diastolic_bp_mmhg", "avg_pulse_bpm"]]

    labs = (load("HDL_L")[["SEQN", "LBDHDD"]]
            .merge(load("TCHOL_L")[["SEQN", "LBXTC"]], on="SEQN", how="outer")
            .merge(load("TRIGLY_L")[["SEQN", "LBXTLG", "LBDLDL"]], on="SEQN", how="outer")
            .merge(load("BIOPRO_L")[["SEQN", "LBXSATSI", "LBXSASSI", "LBXSGTSI",
                                     "LBXSUA", "LBXSCR", "LBXSAL"]], on="SEQN", how="outer")
            .merge(load("CBC_L")[["SEQN", "LBXWBCSI", "LBXHGB", "LBXPLTSI"]], on="SEQN", how="outer"))

    # Label sources. These stay out of every predictor table.
    label = (load("GHB_L")[["SEQN", "LBXGH"]]
             .merge(load("GLU_L")[["SEQN", "LBXGLU", "WTSAF2YR"]], on="SEQN", how="outer")
             .merge(load("INS_L")[["SEQN", "LBXIN"]], on="SEQN", how="outer")
             .merge(load("DIQ_L")[["SEQN", "DIQ010", "DIQ050", "DIQ070", "DIQ160"]], on="SEQN", how="outer"))

    paq = load("PAQ_L")
    paq["moderate_ltp_minutes_week"] = weekly_minutes(paq["PAD790Q"], paq["PAD790U"], paq["PAD800"])
    paq["vigorous_ltp_minutes_week"] = weekly_minutes(paq["PAD810Q"], paq["PAD810U"], paq["PAD820"])
    paq["sedentary_minutes_day"] = clean(paq["PAD680"], "xlarge").mask(lambda s: s > 1380)
    paq = paq[["SEQN", "moderate_ltp_minutes_week", "vigorous_ltp_minutes_week", "sedentary_minutes_day"]]

    smq = load("SMQ_L")[["SEQN", "SMQ020", "SMQ040"]]
    alq = load("ALQ_L")[["SEQN", "ALQ111", "ALQ121", "ALQ130"]]
    slq = load("SLQ_L")[["SEQN", "SLD012", "SLD013"]]
    dpq = load("DPQ_L")[["SEQN"] + [f"DPQ{i:03d}" for i in range(10, 100, 10)]]
    bpq = load("BPQ_L")[["SEQN", "BPQ020", "BPQ150", "BPQ080", "BPQ101D"]]
    mcq = load("MCQ_L")[["SEQN", "MCQ010", "MCQ160B", "MCQ160C", "MCQ160D", "MCQ160E",
                         "MCQ160F", "MCQ160L", "MCQ160M", "MCQ220"]]
    kiq = load("KIQ_U_L")[["SEQN", "KIQ022"]]
    hiq = load("HIQ_L")[["SEQN", "HIQ011"]]
    huq = load("HUQ_L")[["SEQN", "HUQ010", "HUQ030", "HUQ090"]]
    ocq = load("OCQ_L")[["SEQN", "OCD150"]]
    whq = load("WHQ_L")[["SEQN", "WHQ070", "WHD050"]]

    merged = demo
    for part in [bmx, bpx, labs, label, paq, smq, alq, slq, dpq, bpq, mcq, kiq, hiq, huq, ocq, whq]:
        merged = merged.merge(part, on="SEQN", how="left", validate="one_to_one")
    return merged


def derive(raw: pd.DataFrame) -> pd.DataFrame:
    out = pd.DataFrame(index=raw.index)

    # ---- identifiers and survey design -------------------------------------
    out["participant_id"] = raw["SEQN"]
    out["survey_cycle"] = CYCLE
    out["survey_weight_interview_2yr"] = raw["WTINT2YR"]
    out["survey_weight_mec_2yr"] = raw["WTMEC2YR"]
    out["survey_weight_fasting_2yr"] = raw["WTSAF2YR"]
    out["survey_strata"] = raw["SDMVSTRA"].astype("Int16")
    out["survey_psu"] = raw["SDMVPSU"].astype("Int8")

    # ---- demographics ------------------------------------------------------
    age = raw["RIDAGEYR"]
    is_female = raw["RIAGENDR"].eq(2)
    out["age_years"] = age
    out["age_group_brfss"] = pd.cut(age, BRFSS_AGE_EDGES, right=False, labels=range(1, 14)).astype("Int8")
    out["sex"] = raw["RIAGENDR"].map({1: "male", 2: "female"})
    out["race_ethnicity"] = raw["RIDRETH3"].map(RACE_LABELS)
    out["education_level"] = clean(raw["DMDEDUC2"]).map(EDUCATION_LABELS)
    out["education_code"] = clean(raw["DMDEDUC2"]).astype("Int8")
    out["marital_status"] = clean(raw["DMDMARTZ"], "medium").map(MARITAL_LABELS)
    out["born_in_us"] = yes_no(raw["DMDBORN4"], "medium")
    out["family_income_poverty_ratio"] = raw["INDFMPIR"]
    out["income_poverty_category"] = pd.cut(
        raw["INDFMPIR"], [0, 1.0, 2.0, 4.0, np.inf], right=False, labels=[1, 2, 3, 4]).astype("Int8")
    # RIDEXPRG is only collected for women aged 20-44; code 3 means the status
    # could not be ascertained. Men and women past 44 are set to 0 rather than
    # left missing, which keeps the column usable as a confounder flag.
    pregnant = raw["RIDEXPRG"].map({1.0: 1, 2.0: 0})
    pregnant = pregnant.mask(~is_female | age.ge(45), 0)
    out["pregnant"] = pregnant.astype("Int8")
    out["work_status"] = clean(raw["OCD150"]).map(WORK_LABELS)

    # ---- body measures -----------------------------------------------------
    out["bmi_kg_m2"] = raw["BMXBMI"]
    out["bmi_category"] = pd.cut(
        raw["BMXBMI"], [0, 18.5, 25, 30, np.inf], right=False,
        labels=["Underweight", "Normal", "Overweight", "Obese"]).astype("object")
    out["weight_kg"] = raw["BMXWT"]
    out["height_cm"] = raw["BMXHT"]
    out["waist_circumference_cm"] = raw["BMXWAIST"]
    out["hip_circumference_cm"] = raw["BMXHIP"]
    out["arm_circumference_cm"] = raw["BMXARMC"]
    out["waist_to_height_ratio"] = (raw["BMXWAIST"] / raw["BMXHT"]).round(4)
    out["waist_to_hip_ratio"] = (raw["BMXWAIST"] / raw["BMXHIP"]).round(4)
    weight_1yr_ago_kg = clean(raw["WHD050"], [7777, 9999]) * 0.45359237
    out["weight_change_1yr_kg"] = (raw["BMXWT"] - weight_1yr_ago_kg).round(2)
    out["tried_to_lose_weight_past_year"] = yes_no(raw["WHQ070"])

    # ---- blood pressure ----------------------------------------------------
    out["avg_systolic_bp_mmhg"] = raw["avg_systolic_bp_mmhg"].round(2)
    out["avg_diastolic_bp_mmhg"] = raw["avg_diastolic_bp_mmhg"].round(2)
    out["avg_pulse_bpm"] = raw["avg_pulse_bpm"].round(2)
    out["pulse_pressure_mmhg"] = (raw["avg_systolic_bp_mmhg"] - raw["avg_diastolic_bp_mmhg"]).round(2)
    measured_htn = (raw["avg_systolic_bp_mmhg"] >= 130) | (raw["avg_diastolic_bp_mmhg"] >= 80)
    out["hypertension_measured"] = measured_htn.astype("Int8").where(raw["avg_systolic_bp_mmhg"].notna())
    out["hypertension_diagnosed"] = yes_no(raw["BPQ020"])
    # BPQ150 is asked only of respondents who reported a hypertension diagnosis;
    # everyone who was never told they had high blood pressure takes no medicine.
    medication = yes_no(raw["BPQ150"])
    out["bp_medication"] = medication.where(medication.notna(),
                                            out["hypertension_diagnosed"].map({0: 0})).astype("Int8")

    # ---- lipids and other laboratory values --------------------------------
    out["hdl_cholesterol_mg_dl"] = raw["LBDHDD"]
    out["total_cholesterol_mg_dl"] = raw["LBXTC"]
    out["ldl_cholesterol_mg_dl"] = raw["LBDLDL"]
    out["triglycerides_mg_dl"] = raw["LBXTLG"]
    out["non_hdl_cholesterol_mg_dl"] = (raw["LBXTC"] - raw["LBDHDD"]).round(1)
    out["triglyceride_hdl_ratio"] = (raw["LBXTLG"] / raw["LBDHDD"]).round(3)
    out["high_cholesterol_diagnosed"] = yes_no(raw["BPQ080"])
    out["cholesterol_medication"] = yes_no(raw["BPQ101D"])
    out["alt_u_l"] = raw["LBXSATSI"]
    out["ast_u_l"] = raw["LBXSASSI"]
    out["ggt_u_l"] = raw["LBXSGTSI"]
    out["uric_acid_mg_dl"] = raw["LBXSUA"]
    out["creatinine_mg_dl"] = raw["LBXSCR"]
    out["albumin_g_dl"] = raw["LBXSAL"]
    out["egfr_ml_min_1_73m2"] = egfr_ckd_epi_2021(raw["LBXSCR"], age, is_female).round(1)
    out["white_blood_cell_count_1000_ul"] = raw["LBXWBCSI"]
    out["hemoglobin_g_dl"] = raw["LBXHGB"]
    out["platelet_count_1000_ul"] = raw["LBXPLTSI"]

    # ---- lifestyle ---------------------------------------------------------
    out["moderate_ltp_minutes_week"] = raw["moderate_ltp_minutes_week"].round(2)
    out["vigorous_ltp_minutes_week"] = raw["vigorous_ltp_minutes_week"].round(2)
    total_pa = raw["moderate_ltp_minutes_week"] + 2 * raw["vigorous_ltp_minutes_week"]
    out["total_ltp_met_minutes_week"] = total_pa.round(2)
    out["meets_activity_guidelines"] = total_pa.ge(150).astype("Int8").where(total_pa.notna())
    out["sedentary_minutes_day"] = raw["sedentary_minutes_day"]

    smoked_100 = yes_no(raw["SMQ020"])
    now_smokes = clean(raw["SMQ040"])
    out["smoked_100_cigarettes"] = smoked_100
    smoking = pd.Series(pd.NA, index=raw.index, dtype="object")
    smoking[smoked_100.eq(0).fillna(False)] = "never"
    smoking[(smoked_100.eq(1) & now_smokes.eq(3)).fillna(False)] = "former"
    smoking[(smoked_100.eq(1) & now_smokes.isin([1, 2])).fillna(False)] = "current"
    out["smoking_status"] = smoking

    ever_drank = yes_no(raw["ALQ111"])
    drink_days = clean(raw["ALQ121"], "medium").map(DRINK_DAYS_PER_WEEK)
    drinks_per_day = clean(raw["ALQ130"], "large")
    drinks_week = (drink_days * drinks_per_day).where(drink_days.ne(0), 0.0)
    drinks_week = drinks_week.where(ever_drank.ne(0), 0.0)
    out["alcohol_drinks_per_week"] = drinks_week.round(2)
    heavy = np.where(is_female, drinks_week > 7, drinks_week > 14)
    out["heavy_alcohol_use"] = pd.Series(heavy, index=raw.index).astype("Int8").where(drinks_week.notna())

    out["sleep_hours_weekday"] = raw["SLD012"]
    out["sleep_hours_weekend"] = raw["SLD013"]

    dpq_items = raw[[f"DPQ{i:03d}" for i in range(10, 100, 10)]].apply(clean)
    complete = dpq_items.notna().all(axis=1)
    out["phq9_score"] = dpq_items.sum(axis=1).where(complete).astype("Int8")
    out["depression_screen_positive"] = out["phq9_score"].ge(10).astype("Int8").where(complete)

    # ---- health status and access -----------------------------------------
    general_health = clean(raw["HUQ010"])
    out["general_health"] = general_health.astype("Int8")
    out["general_health_label"] = general_health.map(GENERAL_HEALTH_LABELS)
    out["has_health_insurance"] = yes_no(raw["HIQ011"])
    out["routine_healthcare_place"] = clean(raw["HUQ030"]).map({1.0: 1, 3.0: 1, 2.0: 0}).astype("Int8")
    out["mental_health_care_past_year"] = yes_no(raw["HUQ090"])
    out["asthma"] = yes_no(raw["MCQ010"])
    out["congestive_heart_failure"] = yes_no(raw["MCQ160B"])
    out["coronary_heart_disease"] = yes_no(raw["MCQ160C"])
    out["angina"] = yes_no(raw["MCQ160D"])
    out["heart_attack"] = yes_no(raw["MCQ160E"])
    out["stroke"] = yes_no(raw["MCQ160F"])
    out["liver_condition"] = yes_no(raw["MCQ160L"])
    out["thyroid_problem"] = yes_no(raw["MCQ160M"])
    out["cancer_any"] = yes_no(raw["MCQ220"])
    out["weak_or_failing_kidneys"] = yes_no(raw["KIQ022"])
    # The BRFSS composite needs both components answered before it can be zero.
    heart = out[["coronary_heart_disease", "heart_attack"]]
    out["heart_disease_or_attack"] = heart.max(axis=1).where(heart.notna().all(axis=1)).astype("Int8")
    return out


def add_labels(out: pd.DataFrame, raw: pd.DataFrame) -> pd.DataFrame:
    hba1c = raw["LBXGH"]
    glucose = raw["LBXGLU"]
    diagnosed = raw["DIQ010"].eq(1)

    lab_diabetes = hba1c.ge(6.5) | glucose.ge(126)
    lab_prediabetes = hba1c.between(5.7, 6.4999) | glucose.between(100, 125.999)

    out["diabetes"] = (lab_diabetes | diagnosed).astype("int8")
    out["diabetes_diagnosed"] = diagnosed.astype("int8")
    out["diabetes_undiagnosed"] = (lab_diabetes & ~diagnosed).astype("int8")
    out["glycemic_status"] = np.select(
        [out["diabetes"].eq(1), lab_prediabetes | raw["DIQ160"].eq(1)], [2, 1], default=0
    ).astype("int8")
    return out


def build_audit(raw: pd.DataFrame, labelled: pd.DataFrame) -> pd.DataFrame:
    audit = pd.DataFrame({
        "participant_id": raw["SEQN"],
        "hba1c_percent": raw["LBXGH"],
        "fasting_glucose_mg_dl": raw["LBXGLU"],
        "fasting_insulin_uu_ml": raw["LBXIN"],
        "doctor_diagnosed_diabetes_code": raw["DIQ010"].astype("Int8"),
        "told_prediabetes_code": raw["DIQ160"].astype("Int8"),
        "taking_insulin_code": raw["DIQ050"].astype("Int8"),
        "taking_diabetes_pills_code": raw["DIQ070"].astype("Int8"),
    })
    audit["homa_ir"] = (audit["fasting_glucose_mg_dl"] * audit["fasting_insulin_uu_ml"] / 405).round(3)
    for column in ["diabetes", "diabetes_diagnosed", "diabetes_undiagnosed", "glycemic_status"]:
        audit[column] = labelled[column]
    return audit


def build_brfss_view(model: pd.DataFrame) -> pd.DataFrame:
    """A view that uses CDC Diabetes Health Indicators (BRFSS) column names.

    Only the indicators NHANES 2021-2023 can reproduce faithfully are included;
    data/brfss_nhanes_crosswalk.csv records the ones it cannot.
    """
    activity = model["total_ltp_met_minutes_week"]
    return pd.DataFrame({
        "ID": model["participant_id"],
        "Diabetes_binary": model["diabetes"],
        "HighBP": model["hypertension_diagnosed"],
        "HighChol": model["high_cholesterol_diagnosed"],
        "BMI": model["bmi_kg_m2"].round().astype("Int16"),
        "Smoker": model["smoked_100_cigarettes"],
        "Stroke": model["stroke"],
        "HeartDiseaseorAttack": model["heart_disease_or_attack"],
        "PhysActivity": activity.gt(0).astype("Int8").where(activity.notna()),
        "HvyAlcoholConsump": model["heavy_alcohol_use"],
        "AnyHealthcare": model["has_health_insurance"],
        "GenHlth": model["general_health"],
        "Sex": model["sex"].map({"male": 1, "female": 0}).astype("Int8"),
        "Age": model["age_group_brfss"],
        "Education": model["education_code"].map({1: 2, 2: 3, 3: 4, 4: 5, 5: 6}).astype("Int8"),
        "Income": model["income_poverty_category"],
    })


def tidy(model: pd.DataFrame) -> pd.DataFrame:
    """Trim the float noise that XPORT decoding leaves behind."""
    for column in ["survey_weight_interview_2yr", "survey_weight_mec_2yr", "survey_weight_fasting_2yr"]:
        model[column] = model[column].round(6)
    for column in ["age_years", "sedentary_minutes_day"]:
        model[column] = model[column].round().astype("Int16")
    return model


def main() -> None:
    download()
    raw = merge_components()

    cohort = raw["RIDAGEYR"].ge(MIN_AGE) & raw["LBXGH"].notna() & raw["DIQ010"].isin([1, 2, 3])
    raw = raw.loc[cohort].reset_index(drop=True)

    model = tidy(add_labels(derive(raw), raw)).sort_values("participant_id").reset_index(drop=True)
    audit = build_audit(raw, model).sort_values("participant_id").reset_index(drop=True)
    brfss = build_brfss_view(model)

    DATA.mkdir(parents=True, exist_ok=True)
    write_csv(model, DATA / "nhanes_diabetes_2021_2023.csv")
    write_csv(brfss, DATA / "nhanes_diabetes_brfss_harmonized.csv")
    write_csv(audit, DATA / "label_audit_not_for_modeling.csv")

    quality = pd.DataFrame({
        "variable": model.columns,
        "dtype": [str(model[c].dtype) for c in model.columns],
        "non_null": model.notna().sum().values,
        "missing_count": model.isna().sum().values,
        "missing_percent": (model.isna().mean().values * 100).round(2),
        "unique_values": [int(model[c].nunique(dropna=True)) for c in model.columns],
    })
    write_csv(quality, DATA / "data_quality_report.csv")

    predictors = model.shape[1] - 11  # identifier, six design variables, four labels
    print(f"rows            : {len(model):,}")
    print(f"columns         : {model.shape[1]} ({predictors} predictors)")
    print(f"diabetes = 1    : {int(model['diabetes'].sum()):,} ({model['diabetes'].mean():.1%})")
    print(f"  undiagnosed   : {int(model['diabetes_undiagnosed'].sum()):,}")
    counts = model["glycemic_status"].value_counts()
    print("glycemic_status : " + ", ".join(f"{k}={int(counts[k]):,}" for k in sorted(counts.index)))


if __name__ == "__main__":
    main()
