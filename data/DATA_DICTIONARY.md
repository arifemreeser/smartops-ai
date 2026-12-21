# SmartOps veri sözlüğü

Kaynak: Kaggle "Product Backorder" (`Back_order_test.csv`). Aktif ürünlerden sabit seed ile seçilmiş 250 ürün: 65 kritik/riskli, 185 normal (10'u bilinçli seçilmiş aşırı stoklu). Üretim: `.venv/bin/python scripts/build_relational_dataset.py`. Gerçek değerlere dokunulmadı; yalnızca `perf_6_month_avg` içindeki `-99` boş yapıldı (2 ürün).

| Dosya | Sütun | Kaynak | Açıklama |
|---|---|---|---|
| hepsi | `sku` | Gerçek | Ürün kodu, dört dosyayı bağlayan anahtar |
| products | `product_name`, `category` | Türetilmiş | sku'dan sabit seçilen kurgusal ad ve kategori (8 kategori) |
| inventory | `national_inv` | Gerçek | Mevcut stok; eksi değer bekleyen sipariş borcudur |
| inventory | `min_bank` | Gerçek | Asgari (önerilen minimum) stok |
| inventory | `in_transit_qty`, `forecast_3_month`, `went_on_backorder` | Gerçek | Yoldaki adet, 3 aylık talep tahmini, ürünün backorder'a düşüp düşmediği |
| inventory | `max_stock` | Türetilmiş | `min_bank + forecast_6_month`, 10'un katına yukarı yuvarlanır; her zaman `min_bank`'tan büyük |
| suppliers | `lead_time` | Gerçek | Tedarik süresi (hafta) |
| suppliers | `perf_6_month_avg`, `pieces_past_due` | Gerçek | Son 6 ay zamanında teslim oranı (boş: geçmiş yok), gecikmiş parça adedi |
| suppliers | `supplier_id`, `supplier_name` | Türetilmiş | Performans bandına göre 9 kurgusal tedarikçi: ≥0,90 SUP01–03, 0,70–0,90 SUP04–06, <0,70 SUP07–08, performans yok SUP09 |
| suppliers | `unit_cost` | Türetilmiş | Tedarik maliyeti (TL), satış fiyatının %45–75'i |
| sales | `quantity_sold` | Gerçekten türetilmiş | Gerçek `sales_1/3/6/9_month` toplamları son 9 aya (2026-03 – 2026-11) eşit bölündü; pencere toplamları gerçek değerlerle aynıdır |
| sales | `date` | Türetilmiş | Ayın ilk günü (YYYY-MM-01); ham veride tarih yoktur |
| sales | `unit_price` | Türetilmiş | Kategori fiyat aralığında sabit satış fiyatı (TL) |
| agent_stock | `product_id`, `product_name`, `current_stock`, `min_stock` | Görünüm | Uygulamanın (agent, API, arayüz) okuduğu stok dosyası: sku, ürün adı, `max(0, national_inv)`, `min_bank`. Eksi stok 0 yazılır, çünkü stok okuyucu eksi değeri kabul etmez |

Ham kaynak `newdataset/Back_order_test.csv` (17,5 MB) repodadır; script'i çalıştıran herkes aynı dosyaları üretir. `Back_order_train.csv` 122 MB olduğu için (GitHub sınırı 100 MB) repoya girmez ve kullanılmaz.
