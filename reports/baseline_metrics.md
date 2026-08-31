# Baseline results

Stratified 5-fold cross-validation, seed 20212023, out-of-fold predictions pooled before scoring.
Precision, recall and F1 use a decision threshold set at the observed prevalence (0.175) rather than 0.5.

| feature_set      | n_features | model               | roc_auc | pr_auc | precision | recall | f1     | prevalence | roc_auc_gain |
|------------------|------------|---------------------|---------|--------|-----------|--------|--------|------------|--------------|
| demographics     | 12         | logistic_regression | 0.7394  | 0.341  | 0.2977    | 0.7056 | 0.4187 | 0.1755     | nan          |
| demographics     | 12         | gradient_boosting   | 0.7132  | 0.318  | 0.281     | 0.6287 | 0.3884 | 0.1755     | nan          |
| + questionnaire  | 46         | logistic_regression | 0.8272  | 0.4972 | 0.3947    | 0.7493 | 0.517  | 0.1755     | nan          |
| + questionnaire  | 46         | gradient_boosting   | 0.8154  | 0.4714 | 0.4114    | 0.6771 | 0.5118 | 0.1755     | 0.1022       |
| + body measures  | 56         | logistic_regression | 0.8513  | 0.5365 | 0.4087    | 0.7797 | 0.5363 | 0.1755     | nan          |
| + body measures  | 56         | gradient_boosting   | 0.836   | 0.5113 | 0.4427    | 0.6572 | 0.5291 | 0.1755     | 0.0206       |
| + blood pressure | 61         | logistic_regression | 0.8636  | 0.5665 | 0.429     | 0.7892 | 0.5559 | 0.1755     | nan          |
| + blood pressure | 61         | gradient_boosting   | 0.8566  | 0.5538 | 0.4671    | 0.6809 | 0.5541 | 0.1755     | 0.0206       |
| + laboratory     | 77         | logistic_regression | 0.8765  | 0.6069 | 0.4396    | 0.7987 | 0.5671 | 0.1755     | nan          |
| + laboratory     | 77         | gradient_boosting   | 0.8774  | 0.6143 | 0.5184    | 0.6971 | 0.5946 | 0.1755     | 0.0208       |

## Permutation importance, gradient boosting on the full feature set

ROC-AUC lost on a held-out fold when a single column is shuffled.

| feature                 | roc_auc_drop |
|-------------------------|--------------|
| age_years               | 0.0256       |
| cholesterol_medication  | 0.0129       |
| avg_pulse_bpm           | 0.0123       |
| avg_diastolic_bp_mmhg   | 0.0089       |
| race_ethnicity          | 0.0087       |
| uric_acid_mg_dl         | 0.007        |
| general_health          | 0.0053       |
| avg_systolic_bp_mmhg    | 0.0051       |
| ast_u_l                 | 0.0041       |
| pulse_pressure_mmhg     | 0.0039       |
| total_cholesterol_mg_dl | 0.0038       |
| creatinine_mg_dl        | 0.0036       |

Reproduce with `python scripts/baseline_model.py`.
