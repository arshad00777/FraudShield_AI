# FraudShield AI — AI-Based Real-Time Financial Fraud Detection System

An end-to-end **local portfolio project** for AI/ML, financial transaction analysis and fraud operations.
It learns from 6,000 fictional transactions, scores manually entered or streamed demo payments, stores
them in SQLite, and provides a real-time monitoring dashboard and analyst review queue.

**No OpenAI API key, paid service, credentials, PostgreSQL installation, Node.js or npm required.**
The frontend uses native HTML, CSS and JavaScript; FastAPI serves it on the same origin. The real-time
stream is simulated in the browser, not connected to any bank or payment network.

## 1. Run on Windows (VS Code)

Prerequisite: install **Python 3.11 or 3.12** (with pip and the Python launcher) and VS Code.
Extract the ZIP completely first. In VS Code, choose File → Open Folder → **FraudShield_AI** (the folder
containing requirements.txt). Open Terminal → New Terminal (PowerShell).

Run each command individually from the project root:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

If Python 3.11 is installed instead, use `py -3.11 -m venv .venv`. If the Python launcher is not available
but `python --version` works, use `python -m venv .venv`.

**You do not need to activate the virtual environment or change PowerShell execution policy.**
Initial training and sample data insertion can take several seconds. Wait for
`Application startup complete` in the server terminal, and keep that terminal open.

- Dashboard: http://127.0.0.1:8000
- Interactive API docs: http://127.0.0.1:8000/docs
- Health check: http://127.0.0.1:8000/api/health

Alternative: double-click **setup.bat** once and then **start.bat**, or use the VS Code launch profile
after selecting the .venv interpreter and installing the Python debugger extension.

## 2. Run on macOS/Linux

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

## 3. Optional advanced ML mode

The standard mode is fully functional with scikit-learn. Advanced mode uses **XGBoost, SMOTENC (a
SMOTE variant that handles categorical variables), and SHAP**. Install these only if needed.
In Windows PowerShell from the same root, stop the existing server with Ctrl+C and run:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-advanced.txt
$env:FRAUD_ADVANCED="1"
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Linux/macOS: `FRAUD_ADVANCED=1 .venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000`
after installing requirements-advanced.txt.

Advanced mode retrains the models on startup; it compares Random Forest with XGBoost and uses
TreeSHAP for Random Forest explanations. Standard mode compares Random Forest with histogram gradient
boosting and uses actual model score changes after reference-feature replacement, **not SHAP**.
Advanced dependencies were not available in the development environment, so advanced mode
could not be executed here; its source and separate requirements are provided. Existing SQLite transactions
retain their original scores and explanation method. For a fresh demo after switching modes, stop the
server and rename the database. To return to standard mode in PowerShell, use `Remove-Item Env:FRAUD_ADVANCED`.

## 4. Using the dashboard

1. Open Overview. Initial fictional transactions populate the dashboard on first launch.
2. Choose Mixed activity, Typical traffic, or Unusual activity. Click Generate 5 to score five payments.
3. Click Start stream to submit a new simulated transaction every four seconds. Stop stream pauses it.
   The dashboard also refreshes every eight seconds, including data entered via API.
4. Click New transaction and fill example fields. All IDs and values must be fictional.
5. Open a transaction via its arrow to view risk score, anomaly score, model drivers and review status.
6. Mark Pending, Legitimate, or Confirmed fraud. These are analyst-demo review labels, not bank decisions.
7. Use Transactions for search, channel and risk filters, Alert queue for flagged pending cases,
   and Model performance for holdout metrics and confusion matrices.
8. Export CSV downloads the entire transaction ledger for offline Excel/Power BI analysis.

## 5. Technology and architecture

```
Browser (HTML/CSS/JavaScript)
       | JSON REST, same-origin polling
       v
FastAPI + Pydantic validation
       | score / compare / explain
       v
Random Forest + Gradient Boosting + Isolation Forest
       | optional XGBoost / SMOTENC / SHAP
       v
SQLite persistent transaction and review ledger
```

- Backend: Python, FastAPI, Uvicorn, Pydantic
- Frontend: responsive HTML/CSS/JavaScript (no build required; frontend and backend share port 8000)
- ML: NumPy, scikit-learn, Random Forest, HistGradientBoosting, Isolation Forest
- Optional: XGBoost, imbalanced-learn SMOTENC, SHAP
- Storage: SQLite with parameterized queries, WAL and indexes
- Data: deterministic generator and included CSV, no personal data
- Validation: unittest, FastAPI TestClient, Swagger/OpenAPI
- Deployment: Windows local scripts and optional Docker Compose

## 6. Machine-learning workflow

- 6,000 synthetic examples generated reproducibly using a noisy fictional label process.
- 75/25 stratified split with fixed random seed; test set is never used for training or resampling.
- Standard balancing via class weights; optional advanced SMOTENC uses only training data.
- Separate Isolation Forest learned from synthetic normal training examples; anomaly score is normalized
  against training outlier-score percentiles. It is shown separately and not a probability.
- Primary Random Forest model is preselected. Scores are uncalibrated model estimates, shown on 0–100
  scale; >=50 is flagged, >=75 is high-risk. These settings are for synthetic demonstrations only.
- Precision, recall, F1, accuracy, PR-AUC (average precision), ROC-AUC and confusion matrices computed
  on the synthetic holdout. Reports are generated on startup, not hardcoded.
- Drivers reflect model association, not causal explanations.
- Reviews do not change ground truth or retrain the model.
- The demo's metrics are not validated for real-world transactions, Indian financial regulations or business decisions.

## 7. API endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | /api/health | Server/model state |
| GET | /api/summary | Aggregate statistics and chart data |
| GET | /api/model | Held-out model metrics |
| GET | /api/transactions | Paginated list and filters |
| POST | /api/transactions | Validate, score and store fictional payment |
| GET | /api/transactions/{id} | Inspect a record |
| PATCH | /api/transactions/{id}/review | Save analyst demo status |
| POST | /api/simulate | Generate and score 1–30 synthetic transactions |
| GET | /api/transactions/export | Export entire ledger |

Use the built-in Swagger UI at /docs to try each endpoint. No API key is required for this local demo.
Default server binds to 127.0.0.1 only. No authentication, authorization, regulatory controls, encryption,
fraud enforcement or production monitoring are implemented, so **do not expose the server to the internet
or use real financial/personal data**.

## 8. Tests and standalone model evaluation

From the project root:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m backend.train
```

Tests create a temporary database isolated from your data. To regenerate the supplied synthetic CSV:
`python -m backend.data_generator` from project root (or use the venv's Python).

## 9. Docker local deployment (optional)

With Docker Desktop running: `docker compose up --build`. Open http://127.0.0.1:8000.
Stop with Ctrl+C or `docker compose down`. The named volume preserves SQLite data.
Container installation was not executed here; standard local Python path was tested.

## 10. Troubleshooting

- Connection refused: keep the terminal running and wait for application startup complete.
- Port 8000 busy: run the same uvicorn command with `--port 8001` and open http://127.0.0.1:8001.
- ModuleNotFoundError: install requirements.txt using the same venv Python used to run uvicorn.
- Can't open PowerShell activation scripts: no activation needed; use the direct .venv Python command.
- "No module named backend": open the project root, not the backend subfolder.
- Advanced packages fail to install: use Python 3.11/3.12; run standard mode if necessary.
- To reset demo data, stop the server and move/rename data/fraudshield.db (and any matching db-wal/db-shm
  files together). Restart to populate a fresh synthetic ledger. This resets locally stored review history.

## 11. Project structure

```
FraudShield_AI/
  backend/            FastAPI, models, training and generator code
  frontend/           Dashboard HTML, CSS, JavaScript
  data/               6,000-row synthetic training CSV; database created at runtime
  tests/              Automated API and model integration tests
  .vscode/            VS Code launch configuration
  requirements.txt    Standard Python requirements
  requirements-advanced.txt   Optional ML dependencies
  setup.bat / start.bat / start.ps1
  Dockerfile / compose.yaml
  README.md
```

## Suggested resume entry (after running and understanding the project)

**AI-Based Real-Time Financial Fraud Detection System | Python, FastAPI, Scikit-learn, SQLite**
- Built an end-to-end simulated payment risk-scoring pipeline using Random Forest, gradient boosting
  and Isolation Forest, with a responsive dashboard, analyst alert reviews and CSV exports.
- Implemented stratified held-out model evaluation with precision, recall, F1 and PR-AUC on a
  6,000-row synthetic imbalanced dataset.

Include XGBoost, SMOTENC and SHAP in your resume only after successfully running advanced mode.
