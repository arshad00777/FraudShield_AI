"""Train and evaluate models on a held-out split of synthetic data."""
import os
import numpy as np
from sklearn.ensemble import RandomForestClassifier, HistGradientBoostingClassifier, IsolationForest
from sklearn.model_selection import train_test_split
from sklearn.metrics import (accuracy_score, precision_score, recall_score, f1_score,
                             average_precision_score, roc_auc_score, confusion_matrix)
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits
from .data_generator import FEATURES, feature_vector, read_dataset

THRESHOLD = 0.50
DISPLAY_NAMES = dict(zip(FEATURES, ["Transaction amount", "Transaction velocity", "Location distance",
    "Failed attempts", "Account age", "Transaction hour", "New device", "International payment", "Payment channel"]))


class FraudModel:
    def __init__(self, advanced=None):
        self.advanced = (os.getenv("FRAUD_ADVANCED", "0") == "1") if advanced is None else advanced
        self.explainer = None
        X, y = read_dataset()
        train_x, test_x, train_y, test_y = train_test_split(X, y, test_size=.25, stratify=y, random_state=42)
        self.reference = np.median(train_x[train_y == 0], axis=0)
        self.scaler = StandardScaler().fit(train_x)
        self.isolation = IsolationForest(n_estimators=100, contamination="auto", random_state=42, n_jobs=1)
        self.isolation.fit(self.scaler.transform(train_x[train_y == 0]))
        anomaly = -self.isolation.score_samples(self.scaler.transform(train_x[train_y == 0]))
        self.anomaly_low, self.anomaly_high = np.percentile(anomaly, [5, 99])
        self.models = {}
        self.metrics = []
        self.balance_method = "Class weighting (Random Forest); weighted gradient boosting"
        self.explanation_method = "Reference replacement (not SHAP)"
        if self.advanced:
            # Optional imports deliberately fail with a useful error if advanced packages are missing.
            try:
                from imblearn.over_sampling import SMOTENC
                from xgboost import XGBClassifier
                import shap
            except ImportError as exc:
                raise RuntimeError("Advanced mode requires: pip install -r requirements-advanced.txt") from exc
            # Scale numerical variables for nearest-neighbour sampling, retaining categorical columns.
            # Fit scaling/SMOTE only on the training split; never contaminate the test split.
            resampled_x = self.scaler.transform(train_x)
            resampled_x, fit_y = SMOTENC(categorical_features=[6,7,8], random_state=42,
                                                sampling_strategy=.5).fit_resample(resampled_x, train_y)
            fit_x = self.scaler.inverse_transform(resampled_x)
            fit_x[:, [6,7,8]] = np.rint(fit_x[:, [6,7,8]])
            self.balance_method = "SMOTENC (SMOTE for categorical + numeric features, training split only)"
            self.models["Random Forest"] = RandomForestClassifier(n_estimators=150, max_depth=11, min_samples_leaf=5, random_state=42, n_jobs=1)
            self.models["XGBoost"] = XGBClassifier(n_estimators=130, max_depth=4, learning_rate=.07, random_state=42, n_jobs=1,
                                                   eval_metric="logloss")
        else:
            fit_x, fit_y = train_x, train_y
            self.models["Random Forest"] = RandomForestClassifier(n_estimators=150, max_depth=11, min_samples_leaf=5,
                                                                  random_state=42, class_weight="balanced", n_jobs=1)
            self.models["Gradient Boosting"] = HistGradientBoostingClassifier(max_iter=120, max_leaf_nodes=15,
                                                                               class_weight="balanced", random_state=42)
        for name, model in self.models.items():
            with threadpool_limits(limits=2):
                model.fit(fit_x, fit_y)
                p = model.predict_proba(test_x)[:,1]
            pred = p >= THRESHOLD
            self.metrics.append({"model": name, "accuracy": round(float(accuracy_score(test_y, pred)), 4),
                "precision": round(float(precision_score(test_y, pred, zero_division=0)), 4),
                "recall": round(float(recall_score(test_y, pred, zero_division=0)), 4),
                "f1": round(float(f1_score(test_y, pred, zero_division=0)), 4),
                "pr_auc": round(float(average_precision_score(test_y, p)), 4),
                "roc_auc": round(float(roc_auc_score(test_y, p)), 4),
                "confusion_matrix": confusion_matrix(test_y, pred, labels=[0,1]).tolist()})
        # Use a preselected primary model; holdout is not used to choose it.
        self.primary_name = "Random Forest"
        self.primary = self.models[self.primary_name]
        if self.advanced:
            self.explainer = shap.TreeExplainer(self.primary)
            self.explanation_method = "TreeSHAP (positive-class contribution)"
        self.info = {"dataset": "Artificial financial transactions", "samples": int(len(y)),
                     "train_samples": int(len(train_y)), "test_samples": int(len(test_y)),
                     "fraud_prevalence": round(float(np.mean(y)), 4), "test_prevalence": round(float(np.mean(test_y)), 4),
                     "threshold": THRESHOLD, "primary_model": self.primary_name,
                     "balance_method": self.balance_method, "explanation_method": self.explanation_method,
                     "anomaly_model": "Isolation Forest", "advanced": self.advanced, "metrics": self.metrics}

    def score(self, row):
        x = np.asarray(feature_vector(row), dtype=float).reshape(1, -1)
        probability = float(self.primary.predict_proba(x)[0,1])
        anomaly_raw = float(-self.isolation.score_samples(self.scaler.transform(x))[0])
        anomaly_score = float(np.clip((anomaly_raw-self.anomaly_low) / max(.0001,self.anomaly_high-self.anomaly_low), 0, 1))
        if self.explainer is not None:
            vals = self.explainer.shap_values(x)
            # Support common SHAP return shapes across versions.
            if isinstance(vals, list):
                impacts = np.asarray(vals[1])[0]
            elif np.asarray(vals).ndim == 3:
                impacts = np.asarray(vals)[0,:,1]
            else:
                impacts = np.asarray(vals)[0]
        else:
            counterfactual = np.repeat(x, len(FEATURES), axis=0)
            for i,value in enumerate(self.reference):
                counterfactual[i,i] = value
            impacts = probability - self.primary.predict_proba(counterfactual)[:,1]
        ranked = sorted(zip(FEATURES, impacts), key=lambda item: abs(item[1]), reverse=True)[:5]
        return {"risk_score": round(probability*100, 2), "anomaly_score": round(anomaly_score*100, 2),
                "flagged": probability >= THRESHOLD,
                "risk_level": "High" if probability >= .75 else "Elevated" if probability >= THRESHOLD else "Low",
                "model": self.primary_name, "explanation_method": self.explanation_method,
                "factors": [{"feature": DISPLAY_NAMES[key], "impact": round(float(value)*100, 2)} for key,value in ranked]}
