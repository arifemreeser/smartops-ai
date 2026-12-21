import argparse
from functools import lru_cache
import pandas as pd
import csv
import os
import re
from pathlib import Path
from typing import TypedDict

from agents.data_agent import SAMPLE as STOCK, check_stock_risk, collect
from agents.forecast_agent import predict
from agents.advisor_agent import advise, report

from analytics_tools import (
    build_monthly_sales,
    clean_retail_data,
    evaluate_stock_risk,
    forecast_demand,
    get_batch_stock_report,
)

TOOL = "check_stock_risk"
ROOT = Path(__file__).resolve().parent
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
    df["InvoiceDate"] = pd.to_datetime(
        df["InvoiceDate"], format="mixed", errors="coerce"
    )
    df = df.dropna(subset=["StockCode", "InvoiceDate"])
    df = df[(df.StockCode != "") & (df.Quantity > 0) & (df.UnitPrice > 0)]
    if df.empty:
        raise ValueError("Geçerli satış kaydı bulunamadı.")
    df = df.sort_values("InvoiceDate", kind="stable")
    totals = (
        df.groupby("StockCode")
        .agg(quantity=("Quantity", "sum"), description=("Description", "last"))
        .sort_values("quantity", ascending=False, kind="stable")
    )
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
    subset = (
        totals.loc[totals.index == stock_code] if stock_code else totals.head(limit)
    )
    return [
        dict(
            stock_code=str(code),
            description=row.description,
            quantity=int(row.quantity),
            period=period,
        )
        for code, row in subset.iterrows()
    ]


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
OUT = "stockout_30d"
ORDER = "recommend_orders"
REPORT = "inventory_forecast"
TOOLS = {
    OUT: "Önümüzdeki 30 günde stoğu tükenebilecek ürünler",
    ORDER: "Hangi ürünler için yeniden sipariş önerilir?",
    REPORT: "Envanterin tamamı için talep tahmini ve stok raporu",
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
    if re.search(
        r"\bsil|değiştir|güncelle|sipariş (ver(?!meliyim|meliyiz)|oluştur)|satın al|\bekle|azalt|arttır|iptal",
        q,
    ):
        return None, "Yalnızca analiz yapabilirim. Kayıtları değiştiremem."
    if not re.search(CODE, question) and not re.search(
        r"ciro|fiyat|geçen|satış|gelir|%", q
    ):
        numbers = re.findall(r"\d+", q)
        if (
            numbers == ["30"]
            and re.search(r"30\s*gün", q)
            and re.search("tüken|bite|yete|risk", q)
            and "sto" in q
        ):
            return OUT, {}
        if not numbers and re.search(
            r"yeniden sipariş|sipariş (öner|vermel)|hangi ürün.*sipariş", q
        ):
            return ORDER, {}
        if not numbers and re.search(r"envanter tahmini|tüm ürünler.*talep tahmin", q):
            return REPORT, {}
    if re.search(
        r"ciro|gelir|fiyat|son \d+|geçen|bu ay|bugün|\b20\d\d yılında|\d+\s*(?:ay|gün|hafta)|%|\d\.\d",
        q,
    ):
        return None, "Özel dönem, oran veya fiyat sorgusu desteklenmiyor."
    if re.search(r"\d{13,}", q):
        return None, "Sayı çok büyük."
    if "toplu" in q or re.search(CODE + r"\s*:", question):
        pairs = []
        for part in question.split(","):
            match = re.fullmatch(
                r"(?:toplu(?: stok)?(?: risk)?(?: rapor[u]?)?\s*:?\s*)?("
                + CODE
                + r")\s*:\s*(\d+)\s*[?]?",
                part.strip(),
                re.I,
            )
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
        if len(nums) > 1 or (nums and not 1 <= int(nums[0]) <= 50):
            return None, "1–50 arasında bir liste uzunluğu gir."
        return SALES, {"limit": int(nums[0]) if nums else 5}
    # Mask quantities before looking for a product code.
    qty = re.search(r"(?:sto[kğ]\w*\s*[:=]?\s*(-?\d+)\b|(-?\d+)\s*adet\b)", q)
    if qty and len(re.findall(r"\d+", q)) == 1:
        qty = None
    masked = question
    if qty:
        masked = question[: qty.start()] + " " + question[qty.end() :]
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
                return (
                    None,
                    "Satış verisinde mevcut stok yok. Örnek — 85123A stok 1000 risk nedir?",
                )
            amount = int(qty[1] or qty[2])
            if amount < 0:
                return None, "Stok negatif olamaz."
            return RISK, dict(**args, current_stock=amount)
        if re.search(r"tahmin|talep|gelecek ay|önümüzdeki ay", q):
            return FORECAST, args
        if re.search(r"sat[ıi]|kaç adet satt", q):
            return SALES, args
    elif (
        re.search(r"\bsto[kğ]", q)
        and re.search(
            r"kritik|risk|düşük|tüken|bitmiş|biten|azal|asgari|eşik|altında|yetersiz", q
        )
        and not re.search(r"tahmin|gelecek|önümüzdeki|sat[ıi]|sipariş|kaç gün|\d", q)
    ):
        return TOOL, {}
    return None, HELP


def valid_call(calls, expected=TOOL):
    return (
        expected in TOOLS
        and isinstance(calls, list)
        and len(calls) == 1
        and isinstance(calls[0], dict)
        and calls[0].get("name") == expected
        and calls[0].get("args") == {}
    )


def no_tool(message):
    return dict(tool=None, data=[], answer=message)


class State(TypedDict, total=False):
    question: str
    selected: str | None
    args: dict | str
    trace: list
    rows: list
    items: list
    sample: bool
    fallback: bool
    result: dict


def finish(state):
    tool = state["selected"]
    if not tool:
        return {"result": no_tool(state["args"])}
    rows = state["rows"]
    if tool == TOOL:
        answer = (
            "\n".join(
                f"{r['product_name']} ({r['product_id']}) — {r['current_stock']} adet, eşik {r['min_stock']}"
                for r in rows
            )
            or "Kritik ürün yok."
        )
    elif tool == SALES:
        answer = "Ürün kodu bulunamadı."
        if rows:
            answer = f"Brüt satış • {rows[0]['period']} (iadeler hariç)\n" + "\n".join(
                f"{r['stock_code']} • {r['description']} — {r['quantity']} adet"
                for r in rows
            )
    elif tool == FORECAST:
        r = rows[0]
        answer = r.get("error") or (
            f"{r['stock_code']} • {r['description']} — {r['forecast_month']} tahmini "
            f"{r['forecast_next_month_qty']} adet ({r['window_used']} aylık ortalama)."
        )
    else:
        filtered, answer = report(tool, rows)
        if tool in (OUT, ORDER, REPORT):
            rows = filtered
    if state.get("sample"):
        answer = "Örnek stok miktarları • " + answer
    if state.get("fallback"):
        answer = "Ollama yanıt vermedi. Kurallı mod kullanıldı.\n" + answer
    return {"result": dict(tool=tool, data=rows, answer=answer, agents=state["trace"])}


def build_graph(path=STOCK, model=None, *, demo=False, prompt_path=ROOT / "prompt.txt"):
    from langgraph.graph import StateGraph, START, END
    from httpx import TransportError
    from ollama import ResponseError

    if not demo:
        if model is None:
            if os.getenv("SMARTOPS_GGUF"):
                from agents.local_model import LocalQwen

                model = LocalQwen(os.environ["SMARTOPS_GGUF"])
            else:
                from langchain_ollama import ChatOllama

                model = ChatOllama(
                    model=os.getenv("SMARTOPS_MODEL", "qwen2.5:7b"),
                    base_url="http://127.0.0.1:11434",
                    temperature=0,
                    client_kwargs={"trust_env": False, "timeout": 90},
                )
        router = model.bind_tools(
            [
                {
                    "type": "function",
                    "function": {
                        "name": name,
                        "description": desc,
                        "parameters": {
                            "type": "object",
                            "properties": {},
                            "required": [],
                        },
                    },
                }
                for name, desc in TOOLS.items()
            ]
        )
        prompt = Path(prompt_path).read_text(encoding="utf-8")

    def decide(state):
        tool, args = parse_request(state["question"])
        if tool and not demo:
            try:
                msg = router.invoke([("system", prompt), ("human", state["question"])])
            except (ConnectionError, TransportError, ResponseError):
                return {"selected": tool, "args": args, "fallback": True}
            if not valid_call(msg.tool_calls, tool):
                return {
                    "selected": None,
                    "args": "Modelin araç seçimi doğrulanamadı. Soruyu yeniden ifade et.",
                }
        return {"selected": tool, "args": args}

    g = StateGraph(State)
    g.add_node("Router", decide)
    g.add_node("Data", lambda s: collect(s, path, analyze_sales))
    g.add_node("Forecast", lambda s: predict(s, load_retail_monthly_sales()))
    g.add_node("Advisor", advise)
    g.add_node("Answer", finish)
    g.add_edge(START, "Router")
    g.add_conditional_edges(
        "Router", lambda s: "Data" if s["selected"] else "Answer", ["Data", "Answer"]
    )
    g.add_conditional_edges(
        "Data",
        lambda s: "Answer" if s["selected"] in (TOOL, SALES) else "Forecast",
        ["Answer", "Forecast"],
    )
    g.add_conditional_edges(
        "Forecast",
        lambda s: "Answer" if s["selected"] == FORECAST else "Advisor",
        ["Answer", "Advisor"],
    )
    g.add_edge("Advisor", "Answer")
    g.add_edge("Answer", END)
    return g.compile()


def chat(question, path=STOCK, *, demo=False):
    return build_graph(path, demo=demo).invoke({"question": question})["result"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("question", nargs="?", default="Hangi ürünlerin stoğu kritik?")
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--csv", default=STOCK)
    args = parser.parse_args()
    try:
        result = chat(args.question, args.csv, demo=args.demo)
    except ImportError as exc:
        parser.exit(
            1, f"{exc} — requirements.txt paketlerini kur veya --demo kullan.\n"
        )
    except (ValueError, OSError, csv.Error) as exc:
        parser.exit(1, f"Hata — {exc}\n")
    except Exception as exc:
        parser.exit(1, f"Agent çalışmadı. Ollama ve modeli kontrol et. {exc}\n")
    print(
        "Kurallı demo"
        if args.demo
        else (
            "LangGraph + Qwen CPU"
            if os.getenv("SMARTOPS_GGUF")
            else "LangGraph + Ollama"
        )
    )
    print("Araç:", result["tool"] or "yok")
    print(result["answer"])
