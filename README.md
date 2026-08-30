# NHANES 2021–2023 Diabetes Classification Dataset

[![Validate](https://github.com/void040214-afk/nhanes-diabetes-2021-2023/actions/workflows/validate.yml/badge.svg)](../../actions/workflows/validate.yml)
[![Data license: Public Domain](https://img.shields.io/badge/data-U.S.%20Public%20Domain-blue.svg)](LICENSE)
[![Code license: MIT](https://img.shields.io/badge/code-MIT-green.svg)](LICENSE)

An analysis-ready diabetes dataset built from the official CDC/NCHS **National Health and
Nutrition Examination Survey**, August 2021 – August 2023 release. Unlike the widely used
BRFSS-based diabetes datasets, every clinical value here is **measured in a mobile
examination centre or a certified laboratory**, and the outcome is defined from HbA1c and
fasting glucose rather than from self-report alone.

The build is fully reproducible: `scripts/build_dataset.py` downloads the 24 official XPT
component files from CDC and regenerates every CSV in `data/` from scratch.

---

## At a glance

| | |
|---|---|
| Source | NHANES August 2021 – August 2023 (cycle `L`), CDC/NCHS |
| Population | Adults aged 18+ with a valid HbA1c result and a usable diabetes-questionnaire response |
| Rows | 6,001 participants |
| Columns | 88 — 77 predictors, 4 targets, 5 survey-design variables, 2 identifiers |
| Primary target | `diabetes` — 1,053 positive (17.5%), of which **233 are undiagnosed** |
| Secondary target | `glycemic_status` — 2,640 normal / 2,308 prediabetes / 1,053 diabetes |
| Survey design | MEC, interview and fasting-subsample weights plus strata and PSU are all included |
| Baseline ROC-AUC | 0.877 (gradient boosting, 5-fold CV) — see [`reports/baseline_metrics.md`](reports/baseline_metrics.md) |

## Files

| File | What it is |
|---|---|
| [`data/nhanes_diabetes_2021_2023.csv`](data/nhanes_diabetes_2021_2023.csv) | **Main dataset.** All predictors, targets and survey-design variables. |
| [`data/nhanes_diabetes_brfss_harmonized.csv`](data/nhanes_diabetes_brfss_harmonized.csv) | The same participants using the column names of the CDC Diabetes Health Indicators dataset, for cross-source comparison. |
| [`data/label_audit_not_for_modeling.csv`](data/label_audit_not_for_modeling.csv) | HbA1c, fasting glucose, insulin, HOMA-IR and the diabetes questionnaire codes. Provenance for the label — **never use as features**. |
| [`data/data_dictionary.csv`](data/data_dictionary.csv) | Definition, unit, role, source file and original NHANES variable for all 88 columns. |
| [`data/data_quality_report.csv`](data/data_quality_report.csv) | Dtype, missing count, missing percent and cardinality per column. |
| [`data/brfss_nhanes_crosswalk.csv`](data/brfss_nhanes_crosswalk.csv) | All 22 BRFSS indicators, how each maps onto NHANES, and why the seven unmapped ones cannot be reproduced. |
| [`docs/METHODOLOGY.md`](docs/METHODOLOGY.md) | Cohort definition, outcome definition, recoding rules, survey-weighted analysis. |
| [`docs/COMPARISON.md`](docs/COMPARISON.md) | How this dataset differs from the Kaggle / UCI BRFSS diabetes datasets. |
| [`reports/baseline_metrics.md`](reports/baseline_metrics.md) | Reference model scores and permutation importances. |
| [`NHANES_Diabetes_Dataset_Review.xlsx`](NHANES_Diabetes_Dataset_Review.xlsx) | The same material as a formatted workbook: summary, codebook, quality report, crosswalk, baselines and sample rows. |
| [`CHANGELOG.md`](CHANGELOG.md) | What changed from the 17-column v1 release, and why. |

## Quick start

```bash
pip install -r requirements.txt
```

```python
import pandas as pd

df = pd.read_csv("data/nhanes_diabetes_2021_2023.csv")

design = ["participant_id", "survey_cycle", "survey_weight_interview_2yr", "survey_weight_mec_2yr",
          "survey_weight_fasting_2yr", "survey_strata", "survey_psu"]
targets = ["diabetes", "diabetes_diagnosed", "diabetes_undiagnosed", "glycemic_status"]

X = df.drop(columns=design + targets)
y = df["diabetes"]
```

## Outcome definition

`diabetes = 1` when **any** of the following hold:

1. HbA1c ≥ 6.5%, or
2. fasting plasma glucose ≥ 126 mg/dL, or
3. the participant reports a doctor's diagnosis of diabetes (pregnancy-only diabetes excluded).

This is the standard ADA laboratory definition combined with self-report, so the label
captures the **233 participants who meet the laboratory criteria but have never been told
they have diabetes** — a group that is invisible in self-report-only datasets and that
`diabetes_undiagnosed` isolates directly.

`glycemic_status` extends this to three ordered levels, adding prediabetes at HbA1c
5.7–6.4%, fasting glucose 100–125 mg/dL, or a reported prediabetes diagnosis.

### Leakage control

HbA1c, fasting glucose, serum glucose, insulin, HOMA-IR, the diabetes questionnaire and
diabetes medication are held in `label_audit_not_for_modeling.csv` and appear in **no**
predictor table. `scripts/validate_dataset.py` enforces this on every run, and also checks
that the published label can be reproduced exactly from the audit file.

## What is in the predictors

77 predictors across seven groups:

- **Demographics** — age (exact and in BRFSS bands), sex, race and Hispanic origin, education, marital status, nativity, income-to-poverty ratio, work status, pregnancy
- **Body measures** — measured BMI, weight, height, waist, hip and arm circumference, waist-to-height and waist-to-hip ratio, one-year weight change
- **Blood pressure** — averaged oscillometric systolic, diastolic and pulse, pulse pressure, measured and self-reported hypertension, antihypertensive use
- **Laboratory** — HDL, total, LDL and non-HDL cholesterol, triglycerides, triglyceride/HDL ratio, ALT, AST, GGT, uric acid, creatinine, albumin, CKD-EPI 2021 eGFR, white cell count, haemoglobin, platelets
- **Lifestyle** — moderate and vigorous leisure activity, MET-weighted total, sedentary time, smoking status, drinks per week, heavy drinking, weekday and weekend sleep
- **Mental health** — full PHQ-9 score and a positive-screen flag
- **Comorbidity and access** — coronary heart disease, heart attack, stroke, heart failure, angina, liver condition, thyroid problem, cancer, kidney disease, asthma, self-rated general health, insurance, usual source of care

## Comparison with the BRFSS diabetes datasets

This dataset is deliberately complementary to
[CDC Diabetes Health Indicators](https://archive.ics.uci.edu/dataset/891/cdc+diabetes+health+indicators)
(UCI id 891, mirrored on
[Kaggle](https://www.kaggle.com/datasets/siamaktahmasbi/diabetes-health-indicators)), which
is built from BRFSS 2015 telephone interviews.

| | This dataset | CDC Diabetes Health Indicators |
|---|---|---|
| Source | NHANES 2021–2023 | BRFSS 2015 |
| Rows | 6,001 | 253,680 |
| Predictors | 77 | 21 |
| Collection | In-person exam + certified laboratory | Telephone self-report |
| BMI | Measured | Self-reported height and weight |
| Blood pressure, lipids | Measured | Self-reported diagnosis only |
| Target | HbA1c / fasting glucose / self-report | Self-report only |
| Undiagnosed cases | Captured (233) | Not detectable |
| Survey weights | Included | Not included |
| Best use | Clinically grounded modelling, prevalence estimation, external validation | Large-sample training, questionnaire-only screening models |

`data/nhanes_diabetes_brfss_harmonized.csv` renames 14 NHANES variables to the BRFSS column
names so a model trained on one source can be scored on the other. Seven BRFSS indicators
(`CholCheck`, `Fruits`, `Veggies`, `NoDocbcCost`, `MentHlth`, `PhysHlth`, `DiffWalk`) have no
counterpart in the 2021–2023 cycle; `data/brfss_nhanes_crosswalk.csv` records the reason for
each. Full discussion in [`docs/COMPARISON.md`](docs/COMPARISON.md).

## Baseline results

Stratified 5-fold cross-validation, out-of-fold predictions pooled.

| Feature set | Predictors | Model | ROC-AUC | PR-AUC | Recall | Precision |
|---|---|---|---|---|---|---|
| Full | 77 | Gradient boosting | **0.877** | 0.614 | 0.697 | 0.518 |
| Full | 77 | Logistic regression | 0.877 | 0.607 | 0.799 | 0.440 |
| BRFSS-harmonised | 14 | Logistic regression | 0.824 | 0.479 | 0.765 | 0.374 |
| BRFSS-harmonised | 14 | Gradient boosting | 0.800 | 0.442 | 0.710 | 0.359 |

The measured clinical variables are worth roughly **0.05 ROC-AUC** over the
questionnaire-only feature set. Reproduce with `python scripts/baseline_model.py`.

## Rebuilding from source

```bash
pip install -r requirements.txt
python scripts/build_dataset.py     # downloads 24 XPT files, writes data/*.csv
python scripts/make_metadata.py     # regenerates the dictionary and crosswalk
python scripts/validate_dataset.py  # 60+ schema, range, coding and leakage checks
python scripts/baseline_model.py    # optional, rewrites reports/ (needs scikit-learn)
python scripts/make_review_workbook.py  # optional, rebuilds the xlsx (needs openpyxl)
```

Raw XPT files land in `raw/` and are git-ignored; delete them to force a fresh download.
The validation script runs on every push through
[`.github/workflows/validate.yml`](.github/workflows/validate.yml).

## Recommended use

1. Drop `participant_id`, `survey_cycle` and the survey-design columns from the feature matrix.
2. Split with stratification; fit imputation and encoding on the training fold only.
3. Report ROC-AUC, PR-AUC, recall and precision. Accuracy alone is misleading at 17.5% prevalence.
4. For **population estimates** rather than prediction, use `survey_weight_mec_2yr` with
   `survey_strata` and `survey_psu` in a survey package
   ([`samplics`](https://pypi.org/project/samplics/) in Python, `survey` in R). Details in
   [`docs/METHODOLOGY.md`](docs/METHODOLOGY.md).

## Limitations

- **Cross-sectional.** This is diabetes *status classification*, not prediction of future
  incidence. Nothing here supports a causal or prognostic claim.
- **Single cycle.** 6,001 rows is small next to BRFSS. Prefer regularised or tree-based
  models and report confidence intervals.
- Age is top-coded at 80 and the income-to-poverty ratio at 5.0 by NHANES.
- Fasting-subsample variables (`ldl_cholesterol_mg_dl`, `triglycerides_mg_dl`,
  `triglyceride_hdl_ratio`) are missing for about 47% of rows by design, not by error.
- Questions in the MCQ and KIQ components are asked of ages 20+, so 18- and 19-year-olds are
  missing on those columns (about 4% of rows).
- Type 1 and type 2 diabetes are not distinguished.
- **Not for clinical use.** Research and teaching only.

## Licence and citation

NHANES data are produced by a U.S. federal agency and are in the **public domain**. The build
scripts in this repository are **MIT** licensed. See [`LICENSE`](LICENSE).

Cite the underlying survey, not just this repository:

> Centers for Disease Control and Prevention (CDC), National Center for Health Statistics
> (NCHS). *National Health and Nutrition Examination Survey Data, August 2021 – August 2023.*
> U.S. Department of Health and Human Services, CDC.
> https://wwwn.cdc.gov/nchs/nhanes/continuousnhanes/default.aspx?Cycle=2021-2023

Machine-readable metadata is in [`CITATION.cff`](CITATION.cff).

## Official sources

- [NHANES 2021–2023 cycle home](https://wwwn.cdc.gov/nchs/nhanes/continuousnhanes/default.aspx?Cycle=2021-2023)
- [Demographics](https://wwwn.cdc.gov/nchs/nhanes/search/datapage.aspx?Component=Demographics&Cycle=2021-2023) ·
  [Examination](https://wwwn.cdc.gov/nchs/nhanes/search/datapage.aspx?Component=Examination&Cycle=2021-2023) ·
  [Laboratory](https://wwwn.cdc.gov/nchs/nhanes/search/datapage.aspx?Component=Laboratory&Cycle=2021-2023) ·
  [Questionnaire](https://wwwn.cdc.gov/nchs/nhanes/search/datapage.aspx?Component=Questionnaire&Cycle=2021-2023)
- [NHANES analytic guidelines](https://wwwn.cdc.gov/nchs/nhanes/analyticguidelines.aspx)
- [NHANES data user agreement](https://www.cdc.gov/nchs/nhanes/about/data-user-agreement.html)

Review the CDC analytic guidelines and data user agreement before publishing any analysis or
redistributing the data.
