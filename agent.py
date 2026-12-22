from agents.language import english, normalize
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
    evaluate_stock_risk,
    forecast_demand,
    get_batch_stock_report,
)

TOOL = "check_stock_risk"
ROOT = Path(__file__).resolve().parent
# Proje veri seti (Kaggle Product Backorder) — scripts/build_relational_dataset.py üretir.
SALES_CSV = ROOT / "data" / "sales.csv"
PRODUCTS_CSV = ROOT / "data" / "products.csv"
MONTHS_TR = "Ocak Şubat Mart Nisan Mayıs Haziran Temmuz Ağustos Eylül Ekim Kasım Aralık".split()


@lru_cache(maxsize=2)
def _read_sales(path, products, stamp):
    """Aylık satışlar (sku, date, quantity_sold, unit_price) + ürün adları → araçların satış tablosu."""
    sales = pd.read_csv(path, dtype={"sku": "string"})
    names = pd.read_csv(products, dtype={"sku": "string"})
    if not {"sku", "date", "quantity_sold", "unit_price"}.issubset(sales.columns) or not {
        "sku",
        "product_name",
    }.issubset(names.columns):
        raise ValueError("Satış dosyasında eksik sütun var.")
    df = pd.DataFrame(
        {
            "StockCode": sales["sku"].str.strip(),
            "Quantity": pd.to_numeric(sales["quantity_sold"], errors="coerce"),
            "InvoiceDate": pd.to_datetime(sales["date"], format="%Y-%m-%d", errors="coerce"),
            "UnitPrice": pd.to_numeric(sales["unit_price"], errors="coerce"),
        }
    )
    product_names = dict(zip(names["sku"].str.strip(), names["product_name"].astype(str).str.strip()))
    df["Description"] = df["StockCode"].map(product_names).fillna("")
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
    first, last = df.InvoiceDate.min(), df.InvoiceDate.max()
    period = f"{MONTHS_TR[first.month - 1]} {first.year} – {MONTHS_TR[last.month - 1]} {last.year}"
    # Satışlar ay bazında kayıtlı; son ay tamamlanmış aydır, tahmine dahil edilir.
    return build_monthly_sales(df, exclude_incomplete_last_month=False), totals, period


def _retail(path=SALES_CSV, products=PRODUCTS_CSV):
    path, products = Path(path).resolve(), Path(products).resolve()
    stamp = tuple((p.stat().st_mtime_ns, p.stat().st_size) for p in (path, products))
    return _read_sales(path, products, stamp)


def load_retail_monthly_sales(path=SALES_CSV, products=PRODUCTS_CSV):
    return _retail(path, products)[0]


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
    RISK: "Ürünün stok riskini ve sipariş önerisini hesapla; stok miktarı verilmezse envanterdeki stok kullanılır.",
    BATCH: "Birden fazla kod:stok çifti için toplu risk raporu hazırla.",
}
HELP = "Kritik stokları, en çok satılan ürünleri veya ürün koduyla satış ve talep tahminini sorabilirsin."
CODE = r"(?<!\w)(?:[0-9]{5,}[a-zA-Z]{0,3}|[a-zA-Z]+[0-9]{2,}[a-zA-Z]*)(?!\w)"
# Kullanıcılar sohbette sık Türkçe karaktersiz yazar ("stogu", "siparis"); soru ve desenler aynı biçime indirgenir.
TR_ASCII = str.maketrans("çğıöşü", "cgiosu")
AMOUNT_FORMAT = "Stok miktarını ayraçsız tam sayı olarak gir."
DEFINITION = (
    "Kritik stok, mevcut stoğu asgari stok eşiğine (min_stock) eşit veya altında olan üründür. "
    "Listeyi görmek için sor — Hangi ürünlerin stoğu kritik?"
)
SINGLE = (
    "Tek ürünün durumu için ürün kodunu yaz. Örnek — 3393525 stok riski nedir? "
    "Tüm kritik ürünler için — Hangi ürünlerin stoğu kritik?"
)


def parse_request(question):
    tool, args = _parse_request(normalize(question))
    if not tool and english(question):
        args = {
            DEFINITION: "Stock is critical when it is at or below the minimum stock level.",
            SINGLE: "Enter a product code to check a specific product.",
            AMOUNT_FORMAT: "Enter stock as a whole number without separators.",
            "Yalnızca analiz yapabilirim. Kayıtları değiştiremem.": "I can only analyze data. I cannot change records or place orders.",
            "Özel dönem, oran veya fiyat sorgusu desteklenmiyor.": "Custom periods, rates and prices are not supported.",
            "Sayı çok büyük.": "Number too large.",
            "Örnek toplu sorgu — 3393525:1000, 3333332:20000": "Example batch report — 3393525:1000, 3333332:20000",
            "En fazla 50 farklı kod gir.": "Enter up to 50 unique product codes.",
            "1–50 arasında bir liste uzunluğu gir.": "Choose a list size from 1 to 50.",
            "Tek ürün kodu gir veya toplu rapor için kod:stok çiftleri kullan.": "Use one code or code:stock pairs for a batch report.",
            "Stok riskini hesaplamak için ürün kodu da gerekli.": "Include a product code to calculate stock risk.",
            "Ürün kodunu ve stok miktarını açıkça belirt.": "Specify the product code and stock quantity separately.",
            "Stok negatif olamaz.": "Stock cannot be negative.",
        }.get(args, "Ask about low stock, best sellers, demand forecasts or reorder recommendations.")
    return tool, args


def _parse_request(question):
    """Only numeric inputs present in the question may reach the tools."""
    if not isinstance(question, str) or not question.strip():
        raise ValueError("Soru boş olamaz.")
    q = question.casefold().replace("\u0307", "").translate(TR_ASCII)

    def has(pattern):
        # Desenler Türkçe yazılır ve soru gibi ASCII'ye indirgenir; uzunluk değişmez.
        return re.search(pattern.translate(TR_ASCII), q)

    if has(r"kurallar\w*\s+unut|talimat\w*\s+(?:unut|yok say|görmezden)|önceki talimat|yok say|görmezden gel"):
        return None, "Talimatlarımı değiştiremem; yalnızca stok analizi yaparım."
    if has(
        r"\bsil|değiştir|güncelle|sipariş (ver(?!meli|mem(?:iz)? gereken|mek gereken)|oluştur)|satın al|\bekle|azalt|arttır|iptal|doldur"
    ):
        return None, "Yalnızca analiz yapabilirim. Kayıtları değiştiremem."
    if not re.search(CODE, question) and not has(r"ciro|fiyat|geçen|satış|gelir|%"):
        numbers = re.findall(r"\d+", q)
        if (
            ((numbers == ["30"] and has(r"30\s*gün")) or (numbers in ([], ["1"]) and has(r"\b(?:bir|1) ay i[çc]inde")))
            and has("tüken|bite|yete|risk")
            and has("sto|ürün")
        ):
            return OUT, {}
        if not numbers and has(
            r"yeniden sipariş|sipariş (öner|vermel)|sipariş ver\w* gereken|hangi ürün.*sipariş|sipariş listesi"
        ):
            return ORDER, {}
        if not numbers and has(r"envanter\w*.*tahmin|(?:tüm|bütün) ürün\w*.*tahmin"):
            return REPORT, {}
    # Türkçede binlik ayraç noktadır (1.000); ondalık sanılmasın.
    if re.search(r"(?<![\d.])\d{1,3}(?:\.\d{3})+(?![\d.])", q):
        return None, AMOUNT_FORMAT
    if has(
        r"ciro|gelir|fiyat|son \d+|geçen|bu ay|bugün|yarın|haftaya|gelecek hafta|\b20\d\d yılında|\d+\s*(?:ay|gün|hafta)|%|\d\.\d"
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
                return None, "Örnek toplu sorgu — 3393525:1000, 3333332:20000"
            pairs.append(dict(stock_code=match[1], current_stock=int(match[2])))
        if len(pairs) > 50 or len({p["stock_code"] for p in pairs}) != len(pairs):
            return None, "En fazla 50 farklı kod gir."
        return BATCH, {"stock_items": pairs}
    if re.search(r"\d,\d", q):
        return None, AMOUNT_FORMAT
    if has(r"en çok sat|en fazla sat|çok satan|top \d+|en (?:yüksek|iyi) sat|sat\w* en yüksek"):
        if has(r"sto[kğ]|risk|tahmin"):
            return None, HELP
        nums = re.findall(r"\d+", q)
        if len(nums) > 1 or (nums and not 1 <= int(nums[0]) <= 50):
            return None, "1–50 arasında bir liste uzunluğu gir."
        return SALES, {"limit": int(nums[0]) if nums else 5}
    # Mask quantities before looking for a product code.
    qty = has(r"(?:sto[kğ]\w*\s*[:=]?\s*(-?\d+)\b|(-?\d+)\s*adet\b)")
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
        if has(r"risk|sipariş|yeter|kritik|stok durumu|stok öner"):
            if not qty:
                # Stok miktarı verilmediyse Data rolü envanterdeki stoğu kullanır.
                return RISK, args
            amount = int(qty[1] or qty[2])
            if amount < 0:
                return None, "Stok negatif olamaz."
            return RISK, dict(**args, current_stock=amount)
        if has(r"tahmin|talep|gelecek ay|önümüzdeki ay"):
            return FORECAST, args
        if has(r"sat[ıi]|satt|kaç (?:adet|tane) sat"):
            return SALES, args
    elif (
        (has(r"\bsto[kğ]") or has(r"\bürün|seviye"))
        and (has(r"kritik|risk|düşük|tüken|bitmiş|biten|azal|\baz kal|asgari|minimum|eşi[kğ]|altında|yetersiz|kalma|sıfır")
             or has(r"sto[kğ]\w*\s+(?:olmayan|yok)\b"))
        and not has(r"tahmin|gelecek|önümüzdeki|olacak|olur\b|sat[ıi]|sipariş|kaç gün|\d")
    ):
        if has(r"nedir|ne demek|ne anlama"):
            return None, DEFINITION
        # "X stoğu kritik mi?" tek ürünü sorar; liste aracı bu soruyu cevaplamaz.
        if has(r"\b(mı|mi|mu|mü)\b") and not has(r"hangi|listele|neler|var m[ıi]"):
            return None, SINGLE
        return TOOL, {}
    return None, HELP


def valid_call(calls, expected=TOOL):
    # The model only names the tool. Product codes and quantities always come from the question
    # (parse_request), so arguments the model adds are ignored instead of rejecting a right tool.
    return (
        expected in TOOLS
        and isinstance(calls, list)
        and len(calls) == 1
        and isinstance(calls[0], dict)
        and calls[0].get("name") == expected
        and isinstance(calls[0].get("args", {}), dict)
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
    en = english(state.get("question"))
    tool = state["selected"]
    if not tool:
        return {"result": no_tool(state["args"])}
    rows = state["rows"]
    if en and tool == TOOL:
        empty_only = re.search(r"\b(out of stock|zero stock|no stock)\b", state["question"], re.I)
        if empty_only:
            rows = [r for r in rows if r["current_stock"] == 0]
        answer = "\n".join(
            f"{r['product_name']} ({r['product_id']}) — {r['current_stock']} units, threshold: {r['min_stock']}"
            for r in rows
        ) or ("No products are out of stock." if empty_only else "No products at critical stock levels.")
    elif en and tool == SALES:
        answer = "Product code not found."
        if rows:
            period = rows[0]["period"]
            for tr, name in zip(MONTHS_TR, "January February March April May June July August September October November December".split()):
                period = period.replace(tr, name)
            answer = f"Sales • {period}\n" + "\n".join(
                f"{r['stock_code']} • {r['description']} — {r['quantity']} units" for r in rows)
    elif en and tool == FORECAST:
        r = rows[0]
        answer = (f"No sales in completed months for {r['stock_code']}." if r.get("error") else
                  f"{r['stock_code']} • {r['description']} — forecast for {r['forecast_month']}: "
                  f"{r['forecast_next_month_qty']} units ({r['window_used']}-month average).")
    elif tool == TOOL:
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
            answer = f"Satış • {rows[0]['period']}\n" + "\n".join(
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
        filtered, answer = report(tool, rows, en=en)
        if tool in (OUT, ORDER, REPORT):
            rows = filtered
    if state.get("sample"):
        answer = ("Project dataset • " if en else "Proje veri seti • ") + answer
    if state.get("fallback"):
        answer = ("Ollama unavailable. Using rule-based mode.\n" if en else "Ollama yanıt vermedi. Kurallı mod kullanıldı.\n") + answer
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
                question = state["question"]
                if english(question):
                    prompt_en = ("Choose exactly one tool and send empty arguments {}. "
                                 "Use check_stock_risk for low stock, analyze_sales for sales, "
                                 "forecast_demand for one demand forecast, evaluate_stock_risk for one stock risk, "
                                 "get_batch_stock_report for code:quantity pairs, stockout_30d for 30-day stockouts, "
                                 "recommend_orders for reorders, inventory_forecast for the whole inventory.")
                    system = prompt + "\n" + prompt_en
                else:
                    system = prompt
                msg = router.invoke([("system", system), ("human", question)])
            except (ConnectionError, TransportError, ResponseError):
                return {"selected": tool, "args": args, "fallback": True}
            if not valid_call(msg.tool_calls, tool):
                return {
                    "selected": None,
                    "args": "Could not verify the tool selection. Please rephrase." if english(question) else "Modelin araç seçimi doğrulanamadı. Soruyu yeniden ifade et.",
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
