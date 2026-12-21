# SmartOps AI • Satış ve stok asistanı

Mac’te proje klasöründe `./SmartOps.command` ile başlat. İlk kurulum Python 3.12, paketler ve Qwen 2.5 7B için yaklaşık 4,7 GB model indirmesi gerektirebilir. Model olmadan çalıştırmak için `./SmartOps.command --demo` kullan.

## Örnek sorular

| Soru | Araç | Beklenen sonuç |
| --- | --- | --- |
| Kritik stoklar hangileri? | check_stock_risk | Örnek stock.csv dosyasından P03, P04, P01 |
| En çok satılan 5 ürün hangisi? | analyze_sales | İlk sırada 23843, 80.995 adet |
| 85123A kaç adet satıldı? | analyze_sales | Dönem boyunca brüt adet |
| 85123A talep tahmini nedir? | forecast_demand | Aralık 2011 için 3.023 adet |
| 85123A stok 1000 risk nedir? | evaluate_stock_risk | Yüksek risk, 2.628 adet öneri |
| 85123A:1000, 85099B:15000 | get_batch_stock_report | Öncelik sırasıyla yüksek ve düşük risk |

Ürün kodunu CSV’deki harf büyüklüğüyle yaz. Stok adedi için binlik ayracı kullanma. Toplu rapor en fazla 50 farklı ürün kabul eder. Sorular birbirinden bağımsızdır. Agent sipariş oluşturmaz.

## Hesaplama ve sınırlar

- Online_Retail_Cleaned (1).csv içindeki 01.12.2010–09.12.2011 döneminde miktarı ve fiyatı pozitif satırlar sayılır. İadeler düşülmez. Fatura numarası olmadığından iptal ve mükerrer kayıtlar kesin olarak ayırt edilemez.
- Satış toplamına Aralık 2011'in ilk dokuz günü dahildir. Tahminde son kayıt ay sonuna gelmiyorsa o ay çıkarılır. Ürün kodu bazında ilk satıştan itibaren son üç takvim ayının ortalaması yukarı yuvarlanır. Aradaki satışsız aylar sıfır sayılır. Daha kısa geçmişte mevcut aylar kullanılır.
- 85123A için Eylül, Ekim ve Kasım adetleri 2474, 1685 ve 4908. Öneri, tahmin × 1 ay × 1,20 sonucunun yukarı yuvarlanıp mevcut stoktan arındırılmasıyla hesaplanır. Negatif öneri sıfır olur. Bu tarihsel bir senaryodur.
- stock.csv örnek envanterinde eşit ve eşik altı miktarlar kritik sayılır. Satış CSV’si güncel stok içermez. Ürün bazlı risk için stok miktarı soruda verilmelidir.
- Tarih aralığı seçimi, ciro ve serbest biçimli tüm ifadeler desteklenmez.

## Entegrasyon ve test

Python 3.12 ortamında aşağıdaki komutları çalıştır.

    python3.12 -m venv .venv
    source .venv/bin/activate
    python -m pip install -r requirements.txt
    python -m unittest -v
    python sohbet.py --demo
    python sohbet.py

Son komut için Ollama’nın 127.0.0.1 üzerinde 11434 portunda çalışması ve qwen2.5:7b modelinin kurulu olması gerekir. SMARTOPS_MODEL ile farklı bir yerel model seçilebilir.

Ebrar, API açılışında bir kez `graph = build_graph()` oluşturup her istek için `graph.invoke({"question": message})["result"]` çağırabilir. Alternatif olarak `chat(message, demo=True)` modeli atlar. Sonuç sözlüğünde tool, data ve answer bulunur. İstemciden dosya yolu alma. Mevcut satış kaynağı proje klasöründeki sabit CSV’dir.

Python sorudan izin verilen işlem ve girdileri çıkarır. LangGraph, Qwen’in tek parametresiz araç çağrısının işlemle eşleşmesini kontrol eder. Uyuşmazlıkta hesaplama yapılmaz. Ollama bağlantı veya sunucu hatası döndürürse yanıtta kurallı moda geçildiği belirtilir. CSV modele gönderilmez. Otomatik grafik testleri sahte modelle çalışır. Canlı testi ayrıca örnek sorularla yap ve kurallı mod uyarısı olmadığını kontrol et.
