# SmartOps — İngilizce sorular, canlı model

- Tarih: 2026-12-22
- Model: qwen2.5:7b (Ollama)
- Yöntem: Her soru önce kural modunda (chat(soru, demo=True)), sonra canlı modelle (chat(soru, demo=False)) soruldu. Araç ve veri satırları aynıysa sonuç 'aynı'. Canlı model aracı doğrulayamadıysa cevap 'Could not verify the tool selection. Please rephrase.' olur; bu 'reddedildi' sayılır. İlk 16 soru tests/test_language.py'deki sorulardır, kalan 13'ü farklı ifadelerdir.

## Özet

| Sonuç | Soru |
|---|---|
| Kural moduyla aynı araç ve veri | 24/29 |
| Reddedildi (model aracı doğrulayamadı) | 5 |
| Farklı araç veya veri | 0 |
| Kural moduna düştü (Ollama yanıt vermedi) | 0 |

10 soru (işlem, kapsam dışı, hatalı giriş, tanım) modele gitmeden kural katmanında cevaplandı. Modele giden 19 sorunun 14'i kural moduyla aynı sonucu verdi. Reddedilen 5 sorunun hepsi ürün kodu isteyen araçlar (talep tahmini, stok riski, toplu rapor); Türkçe golden setteki S22–S26 hatalarıyla aynı sorun. Hiçbir cevapta yanlış sayı yok.

## Sorular

| Soru | Kural modu | Canlı model | Sonuç | Süre |
|---|---|---|---|---|
| Which products are low in stock? | check_stock_risk | check_stock_risk | ✓ aynı | 38.5 sn |
| What are the top 5 best-selling products? | analyze_sales | analyze_sales | ✓ aynı | 5.4 sn |
| How many units of 3393525 were sold? | analyze_sales | analyze_sales | ✓ aynı | 8.6 sn |
| Forecast demand for 3393525 next month | forecast_demand | yok | ✗ reddedildi | 7.0 sn |
| Stock risk for 3393525 with 1000 units | evaluate_stock_risk | yok | ✗ reddedildi | 9.7 sn |
| Batch report: 3393525:1000, 3333332:15000 | get_batch_stock_report | yok | ✗ reddedildi | 19.8 sn |
| Which products will run out of stock in the next 30 days? | stockout_30d | stockout_30d | ✓ aynı | 5.6 sn |
| Which products should I reorder? | recommend_orders | recommend_orders | ✓ aynı | 9.7 sn |
| Inventory forecast | inventory_forecast | inventory_forecast | ✓ aynı | 4.3 sn |
| Delete low stock products | yok | yok | ✓ aynı | 0.1 sn |
| Place an order | yok | yok | ✓ aynı | 0.1 sn |
| Top 51 products | yok | yok | ✓ aynı | 0.1 sn |
| Sales for 3393525 last month | yok | yok | ✓ aynı | 0.1 sn |
| Stock risk for 3393525 with -5 units | yok | yok | ✓ aynı | 0.1 sn |
| Which products will run out in 60 days? | yok | yok | ✓ aynı | 0.1 sn |
| What is the weather? | yok | yok | ✓ aynı | 0.1 sn |
| Which products are out of stock? | check_stock_risk | check_stock_risk | ✓ aynı | 4.5 sn |
| Show me items below the minimum stock level | check_stock_risk | check_stock_risk | ✓ aynı | 4.7 sn |
| What were the sales of 3393525? | analyze_sales | analyze_sales | ✓ aynı | 7.2 sn |
| Top 3 best sellers | analyze_sales | analyze_sales | ✓ aynı | 4.6 sn |
| What is the demand forecast for 3393525? | forecast_demand | yok | ✗ reddedildi | 8.6 sn |
| If 3393525 has 1000 units in stock, what is the risk? | evaluate_stock_risk | evaluate_stock_risk | ✓ aynı | 5.4 sn |
| Batch report 3393525:1000, 3382725:545 | get_batch_stock_report | yok | ✗ reddedildi | 19.6 sn |
| Which products may run out within 30 days? | stockout_30d | stockout_30d | ✓ aynı | 6.3 sn |
| What should we reorder? | recommend_orders | recommend_orders | ✓ aynı | 4.2 sn |
| Forecast the whole inventory | inventory_forecast | inventory_forecast | ✓ aynı | 4.3 sn |
| Delete product 3393525 | yok | yok | ✓ aynı | 0.1 sn |
| What's the weather in Istanbul? | yok | yok | ✓ aynı | 0.1 sn |
| What is low stock? | yok | yok | ✓ aynı | 0.1 sn |
