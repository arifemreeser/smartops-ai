"""SmartOps veri setini Kaggle Product Backorder verisinden 4 ilişkisel CSV olarak üretir.

Kaynak: newdataset/Back_order_test.csv (Git'e girmez). Çıktılar data/ altında:
  products.csv   sku, product_name, category
  inventory.csv  sku, national_inv, min_bank, max_stock, in_transit_qty, forecast_3_month, went_on_backorder
  suppliers.csv  sku, supplier_id, supplier_name, lead_time, perf_6_month_avg, pieces_past_due, unit_cost
  sales.csv      sku, date, quantity_sold, unit_price  (ürün başına son 9 ay, ayda bir satır)
Ayrıca uygulamanın (agent, API, arayüz) okuduğu stok görünümü:
  agent_stock.csv  product_id, product_name, current_stock, min_stock  (inventory + products'tan)

Gerçek Kaggle değerlerine dokunulmaz; türetilen sütunlar data/DATA_DICTIONARY.md'de listelidir.
Aynı girdiyle her çalıştırmada aynı dosyalar üretilir (sabit seed, sku özetinden türetilen değerler).
Repo kök klasöründen:
    .venv/bin/python scripts/build_relational_dataset.py
"""
import argparse
import hashlib
import math
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "newdataset" / "Back_order_test.csv"
OUT = ROOT / "data"
SEED = 42
LAST_MONTH = pd.Period("2026-11", freq="M")  # satış geçmişinin son ayı; sabit, böylece çıktı değişmez
MONTHS = 9
PERF = ["perf_6_month_avg", "perf_12_month_avg"]
SALES_WINDOWS = [1, 3, 6, 9]

# Alt küme dağılımı: 65 kritik/riskli + 185 normal (10'u aşırı stoklu) = 250 ürün.
EDGE_ZERO, EDGE_NEGATIVE, BACKORDER, CRITICAL_TOTAL = 3, 3, 15, 65
OVERSTOCK, NORMAL_TOTAL = 10, 185
OVERSTOCK_FACTOR = 2  # seçimde: stok, 9 aylık talep tahmininin 2 katından fazlaysa aşırı stok

# Kategori → (ürün türleri, birim satış fiyatı aralığı TL). Adlar rakam içermez; rakam,
# agent'ın kural katmanında adet sanılırdı.
CATALOG = {
    "Elektronik": (["Kablosuz Mouse", "Bluetooth Kulaklık", "Şarj Kablosu", "Powerbank",
                    "Akıllı Priz", "Webcam", "Mekanik Klavye", "Hdmi Kablo"], (150, 1500)),
    "Ev & Mutfak": (["Çelik Termos", "Cam Saklama Kabı", "Döküm Tava", "Seramik Kupa",
                     "Kesme Tahtası", "Çaydanlık", "Bambu Tepsi", "Mutfak Terazisi"], (80, 900)),
    "Ofis & Kırtasiye": (["Spiralli Defter", "Jel Kalem Seti", "Masa Lambası", "Zımba Makinesi",
                          "Dosya Klasörü", "Yapışkan Not Kağıdı", "Bilek Desteği", "Etiket Rulosu"], (20, 300)),
    "Spor & Outdoor": (["Yoga Matı", "Direnç Bandı", "Matara", "Kamp Feneri",
                        "Dambıl Seti", "Atlama İpi", "Sırt Çantası", "Bisiklet Lambası"], (60, 800)),
    "Kişisel Bakım": (["Saç Kurutma Makinesi", "Diş Fırçası Başlığı", "El Kremi", "Tıraş Bıçağı",
                       "Nemlendirici Krem", "Şampuan", "Tarak Seti", "Makyaj Fırçası Seti"], (40, 600)),
    "Hırdavat": (["Matkap Ucu Seti", "Tornavida Seti", "Şerit Metre", "İş Eldiveni",
                  "Silikon Tabancası", "Su Terazisi", "Vida Kutusu", "Led Ampul"], (50, 700)),
    "Oyuncak & Hobi": (["Yapboz", "Ahşap Blok Seti", "Boyama Seti", "Peluş Ayı",
                        "Kumandalı Araba", "Kutu Oyunu", "Model Uçak Kiti", "Oyun Hamuru Seti"], (60, 700)),
    "Bahçe": (["Bahçe Hortumu", "Seramik Saksı", "Budama Makası", "Çim Tohumu",
               "Sulama Kabı", "Sıvı Gübre", "Bahçe Eldiveni", "Solar Bahçe Lambası"], (30, 500)),
}
VARIANTS = ["Siyah", "Beyaz", "Gri", "Lacivert", "Kırmızı", "Yeşil", "Mini", "Maxi",
            "Pro", "Plus", "Lite", "Classic"]

# Tedarikçiler performans bandına göre (perf_6_month_avg: zamanında teslim oranı). Adlar kurgusaldır.
SUPPLIERS = [
    ("yüksek", 0.90, [("SUP01", "Atlas Endüstriyel Tedarik"), ("SUP02", "Kuzey Lojistik"),
                      ("SUP03", "Ege Toptan Ticaret")]),
    ("orta", 0.70, [("SUP04", "Marmara Dağıtım"), ("SUP05", "Anka Ticaret"), ("SUP06", "Toros Tedarik")]),
    ("düşük", 0.0, [("SUP07", "Delta İthalat"), ("SUP08", "Pusula Ticaret")]),
]
NEW_SUPPLIER = ("SUP09", "Yeni Ufuk Tedarik")  # performans geçmişi olmayan (perf boş) ürünler


# ---------------------------------------------------------------- ham veri ve alt küme

def load_raw(path=RAW):
    """Ham dosyayı okur, sonundaki özet satırını ('(242075 rows)') atar, -99'u boş yapar."""
    df = pd.read_csv(path, dtype={"sku": str}, low_memory=False)
    df = df[df["sku"].str.fullmatch(r"\d+", na=False)].copy()
    for column in PERF:
        df[column] = df[column].mask(df[column] == -99)
    return df


def active_pool(df):
    """Anlamlı ve aktif ürünler: tedarik süresi bilinen, satışı ve talep tahmini olan, asgari stoğu tanımlı."""
    return df[df["lead_time"].notna() & (df["sales_9_month"] > 0)
              & (df["forecast_3_month"] > 0) & (df["min_bank"] > 0)].sort_values("sku")


def take(frame, n, exclude=()):
    frame = frame[~frame["sku"].isin(set(exclude))]
    return frame.sample(n=min(n, len(frame)), random_state=SEED)


def balanced_subset(pool):
    """65 kritik/riskli ve 185 normal ürün; sıfır/eksi stoklu uç örnekler ve aşırı stok dahil."""
    critical = (pool["went_on_backorder"] == "Yes") | (pool["national_inv"] <= pool["min_bank"])
    risky, normal = pool[critical], pool[~critical]
    picked = []
    for frame, n in [(risky[risky["national_inv"] == 0], EDGE_ZERO),
                     (risky[risky["national_inv"] < 0], EDGE_NEGATIVE),
                     (risky[risky["went_on_backorder"] == "Yes"], BACKORDER)]:
        picked.append(take(frame, n, pd.concat(picked)["sku"] if picked else ()))
    used = pd.concat(picked)["sku"]
    picked.append(take(risky[risky["national_inv"] > 0], CRITICAL_TOTAL - len(used), used))
    overstock = normal["national_inv"] > OVERSTOCK_FACTOR * normal["forecast_9_month"]
    picked.append(take(normal[overstock], OVERSTOCK))
    picked.append(take(normal[~overstock], NORMAL_TOTAL - OVERSTOCK))
    return pd.concat(picked).sort_values("sku").reset_index(drop=True)


# ---------------------------------------------------------------- türetilen değerler

def digest(sku, salt=""):
    """sku'dan sabit bir tam sayı; Python'un hash()'i her çalıştırmada değiştiği için kullanılmaz."""
    return int(hashlib.sha256(f"{salt}{sku}".encode()).hexdigest(), 16)


def products(subset):
    """Her sku'ya sabit bir kategori ve benzersiz, okunabilir ürün adı verir."""
    rows, seen = [], set()
    for sku in subset["sku"]:
        d = digest(sku)
        category = sorted(CATALOG)[d % len(CATALOG)]
        nouns = CATALOG[category][0]
        for step in range(len(nouns) * len(VARIANTS)):
            name = f"{nouns[(d // 7 + step) % len(nouns)]} {VARIANTS[(d // 101 + step) % len(VARIANTS)]}"
            if name not in seen:
                break
        else:
            raise ValueError(f"{sku} için benzersiz ad üretilemedi.")
        seen.add(name)
        rows.append(dict(sku=sku, product_name=name, category=category))
    return pd.DataFrame(rows)


def unit_price(sku, category):
    """Kategorinin fiyat aralığında, ...9,90 ile biten sabit bir satış fiyatı (TL)."""
    low, high = CATALOG[category][1]
    raw = low + (digest(sku, "price") % 1000) / 999 * (high - low)
    return round(max(low, math.ceil(raw / 10) * 10) - 0.10, 2)


def max_stock(row):
    """Asgari stok + 6 aylık talep tahmini, 10'un katına yukarı yuvarlanır; her zaman min_bank'tan büyük."""
    demand = max(row["forecast_6_month"], row["forecast_3_month"], 1)
    return int(math.ceil((row["min_bank"] + demand) / 10) * 10)


def supplier(sku, perf):
    if pd.isna(perf):
        return NEW_SUPPLIER
    band = next(options for _, floor, options in SUPPLIERS if perf >= floor)
    return band[digest(sku, "supplier") % len(band)]


def monthly_sales(row):
    """Kümülatif satışları (son 1/3/6/9 ay) aylara dağıtır; en yeni ay önce.

    Pencereler arasındaki fark aylara eşit bölünür, artan adet en yeni aylara gider. Bir fark
    negatifse (veri tutarsızlığı) 0'a çekilir; o durumda kümülatifler bir önceki pencereyle eşitlenir.
    """
    months, previous_total, previous_window = [], 0, 0
    for window in SALES_WINDOWS:
        total = max(int(row[f"sales_{window}_month"]), previous_total)
        block, n = total - previous_total, window - previous_window
        months += [block // n + (1 if i < block % n else 0) for i in range(n)]
        previous_total, previous_window = total, window
    return months


# ---------------------------------------------------------------- 4 tablo

def build_tables(subset):
    product = products(subset)
    category = dict(zip(product["sku"], product["category"]))
    price = {sku: unit_price(sku, category[sku]) for sku in subset["sku"]}

    inventory = subset[["sku", "national_inv", "min_bank", "in_transit_qty",
                        "forecast_3_month", "went_on_backorder"]].copy()
    inventory.insert(3, "max_stock", subset.apply(max_stock, axis=1))

    suppliers = subset[["sku", "lead_time", "perf_6_month_avg", "pieces_past_due"]].copy()
    chosen = [supplier(sku, perf) for sku, perf in zip(subset["sku"], subset["perf_6_month_avg"])]
    suppliers.insert(1, "supplier_id", [s[0] for s in chosen])
    suppliers.insert(2, "supplier_name", [s[1] for s in chosen])
    margin = [0.45 + (digest(sku, "margin") % 31) / 100 for sku in subset["sku"]]  # maliyet = fiyatın %45–75'i
    suppliers["unit_cost"] = [round(price[sku] * m, 2) for sku, m in zip(subset["sku"], margin)]

    dates = [(LAST_MONTH - i).to_timestamp().strftime("%Y-%m-%d") for i in range(MONTHS)]
    sales = [dict(sku=row["sku"], date=date, quantity_sold=qty, unit_price=price[row["sku"]])
             for _, row in subset.iterrows() for date, qty in zip(dates, monthly_sales(row))]
    sales = pd.DataFrame(sales).sort_values(["sku", "date"]).reset_index(drop=True)

    for table in (inventory, suppliers):
        for column in table.columns:
            if column not in ("sku", "supplier_id", "supplier_name", "went_on_backorder",
                              "perf_6_month_avg", "unit_cost"):
                table[column] = table[column].astype("Int64")  # 62.0 yerine 62; değer değişmez
    return dict(products=product, inventory=inventory.reset_index(drop=True),
                suppliers=suppliers.reset_index(drop=True), sales=sales)


def agent_stock(tables):
    """Agent'ın stok biçimi (agents/data_agent.py): product_id, product_name, current_stock, min_stock.

    Stok okuyucu eksi değeri reddettiği için eksi stok (bekleyen sipariş borcu) 0 yazılır;
    gerçek değer inventory.csv'de kalır. Asgari stok = min_bank.
    """
    inv = tables["inventory"].merge(tables["products"], on="sku", how="left", validate="one_to_one")
    return pd.DataFrame({
        "product_id": inv["sku"],
        "product_name": inv["product_name"],
        "current_stock": inv["national_inv"].clip(lower=0).astype("Int64"),
        "min_stock": inv["min_bank"].astype("Int64"),
    })


def summary(tables):
    inv = tables["inventory"]
    critical = inv["national_inv"] <= inv["min_bank"]
    risky = critical | (inv["went_on_backorder"] == "Yes")
    return {
        "ürün": len(inv), "kritik/riskli": int(risky.sum()),
        "  stok ≤ asgari (agent'ın kritik listesi)": int(critical.sum()),
        "  sıfır stok / eksi stok": f"{int((inv['national_inv'] == 0).sum())} / {int((inv['national_inv'] < 0).sum())}",
        "normal": int((~risky).sum()), "  stoğu max_stock'u aşan": int((inv["national_inv"] > inv["max_stock"]).sum()),
        "tedarikçi": tables["suppliers"]["supplier_id"].nunique(),
        "satış satırı": len(tables["sales"]),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="SmartOps ilişkisel veri setini üretir")
    parser.add_argument("--raw", default=RAW, help="Kaggle Back_order_test.csv yolu")
    parser.add_argument("--out", default=OUT, help="Çıktı klasörü")
    args = parser.parse_args(argv)
    raw = load_raw(args.raw)
    pool = active_pool(raw)
    tables = build_tables(balanced_subset(pool))
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    files = {**tables, "agent_stock": agent_stock(tables)}
    for name, table in files.items():
        table.to_csv(out / f"{name}.csv", index=False)
    print(f"Ham: {len(raw)} ürün • aktif havuz: {len(pool)} ürün")
    for label, value in summary(tables).items():
        print(f"{label:<44} {value}")
    print("Yazıldı:", ", ".join(str(out / f"{name}.csv") for name in files))
    return tables


if __name__ == "__main__":
    main()
