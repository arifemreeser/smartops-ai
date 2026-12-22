"""Single-origin frontend for SmartOps AI; run uvicorn frontend.web:app."""
import csv
from pathlib import Path

from fastapi import HTTPException
from fastapi.responses import HTMLResponse
from backend import main

app = main.app
HERE = Path(__file__).resolve().parent


@app.get("/smartops", include_in_schema=False)
def smartops_ui():
    html = (HERE / "inventory.html").read_text(encoding="utf-8")
    catalog = (HERE / "en.json").read_text(encoding="utf-8").replace("<", r"\u003c")
    return HTMLResponse(html.replace("/*translations*/{}", catalog))


@app.get("/ui/products", include_in_schema=False)
def ui_products(dataset_id: str | None = None):
    """Use the backend's existing validated dataset resolver, not client paths."""
    if not hasattr(main, "resolve_dataset"):
        raise HTTPException(501, "Backend needs its existing resolve_dataset function.")
    path = main.resolve_dataset(dataset_id)
    try:
        with Path(path).open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        return {"count": len(rows), "data": rows}
    except (OSError, UnicodeError, csv.Error):
        raise HTTPException(404, "Stok dosyası okunamadı.")
