"""FraudShield AI: local, synthetic-data fraud investigation demonstration."""
import csv
import io
import json
import os
import sqlite3
import threading
import uuid
from contextlib import asynccontextmanager, contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal
import numpy as np
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from .data_generator import sample
from .model import FraudModel

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
DEFAULT_DB = ROOT / "data" / "fraudshield.db"
Channel = Literal["UPI", "Credit Card", "Debit Card", "Net Banking"]
Merchant = Literal["Retail", "Travel", "Food", "Digital Services", "Utilities", "Other"]
Status = Literal["Pending", "Confirmed fraud", "Legitimate"]


class Transaction(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    customer_id: str = Field(default="CUST-DEMO", min_length=1, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")
    amount: float = Field(gt=0, le=5000000)
    channel: Channel
    merchant: Merchant = "Retail"
    transactions_1h: int = Field(ge=0, le=1000)
    distance_km: float = Field(ge=0, le=20000)
    failed_attempts: int = Field(ge=0, le=100)
    account_age_days: int = Field(ge=0, le=36500)
    hour: int = Field(ge=0, le=23)
    new_device: bool = False
    international: bool = False


class Simulate(BaseModel):
    count: int = Field(default=1, ge=1, le=30)
    mode: Literal["mixed", "normal", "suspicious"] = "mixed"


class Review(BaseModel):
    status: Status


def utc_now():
    return datetime.now(timezone.utc)


def create_app(db_path=None, advanced=None, seed_demo=True):
    db_path = Path(db_path or os.getenv("FRAUD_DB_PATH", str(DEFAULT_DB)))
    db_path.parent.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng()
    rng_lock = threading.Lock()

    @contextmanager
    def db():
        con = sqlite3.connect(db_path, timeout=10)
        con.row_factory = sqlite3.Row
        try:
            with con:
                yield con
        finally:
            con.close()

    def initialize():
        with db() as con:
            con.execute("PRAGMA journal_mode=WAL")
            con.execute("""CREATE TABLE IF NOT EXISTS transactions (
                id TEXT PRIMARY KEY, created_at TEXT NOT NULL, customer_id TEXT NOT NULL,
                amount REAL NOT NULL, channel TEXT NOT NULL, merchant TEXT NOT NULL,
                risk_score REAL NOT NULL, anomaly_score REAL NOT NULL, flagged INTEGER NOT NULL,
                risk_level TEXT NOT NULL, review_status TEXT NOT NULL DEFAULT 'Pending',
                source TEXT NOT NULL, synthetic_label INTEGER, details TEXT NOT NULL
            )""")
            con.execute("CREATE INDEX IF NOT EXISTS idx_transaction_time ON transactions(created_at)")
            con.execute("CREATE INDEX IF NOT EXISTS idx_transaction_review ON transactions(flagged,review_status)")

    def decode(row):
        item = dict(row)
        item["flagged"] = bool(item["flagged"])
        item.update(json.loads(item.pop("details")))
        return item

    def insert(con, row, source, label=None, when=None):
        result = app.state.model.score(row)
        id_ = "TXN-" + uuid.uuid4().hex[:12].upper()
        created = (when or utc_now()).isoformat(timespec="seconds")
        details = {**row, "model": result["model"], "factors": result["factors"],
                   "explanation_method": result["explanation_method"]}
        con.execute("""INSERT INTO transactions
            (id,created_at,customer_id,amount,channel,merchant,risk_score,anomaly_score,flagged,
             risk_level,source,synthetic_label,details) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (id_, created, row["customer_id"], row["amount"], row["channel"], row["merchant"],
             result["risk_score"], result["anomaly_score"], int(result["flagged"]),
             result["risk_level"], source, label, json.dumps(details)))
        return decode(con.execute("SELECT * FROM transactions WHERE id=?", (id_,)).fetchone())

    def seed():
        with db() as con:
            if con.execute("SELECT COUNT(*) FROM transactions").fetchone()[0] == 0:
                demo_rng = np.random.default_rng(766)
                for i in range(54):
                    row = sample(demo_rng, "suspicious" if i % 7 == 0 else "mixed")
                    label = row.pop("synthetic_fraud")
                    insert(con, row, "Demo seed", label, utc_now()-timedelta(minutes=20*i))

    @asynccontextmanager
    async def lifespan(app):
        initialize()
        app.state.model = FraudModel(advanced=advanced)
        if seed_demo:
            seed()
        yield

    app = FastAPI(title="FraudShield AI", version="1.0.0", description="Local portfolio demo. Only use synthetic transactions.", lifespan=lifespan)

    @app.get("/api/health")
    def health():
        return {"status": "ok", "model_ready": hasattr(app.state, "model"), "demo": True,
                "storage": "SQLite", "advanced": app.state.model.advanced}

    @app.get("/api/model")
    def model_info():
        return app.state.model.info

    @app.get("/api/summary")
    def summary():
        with db() as con:
            agg = dict(con.execute("""SELECT COUNT(*) AS total, COALESCE(SUM(flagged),0) AS flagged,
              COALESCE(SUM(CASE WHEN flagged=1 AND review_status='Pending' THEN 1 ELSE 0 END),0) AS pending_alerts,
              COALESCE(SUM(CASE WHEN flagged=1 THEN amount ELSE 0 END),0) AS flagged_amount,
              COALESCE(AVG(risk_score),0) AS avg_score,
              COALESCE(SUM(CASE WHEN review_status='Confirmed fraud' THEN 1 ELSE 0 END),0) AS confirmed
              FROM transactions""").fetchone())
            channels = [dict(r) for r in con.execute("""SELECT channel,COUNT(*) AS total, SUM(flagged) AS flagged
                                                               FROM transactions GROUP BY channel ORDER BY total DESC""")]
            since = (utc_now() - timedelta(hours=23)).replace(minute=0,second=0,microsecond=0)
            hourly = {r["hour"]: dict(r) for r in con.execute("""SELECT substr(created_at,1,13) AS hour,
                      COUNT(*) AS total, SUM(flagged) AS flagged FROM transactions WHERE created_at>=? GROUP BY hour""",
                      (since.isoformat(timespec="seconds"),))}
            trend = []
            for i in range(24):
                key = (since + timedelta(hours=i)).isoformat()[:13]
                trend.append(hourly.get(key, {"hour":key,"total":0,"flagged":0}))
        agg["flag_rate"] = round(100 * agg["flagged"] / max(1, agg["total"]),1)
        agg["avg_score"] = round(agg["avg_score"],1)
        agg["flagged_amount"] = round(agg["flagged_amount"],2)
        return {**agg, "channels": channels, "trend": trend, "time_zone": "UTC"}

    @app.get("/api/transactions")
    def transactions(search: str = Query("", max_length=100), filter: Literal["all","flagged","pending","cleared","reviewed"]="all",
                     channel: str = Query("", max_length=30), limit: int = Query(25, ge=1, le=100), offset: int = Query(0,ge=0)):
        clauses, params = ["1=1"], []
        if search:
            term = "%" + search + "%"
            clauses.append("(id LIKE ? OR customer_id LIKE ? OR merchant LIKE ?)")
            params += [term, term, term]
        if filter == "flagged":
            clauses.append("flagged=1")
        elif filter == "pending":
            clauses.append("flagged=1 AND review_status='Pending'")
        elif filter == "cleared":
            clauses.append("flagged=0")
        elif filter == "reviewed":
            clauses.append("review_status!='Pending'")
        if channel:
            clauses.append("channel=?")
            params.append(channel)
        where = " AND ".join(clauses)
        with db() as con:
            total = con.execute("SELECT COUNT(*) FROM transactions WHERE "+where, params).fetchone()[0]
            items = [decode(row) for row in con.execute("SELECT * FROM transactions WHERE "+where+
                        " ORDER BY created_at DESC, rowid DESC LIMIT ? OFFSET ?", params+[limit,offset])]
        return {"items": items, "total": total, "offset": offset, "limit": limit}

    @app.get("/api/transactions/export")
    def export():
        fields = ["id","created_at","customer_id","amount","channel","merchant","risk_score",
                  "anomaly_score","flagged","risk_level","review_status","source","synthetic_label"]
        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=fields)
        writer.writeheader()
        with db() as con:
            for row in con.execute("SELECT "+",".join(fields)+" FROM transactions ORDER BY created_at DESC"):
                writer.writerow(dict(row))
        return StreamingResponse(iter([output.getvalue()]), media_type="text/csv", headers={
            "Content-Disposition":"attachment; filename=fraudshield_transactions.csv"})

    @app.get("/api/transactions/{transaction_id}")
    def get_transaction(transaction_id: str):
        with db() as con:
            row = con.execute("SELECT * FROM transactions WHERE id=?", (transaction_id,)).fetchone()
            if row is None:
                raise HTTPException(404, "Transaction not found")
            return decode(row)

    @app.post("/api/transactions", status_code=201)
    def create_transaction(payload: Transaction):
        with db() as con:
            return insert(con, payload.model_dump(), "Manual demo")

    @app.post("/api/simulate", status_code=201)
    def simulate(payload: Simulate):
        with rng_lock, db() as con:
            items = []
            for _ in range(payload.count):
                row = sample(rng, payload.mode)
                label = row.pop("synthetic_fraud")
                items.append(insert(con, row, "Simulation", label))
        return {"items": items, "created": len(items)}

    @app.patch("/api/transactions/{transaction_id}/review")
    def review(transaction_id: str, payload: Review):
        with db() as con:
            res = con.execute("UPDATE transactions SET review_status=? WHERE id=?", (payload.status,transaction_id))
            if res.rowcount == 0:
                raise HTTPException(404,"Transaction not found")
            return decode(con.execute("SELECT * FROM transactions WHERE id=?", (transaction_id,)).fetchone())

    @app.get("/", include_in_schema=False)
    def home():
        return FileResponse(FRONTEND / "index.html")

    app.mount("/assets", StaticFiles(directory=FRONTEND), name="assets")
    return app


app = create_app()
