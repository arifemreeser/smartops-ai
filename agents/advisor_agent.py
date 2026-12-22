import csv
from functools import lru_cache
from math import ceil
from pathlib import Path

from analytics_tools import advise_stock

SUPPLIERS = Path(__file__).resolve().parents[1] / "data" / "suppliers.csv"
DEFAULT_LEAD_MONTHS = 1.0  # tedarikçisi bilinmeyen ürün (ör. yüklenen stok dosyası)


@lru_cache(maxsize=2)
def lead_times(path=SUPPLIERS):
    """sku → tedarik süresi (ay). Kaggle lead_time haftadır; 30 günlük ayla çevrilir (8 hafta → 1,87 ay)."""
    try:
        with open(path, encoding="utf-8-sig", newline="") as file:
            return {r["sku"]: round(float(r["lead_time"]) * 7 / 30, 2) for r in csv.DictReader(file)}
    except (OSError, KeyError, ValueError):
        return {}


def advise(state):
    """Apply the same order policy to single, batch and inventory queries."""
    leads = lead_times()
    rows = []
    for row in state["rows"]:
        if "error" in row:
            rows.append(row)
            continue
        stock = row["current_stock"]
        qty = row["forecast_next_month_qty"]
        rec = advise_stock(row, stock, leads.get(row["stock_code"], DEFAULT_LEAD_MONTHS))
        rec["days_left"] = 0 if not stock else ceil(stock * 30 / qty) if qty else None
        rows.append(rec)
    rows.sort(
        key=lambda r: (
            {"High": 0, "Medium": 1, "Low": 2}.get(r.get("risk_level"), 3),
            -r.get("recommended_order_qty", 0),
        )
    )
    return {"rows": rows, "trace": [*state["trace"], "Advisor"]}


def report(tool, rows, en=False):
    missing = [r for r in rows if "error" in r]
    valid = [r for r in rows if "error" not in r]
    if tool == "stockout_30d":
        valid = [
            r for r in valid if r["days_left"] is not None and r["days_left"] <= 30
        ]
        valid.sort(key=lambda r: r["days_left"])
    elif tool == "recommend_orders":
        valid = [r for r in valid if r["recommended_order_qty"] > 0]
    if en:
        from agents.language import english_report
        return valid, english_report(tool, valid, missing)
    title = {
        "stockout_30d": "30 gün içinde tükenebilecek veya tükenmiş ürünler",
        "recommend_orders": "Yeniden sipariş önerileri",
        "inventory_forecast": "Envanter tahmini",
    }.get(tool, "Ürün analizi")
    lines = [f"{title} • {len(valid)} ürün"]
    if valid:
        lines.append(
            f"{valid[0]['forecast_month']} tahmini • 30 günlük ay, tedarik süresi tedarikçiden (bilinmiyorsa 1 ay), %20 güvenlik payı."
        )
    for r in valid[:50]:
        days = r["days_left"]
        duration = (
            "tükendi"
            if days == 0
            else f"{days} gün" if days else "tükenme süresi belirsiz"
        )
        risk = {"High": "yüksek", "Medium": "orta", "Low": "düşük"}[r["risk_level"]]
        lines.append(
            f"{r['stock_code']} • {r['description']} — stok {r['current_stock']}, talep {r['forecast_next_month_qty']}, {duration}, risk {risk}, önerilen sipariş {r['recommended_order_qty']} adet."
        )
    if len(valid) > 50:
        lines.append("İlk 50 ürün gösteriliyor.")
    if any(r["window_used"] < 3 for r in valid):
        lines.append(
            "Bazı ürünlerin geçmişi üç aydan kısa. Tahmin mevcut aylarla sınırlı."
        )
    if missing:
        lines.append(
            f"{len(missing)} ürün için satış veya stok kaydı bulunamadı. Hesap dışı kalan kodlar • "
            + ", ".join(r["stock_code"] for r in missing[:10])
        )
    return valid, "\n".join(lines)
