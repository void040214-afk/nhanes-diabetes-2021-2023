# Baseline results

Stratified 5-fold cross-validation, seed 20212023, out-of-fold predictions pooled before scoring.
Precision, recall and F1 use a decision threshold set at the observed prevalence (0.175) rather than 0.5.

| feature_set      | n_features | model               | roc_auc | pr_auc | precision | recall | f1     | prevalence |
|------------------|------------|---------------------|---------|--------|-----------|--------|--------|------------|
| full             | 77         | logistic_regression | 0.8765  | 0.6069 | 0.4396    | 0.7987 | 0.5671 | 0.1755     |
| full             | 77         | gradient_boosting   | 0.8774  | 0.6143 | 0.5184    | 0.6971 | 0.5946 | 0.1755     |
| brfss_harmonized | 14         | logistic_regression | 0.8235  | 0.4788 | 0.3738    | 0.7654 | 0.5023 | 0.1755     |
| brfss_harmonized | 14         | gradient_boosting   | 0.7995  | 0.442  | 0.3591    | 0.7104 | 0.477  | 0.1755     |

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
