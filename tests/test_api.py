"""SmartOps AI API regression tests (no running Uvicorn or Ollama needed).

Run from repository root:
    python -m pytest tests/test_api.py -v

These tests exercise the FastAPI app with isolated temporary files. The live
model itself is intentionally not called: deterministic demo mode exercises
the stock tool, and the live route forwarding is tested with a mock.
"""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import UUID, uuid4

from fastapi.testclient import TestClient

from backend import main
from frontend.web import app


HEADER = "product_id,product_name,current_stock,min_stock\n"
DEFAULT_CSV = HEADER + (
    "P01,Klavye,4,5\n"
    "P02,Fare,12,6\n"
    "P03,USB kablo,0,8\n"
)
UPLOADED_CSV = HEADER + (
    "T01,Laptop,2,10\n"
    "T02,Tablet,50,5\n"
    "T03,Kulaklık,0,8\n"
)
QUESTION = "Hangi ürünlerin stoğu kritik?"


class TestSmartOpsAPI(unittest.TestCase):
    def setUp(self):
        # Never overwrite the project's stock.csv or real uploads directory.
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.stock = folder / "stock.csv"
        self.stock.write_text(DEFAULT_CSV, encoding="utf-8")
        self.uploads = folder / "uploads"
        self.uploads.mkdir()
        self.enterContext(patch.object(main, "STOCK_FILE", self.stock))
        self.enterContext(patch.object(main, "UPLOAD_DIR", self.uploads))
        self.client = self.enterContext(TestClient(app))

    def upload(self, content=UPLOADED_CSV, filename="stock_test.csv"):
        return self.client.post(
            "/api/upload",
            files={"file": (filename, content.encode("utf-8"), "text/csv")},
        )

    def uploaded_id(self):
        response = self.upload()
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["dataset_id"]

    def ask(self, question=QUESTION, **extra):
        return self.client.post(
            "/api/chat", json={"message": question, "demo": True, **extra}
        )

    def test_01_health(self):
        r = self.client.get("/health")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["status"], "healthy")
        self.assertTrue(r.json()["stock_file_exists"])

    def test_02_products(self):
        r = self.client.get("/api/products")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["count"], 3)
        rows = r.json()["data"]
        self.assertEqual({row["product_id"] for row in rows}, {"P01", "P02", "P03"})
        self.assertEqual(sum(int(row["current_stock"]) for row in rows), 16)

    def test_03_critical_stock(self):
        r = self.client.get("/api/stock/risk")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["count"], 2)
        self.assertEqual([p["product_id"] for p in r.json()["data"]], ["P03", "P01"])

    def test_04_default_dashboard(self):
        r = self.client.get("/api/analytics/summary")
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertEqual(data["total_products"], 3)
        self.assertEqual(data["total_stock"], 16)
        self.assertEqual(data["critical_products"], 2)
        self.assertEqual(data["normal_products"], 1)
        self.assertEqual(data["out_of_stock"], 1)
        self.assertAlmostEqual(data["risk_percentage"], 66.67, places=2)

    def test_05_chat_critical_stock(self):
        r = self.ask()
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["tool"], "check_stock_risk")
        self.assertEqual(
            [p["product_id"] for p in r.json()["data"]], ["P03", "P01"]
        )

    def test_06_chat_unsupported_intent(self):
        # Greeting should not call a stock-analysis tool.
        r = self.ask("Merhaba")
        self.assertEqual(r.status_code, 200)
        self.assertIsNone(r.json()["tool"])
        self.assertEqual(r.json()["data"], [])

    def test_07_chat_empty_question(self):
        r = self.ask("")
        self.assertEqual(r.status_code, 422)

    def test_08_chat_whitespace_question(self):
        r = self.ask("   ")
        self.assertEqual(r.status_code, 400)

    def test_09_upload_valid_csv(self):
        r = self.upload()
        self.assertEqual(r.status_code, 200, r.text)
        data = r.json()
        self.assertEqual(data["status"], "success")
        self.assertEqual(data["product_count"], 3)
        self.assertEqual(data["critical_stock_count"], 2)
        dataset_id = UUID(data["dataset_id"]).hex
        self.assertTrue((self.uploads / f"{dataset_id}.csv").is_file())
        self.assertEqual(self.stock.read_text(encoding="utf-8"), DEFAULT_CSV)

    def test_10_upload_wrong_extension(self):
        r = self.upload(filename="stock.txt")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(list(self.uploads.iterdir()), [])

    def test_11_upload_empty_file(self):
        r = self.upload(content="")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(list(self.uploads.iterdir()), [])

    def test_12_upload_missing_columns(self):
        r = self.upload(content="product_id,product_name\nP01,Klavye\n")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(list(self.uploads.iterdir()), [])

    def test_13_upload_negative_stock(self):
        r = self.upload(content=HEADER + "X01,Laptop,-3,10\n")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(list(self.uploads.iterdir()), [])

    def test_14_upload_duplicate_product(self):
        r = self.upload(content=HEADER + "X01,Laptop,2,10\nX01,Tablet,4,5\n")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(list(self.uploads.iterdir()), [])

    def test_15_upload_file_limit(self):
        # Tiny temporary limit means we don't need to generate a large file.
        with patch.object(main, "MAX_FILE_SIZE", 16):
            r = self.upload()
        self.assertEqual(r.status_code, 413)
        self.assertEqual(list(self.uploads.iterdir()), [])

    def test_16_uploaded_dataset_dashboard(self):
        dataset_id = self.uploaded_id()
        r = self.client.get("/api/analytics/summary", params={"dataset_id": dataset_id})
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertEqual(data["dataset_id"], dataset_id)
        self.assertEqual(data["total_products"], 3)
        self.assertEqual(data["total_stock"], 52)
        self.assertEqual(data["critical_products"], 2)
        self.assertEqual(data["out_of_stock"], 1)
        self.assertAlmostEqual(data["risk_percentage"], 66.67, places=2)
        self.assertEqual(
            {p["product_id"] for p in data["critical_details"]}, {"T01", "T03"}
        )
        # The default dataset remains unchanged.
        self.assertEqual(
            self.client.get("/api/analytics/summary").json()["total_stock"], 16
        )

    def test_17_uploaded_dataset_agent(self):
        dataset_id = self.uploaded_id()
        r = self.ask(dataset_id=dataset_id)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["tool"], "check_stock_risk")
        self.assertEqual(
            [p["product_id"] for p in r.json()["data"]], ["T03", "T01"]
        )
        self.assertEqual(
            [p["product_id"] for p in self.ask().json()["data"]], ["P03", "P01"]
        )

    def test_18_invalid_dataset_id(self):
        r = self.ask(dataset_id="../stock.csv")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(list(self.uploads.iterdir()), [])

    def test_19_missing_dataset_id(self):
        r = self.ask(dataset_id=uuid4().hex)
        self.assertEqual(r.status_code, 404)

    def test_20_frontend_route(self):
        r = self.client.get("/smartops")
        self.assertEqual(r.status_code, 200)
        self.assertIn("text/html", r.headers["content-type"])
        self.assertIn("SmartOps AI", r.text)

    def test_21_frontend_uploaded_products(self):
        dataset_id = self.uploaded_id()
        r = self.client.get("/ui/products", params={"dataset_id": dataset_id})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["count"], 3)
        self.assertEqual(
            {p["product_id"] for p in r.json()["data"]}, {"T01", "T02", "T03"}
        )

    def test_22_live_chat_arguments(self):
        # Validates that the live path is forwarded, without contacting Ollama.
        dataset_id = self.uploaded_id()
        expected = {"tool": "check_stock_risk", "answer": "Test", "data": []}
        with patch.object(main, "chat", return_value=expected) as chat:
            r = self.ask(demo=False, dataset_id=dataset_id)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json(), expected)
        chat.assert_called_once_with(
            question=QUESTION, path=self.uploads / f"{dataset_id}.csv", demo=False
        )


if __name__ == "__main__":
    unittest.main()
