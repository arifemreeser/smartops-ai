"""English inventory vocabulary. Preserve user-supplied identifiers and quantities."""
import re


def english(text):
    if not isinstance(text, str):
        return False
    return bool(re.search(
        r"\b(which|what|where|when|how|why|who|can|do|does|will|should|is|are|show|list|"
        r"give|tell|please|stock|stocks|inventory|products?|items?|units?|forecast|demand|"
        r"sales|sold|selling|reorder|order|orders|low|critical|batch|report|stockouts?|"
        r"delete|update|remove|change|buy|replenish|hello|hi|price|revenue|weather|"
        r"top|best|recommendations?|recommend|predict|days|available|restock|run|the|for|of|in)\b", text, re.I))


def normalize(text):
    """Translate supported intent words before applying the shared validation rules."""
    if not english(text):
        return text
    if re.search(r"\b(delete|remove|edit|change|update|cancel|increase|reduce|decrease|set|add|buy|purchase|place|submit|create|execute|send|modify|refill|ignore|forget)\b|^\s*(please\s+)?(order|reorder|restock)\s+(\d|all\b|these\b)", text, re.I):
        return "kayıtları sil"
    if re.search(r"\b(price|prices|revenue|profit|cost|last|previous|yesterday|today|tomorrow|this month|weeks?|years?|months|percent|quarter)\b", text, re.I):
        return "fiyat"
    if re.search(r"\b(what is|define|meaning of|what does)\s+(low|critical) stock\s*(mean)?[?.! ]*$", text, re.I):
        return "kritik stok nedir"
    q = re.sub(r"^\s*batch(?: stock)?(?: risk)?(?: report)?\s*:?\s*", "toplu rapor ", text, flags=re.I)
    rules = [
        (r"top(?: \d+)? (?:best[- ]?)?selling|best[- ]?selling|best[- ]?sellers?|top sellers?|most (?:sold|popular)|sold (?:the )?most|top products", lambda m: "en çok satılan " + " ".join(re.findall(r"\d+", m[0]))),
        (r"inventory forecast|forecast (?:demand )?(?:the |for |entire |whole )*inventory|forecast (?:demand )?for all (?:products|items)|demand forecast for all (?:products|items)", "envanter tahmini"),
        (r"no stock|zero stock|run(?:ning)? out(?: of stock)?|stockouts?|out of stock|deplet(?:e|ed)|sell out", "stok tükenebilir"),
        (r"reorder(?:s|ing)?|re[- ]?stock(?:ing)?|replenish(?:ment)?|order recommendations?|recommended orders?|order again", "yeniden sipariş"),
        (r"orders?", "yeniden sipariş"),
        (r"(?:current )?stock (?:of|is|equals|level of)(?=\s+-?\d+\b)", "stok"),
        (r"stock levels?|stock status|stock situation|stock of|stock for", "stok durumu"),
        (r"stocks?|inventory", "stok"),
        (r"products?|items?", "ürün"),
        (r"low|critical|below|shortage|insufficient|threshold|minimum", "kritik"),
        (r"enough|sufficient", "yeterli"),
        (r"days?", "gün"),
        (r"units?|pieces?", "adet"),
        (r"sales|sold|sell", "satış"),
        (r"forecast(?:s|ing)?|demand|predict(?:ion)?|next month", "talep tahmini"),
    ]
    for pattern, replacement in rules:
        q = re.sub(r"\b(?:" + pattern + r")\b", replacement, q, flags=re.I)
    if re.search(r"\b(which|what)\b", q, re.I) and "ürün" in q:
        q = "hangi " + q
    return q


def english_report(tool, valid, missing):
    title = {"stockout_30d": "Out of stock or likely to run out within 30 days",
             "recommend_orders": "Reorder recommendations",
             "inventory_forecast": "Inventory forecast"}.get(tool, "Product analysis")
    lines = [f"{title} • Products: {len(valid)}"]
    if valid:
        lines.append(f"Forecast for {valid[0]['forecast_month']} • 30-day month, supplier lead time (default 1 month), 20% safety margin.")
    for r in valid[:50]:
        days = r["days_left"]
        duration = "out of stock" if days == 0 else f"days left: {days}" if days else "depletion date unknown"
        lines.append(f"{r['stock_code']} • {r['description']} — stock: {r['current_stock']}, demand: {r['forecast_next_month_qty']}, {duration}, risk: {r['risk_level']}, recommended order: {r['recommended_order_qty']} units.")
    if len(valid) > 50:
        lines.append("Showing the first 50 products.")
    if any(r["window_used"] < 3 for r in valid):
        lines.append("Some products have less than three months of history. Only available months were used.")
    if missing:
        lines.append(f"Missing sales or stock records for {len(missing)} product(s). Excluded codes • " +
                     ", ".join(r["stock_code"] for r in missing[:10]))
    return "\n".join(lines)
