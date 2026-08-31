# Methodology

Everything below is implemented in `scripts/build_dataset.py` and enforced by
`scripts/validate_dataset.py`. Nothing in `data/` is hand-edited.

## 1. Source

NHANES August 2021 – August 2023 (cycle suffix `L`), published by CDC/NCHS. This release
covers a 25-month field period rather than the usual two years, because data collection was
suspended during the COVID-19 pandemic. NCHS therefore publishes it as a **nationally
representative but non-standard cycle**; its weights are not interchangeable with the
pre-2020 two-year cycles.

24 component files are downloaded from
`https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/2021/DataFiles/` and merged on `SEQN`:

| Group | Files |
|---|---|
| Demographics | `DEMO_L` |
| Examination | `BMX_L`, `BPXO_L` |
| Laboratory | `GHB_L`, `GLU_L`, `INS_L`, `HDL_L`, `TCHOL_L`, `TRIGLY_L`, `BIOPRO_L`, `CBC_L` |
| Questionnaire | `DIQ_L`, `PAQ_L`, `SMQ_L`, `ALQ_L`, `SLQ_L`, `DPQ_L`, `BPQ_L`, `MCQ_L`, `KIQ_U_L`, `HIQ_L`, `HUQ_L`, `OCQ_L`, `WHQ_L` |

Every merge is a validated one-to-one left join onto the demographics file, and each file is
checked for duplicate `SEQN` values at load time.

## 2. Cohort

A participant enters the analytic cohort when all three hold:

1. age at screening ≥ 18 years,
2. a valid HbA1c measurement exists, and
3. the diabetes questionnaire answer is *yes*, *no* or *borderline* (`DIQ010 ∈ {1, 2, 3}`).

That yields **6,001 participants**. Requiring HbA1c means every cohort member was examined,
so `survey_weight_mec_2yr` is strictly positive throughout.

## 3. Outcome

```
diabetes = 1  if  HbA1c ≥ 6.5%
              or  fasting plasma glucose ≥ 126 mg/dL
              or  DIQ010 = 1 (told by a doctor they have diabetes)
```

Fasting glucose is only measured in the morning fasting subsample; a missing value simply
fails that clause and never excludes a participant.

Three companion labels are derived from the same inputs:

| Column | Meaning |
|---|---|
| `diabetes_diagnosed` | Reported a physician diagnosis (`DIQ010 = 1`) |
| `diabetes_undiagnosed` | Meets the laboratory criteria but reports no diagnosis — 233 participants |
| `glycemic_status` | `0` normal, `1` prediabetes, `2` diabetes |

Prediabetes is HbA1c 5.7–6.4%, fasting glucose 100–125 mg/dL, or a reported prediabetes
diagnosis (`DIQ160 = 1`).

`DIQ010 = 3` (*borderline*) is **not** counted as diabetes. Borderline respondents enter the
cohort and are labelled on their laboratory values alone.

### Preventing target leakage

`hba1c_percent`, `fasting_glucose_mg_dl`, `fasting_insulin_uu_ml`, `homa_ir`, the serum
glucose from `BIOPRO_L` and every `DIQ` code live only in
`data/label_audit_not_for_modeling.csv`. The validator rejects any predictor table whose
column names contain `hba1c`, `glucose`, `insulin`, `homa`, `diq`, `lbxgh` or `lbxglu`, and
separately recomputes the label from the audit file to confirm the two agree row for row.

Note that `insulin` is excluded even though it is not part of the label definition: fasting
insulin and HOMA-IR are so tightly coupled to fasting glucose that including either would
make the modelling task trivial and uninformative.

## 4. Recoding rules

**Missing-value sentinels.** NHANES encodes *refused* and *don't know* as 7/9, 77/99,
777/999 or 7777/9999 depending on field width. Each variable is cleared against the codes
that apply to its own width — a blanket rule would delete legitimate values such as a
sedentary time of 777 minutes.

**Denormal zeros.** The XPORT decoder renders a stored numeric zero as roughly `5.4e-79` in
several files (`INDFMPIR`, `PAD680`, `PAD790Q`, `DPQ*`, `ALQ121`, `WTMEC2YR`). Left alone,
those values break every comparison against zero. `nhanes_common.load` snaps any absolute
value below `1e-30` back to `0.0` across all numeric columns of every file at load time.

**Blood pressure.** Systolic, diastolic and pulse are averaged over whichever of the three
oscillometric readings are present. A diastolic mean of zero means the device could not
detect the phase and is set to missing. `hypertension_measured` uses the 2017 ACC/AHA
threshold of 130/80 mmHg.

**Physical activity.** NHANES asks a frequency, a unit (`D`/`W`/`M`/`Y`) and a per-session
duration. Weekly minutes are `frequency × unit_factor × duration`, with unit factors 7, 1,
12/52 and 1/52. When the reported frequency is zero, NHANES skips the unit and duration
questions, so the result is set to 0 rather than left missing. Session durations above 1440
minutes and weekly totals above 10,080 minutes are treated as impossible and dropped.
`total_ltp_met_minutes_week` is `moderate + 2 × vigorous`, the conventional MET weighting.

**Alcohol.** `ALQ121` (usual frequency in the past 12 months) is converted to drinking days
per week, multiplied by `ALQ130` (drinks per drinking day), and set to zero for anyone who
reports never drinking (`ALQ111 = 2`). `heavy_alcohol_use` applies the standard CDC
threshold: more than 14 drinks a week for men, more than 7 for women.

**Smoking.** `never` when fewer than 100 lifetime cigarettes; among the rest, `current` when
smoking every day or some days, `former` when not at all.

**Blood pressure medication.** `BPQ150` is asked only of respondents who reported a
hypertension diagnosis. Anyone who was never told they had high blood pressure is set to 0
rather than left missing, since they cannot be on treatment for it.

**PHQ-9.** Summed over all nine `DPQ010`–`DPQ090` items and left missing unless every item is
answered, which is the scoring rule NCHS specifies. `depression_screen_positive` is a total
of 10 or more.

**eGFR.** The race-free CKD-EPI 2021 equation:

```
eGFR = 142 · min(Scr/κ, 1)^α · max(Scr/κ, 1)^(-1.200) · 0.9938^age · 1.012 [if female]
κ = 0.7 (female) or 0.9 (male);  α = -0.241 (female) or -0.302 (male)
```

**Pregnancy.** `RIDEXPRG` is only collected for women aged 20–44. Men and women aged 45 and
over are set to 0 rather than left missing, so the column works as a confounder flag rather
than a mostly-empty one.

**Self-reported prior weight.** `weight_change_1yr_kg` subtracts the self-reported weight one
year ago from the measured weight. Self-report is left unedited, so the tails are wide — 15
rows exceed ±50 kg. Filter if that matters for your analysis.

## 5. Known missingness patterns

Missingness here is mostly structural rather than accidental. The largest blocks:

| Columns | Missing | Reason |
|---|---|---|
| `ldl_cholesterol_mg_dl`, `triglycerides_mg_dl`, `triglyceride_hdl_ratio` | ~47% | Measured in the morning fasting subsample only |
| `survey_weight_fasting_2yr` | ~44% | Defined only for the fasting subsample |
| `phq9_score`, `depression_screen_positive` | ~14% | `DPQ_L` is administered to a subsample |
| `family_income_poverty_ratio`, `income_poverty_category` | ~13% | Income non-response, the usual NHANES rate |
| `MCQ` and `KIQ` conditions | ~4% | Those questions start at age 20, so 18- and 19-year-olds are skipped |

Nothing is imputed at build time. Impute inside your cross-validation folds so the
imputation model never sees the evaluation data.

## 6. Survey-weighted analysis

The prevalence figures in this repository are **unweighted counts of the analytic sample**
and are not national estimates. For population inference, use the design variables:

```python
import pandas as pd
from samplics.estimation import TaylorEstimator

df = pd.read_csv("data/nhanes_diabetes_2021_2023.csv")
estimator = TaylorEstimator("proportion")
estimator.estimate(
    y=df["diabetes"],
    samp_weight=df["survey_weight_mec_2yr"],
    stratum=df["survey_strata"],
    psu=df["survey_psu"],
)
```

In R:

```r
library(survey)
design <- svydesign(ids = ~survey_psu, strata = ~survey_strata,
                    weights = ~survey_weight_mec_2yr, nest = TRUE,
                    data = read.csv("data/nhanes_diabetes_2021_2023.csv"))
svymean(~diabetes, design)
```

Two rules from the NHANES analytic guidelines matter here:

1. Use `survey_weight_mec_2yr` for anything involving examination or laboratory variables,
   and `survey_weight_fasting_2yr` for analyses restricted to fasting measures.
2. Subset **inside** the design object, never by filtering the data frame first, or the
   variance estimates will be wrong.

## 7. Reproducibility

```bash
python scripts/build_dataset.py
python scripts/make_metadata.py
python scripts/validate_dataset.py
```

The build is deterministic given the CDC source files; NCHS occasionally reissues a component
file, in which case row counts can shift and the validator will say so. `make_metadata.py`
fails if the data dictionary and the dataset columns drift apart, so the documentation cannot
silently go stale.
