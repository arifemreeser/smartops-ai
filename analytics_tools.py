from typing import Optional
import numpy as np
import pandas as pd


def clean_retail_data(
    raw_csv_path: str = "Online_Retail.csv",
    cleaned_csv_path: Optional[str] = "Online_Retail_Cleaned.csv",
) -> pd.DataFrame:
    df = pd.read_csv(raw_csv_path, encoding="latin1")

    df = df[~df["InvoiceNo"].astype(str).str.startswith("C")].copy()
    df = df[(df["Quantity"] > 0) & (df["UnitPrice"] > 0)].copy()

    df["Description"] = (
        df["Description"].fillna("Unknown Product").astype(str).str.strip()
    )
    df["StockCode"] = df["StockCode"].astype(str).str.strip()
    df["InvoiceDate"] = pd.to_datetime(
        df["InvoiceDate"], format="%m/%d/%y %H:%M", errors="coerce"
    )

    df = df.drop_duplicates().copy()
    selected_columns = [
        "StockCode",
        "Description",
        "Quantity",
        "InvoiceDate",
        "UnitPrice",
    ]
    clean_df = df[selected_columns].copy()

    if cleaned_csv_path:
        clean_df.to_csv(cleaned_csv_path, index=False)

    return clean_df


def build_monthly_sales(
    clean_df: pd.DataFrame, exclude_incomplete_last_month: bool = True
) -> pd.DataFrame:
    working_df = clean_df.copy()
    working_df["InvoiceDate"] = pd.to_datetime(working_df["InvoiceDate"])
    working_df["YearMonth"] = working_df["InvoiceDate"].dt.to_period("M")

    if exclude_incomplete_last_month and not working_df.empty:
        last = working_df["InvoiceDate"].max()
        if not last.is_month_end:
            working_df = working_df[working_df["YearMonth"] < last.to_period("M")]

    # Description can change without a change in product identity.
    monthly_sales = working_df.groupby(["StockCode", "YearMonth"], as_index=False).agg(
        Quantity=("Quantity", "sum"), Description=("Description", "last")
    )
    return monthly_sales


def forecast_demand(monthly_df: pd.DataFrame, stock_code: str, window: int = 3) -> dict:
    code = str(stock_code).strip()
    window = max(1, int(window))

    sub = monthly_df[monthly_df["StockCode"] == code].sort_values("YearMonth")
    return forecast_product(sub, code, monthly_df["YearMonth"].max(), window)


def forecast_product(sub, code, end, window=3):
    if sub.empty:
        return {
            "stock_code": code,
            "error": f"StockCode '{code}' not found in monthly sales data.",
        }

    # Include zero-sales months through the last complete dataset month.

    months = pd.period_range(sub["YearMonth"].min(), end, freq="M")
    recent_qty = (
        sub.set_index("YearMonth")["Quantity"]
        .reindex(months, fill_value=0)
        .tail(window)
    )
    avg_qty = float(recent_qty.mean())
    forecast_qty = int(np.ceil(avg_qty))

    return {
        "stock_code": code,
        "description": str(sub["Description"].iloc[-1]),
        "months_observed": int(len(sub)),
        "forecast_month": str(end + 1),
        "window_used": int(len(recent_qty)),
        "avg_monthly_qty": round(avg_qty, 2),
        "forecast_next_month_qty": forecast_qty,
    }


def evaluate_stock_risk(
    monthly_df: pd.DataFrame,
    stock_code: str,
    current_stock: int,
    lead_time_months: float = 1.0,
    safety_buffer: float = 0.2,
    window: int = 3,
) -> dict:
    forecast_res = forecast_demand(monthly_df, stock_code=stock_code, window=window)
    if "error" in forecast_res:
        return forecast_res

    return advise_stock(forecast_res, current_stock, lead_time_months, safety_buffer)


def advise_stock(forecast_res, current_stock, lead_time_months=1.0, safety_buffer=0.2):
    safe_stock = max(0, int(current_stock))
    lead_time = max(0.1, float(lead_time_months))
    buffer_ratio = max(0.0, float(safety_buffer))
    forecast_qty = forecast_res["forecast_next_month_qty"]

    if forecast_qty > 0:
        months_of_stock = round(float(safe_stock / forecast_qty), 2)
    else:
        months_of_stock = 999.0

    if months_of_stock < lead_time * 0.75:
        risk_level = "High"
    elif months_of_stock < lead_time * 1.5:
        risk_level = "Medium"
    else:
        risk_level = "Low"

    target_stock = int(
        np.ceil(round(forecast_qty * lead_time * (1.0 + buffer_ratio), 9))
    )
    recommended_order_qty = max(0, target_stock - safe_stock)

    return {
        **forecast_res,
        "current_stock": safe_stock,
        "lead_time_months": lead_time,
        "months_of_stock": months_of_stock,
        "risk_level": risk_level,
        "recommended_order_qty": int(recommended_order_qty),
    }


def get_batch_stock_report(
    monthly_df: pd.DataFrame,
    stock_items: list,
    lead_time_months: float = 1.0,
    safety_buffer: float = 0.2,
    window: int = 3,
) -> list:
    results = []
    for item in stock_items:
        res = evaluate_stock_risk(
            monthly_df=monthly_df,
            stock_code=item.get("stock_code", ""),
            current_stock=item.get("current_stock", 0),
            lead_time_months=item.get("lead_time_months", lead_time_months),
            safety_buffer=item.get("safety_buffer", safety_buffer),
            window=item.get("window", window),
        )
        results.append(res)

    risk_order = {"High": 0, "Medium": 1, "Low": 2}
    results.sort(
        key=lambda x: (
            risk_order.get(x.get("risk_level", ""), 3),
            -x.get("recommended_order_qty", 0),
        )
    )
    return results
