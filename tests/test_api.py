"""Integration tests: run from the project root with python -m unittest discover -s tests -v."""
import tempfile
import unittest
from pathlib import Path
from fastapi.testclient import TestClient
from backend.main import create_app

VALID = {"customer_id":"CUST-TEST","amount":12000,"channel":"UPI","merchant":"Retail",
         "transactions_1h":4,"distance_km":23,"failed_attempts":1,"account_age_days":365,"hour":12,
         "new_device":False,"international":False}


class APITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.db_path = Path(cls.temp.name)/"test.db"
        cls.ctx = TestClient(create_app(cls.db_path, advanced=False, seed_demo=False))
        cls.client = cls.ctx.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.ctx.__exit__(None,None,None)
        cls.temp.cleanup()

    def test_dashboard_and_assets(self):
        self.assertEqual(self.client.get("/").status_code,200)
        self.assertIn("FraudShield",self.client.get("/").text)
        self.assertEqual(self.client.get("/assets/app.js").status_code,200)
        self.assertEqual(self.client.get("/api/health").json()["status"],"ok")

    def test_model_metrics(self):
        m=self.client.get("/api/model").json()
        self.assertEqual(m["samples"],6000)
        self.assertEqual(m["test_samples"],1500)
        self.assertEqual(m["train_samples"]+m["test_samples"],m["samples"])
        for model in m["metrics"]:
            self.assertEqual(sum(sum(row) for row in model["confusion_matrix"]),m["test_samples"])
            for metric in ["accuracy","precision","recall","f1","pr_auc","roc_auc"]:
                self.assertTrue(0<=model[metric]<=1)

    def test_prediction_and_persistence(self):
        res=self.client.post("/api/transactions",json=VALID)
        self.assertEqual(res.status_code,201,res.text)
        t=res.json()
        self.assertTrue(0<=t["risk_score"]<=100)
        self.assertTrue(0<=t["anomaly_score"]<=100)
        self.assertEqual(len(t["factors"]),5)
        self.assertIsNone(t["synthetic_label"])
        self.assertEqual(self.client.get("/api/transactions/"+t["id"]).json(),t)
        self.assertEqual(self.client.get("/api/transactions",params={"search":t["id"]}).json()["total"],1)
        self.assertTrue(self.db_path.is_file())

    def test_validation(self):
        r=self.client.post("/api/transactions",json={**VALID,"amount":-1})
        self.assertEqual(r.status_code,422)
        self.assertEqual(self.client.post("/api/simulate",json={"count":31}).status_code,422)
        self.assertEqual(self.client.post("/api/transactions",json={**VALID,"customer_id":"=bad"}).status_code,422)

    def test_simulation_summary_and_export(self):
        before=self.client.get("/api/summary").json()["total"]
        r=self.client.post("/api/simulate",json={"count":5,"mode":"suspicious"})
        self.assertEqual(r.status_code,201)
        self.assertEqual(r.json()["created"],5)
        self.assertTrue(all(x["synthetic_label"] in [0,1] for x in r.json()["items"]))
        s=self.client.get("/api/summary").json()
        self.assertEqual(s["total"],before+5)
        self.assertEqual(len(s["trend"]),24)
        self.assertEqual(sum(x["total"] for x in s["channels"]),s["total"])
        report=self.client.get("/api/transactions/export")
        self.assertIn("text/csv",report.headers["content-type"])
        self.assertIn(r.json()["items"][0]["id"],report.text)

    def test_review_and_filter(self):
        # Score a clearly unusual fictional test case; classification isn't hardcoded.
        t=self.client.post("/api/transactions",json={**VALID,"transactions_1h":20,"new_device":True,"international":True,
            "failed_attempts":6,"distance_km":1000,"account_age_days":5}).json()
        r=self.client.patch("/api/transactions/"+t["id"]+"/review",json={"status":"Legitimate"})
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.json()["review_status"],"Legitimate")
        self.assertEqual(self.client.get("/api/transactions",params={"filter":"reviewed","search":t["id"]}).json()["total"],1)
        self.assertEqual(self.client.get("/api/transactions",params={"filter":"pending","search":t["id"]}).json()["total"],0)
        self.assertEqual(self.client.get("/api/transactions/nonexistent").status_code,404)

if __name__=="__main__":
    unittest.main()
