from fastapi.testclient import TestClient
from backend import main
from agent import chat, parse_request
from evaluate import CASES
from unittest.mock import patch


def test_routes():
    for q, expected in CASES:
        assert parse_request(q)[0] == expected, q
    for q in ["Sipariş ver", "Sipariş oluştur", "60 günde stok riski", "stokları sil"]:
        assert parse_request(q)[0] is None


def test_live_data_demo():
    sales = chat(CASES[3][0], demo=True)
    assert sales["agents"] == ["Data"]
    assert chat("3393525 talep tahmini", demo=True)["agents"] == ["Data", "Forecast"]
    out = chat(CASES[14][0], demo=True)
    order = chat(CASES[16][0], demo=True)
    assert len(out["data"]) == 57
    assert len(order["data"]) == 88
    assert out["agents"] == order["agents"] == ["Data", "Forecast", "Advisor"]
    assert all(r["days_left"] <= 30 for r in out["data"])
    assert all(r["recommended_order_qty"] > 0 for r in order["data"])
    assert (
        next(r for r in order["data"] if r["stock_code"] == "3382725")[
            "recommended_order_qty"
        ]
        == 2543  # 12 hafta tedarik: 919 × 2,8 ay × 1,2 − 545
    )


def test_dataset_isolation(tmp_path):
    client = TestClient(main.app)
    with patch.object(main, "UPLOAD_DIR", tmp_path):
        stock = "product_id,product_name,current_stock,min_stock\n3393525,A,2075,10\nX88,Unknown,2,1\n"
        uid = client.post(
            "/api/upload", files={"file": ("my.csv", stock, "text/csv")}
        ).json()["dataset_id"]
        data = client.get("/api/analytics/forecast", params={"dataset_id": uid}).json()
        assert len(data["data"]) == 1 and "X88" in data["answer"]
        assert data["data"][0]["days_left"] == 30
        result = client.post(
            "/api/chat", json={"message": CASES[14][0], "demo": True, "dataset_id": uid}
        ).json()
        assert result["data"] == data["data"]
        assert len(client.get("/api/analytics/forecast").json()["data"]) == 250


def test_suppliers_summary():
    data = TestClient(main.app).get("/api/suppliers").json()["data"]
    assert len(data) == 9
    assert sum(s["product_count"] for s in data) == 250
    assert sum(s["critical_products"] for s in data) == 56  # kritik stok listesiyle aynı
    assert next(s for s in data if s["supplier_id"] == "SUP09")["on_time_rate"] is None  # performans geçmişi yok
    assert all(s["on_time_rate"] is None or 0 <= s["on_time_rate"] <= 100 for s in data)
