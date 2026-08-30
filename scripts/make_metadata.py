"""Emit the data dictionary and the BRFSS crosswalk for the built dataset.

Running this after build_dataset.py keeps the documentation in step with the
CSV: the script fails if any column of the dataset is undocumented, or if the
dictionary describes a column the dataset does not contain.
"""

from __future__ import annotations

import pandas as pd

from nhanes_common import DATA, write_csv

# variable, role, type, description, unit_or_categories, source_file, original_variable
FIELDS = [
    # --- identifiers and survey design --------------------------------------
    ("participant_id", "identifier", "integer", "NHANES respondent sequence number", "identifier", "DEMO_L", "SEQN"),
    ("survey_cycle", "identifier", "string", "NHANES release the record comes from", "2021-2023", "DEMO_L", "-"),
    ("survey_weight_interview_2yr", "design", "numeric", "Full-sample 2-year interview weight", "persons", "DEMO_L", "WTINT2YR"),
    ("survey_weight_mec_2yr", "design", "numeric", "Full-sample 2-year MEC examination weight; use this for analyses of examined participants", "persons", "DEMO_L", "WTMEC2YR"),
    ("survey_weight_fasting_2yr", "design", "numeric", "Fasting subsample 2-year weight; missing outside the morning fasting subsample", "persons", "GLU_L", "WTSAF2YR"),
    ("survey_strata", "design", "integer", "Masked variance pseudo-stratum", "173-187", "DEMO_L", "SDMVSTRA"),
    ("survey_psu", "design", "integer", "Masked variance pseudo-PSU", "1; 2", "DEMO_L", "SDMVPSU"),

    # --- demographics --------------------------------------------------------
    ("age_years", "predictor", "integer", "Age at screening; NHANES top-codes every age of 80 or above as 80", "years", "DEMO_L", "RIDAGEYR"),
    ("age_group_brfss", "predictor", "ordinal", "Age banded to the BRFSS _AGEG5YR scale so the record lines up with the CDC Diabetes Health Indicators data", "1=18-24 ... 12=75-79; 13=80+", "DEMO_L", "RIDAGEYR"),
    ("sex", "predictor", "categorical", "Sex recorded at screening", "male; female", "DEMO_L", "RIAGENDR"),
    ("race_ethnicity", "predictor", "categorical", "Race and Hispanic origin", "Mexican American; Other Hispanic; Non-Hispanic White; Non-Hispanic Black; Non-Hispanic Asian; Other or multiracial", "DEMO_L", "RIDRETH3"),
    ("education_level", "predictor", "categorical", "Highest education level completed", "Less than 9th grade; 9th-11th grade; High school/GED; Some college/AA; College graduate or above", "DEMO_L", "DMDEDUC2"),
    ("education_code", "predictor", "ordinal", "Numeric form of education_level", "1-5, increasing with attainment", "DEMO_L", "DMDEDUC2"),
    ("marital_status", "predictor", "categorical", "Marital status collapsed to the three NHANES release categories", "Married or living with partner; Widowed, divorced or separated; Never married", "DEMO_L", "DMDMARTZ"),
    ("born_in_us", "predictor", "binary", "Born in the 50 states or Washington DC", "1=yes; 0=no", "DEMO_L", "DMDBORN4"),
    ("family_income_poverty_ratio", "predictor", "numeric", "Ratio of family income to the federal poverty threshold; NHANES caps the value at 5", "0-5", "DEMO_L", "INDFMPIR"),
    ("income_poverty_category", "predictor", "ordinal", "Poverty ratio banded for use in place of the BRFSS income scale", "1=<1.0; 2=1.0-1.99; 3=2.0-3.99; 4=>=4.0", "DEMO_L", "INDFMPIR"),
    ("pregnant", "predictor", "binary", "Pregnant at examination; NHANES tests women aged 20-44 only, and men and women aged 45+ are set to 0", "1=yes; 0=no", "DEMO_L", "RIDEXPRG"),
    ("work_status", "predictor", "categorical", "Employment status last week", "Working; With a job but not at work; Looking for work; Not working", "OCQ_L", "OCD150"),

    # --- body measures -------------------------------------------------------
    ("bmi_kg_m2", "predictor", "numeric", "Body mass index measured in the mobile examination centre", "kg/m^2", "BMX_L", "BMXBMI"),
    ("bmi_category", "predictor", "categorical", "Standard WHO body mass index band", "Underweight; Normal; Overweight; Obese", "BMX_L", "BMXBMI"),
    ("weight_kg", "predictor", "numeric", "Measured body weight", "kg", "BMX_L", "BMXWT"),
    ("height_cm", "predictor", "numeric", "Measured standing height", "cm", "BMX_L", "BMXHT"),
    ("waist_circumference_cm", "predictor", "numeric", "Measured waist circumference", "cm", "BMX_L", "BMXWAIST"),
    ("hip_circumference_cm", "predictor", "numeric", "Measured hip circumference", "cm", "BMX_L", "BMXHIP"),
    ("arm_circumference_cm", "predictor", "numeric", "Measured upper arm circumference", "cm", "BMX_L", "BMXARMC"),
    ("waist_to_height_ratio", "predictor", "numeric", "Derived central adiposity index", "ratio", "BMX_L", "BMXWAIST/BMXHT"),
    ("waist_to_hip_ratio", "predictor", "numeric", "Derived fat distribution index", "ratio", "BMX_L", "BMXWAIST/BMXHIP"),
    ("weight_change_1yr_kg", "predictor", "numeric", "Measured weight now minus self-reported weight one year ago; self-report is left unedited, so the tails are wide", "kg", "BMX_L; WHQ_L", "BMXWT-WHD050"),
    ("tried_to_lose_weight_past_year", "predictor", "binary", "Tried to lose weight in the past 12 months", "1=yes; 0=no", "WHQ_L", "WHQ070"),

    # --- blood pressure ------------------------------------------------------
    ("avg_systolic_bp_mmhg", "predictor", "numeric", "Mean of the available oscillometric systolic readings", "mmHg", "BPXO_L", "BPXOSY1-BPXOSY3"),
    ("avg_diastolic_bp_mmhg", "predictor", "numeric", "Mean of the available oscillometric diastolic readings; a mean of zero is treated as a failed measurement", "mmHg", "BPXO_L", "BPXODI1-BPXODI3"),
    ("avg_pulse_bpm", "predictor", "numeric", "Mean of the available oscillometric pulse readings", "beats/min", "BPXO_L", "BPXOPLS1-BPXOPLS3"),
    ("pulse_pressure_mmhg", "predictor", "numeric", "Systolic minus diastolic pressure, an arterial stiffness marker", "mmHg", "BPXO_L", "derived"),
    ("hypertension_measured", "predictor", "binary", "Measured blood pressure at or above 130/80 mmHg (2017 ACC/AHA threshold)", "1=yes; 0=no", "BPXO_L", "derived"),
    ("hypertension_diagnosed", "predictor", "binary", "Ever told by a health professional that they had high blood pressure", "1=yes; 0=no", "BPQ_L", "BPQ020"),
    ("bp_medication", "predictor", "binary", "Currently taking prescribed blood pressure medication; respondents never told they had high blood pressure are set to 0", "1=yes; 0=no", "BPQ_L", "BPQ020; BPQ150"),

    # --- laboratory ----------------------------------------------------------
    ("hdl_cholesterol_mg_dl", "predictor", "numeric", "Direct HDL cholesterol", "mg/dL", "HDL_L", "LBDHDD"),
    ("total_cholesterol_mg_dl", "predictor", "numeric", "Total cholesterol", "mg/dL", "TCHOL_L", "LBXTC"),
    ("ldl_cholesterol_mg_dl", "predictor", "numeric", "LDL cholesterol (Friedewald); fasting subsample only", "mg/dL", "TRIGLY_L", "LBDLDL"),
    ("triglycerides_mg_dl", "predictor", "numeric", "Triglycerides; fasting subsample only", "mg/dL", "TRIGLY_L", "LBXTLG"),
    ("non_hdl_cholesterol_mg_dl", "predictor", "numeric", "Total minus HDL cholesterol", "mg/dL", "TCHOL_L; HDL_L", "derived"),
    ("triglyceride_hdl_ratio", "predictor", "numeric", "Triglyceride to HDL ratio, a surrogate marker of insulin resistance; fasting subsample only", "ratio", "TRIGLY_L; HDL_L", "derived"),
    ("high_cholesterol_diagnosed", "predictor", "binary", "Ever told by a health professional that their cholesterol was high", "1=yes; 0=no", "BPQ_L", "BPQ080"),
    ("cholesterol_medication", "predictor", "binary", "Currently taking prescribed cholesterol medication", "1=yes; 0=no", "BPQ_L", "BPQ101D"),
    ("alt_u_l", "predictor", "numeric", "Alanine aminotransferase", "U/L", "BIOPRO_L", "LBXSATSI"),
    ("ast_u_l", "predictor", "numeric", "Aspartate aminotransferase", "U/L", "BIOPRO_L", "LBXSASSI"),
    ("ggt_u_l", "predictor", "numeric", "Gamma glutamyl transferase", "U/L", "BIOPRO_L", "LBXSGTSI"),
    ("uric_acid_mg_dl", "predictor", "numeric", "Serum uric acid", "mg/dL", "BIOPRO_L", "LBXSUA"),
    ("creatinine_mg_dl", "predictor", "numeric", "Serum creatinine", "mg/dL", "BIOPRO_L", "LBXSCR"),
    ("albumin_g_dl", "predictor", "numeric", "Serum albumin", "g/dL", "BIOPRO_L", "LBXSAL"),
    ("egfr_ml_min_1_73m2", "predictor", "numeric", "Estimated glomerular filtration rate, race-free CKD-EPI 2021 equation", "mL/min/1.73m^2", "BIOPRO_L; DEMO_L", "derived"),
    ("white_blood_cell_count_1000_ul", "predictor", "numeric", "White blood cell count", "1000 cells/uL", "CBC_L", "LBXWBCSI"),
    ("hemoglobin_g_dl", "predictor", "numeric", "Haemoglobin", "g/dL", "CBC_L", "LBXHGB"),
    ("platelet_count_1000_ul", "predictor", "numeric", "Platelet count", "1000 cells/uL", "CBC_L", "LBXPLTSI"),

    # --- lifestyle -----------------------------------------------------------
    ("moderate_ltp_minutes_week", "predictor", "numeric", "Weekly minutes of moderate leisure-time physical activity", "minutes/week", "PAQ_L", "PAD790Q; PAD790U; PAD800"),
    ("vigorous_ltp_minutes_week", "predictor", "numeric", "Weekly minutes of vigorous leisure-time physical activity", "minutes/week", "PAQ_L", "PAD810Q; PAD810U; PAD820"),
    ("total_ltp_met_minutes_week", "predictor", "numeric", "Moderate minutes plus twice the vigorous minutes, the standard MET-weighted total", "minutes/week", "PAQ_L", "derived"),
    ("meets_activity_guidelines", "predictor", "binary", "At least 150 MET-weighted leisure minutes per week", "1=yes; 0=no", "PAQ_L", "derived"),
    ("sedentary_minutes_day", "predictor", "integer", "Typical daily sitting time excluding sleep", "minutes/day", "PAQ_L", "PAD680"),
    ("smoked_100_cigarettes", "predictor", "binary", "Smoked at least 100 cigarettes in their life; the wording matches the BRFSS Smoker item", "1=yes; 0=no", "SMQ_L", "SMQ020"),
    ("smoking_status", "predictor", "categorical", "Cigarette smoking status", "never; former; current", "SMQ_L", "SMQ020; SMQ040"),
    ("alcohol_drinks_per_week", "predictor", "numeric", "Usual drinking frequency multiplied by usual drinks per drinking day", "drinks/week", "ALQ_L", "ALQ111; ALQ121; ALQ130"),
    ("heavy_alcohol_use", "predictor", "binary", "More than 14 drinks a week for men or more than 7 for women, the BRFSS heavy-drinking rule", "1=yes; 0=no", "ALQ_L", "derived"),
    ("sleep_hours_weekday", "predictor", "numeric", "Usual sleep duration on weekdays or workdays", "hours", "SLQ_L", "SLD012"),
    ("sleep_hours_weekend", "predictor", "numeric", "Usual sleep duration on weekends or non-workdays", "hours", "SLQ_L", "SLD013"),
    ("phq9_score", "predictor", "integer", "PHQ-9 depression screener total; computed only when all nine items are answered", "0-27", "DPQ_L", "DPQ010-DPQ090"),
    ("depression_screen_positive", "predictor", "binary", "PHQ-9 total of 10 or more", "1=yes; 0=no", "DPQ_L", "derived"),

    # --- health status and access -------------------------------------------
    ("general_health", "predictor", "ordinal", "Self-rated general health; identical wording to the BRFSS GenHlth item", "1=excellent ... 5=poor", "HUQ_L", "HUQ010"),
    ("general_health_label", "predictor", "categorical", "Text form of general_health", "Excellent; Very good; Good; Fair; Poor", "HUQ_L", "HUQ010"),
    ("has_health_insurance", "predictor", "binary", "Covered by health insurance or another health care plan", "1=yes; 0=no", "HIQ_L", "HIQ011"),
    ("routine_healthcare_place", "predictor", "binary", "Has a usual place to go for health care", "1=yes; 0=no", "HUQ_L", "HUQ030"),
    ("mental_health_care_past_year", "predictor", "binary", "Saw a mental health professional in the past 12 months", "1=yes; 0=no", "HUQ_L", "HUQ090"),
    ("asthma", "predictor", "binary", "Ever told they had asthma", "1=yes; 0=no", "MCQ_L", "MCQ010"),
    ("congestive_heart_failure", "predictor", "binary", "Ever told they had congestive heart failure; asked of ages 20+", "1=yes; 0=no", "MCQ_L", "MCQ160B"),
    ("coronary_heart_disease", "predictor", "binary", "Ever told they had coronary heart disease; asked of ages 20+", "1=yes; 0=no", "MCQ_L", "MCQ160C"),
    ("angina", "predictor", "binary", "Ever told they had angina; asked of ages 20+", "1=yes; 0=no", "MCQ_L", "MCQ160D"),
    ("heart_attack", "predictor", "binary", "Ever told they had a heart attack; asked of ages 20+", "1=yes; 0=no", "MCQ_L", "MCQ160E"),
    ("stroke", "predictor", "binary", "Ever told they had a stroke; asked of ages 20+", "1=yes; 0=no", "MCQ_L", "MCQ160F"),
    ("liver_condition", "predictor", "binary", "Ever told they had a liver condition; asked of ages 20+", "1=yes; 0=no", "MCQ_L", "MCQ160L"),
    ("thyroid_problem", "predictor", "binary", "Ever told they had a thyroid problem; asked of ages 20+", "1=yes; 0=no", "MCQ_L", "MCQ160M"),
    ("cancer_any", "predictor", "binary", "Ever told they had cancer or a malignancy; asked of ages 20+", "1=yes; 0=no", "MCQ_L", "MCQ220"),
    ("weak_or_failing_kidneys", "predictor", "binary", "Ever told they had weak or failing kidneys; asked of ages 20+", "1=yes; 0=no", "KIQ_U_L", "KIQ022"),
    ("heart_disease_or_attack", "predictor", "binary", "Coronary heart disease or heart attack; matches the BRFSS composite", "1=yes; 0=no", "MCQ_L", "MCQ160C; MCQ160E"),

    # --- targets -------------------------------------------------------------
    ("diabetes", "target", "binary", "Diabetes by HbA1c >= 6.5%, fasting glucose >= 126 mg/dL, or a reported physician diagnosis", "1=diabetes; 0=no diabetes", "derived", "LBXGH; LBXGLU; DIQ010"),
    ("diabetes_diagnosed", "target", "binary", "Reported a physician diagnosis of diabetes", "1=yes; 0=no", "DIQ_L", "DIQ010"),
    ("diabetes_undiagnosed", "target", "binary", "Meets the laboratory definition but reports no physician diagnosis", "1=yes; 0=no", "derived", "LBXGH; LBXGLU; DIQ010"),
    ("glycemic_status", "target", "ordinal", "Three-level glycaemic state; prediabetes is HbA1c 5.7-6.4%, fasting glucose 100-125 mg/dL, or a reported prediabetes diagnosis", "0=normal; 1=prediabetes; 2=diabetes", "derived", "LBXGH; LBXGLU; DIQ010; DIQ160"),
]

# BRFSS indicator, harmonised column, status, note
CROSSWALK = [
    ("Diabetes_binary", "Diabetes_binary", "reproduced, definition differs", "BRFSS uses self-report alone; NHANES adds measured HbA1c and fasting glucose, so it also catches undiagnosed cases."),
    ("HighBP", "HighBP", "reproduced", "BPQ020, ever told they had hypertension. Same question intent as the BRFSS item."),
    ("HighChol", "HighChol", "reproduced", "BPQ080, ever told their cholesterol was high."),
    ("CholCheck", "-", "not available", "NHANES 2021-2023 has no cholesterol-screening-in-5-years question. In BRFSS the indicator is roughly 96% ones and carries almost no signal."),
    ("BMI", "BMI", "reproduced, better source", "BRFSS BMI comes from self-reported height and weight; NHANES measures both in the examination centre."),
    ("Smoker", "Smoker", "reproduced", "SMQ020 uses the same 100-cigarettes wording as BRFSS."),
    ("Stroke", "Stroke", "reproduced", "MCQ160F. Asked of ages 20 and over, so 18- and 19-year-olds are missing."),
    ("HeartDiseaseorAttack", "HeartDiseaseorAttack", "reproduced", "MCQ160C or MCQ160E, the same coronary-heart-disease-or-myocardial-infarction composite."),
    ("PhysActivity", "PhysActivity", "reproduced, definition differs", "Any leisure-time moderate or vigorous activity. BRFSS asks about the past 30 days; NHANES asks about a typical week."),
    ("Fruits", "-", "not available", "No fruit frequency item in the 2021-2023 questionnaire. It could be rebuilt from the 24-hour dietary recall food codes, which is out of scope here."),
    ("Veggies", "-", "not available", "Same as Fruits."),
    ("HvyAlcoholConsump", "HvyAlcoholConsump", "reproduced", "Derived from ALQ111, ALQ121 and ALQ130 using the BRFSS thresholds of more than 14 drinks a week for men and more than 7 for women."),
    ("AnyHealthcare", "AnyHealthcare", "reproduced", "HIQ011, covered by health insurance or another health plan."),
    ("NoDocbcCost", "-", "not available", "The cost-barrier question was dropped from the 2021-2023 access-to-care component."),
    ("GenHlth", "GenHlth", "reproduced", "HUQ010 uses the identical five-point excellent-to-poor scale."),
    ("MentHlth", "-", "substitute available", "NHANES has no poor-mental-health-days count. Use phq9_score or depression_screen_positive in the full dataset instead."),
    ("PhysHlth", "-", "not available", "No poor-physical-health-days count in this cycle."),
    ("DiffWalk", "-", "not available", "The physical functioning file (PFQ) was not released for the 2021-2023 cycle."),
    ("Sex", "Sex", "reproduced", "RIAGENDR recoded to the BRFSS convention of 1 for male and 0 for female."),
    ("Age", "Age", "reproduced", "Exact age binned to the 13 BRFSS _AGEG5YR bands. NHANES top-codes age at 80, so band 13 is 80 exactly."),
    ("Education", "Education", "reproduced, approximate", "DMDEDUC2 shifted onto the BRFSS 1-6 scale. BRFSS level 1, never attended school, has no NHANES counterpart, so the harmonised column starts at 2."),
    ("Income", "Income", "substitute", "NHANES 2021-2023 releases only the income-to-poverty ratio, not the eight BRFSS income brackets, so income_poverty_category (1-4) is supplied in its place."),
]


def main() -> None:
    model = pd.read_csv(DATA / "nhanes_diabetes_2021_2023.csv", nrows=1)
    dictionary = pd.DataFrame(FIELDS, columns=[
        "variable", "role", "type", "description", "unit_or_categories", "source_file", "original_variable",
    ])

    documented, actual = set(dictionary["variable"]), set(model.columns)
    if documented != actual:
        raise SystemExit(f"undocumented: {sorted(actual - documented)}\nstale entries: {sorted(documented - actual)}")
    if list(dictionary["variable"]) != list(model.columns):
        raise SystemExit("dictionary order does not match the dataset column order")

    write_csv(dictionary, DATA / "data_dictionary.csv")
    crosswalk = pd.DataFrame(CROSSWALK, columns=["brfss_indicator", "harmonized_column", "status", "note"])
    write_csv(crosswalk, DATA / "brfss_nhanes_crosswalk.csv")

    roles = dictionary["role"].value_counts()
    print(f"data_dictionary.csv        : {len(dictionary)} variables ({dict(roles)})")
    print(f"brfss_nhanes_crosswalk.csv : {len(CROSSWALK)} BRFSS indicators")


if __name__ == "__main__":
    main()
