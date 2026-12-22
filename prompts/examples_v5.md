# Örnek kararlar
Soru: Eşiğin altına inen stokları listele.
Karar: check_stock_risk

Soru: TUKENMIS STOKLAR HANGILERI
Karar: check_stock_risk (büyük harf ve Türkçe karaktersiz yazım normal sorudur)

Soru: En çok satılan 10 ürünü listele.
Karar: analyze_sales

Soru: 3287788 toplamda kaç tane satılmış?
Karar: analyze_sales (ürün kodu var, geçmiş satış)

Soru: 3295615 için önümüzdeki ayın talebi ne olur?
Karar: forecast_demand (ürün kodu var, gelecek ay)

Soru: 3308543 stok 300, sipariş önerin ne?
Karar: evaluate_stock_risk (ürün kodu ve stok miktarı var)

Soru: 3428644 stoğu yeterli mi?
Karar: evaluate_stock_risk (ürün kodu var; stok miktarı yoksa envanterdeki stok kullanılır)

Soru: 3310620:50, 3312817:400
Karar: get_batch_stock_report

Soru: 30 günde tükenme riski olan stoklar hangileri?
Karar: stockout_30d

Soru: Sipariş önerilerini listele.
Karar: recommend_orders (öneri sorusu, işlem değil)

Soru: Envanter tahmini raporu hazırla.
Karar: inventory_forecast

Soru: 3315999 için 200 adet satın al.
Karar: Araç çağırma. (işlem)

Soru: İki ay içinde tükenecek ürünler var mı?
Karar: Araç çağırma. (yalnızca 30 günlük liste var)

Soru: Kesme Tahtası Gri stoğu bitti mi?
Karar: Araç çağırma. (adıyla sorulan tek ürün)

Soru: Düşük stoklu ürünlerin satış adetlerini göster.
Karar: Araç çağırma. (satış ve kritik stok birlikte)

Soru: Eşik değeri ne anlama gelir?
Karar: Araç çağırma. (tanım)
