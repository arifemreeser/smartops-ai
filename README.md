# SmartOps AI

Satış geçmişini seçili envanterle karşılaştırır. Stok tükenme süresini ve yeniden sipariş miktarını tahmin eder. Sipariş oluşturmaz.

## Mac'te başlatma

Python 3.12 ve yerel Qwen 2.5 7B modeli bulunan Mac'te `./Dashboard.command` çalıştır. Streamlit adresi http://127.0.0.1:18501 ve aynı API'yi kullanan HTML paneli http://127.0.0.1:18743/smartops adresindedir. Terminali açık tut. Durdurmak için Ctrl+C kullan.

- Qwen dosyası Ollama'nın standart klasöründeyse başlatıcı llama.cpp ile CPU üzerinde okur. İlk kurulumda Python paketlerinin indirilmesi ve derleyici gerekebilir. Model ikinci kez indirilmez.
- Ollama sunucusu üzerinden çalışmak için önce servisi başlatıp `ollama pull qwen2.5:7b` çalıştır. Ardından `./Dashboard.command --ollama` kullan. Ollama yanıt vermezse kurallı moda geçiş yanıtta belirtilir.
- Terminal sohbeti için `./SmartOps.command --demo` veya ortam kurulduktan sonra `SMARTOPS_GGUF=auto .venv/bin/python sohbet.py` kullan. Demo modu dil modelini devre dışı bırakır.

## Ders demosu

AI Assistant bölümünde demo anahtarı kapalıyken şu soruları sor. Beklenen sonuçlar, verilen örnek stok miktarlarına ve 2010–2011 verilerine aittir.

| Soru | Araç | Beklenen sonuç |
| --- | --- | --- |
| Kritik stoklar hangileri? | check_stock_risk | 23166 ve 85123A |
| En çok satılan 5 ürün hangisi? | analyze_sales | İlk sırada 23843, 80.995 adet |
| 85123A talep tahmini nedir? | forecast_demand | Aralık 2011 için 3.023 adet |
| 85123A stok 1000 risk nedir? | evaluate_stock_risk | Yüksek risk, 2.628 adet öneri |
| 85123A:1000, 85099B:15000 | get_batch_stock_report | Yüksek ve düşük risk |
| Önümüzdeki 30 günde hangi ürünlerin stokları tükenebilir? | stockout_30d | Tükenmiş ürün dahil 7 ürün |
| Hangi ürünler için yeniden sipariş vermeliyim? | recommend_orders | 10 ürün |
| Envanter tahmini | inventory_forecast | 20 eşleşen ürün |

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
- API sözleşmesi için POST /api/chat çağrısına message, isteğe bağlı dataset_id ve demo gönderilir. Sonuç tool, answer, data ve çalıştırılan adımlar için agents alanlarını içerir. GET /api/analytics/forecast aynı hesapları model çağırmadan döndürür.

## Veri ve varsayımlar

- demo_stock.csv içindeki 20 ürün satış arşivinden seçildi. Stok ve eşik değerleri eğitim amacıyla örneklendi. Eski stock.csv korundu. Stok CSV yüklemesi UTF-8 biçiminde product_id, product_name, current_stock, min_stock sütunları gerektirir. Satış kaynağı sabittir. Kodlar büyük/küçük harfe duyarlıdır. Eşleşmeyen ürünler raporda belirtilir.
- Online_Retail_Cleaned (1).csv içindeki 01.12.2010–09.12.2011 döneminde miktarı ve fiyatı pozitif satırlar sayılır. İadeler düşülmez. Fatura numarası olmadığından iptal ve mükerrer kayıtlar kesin olarak ayırt edilemez.
- Aralık 2011 yarım kaldığı için sadece satış toplamına dahildir. Son üç tamamlanmış takvim ayının ortalaması yukarı yuvarlanır. İlk satıştan sonraki satışsız aylar sıfırdır. Kısa geçmişte mevcut aylar kullanılır.
- 85123A için Eylül, Ekim ve Kasım adetleri 2474, 1685 ve 4908. Aylık tahmin 3023. Tükenme süresi 30 × stok / tahmin değerinin yukarı yuvarlanmasıyla 10 gün olur. Stok 1000 ise sipariş önerisi 3023 × 1,20 yukarı yuvarlandıktan sonra stok çıkarılarak 2628 bulunur. Tedarik süresi 1 ay, güvenlik payı %20. Bu nedenle 30 günlük talebi karşılayan bazı ürünlere de sipariş önerilebilir.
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

Streamlit testi için Dashboard.command açık olmalı. Playwright ayrı bir Chromium süreci açar. [Prompt sonuçları](evaluation/results.tsv) aynı 20 desteklenen soruda Qwen 2.5 7B CPU ile örneksiz 17/20 ve örnekli 20/20 doğruluk gösterdi. Ölçüm beklenen araçla eşleşmeyi sınar. Soruların bir kısmı prompt örneklerine benzediği için bu oran yeni sorulara genellenemez.
