# Changelog

## 2.0.0

A rebuild of the original 17-column release. The cohort definition and the `diabetes` label
are unchanged — still 6,001 rows and 1,053 positives — so anything built on v1 still lines
up row for row.

### Added

- **Survey design variables.** `survey_weight_mec_2yr`, `survey_weight_interview_2yr`,
  `survey_weight_fasting_2yr`, `survey_strata` and `survey_psu`. v1 told users to apply
  survey weights but did not ship them, so weighted analysis was impossible.
- **62 predictors**, taking the total from 15 to 77, from 14 additional NHANES components:
  lipids beyond HDL and total cholesterol, liver and kidney chemistry, CKD-EPI 2021 eGFR,
  complete blood count, sleep, alcohol, PHQ-9 depression screening, self-rated health,
  insurance and usual source of care, and nine physician-diagnosed comorbidities.
- **Three more targets.** `glycemic_status` (normal / prediabetes / diabetes),
  `diabetes_diagnosed`, and `diabetes_undiagnosed`, which isolates the 233 participants who
  meet the laboratory criteria but have never been told they have diabetes.
- **`data/nhanes_diabetes_brfss_harmonized.csv`** — the same participants under the column
  names of the CDC Diabetes Health Indicators dataset (UCI id 891), so a model can be moved
  between the two sources.
- **`data/brfss_nhanes_crosswalk.csv`** — all 22 BRFSS indicators, how each maps, and why
  the seven unmapped ones cannot be reproduced from this cycle.
- **`scripts/validate_dataset.py`** — 70+ assertions on shape, keys, value ranges, binary
  codings, documentation drift and label leakage. Wired to GitHub Actions.
- **`scripts/baseline_model.py`** — reference logistic-regression and gradient-boosting
  scores plus permutation importances, written to `reports/`.
- **`scripts/make_metadata.py`** — regenerates the data dictionary and crosswalk, and fails
  if a dataset column is undocumented or a documented column has disappeared.
- `docs/METHODOLOGY.md`, `docs/COMPARISON.md`, `LICENSE`, `CITATION.cff`,
  `dataset-metadata.json` for Kaggle, and a CI workflow.

### Fixed

- **Denormal zeros.** The XPORT decoder renders a stored zero as roughly `5.4e-79` in
  several files. v1 patched this for one physical-activity field only, leaving `INDFMPIR`,
  `PAD680`, `DPQ*`, `ALQ121` and `WTMEC2YR` affected. It is now corrected for every numeric
  column of every file at load time.
- **Missing-value sentinels.** v1 cleared 7777/9999 in the physical activity block and
  nothing else. Every questionnaire variable is now cleared against the refused and
  don't-know codes that match its own field width.
- **Diastolic blood pressure of zero** — a failed oscillometric reading — was averaged in as
  a real value. It is now treated as missing.
- **Implausible activity durations.** Per-session durations above 1440 minutes and weekly
  totals above 10,080 minutes are dropped.
- **Blood pressure medication** is no longer missing for the ~92% of respondents who were
  never told they had high blood pressure; they are correctly set to 0.
- **`label_audit_not_for_modeling.csv` is now published.** v1 listed it in the README while
  `.gitignore` excluded it from the repository, so the label could not actually be audited.
- **Serum glucose is excluded.** `LBXSGL` travels with the biochemistry panel and is a
  direct proxy for the outcome; it never enters a predictor table. Fasting insulin and
  HOMA-IR are held back for the same reason.

### Changed

- Column order is grouped by domain: identifiers and design, demographics, body measures,
  blood pressure, laboratory, lifestyle, health status, targets.
- `data_quality_report.csv` gains dtype, non-null count and cardinality columns.
- `age_years` and `sedentary_minutes_day` are integers rather than floats; survey weights
  are rounded to six decimal places.
- The build is split across `nhanes_common.py`, `build_dataset.py`, `make_metadata.py`,
  `validate_dataset.py` and `baseline_model.py` rather than one script.

## 1.0.0

Initial release: 6,001 rows, 15 predictors, one binary target, a single build script, a data
dictionary and a missing-value report.
