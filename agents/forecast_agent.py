from analytics_tools import forecast_product


def predict(state, monthly):
    """Match only exact codes, using the same closing month for every SKU."""
    end = monthly.YearMonth.max()
    codes = {item["stock_code"] for item in state["items"]}
    groups = {
        key: group
        for key, group in monthly[monthly.StockCode.isin(codes)]
        .sort_values("YearMonth")
        .groupby("StockCode")
    }
    rows = []
    for item in state["items"]:
        code = item["stock_code"]
        if "error" in item:  # ör. stok dosyasında olmayan ürün
            rows.append(item)
            continue
        if code not in groups:
            rows.append({**item, "error": f"{code} için tamamlanmış aylarda eşleşen satış yok."})
            continue
        prediction = forecast_product(groups[code], code, end)
        rows.append({**item, **prediction})
    return {"rows": rows, "trace": [*state["trace"], "Forecast"]}
