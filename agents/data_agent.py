"""Load only the selected inventory. Never join by product description."""

import csv
from pathlib import Path

# Proje veri seti (Kaggle Product Backorder) — scripts/build_relational_dataset.py üretir.
SAMPLE = Path(__file__).resolve().parents[1] / "data" / "agent_stock.csv"


def inventory(path):
    seen = set()
    rows = []
    with open(path, encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        fields = {"product_id", "product_name", "current_stock", "min_stock"}
        if not fields.issubset(reader.fieldnames or []):
            raise ValueError("Stok dosyasında eksik sütun var.")
        for row in reader:
            pid = (row["product_id"] or "").strip()
            name = (row["product_name"] or "").strip()
            if not pid or not name or pid in seen:
                raise ValueError(f"Satır {reader.line_num} hatalı veya tekrarlı.")
            seen.add(pid)
            try:
                qty, limit = int(row["current_stock"]), int(row["min_stock"])
                if min(qty, limit) < 0 or max(qty, limit) > 10**12:
                    raise ValueError
            except (TypeError, ValueError):
                raise ValueError(
                    f"{pid} için 0 ile 10¹² arasında tam sayı gerekli."
                ) from None
            rows.append(
                dict(
                    product_id=pid,
                    product_name=name,
                    current_stock=qty,
                    min_stock=limit,
                )
            )
    if not rows:
        raise ValueError("Stok kaydı yok.")
    return rows


def check_stock_risk(path=SAMPLE):
    return sorted(
        (r for r in inventory(path) if r["current_stock"] <= r["min_stock"]),
        key=lambda r: r["current_stock"],
    )


def collect(state, path, sales):
    tool, args = state["selected"], state["args"]
    result = {"trace": ["Data"], "sample": False}
    if tool == "check_stock_risk":
        result.update(rows=check_stock_risk(path), sample=Path(path) == SAMPLE)
    elif tool == "analyze_sales":
        result["rows"] = sales(**args)
    elif tool in ("stockout_30d", "recommend_orders", "inventory_forecast"):
        result.update(
            items=[
                dict(stock_code=r["product_id"], current_stock=r["current_stock"])
                for r in inventory(path)
            ],
            sample=Path(path) == SAMPLE,
        )
    else:
        items = args["stock_items"] if "stock_items" in args else [args]
        if tool == "evaluate_stock_risk" and "current_stock" not in args:
            # Risk sorusunda stok miktarı yoksa seçili envanterdeki stok kullanılır.
            stock = {r["product_id"]: r["current_stock"] for r in inventory(path)}
            items = [
                item if "current_stock" in item
                else dict(item, current_stock=stock[item["stock_code"]]) if item["stock_code"] in stock
                else dict(item, error=f"{item['stock_code']} stok dosyasında yok.")
                for item in items
            ]
            result["sample"] = Path(path) == SAMPLE
        result["items"] = items
    return result
