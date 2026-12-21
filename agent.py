import argparse
import csv
import os
import re
from pathlib import Path
from typing import TypedDict

ROOT = Path(__file__).resolve().parent
STOCK = ROOT / "stock.csv"
TOOL = "check_stock_risk"


def check_stock_risk(path=STOCK):
    """Sevinç'in fonksiyonuyla değiştirilebilecek örnek hesaplama."""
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


def stock_request(question):
    """Limit tool use to current stock alerts, even if the model over-calls."""
    q = question.casefold().replace("̇", "")
    if re.search(r"tahmin|gelecek|önümüzdeki|\bsat[ıi]|sipariş|kaç gün|değiştir|\bsil|\bp\d+", q):
        return False
    return bool(re.search(r"\bsto[kğ]", q) and re.search("kritik|risk|düşük|tükenmiş|tükenen|bitmiş|biten|azal|asgari|eşik|altında|yetersiz", q))


class State(TypedDict, total=False):
    question: str
    selected: bool
    result: dict


def valid_call(calls):
    return (len(calls) == 1 and calls[0].get("name") == TOOL
            and calls[0].get("args") == {})


def execute(selected, path):
    if not selected:
        return dict(tool=None, data=[], answer="Şu an yalnızca kritik stok listesini sorgulayabilirim.")
    rows = check_stock_risk(path)
    lines = [f"{r['product_name']} ({r['product_id']}) — {r['current_stock']} adet, eşik {r['min_stock']}" for r in rows]
    return dict(tool=TOOL, data=rows, answer="\n".join(lines) or "Kritik ürün yok.")


def build_graph(path=STOCK, model=None):
    from langgraph.graph import StateGraph, START, END
    if model is None:
        from langchain_ollama import ChatOllama
        model = ChatOllama(model=os.getenv("SMARTOPS_MODEL", "qwen2.5:7b"),
                           base_url="http://127.0.0.1:11434", temperature=0)
    schema = {"type": "function", "function": {
        "name": TOOL, "description": "Mevcut kritik stok listesini getirir.",
        "parameters": {"type": "object", "properties": {}, "required": []}}}
    router = model.bind_tools([schema])
    prompt = (ROOT / "prompt.txt").read_text(encoding="utf-8")

    def decide(state):
        if not stock_request(state["question"]):
            return {"selected": False}
        msg = router.invoke([("system", prompt), ("human", state["question"])])
        return {"selected": valid_call(msg.tool_calls)}

    graph = StateGraph(State)
    graph.add_node("decide", decide)
    graph.add_node(TOOL, lambda state: {"result": execute(True, path)})
    graph.add_node("unsupported", lambda state: {"result": execute(False, path)})
    graph.add_edge(START, "decide")
    graph.add_conditional_edges("decide", lambda state: TOOL if state["selected"] else "unsupported",
                                {TOOL: TOOL, "unsupported": "unsupported"})
    graph.add_edge(TOOL, END)
    graph.add_edge("unsupported", END)
    return graph.compile()


def chat(question, path=STOCK, *, demo=False):
    if not isinstance(question, str) or not question.strip():
        raise ValueError("Soru boş olamaz.")
    if demo:
        return execute(stock_request(question), path)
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

from analytics_tools import (
    build_monthly_sales,
    clean_retail_data,
    evaluate_stock_risk,
    forecast_demand,
    get_batch_stock_report,
)

CLEANED_RETAIL = ROOT / "Online_Retail_Cleaned.csv"
RAW_RETAIL = ROOT / "Online_Retail.csv"
_MONTHLY_SALES_CACHE = None


def load_retail_monthly_sales(cleaned_path=CLEANED_RETAIL, raw_path=RAW_RETAIL):
    """Load cleaned retail data if present, otherwise clean raw CSV and build monthly sales."""
    global _MONTHLY_SALES_CACHE
    if _MONTHLY_SALES_CACHE is not None:
        return _MONTHLY_SALES_CACHE

    cleaned_file = Path(cleaned_path)
    if cleaned_file.exists():
        import pandas as pd
        clean_df = pd.read_csv(cleaned_file)
    else:
        clean_df = clean_retail_data(str(raw_path), str(cleaned_file))

    _MONTHLY_SALES_CACHE = build_monthly_sales(clean_df)
    return _MONTHLY_SALES_CACHE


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
