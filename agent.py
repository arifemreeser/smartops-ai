import argparse
from functools import lru_cache
import pandas as pd
import csv
import os
import re
from pathlib import Path
from typing import TypedDict

ROOT = Path(__file__).resolve().parent
STOCK = ROOT / "stock.csv"
TOOL = "check_stock_risk"


def check_stock_risk(path=STOCK):
    """Eşik kontrolü yalnızca stok dosyasındaki ürünleri kapsar."""
    seen, risks = set(), []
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
                if min(qty, limit) < 0:
                    raise ValueError
            except (TypeError, ValueError):
                raise ValueError(f"{pid} için stok ve eşik negatif olmayan tam sayı olmalı.") from None
            if qty <= limit:
                risks.append(dict(product_id=pid, product_name=name,
                                  current_stock=qty, min_stock=limit))
    if not seen:
        raise ValueError("Stok kaydı yok.")
    return sorted(risks, key=lambda item: item["current_stock"])


from analytics_tools import (
    build_monthly_sales,
    clean_retail_data,
    evaluate_stock_risk,
    forecast_demand,
    get_batch_stock_report,
)

CLEANED_RETAIL = ROOT / "Online_Retail_Cleaned (1).csv"
RAW_RETAIL = ROOT / "Online_Retail.csv"


@lru_cache(maxsize=2)
def _read_retail(path, raw, modified_ns, size):
    if raw:
        df = clean_retail_data(str(path), None)
    else:
        df = pd.read_csv(path, dtype={"StockCode": "string"}, low_memory=False)
    fields = {"StockCode", "Description", "Quantity", "InvoiceDate", "UnitPrice"}
    if not fields.issubset(df.columns):
        raise ValueError("Satış dosyasında eksik sütun var.")
    df["StockCode"] = df["StockCode"].astype("string").str.strip()
    df["Description"] = df["Description"].fillna("").astype(str).str.strip()
    for key in ["UnitPrice", "Quantity"]:
        df[key] = pd.to_numeric(df[key], errors="coerce")
    df["InvoiceDate"] = pd.to_datetime(df["InvoiceDate"], format="mixed", errors="coerce")
    df = df.dropna(subset=["StockCode", "InvoiceDate"])
    df = df[(df.StockCode != "") & (df.Quantity > 0) & (df.UnitPrice > 0)]
    if df.empty:
        raise ValueError("Geçerli satış kaydı bulunamadı.")
    df = df.sort_values("InvoiceDate", kind="stable")
    totals = df.groupby("StockCode").agg(
        quantity=("Quantity", "sum"), description=("Description", "last")
    ).sort_values("quantity", ascending=False, kind="stable")
    period = f"{df.InvoiceDate.min():%d.%m.%Y} – {df.InvoiceDate.max():%d.%m.%Y}"
    return build_monthly_sales(df), totals, period


def _retail(cleaned_path=CLEANED_RETAIL, raw_path=RAW_RETAIL):
    path = Path(cleaned_path)
    if path == CLEANED_RETAIL and not path.exists():
        path = ROOT / "Online_Retail_Cleaned.csv"
    raw = not path.exists()
    if raw:
        path = Path(raw_path)
    stat = path.stat()
    return _read_retail(path.resolve(), raw, stat.st_mtime_ns, stat.st_size)


def load_retail_monthly_sales(cleaned_path=CLEANED_RETAIL, raw_path=RAW_RETAIL):
    return _retail(cleaned_path, raw_path)[0]


def analyze_sales(limit=5, stock_code=None):
    _, totals, period = _retail()
    subset = totals.loc[totals.index == stock_code] if stock_code else totals.head(limit)
    return [dict(stock_code=str(code), description=row.description,
                 quantity=int(row.quantity), period=period)
            for code, row in subset.iterrows()]


def forecast_retail_demand(stock_code: str, window: int = 3):
    monthly_df = load_retail_monthly_sales()
    return forecast_demand(monthly_df, stock_code=stock_code, window=window)


def evaluate_retail_stock_risk(
    stock_code: str,
    current_stock: int,
    lead_time_months: float = 1.0,
    safety_buffer: float = 0.2,
    window: int = 3,
):
    monthly_df = load_retail_monthly_sales()
    return evaluate_stock_risk(
        monthly_df=monthly_df,
        stock_code=stock_code,
        current_stock=current_stock,
        lead_time_months=lead_time_months,
        safety_buffer=safety_buffer,
        window=window,
    )


def get_retail_batch_report(stock_items: list, lead_time_months: float = 1.0):
    monthly_df = load_retail_monthly_sales()
    return get_batch_stock_report(
        monthly_df=monthly_df,
        stock_items=stock_items,
        lead_time_months=lead_time_months,
    )


SALES = "analyze_sales"
FORECAST = "forecast_demand"
RISK = "evaluate_stock_risk"
BATCH = "get_batch_stock_report"
TOOLS = {
    TOOL: "Mevcut kritik stokları listele.",
    SALES: "En çok satılan ürünleri veya bir ürünün satış adedini bul.",
    FORECAST: "Ürün için gelecek ay talep tahmini yap.",
    RISK: "Verilen stok miktarından risk ve sipariş önerisi hesapla.",
    BATCH: "Birden fazla kod:stok çifti için toplu risk raporu hazırla.",
}
HELP = "Kritik stokları, en çok satılan ürünleri veya ürün koduyla satış ve talep tahminini sorabilirsin."
CODE = r"(?<!\w)(?:[0-9]{5,}[a-zA-Z]{0,3}|[a-zA-Z]+[0-9]{2,}[a-zA-Z]*)(?!\w)"


def parse_request(question):
    """Only numeric inputs present in the question may reach the tools."""
    if not isinstance(question, str) or not question.strip():
        raise ValueError("Soru boş olamaz.")
    q = question.casefold().replace("\u0307", "")
    if re.search(r"\bsil|değiştir|güncelle|sipariş (ver|oluştur)|satın al|\bekle|azalt|arttır|iptal", q):
        return None, "Yalnızca analiz yapabilirim. Kayıtları değiştiremem."
    if re.search(r"ciro|gelir|fiyat|son \d+|geçen|bu ay|bugün|\b20\d\d yılında|\d+\s*(?:ay|gün|hafta)|%|\d\.\d", q):
        return None, "Özel dönem, oran veya fiyat sorgusu desteklenmiyor."
    if "toplu" in q or re.search(CODE + r"\s*:", question):
        pairs = []
        for part in question.split(","):
            match = re.fullmatch(r"(?:toplu(?: stok)?(?: risk)?(?: rapor[u]?)?\s*:?\s*)?("+CODE+r")\s*:\s*(\d+)\s*[?]?", part.strip(), re.I)
            if not match:
                return None, "Örnek toplu sorgu — 85123A:1000, 85099B:15000"
            pairs.append(dict(stock_code=match[1], current_stock=int(match[2])))
        if len(pairs) > 50 or len({p["stock_code"] for p in pairs}) != len(pairs):
            return None, "En fazla 50 farklı kod gir."
        return BATCH, {"stock_items": pairs}
    if re.search(r"\d,\d", q):
        return None, "Stok miktarını ayraçsız tam sayı olarak gir."
    if re.search(r"en çok sat|en fazla sat|çok satan|top \d+", q):
        if re.search(r"sto[kğ]|risk|tahmin", q):
            return None, HELP
        nums = re.findall(r"\d+", q)
        if len(nums)>1 or (nums and not 1 <= int(nums[0]) <= 50):
            return None, "1–50 arasında bir liste uzunluğu gir."
        return SALES, {"limit": int(nums[0]) if nums else 5}
    # Mask quantities before looking for a product code.
    qty = re.search(r"(?:sto[kğ]\w*\s*[:=]?\s*(-?\d+)\b|(-?\d+)\s*adet\b)", q)
    if qty and len(re.findall(r"\d+", q)) == 1:
        qty = None
    masked = question
    if qty:
        masked = question[:qty.start()] + " " + question[qty.end():]
    codes = re.findall(CODE, masked)
    if len(codes) > 1:
        return None, "Tek ürün kodu gir veya toplu rapor için kod:stok çiftleri kullan."
    if qty and not codes:
        return None, "Stok riskini hesaplamak için ürün kodu da gerekli."
    if codes and re.search(r"\d", masked.replace(codes[0], "", 1)):
        return None, "Ürün kodunu ve stok miktarını açıkça belirt."
    if codes:
        args = {"stock_code": codes[0]}
        if re.search(r"risk|sipariş|yeter|kritik|stok durumu|stok öner", q):
            if not qty:
                return None, "Satış verisinde mevcut stok yok. Örnek — 85123A stok 1000 risk nedir?"
            amount = int(qty[1] or qty[2])
            if amount < 0:
                return None, "Stok negatif olamaz."
            return RISK, dict(**args, current_stock=amount)
        if re.search(r"tahmin|talep|gelecek ay|önümüzdeki ay", q):
            return FORECAST, args
        if re.search(r"sat[ıi]|kaç adet satt", q):
            return SALES, args
    elif (re.search(r"\bsto[kğ]", q) and re.search(r"kritik|risk|düşük|tüken|bitmiş|biten|azal|asgari|eşik|altında|yetersiz", q)
          and not re.search(r"tahmin|gelecek|önümüzdeki|sat[ıi]|sipariş|kaç gün|\d", q)):
        return TOOL, {}
    return None, HELP


def valid_call(calls, expected=TOOL):
    return (expected in TOOLS and isinstance(calls, list) and len(calls) == 1
            and isinstance(calls[0], dict) and calls[0].get("name") == expected
            and calls[0].get("args") == {})


def no_tool(message):
    return dict(tool=None, data=[], answer=message)


def execute(tool, args, path):
    if not tool:
        return no_tool(args)
    if tool == TOOL:
        rows = check_stock_risk(path)
        lines = [f"{r['product_name']} ({r['product_id']}) — {r['current_stock']} adet, eşik {r['min_stock']}" for r in rows]
        answer = "Stok dosyası • " + ("\n".join(lines) or "Kritik ürün yok.")
    elif tool == SALES:
        rows = analyze_sales(**args)
        answer = "Ürün kodu bulunamadı."
        if rows:
            answer = f"Brüt satış • {rows[0]['period']} (iadeler hariç)\n" + "\n".join(
                f"{r['stock_code']} • {r['description']} — {r['quantity']} adet" for r in rows)
    else:
        if tool == BATCH:
            rows = get_retail_batch_report(**args)
        elif tool == RISK:
            rows = [evaluate_retail_stock_risk(**args)]
        else:
            rows = [forecast_retail_demand(**args)]
        lines = []
        for r in rows:
            code = r["stock_code"]
            if "error" in r:
                lines.append(f"{code} için tamamlanmış aylarda satış bulunamadı.")
                continue
            line = (f"{code} • {r['description']} — {r['forecast_month']} tahmini "
                    f"{r['forecast_next_month_qty']} adet ({r['window_used']} aylık ortalama).")
            if "risk_level" in r:
                level = {"High":"yüksek", "Medium":"orta", "Low":"düşük"}[r["risk_level"]]
                line += (f" Stok {r['current_stock']}, risk {level}, önerilen sipariş "
                         f"{r['recommended_order_qty']} adet (1 ay tedarik, %20 güvenlik payı).")
            lines.append(line)
        answer = "\n".join(lines)
    return dict(tool=tool, data=rows, answer=answer)


class State(TypedDict, total=False):
    question: str
    selected: str | None
    args: dict | str
    result: dict
    fallback: bool


def build_graph(path=STOCK, model=None):
    from langgraph.graph import StateGraph, START, END
    from httpx import TransportError
    from ollama import ResponseError
    if model is None:
        from langchain_ollama import ChatOllama
        model = ChatOllama(model=os.getenv("SMARTOPS_MODEL", "qwen2.5:7b"),
                           base_url="http://127.0.0.1:11434", temperature=0, client_kwargs={"trust_env": False})
    router = model.bind_tools([{"type": "function", "function": {
        "name": name, "description": desc,
        "parameters": {"type": "object", "properties": {}, "required": []}}}
        for name, desc in TOOLS.items()])
    prompt = (ROOT / "prompt.txt").read_text(encoding="utf-8")

    def decide(state):
        tool, args = parse_request(state["question"])
        if tool:
            try:
                msg = router.invoke([("system", prompt), ("human", state["question"])])
            except (ConnectionError, TransportError, ResponseError):
                return {"selected": tool, "args": args, "fallback": True}
            if not valid_call(msg.tool_calls, tool):
                return {"selected": None, "args": "Modelin araç seçimi doğrulanamadı. Soruyu yeniden ifade et."}
        return {"selected": tool, "args": args}

    def run_tool(state):
        result = execute(state["selected"], state["args"], path)
        if state.get("fallback"):
            result["answer"] = "Ollama yanıt vermedi. Kurallı mod kullanıldı.\n" + result["answer"]
        return {"result": result}

    graph = StateGraph(State)
    graph.add_node("decide", decide)
    graph.add_edge(START, "decide")
    nodes = [*TOOLS, "unsupported"]
    for name in nodes:
        graph.add_node(name, run_tool)
        graph.add_edge(name, END)
    graph.add_conditional_edges("decide", lambda state: state["selected"] or "unsupported", nodes)
    return graph.compile()


def chat(question, path=STOCK, *, demo=False):
    if demo:
        return execute(*parse_request(question), path)
    return build_graph(path).invoke({"question": question})["result"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("question", nargs="?", default="Hangi ürünlerin stoğu kritik?")
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--csv", default=STOCK)
    args = parser.parse_args()
    try:
        result = chat(args.question, args.csv, demo=args.demo)
    except ImportError as exc:
        parser.exit(1, f"{exc} — requirements.txt paketlerini kur veya --demo kullan.\n")
    except (ValueError, OSError, csv.Error) as exc:
        parser.exit(1, f"Hata — {exc}\n")
    except Exception as exc:
        parser.exit(1, f"Agent çalışmadı. Ollama ve modeli kontrol et. {exc}\n")
    print("Kurallı demo" if args.demo else "LangGraph + Ollama")
    print("Araç:", result["tool"] or "yok")
    print(result["answer"])
