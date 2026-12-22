import csv
import logging
from pathlib import Path
from uuid import uuid4, UUID

from fastapi import FastAPI, HTTPException, File, UploadFile
from pydantic import BaseModel, Field

from agent import chat, check_stock_risk, STOCK

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parent.parent
STOCK_FILE = STOCK
SUPPLIERS_FILE = ROOT / "data" / "suppliers.csv"
UPLOAD_DIR = ROOT / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)

MAX_FILE_SIZE = 5 * 1024 * 1024

app = FastAPI(
    title="SmartOps AI API",
    description="AI-powered inventory and operations management",
    version="0.1.0"
)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    demo: bool = False
    dataset_id: str | None = None

def resolve_dataset(dataset_id: str | None = None):

    if dataset_id is None:
        return STOCK_FILE

    try:
        validated_id = UUID(dataset_id).hex

    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="Geçersiz dataset ID."
        )

    file_path = UPLOAD_DIR / f"{validated_id}.csv"

    if not file_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="Veri seti bulunamadı."
        )

    return file_path

@app.get("/")
def root():
    return {
        "application": "SmartOps AI",
        "version": "0.1.0",
        "status": "running"
    }


@app.get("/health")
def health():
    return {
        "status": "healthy",
        "stock_file_exists": STOCK_FILE.is_file()
    }


@app.get("/api/products")
def get_products():
    try:
        with STOCK_FILE.open(
            encoding="utf-8-sig",
            newline=""
        ) as file:
            products = list(csv.DictReader(file))

        return {
            "count": len(products),
            "data": products
        }

    except OSError:
        raise HTTPException(
            status_code=404,
            detail="Stok dosyası okunamadı."
        )


@app.get("/api/stock/risk")
def get_stock_risk():
    try:
        risks = check_stock_risk(STOCK_FILE)

        return {
            "count": len(risks),
            "data": risks
        }

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc)
        )

    except OSError:
        raise HTTPException(
            status_code=404,
            detail="Stok dosyası okunamadı."
        )



@app.get("/api/suppliers")
def get_suppliers():
    """Proje veri setinin tedarikçileri: ürün sayısı, kritik ürün, tedarik süresi ve teslim performansı."""
    try:
        with SUPPLIERS_FILE.open(encoding="utf-8-sig", newline="") as file:
            rows = list(csv.DictReader(file))
        critical = {r["product_id"] for r in check_stock_risk(STOCK_FILE)}
    except (OSError, ValueError, csv.Error):
        raise HTTPException(
            status_code=404,
            detail="Tedarikçi dosyası okunamadı."
        )

    groups = {}
    for row in rows:
        group = groups.setdefault(row["supplier_id"], {
            "supplier_name": row["supplier_name"], "skus": [], "lead": [], "perf": [], "past_due": 0
        })
        group["skus"].append(row["sku"])
        group["lead"].append(float(row["lead_time"]))
        if row["perf_6_month_avg"]:  # boş: performans geçmişi yok
            group["perf"].append(float(row["perf_6_month_avg"]))
        group["past_due"] += int(row["pieces_past_due"])

    data = [
        {
            "supplier_id": supplier_id,
            "supplier_name": group["supplier_name"],
            "product_count": len(group["skus"]),
            "critical_products": sum(sku in critical for sku in group["skus"]),
            "avg_lead_time_weeks": round(sum(group["lead"]) / len(group["lead"]), 1),
            "on_time_rate": round(100 * sum(group["perf"]) / len(group["perf"]), 1) if group["perf"] else None,
            "pieces_past_due": group["past_due"],
        }
        for supplier_id, group in sorted(groups.items())
    ]
    return {
        "count": len(data),
        "data": data
    }


@app.post("/api/chat")
def agent_chat(request: ChatRequest):

    file_path = resolve_dataset(request.dataset_id)

    try:
        return chat(
            question=request.message,
            path=file_path,
            demo=request.demo
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc)
        )

    except Exception:
        logger.exception("Agent execution failed")

        raise HTTPException(
            status_code=500,
            detail="Agent çalıştırılamadı."
        )

 
@app.post("/api/upload")
async def upload_stock(file: UploadFile = File(...)):

    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(
            status_code=400,
            detail="Yalnızca CSV dosyaları yüklenebilir."
        )

    content = await file.read(MAX_FILE_SIZE + 1)

    if not content:
        raise HTTPException(
            status_code=400,
            detail="Dosya boş olamaz."
        )

    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=413,
            detail="Dosya boyutu 5 MB'ı geçemez."
        )

    dataset_id = uuid4().hex
    file_path = UPLOAD_DIR / f"{dataset_id}.csv"

    try:
        file_path.write_bytes(content)

        risks = check_stock_risk(file_path)

        with file_path.open(
            encoding="utf-8-sig",
            newline=""
        ) as csv_file:
            products = list(csv.DictReader(csv_file))

    except (ValueError, csv.Error) as exc:
        file_path.unlink(missing_ok=True)

        raise HTTPException(
            status_code=400,
            detail=f"Geçersiz CSV dosyası: {exc}"
        )

    except OSError:
        file_path.unlink(missing_ok=True)

        raise HTTPException(
            status_code=500,
            detail="Dosya işlenemedi."
        )

    return {
        "status": "success",
        "message": "CSV dosyası başarıyla yüklendi.",
        "dataset_id": dataset_id,
        "filename": file.filename,
        "product_count": len(products),
        "critical_stock_count": len(risks)
    }

@app.get("/api/analytics/summary")
def analytics_summary(dataset_id: str | None = None):

    file_path = resolve_dataset(dataset_id)

    try:
        risks = check_stock_risk(file_path)

        with file_path.open(
            encoding="utf-8-sig",
            newline=""
        ) as file:
            products = list(csv.DictReader(file))

        total_products = len(products)

        total_stock = sum(
            int(p["current_stock"]) for p in products
        )

        critical_products = len(risks)

        out_of_stock = sum(
            int(p["current_stock"]) == 0
            for p in products
        )

        normal_products = total_products - critical_products

        risk_percentage = round(
            critical_products / total_products * 100, 2
        ) if total_products else 0

        return {
            "dataset_id": dataset_id,
            "total_products": total_products,
            "total_stock": total_stock,
            "critical_products": critical_products,
            "normal_products": normal_products,
            "out_of_stock": out_of_stock,
            "risk_percentage": risk_percentage,
            "critical_details": risks
        }

    except (ValueError, KeyError, csv.Error) as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc)
        )

    except OSError:
        raise HTTPException(
            status_code=404,
            detail="Stok dosyası okunamadı."
        )


@app.get("/api/analytics/forecast")
def inventory_forecast(dataset_id: str | None = None, lang: str = "tr"):
    """Deterministic report for the active dataset, independent of chat availability."""
    return agent_chat(ChatRequest(message="Inventory forecast" if lang == "en" else "Envanter tahmini",dataset_id=dataset_id,demo=True))
