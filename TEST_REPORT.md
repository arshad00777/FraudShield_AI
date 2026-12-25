# Verification report

Standard-mode verification completed in the development environment (Python 3.12).

| Check | Result |
|---|---|
| Dashboard HTML and JS assets (API test) | Pass |
| Held-out model metrics and confusion matrix totals | Pass |
| Manual scoring and persistent SQLite record | Pass |
| Analyst review and filter | Pass |
| Transaction simulation, summaries and CSV export | Pass |
| Input validation and limits | Pass |
| Uvicorn server: HTTP dashboard/assets/docs/health | Pass |
| Uvicorn server: generate, score, review, export | Pass |
| JavaScript syntax (node --check) | Pass |
| Interactive browser rendering | Not tested: browser executable unavailable |
| Optional advanced ML mode | Not tested: XGBoost / imbalanced-learn / SHAP unavailable |
| Windows and Docker execution | Not directly tested; startup instructions provided |

## Standard Random Forest held-out results

Synthetic dataset: 6,000 rows; 4,500 training, 1,500 testing; 9.33% synthetic fraud prevalence.

| Metric | Value |
|---|---:|
| Accuracy | 92.93% |
| Precision | 59.55% |
| Recall | 75.71% |
| F1 | 66.67% |
| Average precision (PR-AUC) | 66.01% |
| ROC-AUC | 88.66% |

Threshold 0.50; confusion matrix: true negatives 1,288; false positives 72; false negatives 34; true positives 106.
Results are for the included synthetic data only. They are not evidence of production fraud detection effectiveness.
