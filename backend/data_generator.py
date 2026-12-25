"""Deterministic, entirely synthetic transaction data for portfolio demonstrations."""
import csv
import math
from pathlib import Path
import numpy as np

FEATURES = ["amount", "transactions_1h", "distance_km", "failed_attempts", "account_age_days",
            "hour", "new_device", "international", "channel_code"]
CHANNELS = ["UPI", "Credit Card", "Debit Card", "Net Banking"]
MERCHANTS = ["Retail", "Travel", "Food", "Digital Services", "Utilities", "Other"]
FIELDS = ["customer_id", "amount", "channel", "merchant", "transactions_1h", "distance_km",
          "failed_attempts", "account_age_days", "hour", "new_device", "international", "synthetic_fraud"]
DATA_FILE = Path(__file__).resolve().parents[1] / "data" / "synthetic_transactions.csv"


def sample(rng: np.random.Generator, mode="mixed"):
    # Illustrative, fictional patterns. No real customer/financial records.
    unusual = bool(rng.random() < 0.14) if mode == "mixed" else mode == "suspicious"
    amount = min(500000, rng.lognormal(8.55 if unusual else 6.8, 1.0))
    row = {
        "customer_id": f"CUST-{rng.integers(1000, 9999)}", "amount": round(float(amount), 2),
        "channel": str(rng.choice(CHANNELS)), "merchant": str(rng.choice(MERCHANTS)),
        "transactions_1h": min(60, int(rng.poisson(7 if unusual else 1.6))),
        "distance_km": round(float(min(15000, rng.exponential(650 if unusual else 28))), 1),
        "failed_attempts": min(20, int(rng.poisson(2.2 if unusual else .15))),
        "account_age_days": int(rng.integers(1, 220 if unusual else 2000)),
        "hour": int(rng.integers(0, 24)),
        "new_device": bool(rng.random() < (.69 if unusual else .12)),
        "international": bool(rng.random() < (.40 if unusual else .035)),
    }
    # No deterministic ground truth rule: labels contain uncertainty and noise.
    logit = (-5.4 + .42 * math.log1p(row["amount"] / 1000)
             + .20 * row["transactions_1h"] + .45 * math.log1p(row["distance_km"] / 30)
             + .48 * row["failed_attempts"] + 1.20 * row["new_device"]
             + .9 * row["international"] + .65 * (row["account_age_days"] < 40)
             + .35 * (row["hour"] < 5) + rng.normal(0, .65))
    row["synthetic_fraud"] = int(rng.random() < 1 / (1 + math.exp(-logit)))
    return row


def feature_vector(row):
    return [float(row["amount"]), float(row["transactions_1h"]), float(row["distance_km"]),
            float(row["failed_attempts"]), float(row["account_age_days"]), float(row["hour"]),
            float(row["new_device"]), float(row["international"]), float(CHANNELS.index(row["channel"]))]


def generate_csv(path=DATA_FILE, size=6000):
    path.parent.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(4127)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(sample(rng) for _ in range(size))
    return path


def read_dataset(path=DATA_FILE):
    if not path.is_file():
        generate_csv(path)
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    for row in rows:
        for key in ["new_device", "international"]:
            row[key] = row[key].lower() in ("true", "1")
    return np.array([feature_vector(row) for row in rows]), np.array([int(row["synthetic_fraud"]) for row in rows])


if __name__ == "__main__":
    print(generate_csv())
