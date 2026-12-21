"""SmartOps AI browser regression tests (Playwright + pytest).

Run from the repository root:
    python -m pip install pytest httpx playwright
    python -m playwright install chromium
    python -m pytest tests/test_ui.py -v

Starts an isolated Uvicorn server on a free local port. Existing stock.csv,
uploads and a running app on port 8000 are not modified. Agent tests use
the UI's deterministic demo mode, not the live Ollama model.
"""
import csv
import io
import re
import socket
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import uvicorn
from playwright.sync_api import expect, sync_playwright

from backend import main
from frontend.web import app


HEADER = "product_id,product_name,current_stock,min_stock\n"
DEFAULT_CSV = HEADER + "P01,Klavye,4,5\nP02,Fare,12,6\nP03,USB kablo,0,8\n"
UPLOADED_CSV = HEADER + "T01,Laptop,2,10\nT02,Tablet,50,5\nT03,Kulaklık,0,8\n"


def start_test_server(app):
    """Bind an available port before launching Uvicorn to avoid collisions."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    config = uvicorn.Config(app, log_level="error", access_log=False)
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    return server, thread, sock, port


class TestSmartOpsUI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.playwright = sync_playwright().start()
        cls.addClassCleanup(cls.playwright.stop)
        cls.browser = cls.playwright.chromium.launch(headless=True)
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.stock = root / "stock.csv"
        self.stock.write_text(DEFAULT_CSV, encoding="utf-8")
        self.uploads = root / "uploads"
        self.uploads.mkdir()
        self.enterContext(patch.object(main, "STOCK_FILE", self.stock))
        self.enterContext(patch.object(main, "UPLOAD_DIR", self.uploads))

        self.server, self.thread, self.sock, port = start_test_server(app)
        self.addCleanup(self.stop_server)
        deadline = time.monotonic() + 10
        while not self.server.started and self.thread.is_alive() and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertTrue(self.server.started, "Test server failed to start.")

        self.context = self.browser.new_context(
            base_url=f"http://127.0.0.1:{port}",
            viewport={"width": 1440, "height": 900},
            accept_downloads=True,
        )
        self.addCleanup(self.context.close)
        self.page = self.context.new_page()
        self.page.set_default_timeout(10000)
        self.js_errors = []
        self.page.on("pageerror", lambda error: self.js_errors.append(str(error)))
        self.page.goto("/smartops")
        expect(self.page.locator("#health-label")).to_have_text("Bağlı", timeout=10000)
        expect(self.page.locator("#overview .metric-value")).to_have_text(
            ["3", "16", "2", "1"], timeout=10000
        )

    def stop_server(self):
        self.server.should_exit = True
        self.thread.join(timeout=10)
        if self.thread.is_alive():
            self.server.force_exit = True
            self.thread.join(timeout=3)
        self.sock.close()

    def tearDown(self):
        # A UI that displays correct data but throws an uncaught JS error fails.
        if hasattr(self, "js_errors"):
            self.assertEqual(self.js_errors, [], "Uncaught JavaScript errors")

    def navigate(self, label):
        self.page.locator("#nav").get_by_role("button", name=label, exact=True).click()

    def upload(self, content=UPLOADED_CSV, filename="uploaded.csv"):
        self.navigate("Veri Yönetimi")
        self.page.locator("#csv-file").set_input_files(
            {
                "name": filename,
                "mimeType": "text/csv",
                "buffer": content.encode("utf-8"),
            }
        )
        self.page.locator("#upload-button").click()

    def upload_valid(self):
        self.upload()
        expect(self.page.locator("#upload-result")).to_contain_text(
            "3 ürün yüklendi", timeout=10000
        )
        expect(self.page.locator("#data-table")).to_contain_text("Laptop", timeout=10000)

    def send_question(self, text):
        self.page.locator("#demo-mode").check()
        self.page.locator("#chat-input").fill(text)
        self.page.locator("#send-chat").click()
        expect(self.page.locator(".message.assistant").last).to_be_visible(timeout=10000)
        return self.page.locator(".message.assistant").last

    def test_01_dashboard_open(self):
        expect(self.page).to_have_title("SmartOps AI | Inventory Management")
        expect(self.page.locator("#view-dashboard")).to_be_visible()
        expect(self.page.locator("#health-label")).to_have_text("Bağlı")

    def test_02_dashboard_kpi_values(self):
        expect(self.page.locator("#overview .metric-value")).to_have_text(
            ["3", "16", "2", "1"]
        )
        expect(self.page.locator("#inventory-summary .metric-value")).to_have_text(
            ["16", "1"]
        )

    def test_03_dashboard_critical_stock_list(self):
        low = self.page.locator("#low-list")
        expect(low).to_contain_text("USB kablo")
        expect(low).to_contain_text("Klavye")
        expect(low).not_to_contain_text("Fare")

    def test_04_inventory_navigation(self):
        self.navigate("Envanter")
        expect(self.page.locator("#view-inventory")).to_be_visible()
        expect(self.page.locator("#product-table tbody tr")).to_have_count(3)

    def test_05_product_search(self):
        self.navigate("Envanter")
        self.page.locator("#product-filter").fill("Fare")
        expect(self.page.locator("#product-table tbody tr")).to_have_count(1)
        expect(self.page.locator("#product-table")).to_contain_text("Fare")

    def test_06_stock_filter(self):
        self.navigate("Envanter")
        self.page.locator("#status-filter").select_option("risk")
        expect(self.page.locator("#product-table tbody tr")).to_have_count(2)
        expect(self.page.locator("#product-table")).not_to_contain_text("Fare")
        self.page.locator("#status-filter").select_option("empty")
        expect(self.page.locator("#product-table tbody tr")).to_have_count(1)
        expect(self.page.locator("#product-table")).to_contain_text("USB kablo")

    def test_07_global_search_opens_inventory(self):
        self.page.locator("#global-query").fill("P01")
        self.page.locator("#global-query").press("Enter")
        expect(self.page.locator("#view-inventory")).to_be_visible()
        expect(self.page.locator("#product-table tbody tr")).to_have_count(1)
        expect(self.page.locator("#product-table")).to_contain_text("Klavye")

    def test_08_upload_updates_dashboard(self):
        self.upload_valid()
        expect(self.page.locator("#upload-result")).to_contain_text("2 kritik ürün")
        self.navigate("Dashboard")
        expect(self.page.locator("#overview .metric-value")).to_have_text(
            ["3", "52", "2", "1"], timeout=10000
        )
        expect(self.page.locator("#low-list")).to_contain_text("Laptop")
        expect(self.page.locator("#low-list")).not_to_contain_text("Klavye")
        self.assertEqual(self.stock.read_text(encoding="utf-8"), DEFAULT_CSV)

    def test_09_switch_back_to_default_dataset(self):
        self.upload_valid()
        self.page.locator("#dataset").select_option(value="")
        expect(self.page.locator("#data-table")).to_contain_text("Klavye", timeout=10000)
        expect(self.page.locator("#data-table")).not_to_contain_text("Laptop")
        self.navigate("Dashboard")
        expect(self.page.locator("#overview .metric-value")).to_have_text(
            ["3", "16", "2", "1"]
        )

    def test_10_invalid_csv_rejected(self):
        self.upload("product_id,product_name\nX01,Laptop\n", "invalid.csv")
        expect(self.page.locator("#upload-result")).to_contain_text(
            re.compile(r"geçersiz|eksik|hata", re.I), timeout=10000
        )
        self.assertEqual(list(self.uploads.iterdir()), [])
        # No new invalid dataset can be selected.
        expect(self.page.locator("#dataset option")).to_have_count(1)

    def test_11_agent_default_dataset(self):
        self.navigate("AI Assistant")
        answer = self.send_question("Hangi ürünlerin stoğu kritik?")
        expect(answer).to_contain_text("USB kablo")
        expect(answer).to_contain_text("Klavye")
        expect(answer).not_to_contain_text("Fare")
        expect(answer).to_contain_text("check_stock_risk")

    def test_12_agent_uploaded_dataset(self):
        self.upload_valid()
        self.navigate("AI Assistant")
        answer = self.send_question("Hangi ürünlerin stoğu kritik?")
        expect(answer).to_contain_text("Laptop")
        expect(answer).to_contain_text("Kulaklık")
        expect(answer).not_to_contain_text("Tablet")
        expect(answer).to_contain_text("check_stock_risk")

    def test_13_agent_unsupported_question(self):
        self.navigate("AI Assistant")
        answer = self.send_question("Merhaba")
        expect(answer).not_to_contain_text("check_stock_risk")
        expect(answer.locator("small")).to_have_count(0)

    def test_14_clear_chat(self):
        self.navigate("AI Assistant")
        self.send_question("Hangi ürünlerin stoğu kritik?")
        expect(self.page.locator(".message")).to_have_count(2)
        self.page.locator("#clear-chat").click()
        expect(self.page.locator(".message")).to_have_count(0)
        expect(self.page.locator("#chat-box")).to_contain_text("Bir stok sorusu")

    def test_15_filtered_csv_download(self):
        self.navigate("Envanter")
        self.page.locator("#product-filter").fill("Fare")
        expect(self.page.locator("#product-table tbody tr")).to_have_count(1)
        with self.page.expect_download() as download_info:
            self.page.locator("#export-csv").click()
        download = download_info.value
        self.assertEqual(download.suggested_filename, "smartops-stok.csv")
        raw = download.path().read_text(encoding="utf-8-sig")
        rows = list(csv.DictReader(io.StringIO(raw)))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["product_id"], "P02")
        self.assertEqual(rows[0]["product_name"], "Fare")

    def test_16_mobile_navigation(self):
        self.page.set_viewport_size({"width": 390, "height": 844})
        expect(self.page.locator("#mobile-menu")).to_be_visible()
        self.page.locator("#mobile-menu").click()
        expect(self.page.locator("#sidebar")).to_have_class(re.compile(r"\bopen\b"))
        self.navigate("Envanter")
        expect(self.page.locator("#view-inventory")).to_be_visible()
        expect(self.page.locator("#sidebar")).not_to_have_class(re.compile(r"\bopen\b"))
        expect(self.page.locator("#product-table tbody tr")).to_have_count(3)


if __name__ == "__main__":
    unittest.main()
