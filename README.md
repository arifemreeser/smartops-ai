# SmartOps AI

Satış geçmişini seçili envanterle karşılaştırır. Stok tükenme süresini ve yeniden sipariş miktarını tahmin eder. Sipariş oluşturmaz.

## Mac'te başlatma

Python 3.12 ve yerel Qwen 2.5 7B modeli bulunan Mac'te `./Dashboard.command` çalıştır. Streamlit adresi http://127.0.0.1:18501 ve aynı API'yi kullanan HTML paneli http://127.0.0.1:18743/smartops adresindedir. Terminali açık tut. Durdurmak için Ctrl+C kullan.

- Qwen dosyası Ollama'nın standart klasöründeyse başlatıcı llama.cpp ile CPU üzerinde okur. İlk kurulumda Python paketlerinin indirilmesi ve derleyici gerekebilir. Model ikinci kez indirilmez.
- Ollama sunucusu üzerinden çalışmak için önce servisi başlatıp `ollama pull qwen2.5:7b` çalıştır. Ardından `./Dashboard.command --ollama` kullan. Ollama yanıt vermezse kurallı moda geçiş yanıtta belirtilir.
- Terminal sohbeti için `./SmartOps.command --demo` veya ortam kurulduktan sonra `SMARTOPS_GGUF=auto .venv/bin/python sohbet.py` kullan. Demo modu dil modelini devre dışı bırakır.

## Ders demosu

AI Assistant bölümünde demo anahtarı kapalıyken şu soruları sor. Beklenen sonuçlar proje veri setine (data/, Mart–Kasım 2026 satışları) aittir.

| Soru | Araç | Beklenen sonuç |
| --- | --- | --- |
| Kritik stoklar hangileri? | check_stock_risk | 56 ürün, ilk sırada 3291636 (stok 0) |
| En çok satılan 5 ürün hangisi? | analyze_sales | İlk sırada 3393525, 18.928 adet |
| 3393525 talep tahmini nedir? | forecast_demand | Aralık 2026 için 2.075 adet |
| 3393525 stok 1000 risk nedir? | evaluate_stock_risk | Yüksek risk, 3.657 adet öneri |
| 3393525:1000, 3333332:20000 | get_batch_stock_report | Yüksek ve düşük risk |
| Önümüzdeki 30 günde hangi ürünlerin stokları tükenebilir? | stockout_30d | Tükenmiş ürünler dahil 57 ürün |
| Hangi ürünler için yeniden sipariş vermeliyim? | recommend_orders | 88 ürün |
| Envanter tahmini | inventory_forecast | 250 eşleşen ürün |

## Arayüz

Ekran görüntüleri HTML panelinden (`./start.sh` sonrası http://127.0.0.1:8000/smartops) proje veri setiyle alındı. AI Assistant görüntüleri demo modundadır. Panel Türkçe ve İngilizce kullanılabilir (üst çubuktaki TR/EN seçimi); Streamlit arayüzü aynı API'yi kullanır. Görüntüler [docs/screenshots/panel-en/](docs/screenshots/panel-en/) klasöründedir, rapor ve sunumda bunlar kullanılır.

| Ekran | Görüntü |
| --- | --- |
| Dashboard: 250 ürün, 56 kritik, 12 tükenen | [dashboard.png](docs/screenshots/panel-en/dashboard.png) |
| Dashboard, Türkçe | [dashboard-tr.png](docs/screenshots/panel-en/dashboard-tr.png) |
| AI Assistant: risk sorusu ve reddedilen sipariş isteği | [ai-assistant-risk-order.png](docs/screenshots/panel-en/ai-assistant-risk-order.png) |
| AI Assistant: en çok satılan 5 ürün | [ai-assistant-sales.png](docs/screenshots/panel-en/ai-assistant-sales.png) |
| Raporlar / Talep Tahmini: 250 ürün, ilk sırada 3382725 | [demand-forecast.png](docs/screenshots/panel-en/demand-forecast.png) |
| Siparişler: 88 sipariş önerisi | [orders.png](docs/screenshots/panel-en/orders.png) |
| Tedarikçiler: 9 tedarikçi | [suppliers.png](docs/screenshots/panel-en/suppliers.png) |
| Envanter: ürün listesi, arama ve CSV | [stock-analysis.png](docs/screenshots/panel-en/stock-analysis.png) |
| Veri Yönetimi: stok CSV yükleme | [data-management.png](docs/screenshots/panel-en/data-management.png) |

## LangGraph mimarisi

```mermaid
flowchart TD
    UI[Streamlit veya HTML] --> API[FastAPI]
    API --> R[Router]
    R -->|Geçerli sorgu| D[Data]
    R -->|Kapsam dışı| A[Answer]
    D -->|Satış veya eşik| A
    D -->|Ürün ve stok| F[Forecast]
    F -->|Talep| A
    F -->|Karar desteği| V[Advisor]
    V --> A
```

- Router, sorunun desteklenen bir işlem olup olmadığını ve sayısal girdileri Python ile denetler. Canlı modda Qwen de aracı seçer. İki seçim uyuşmazsa araç çalıştırılmaz. CPU seçeneği araç adını sınırlı çıktı sözlüğünden üretir. Ollama seçeneği bind_tools kullanır.
- Data rolü aktif envanteri doğrular ve stokları ürün kodlarıyla hazırlar. Satış listesi tüm satış arşivini kapsar. Forecast seçilen ürün kodlarının aylık geçmişini eşleştirir. Advisor stok ve tahminleri değerlendirir. Bunlar aynı grafiğin üç uzman Python adımıdır. Tek bir dil modeli kullanılır.
- API sözleşmesi için POST /api/chat çağrısına message, isteğe bağlı dataset_id ve demo gönderilir. Sonuç tool, answer, data ve çalıştırılan adımlar için agents alanlarını içerir. GET /api/analytics/forecast aynı hesapları model çağırmadan döndürür. GET /api/suppliers proje veri setinin tedarikçilerini özetler: ürün ve kritik ürün sayısı, ortalama tedarik süresi, son 6 ay zamanında teslim oranı, gecikmiş parça.

## Veri ve varsayımlar

- Proje veri seti, Kaggle Product Backorder verisinden seçilen 250 üründür (65 kritik/riskli, 185 normal). `scripts/build_relational_dataset.py`, newdataset/Back_order_test.csv dosyasından data/ altındaki products, inventory, suppliers ve sales tablolarını ve uygulamanın okuduğu agent_stock.csv dosyasını üretir. Sütunların hangisinin gerçek, hangisinin türetilmiş olduğu data/DATA_DICTIONARY.md dosyasındadır.
- agent_stock.csv'de stok = national_inv, eşik = min_bank. Eksi stok (bekleyen sipariş) 0 yazılır; gerçek değer inventory.csv'de kalır. Stok CSV yüklemesi UTF-8 biçiminde product_id, product_name, current_stock, min_stock sütunları gerektirir. Satış kaynağı sabittir (data/sales.csv). Eşleşmeyen ürünler raporda belirtilir.
- Satışlar ürün başına Mart–Kasım 2026 arasında aylıktır. Kaggle'ın 1, 3, 6 ve 9 aylık satış toplamları aylara bölündü; toplamlar korunur. Son üç ayın ortalaması yukarı yuvarlanır. İlk satıştan sonraki satışsız aylar sıfırdır.
- 3393525 için Eylül, Ekim ve Kasım adetleri 2226, 2227 ve 1770. Aylık tahmin 2075. Tükenme süresi 30 × stok / tahmin değerinin yukarı yuvarlanmasıyla stok 1000 için 15 gün olur. Ürünün tedarikçisi 8 haftada teslim eder: 8 × 7 / 30 = 1,87 ay. Sipariş önerisi 2075 × 1,87 × 1,20 yukarı yuvarlandıktan sonra stok çıkarılarak 3657 bulunur.
- Tedarik süresi ürünün tedarikçisinden gelir (data/suppliers.csv, hafta → 30 günlük ay); tedarikçisi bilinmeyen ürünlerde (ör. yüklenen stok dosyası) 1 ay kabul edilir. Güvenlik payı %20. Stok, tedarik süresi boyunca beklenen talebin %20 fazlasına tamamlanacak şekilde önerilir; bu nedenle 30 günlük talebi karşılayan bazı ürünlere de sipariş önerilebilir.
- Sıfır stok 0 gün, pozitif stok ve sıfır talep belirsiz süre olarak gösterilir. Stok kapsama süresi tedarik süresinin 0,75 katından azsa risk yüksek, 1,5 katından azsa orta, diğer durumlarda düşüktür.

## Doğrulama

Proje klasöründe aşağıdaki komutları kullan.

    source .venv/bin/activate
    python -m pip install -r requirements-test.txt
    python -m pytest -q test_agent.py tests/test_api.py tests/test_roles.py
    SMARTOPS_GGUF=auto python evaluate.py
    SMARTOPS_API_URL=http://127.0.0.1:18743 python tests/live_streamlit.py
    python -m playwright install chromium
    python -m pytest -q tests/test_ui.py

Streamlit testi için Dashboard.command açık olmalı. Playwright ayrı bir Chromium süreci açar. [Prompt sonuçları](evaluation/results.tsv) aynı 20 desteklenen soruda Qwen 2.5 7B CPU ile örneksiz 17/20 ve örnekli 20/20 doğruluk gösterdi. Ölçüm beklenen araçla eşleşmeyi sınar. Soruların bir kısmı prompt örneklerine benzediği için bu oran yeni sorulara genellenemez. Ollama ile canlı ölçüm sonuçları [evaluation/README.md](evaluation/README.md) dosyasında: golden 33/34; görülmemiş kontrol setlerinde ilk ölçümler 16/21 (v1), 15/21 (v2) ve 18/21 (v3); 29 İngilizce sorunun 29'u kural moduyla aynı sonucu verdi.
