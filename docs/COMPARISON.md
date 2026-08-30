# Comparison with the BRFSS diabetes datasets

The most widely used public diabetes classification dataset is **CDC Diabetes Health
Indicators**, published as [UCI id 891](https://archive.ics.uci.edu/dataset/891/cdc+diabetes+health+indicators)
and mirrored on Kaggle, including
[siamaktahmasbi/diabetes-health-indicators](https://www.kaggle.com/datasets/siamaktahmasbi/diabetes-health-indicators).
It contains 253,680 rows and 21 features drawn from the **BRFSS 2015** telephone survey.

This repository is not a replacement for it. The two datasets answer different questions, and
the harmonised view in `data/nhanes_diabetes_brfss_harmonized.csv` exists so they can be used
together.

## Where they differ

| | NHANES 2021–2023 (this repo) | CDC Diabetes Health Indicators |
|---|---|---|
| Instrument | In-person interview, physical exam, certified lab | Telephone interview |
| Year | 2021–2023 | 2015 |
| Rows | 6,001 | 253,680 |
| Predictors | 77 | 21 |
| BMI | Measured, continuous | Self-reported, integer |
| Blood pressure | Measured, three oscillometric readings averaged | Self-reported diagnosis only |
| Cholesterol | Measured HDL, LDL, total, triglycerides | Self-reported diagnosis only |
| Other labs | ALT, AST, GGT, uric acid, creatinine, eGFR, CBC | None |
| Target | HbA1c ≥ 6.5% or FPG ≥ 126 or self-report | Self-report only |
| Prediabetes | Separate `glycemic_status` level | Folded into the positive class |
| Undiagnosed diabetes | Identified (233 cases, 22% of all positives) | Structurally invisible |
| Survey weights | Included | Not included |
| Positive rate | 17.5% | 13.9% |

The two most consequential differences:

**Measurement versus self-report.** A BRFSS respondent reports whether a doctor ever told
them their blood pressure or cholesterol was high. An NHANES participant has both actually
measured. Self-reported diagnoses fold in access to care — someone who has never seen a
doctor reports "no" regardless of their true state.

**Label construction.** Because BRFSS asks only whether the respondent has been *told* they
have diabetes, its negative class silently contains every undiagnosed case. In NHANES, 233 of
the 1,053 positives (22%) had never received a diagnosis. Any model trained on BRFSS is
learning *who has been diagnosed*, which is partly a model of health care access. Models
trained here learn who *has* diabetes.

## Sample size versus depth

253,680 rows against 6,001 is a 42× difference, and it is the main reason to keep using the
BRFSS dataset. Useful pairings:

- **Train on BRFSS, validate here.** Fit on the large questionnaire-only sample, then score
  the harmonised view for an external check against measured outcomes.
- **Train here, interpret there.** Use the measured labs to find which physiological signals
  matter, then check whether their questionnaire proxies survive at BRFSS scale.
- **Quantify the self-report penalty.** The two label definitions differ by construction;
  comparing them on the same participants puts a number on it.

The baselines in `reports/baseline_metrics.md` give the within-NHANES version of the last
point: the full measured feature set reaches ROC-AUC 0.877 against 0.824 for the
questionnaire-only harmonised view — roughly **0.05 ROC-AUC** for the clinical measurements.

## Column mapping

`data/brfss_nhanes_crosswalk.csv` holds the full 22-row table. Summary:

**Carried across (15 of 22).** The target `Diabetes_binary` plus 14 predictors: `HighBP`,
`HighChol`, `BMI`, `Smoker`, `Stroke`, `HeartDiseaseorAttack`, `PhysActivity`,
`HvyAlcoholConsump`, `AnyHealthcare`, `GenHlth`, `Sex`, `Age`, `Education` and `Income`.
With the `ID` key that makes 16 columns in the file.

Four of these are close analogues rather than exact matches:

- `Diabetes_binary` uses the NHANES lab-plus-self-report definition, not self-report alone.
- `PhysActivity` is any leisure-time moderate or vigorous activity in a typical week; BRFSS
  asks about the past 30 days.
- `Education` shifts NHANES `DMDEDUC2` onto the BRFSS 1–6 scale. BRFSS level 1, *never
  attended school*, has no NHANES counterpart, so the harmonised column starts at 2.
- `Income` is `income_poverty_category` (1–4, banded from the income-to-poverty ratio).
  NHANES 2021–2023 does not release the eight BRFSS income brackets.

**Not available (7).**

| BRFSS column | Why not |
|---|---|
| `CholCheck` | No cholesterol-screening-in-5-years question in this cycle. In BRFSS it is roughly 96% ones and carries almost no signal. |
| `Fruits`, `Veggies` | No fruit or vegetable frequency items. They could be rebuilt from the 24-hour dietary recall food codes, which is out of scope for this build. |
| `NoDocbcCost` | The cost-barrier question was dropped from the 2021–2023 access-to-care component. |
| `MentHlth` | No poor-mental-health-days count. Use `phq9_score` or `depression_screen_positive` from the full dataset instead. |
| `PhysHlth` | No poor-physical-health-days count in this cycle. |
| `DiffWalk` | The physical functioning component (`PFQ`) was not released for 2021–2023. |

Because the harmonised view is missing seven BRFSS columns, a model trained on the full
BRFSS feature set cannot be applied to it directly. Either train the BRFSS model on the 14
shared columns, or impute the missing seven and accept the resulting bias — the first option
is cleaner.

## Choosing between them

| You want to | Use |
|---|---|
| Train a large questionnaire-only screening model | CDC Diabetes Health Indicators |
| Model measured physiology | This dataset |
| Estimate national prevalence with correct standard errors | This dataset, with the survey weights |
| Study undiagnosed diabetes or prediabetes | This dataset |
| Externally validate a BRFSS model against measured outcomes | Both, through the harmonised view |
| Benchmark algorithms where sample size dominates | CDC Diabetes Health Indicators |
