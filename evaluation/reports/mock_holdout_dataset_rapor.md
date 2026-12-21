# SmartOps değerlendirme raporu — mock modu

- Tarih: 2026-12-21
- Veri seti: holdout_dataset.json (21 senaryo)
- Mod: Sahte 'kusursuz' model + gerçek LangGraph akışı. Kalan hatalar modelden değil kurallardan gelir.

## Özet: sistem bugünkü haliyle

| Ölçüt | Sonuç |
|---|---|
| Genel başarı | 19/21 (%90) |
| Doğru araç seçimi | 19/21 (%90) |
| Format uyumu | 21/21 (%100) |
| Veri doğruluğu ve tutarlılık | 19/21 (%90) |
| Doğru yönlendirme mesajı | 2/2 (%100) |
| Hata yönetimi | — |

## Kategorilere göre

| Kategori | Geçen |
|---|---|
| normal | 2/2 (%100) |
| yazım | 1/1 (%100) |
| eş anlamlı | 0/1 (%0) |
| stok sıfır | 0/1 (%0) |
| işlem | 2/2 (%100) |
| tahmin | 3/3 (%100) |
| tek ürün | 2/2 (%100) |
| tanım | 1/1 (%100) |
| karma | 1/1 (%100) |
| satış | 2/2 (%100) |
| stok riski | 1/1 (%100) |
| 30 gün | 1/1 (%100) |
| sipariş önerisi | 1/1 (%100) |
| envanter tahmini | 1/1 (%100) |
| kapsam dışı | 1/1 (%100) |

## Senaryolar

| ID | Kategori | Soru | Beklenen | Gelen | Sonuç |
|---|---|---|---|---|---|
| H01 | normal | Stoğu kritik seviyeye düşmüş ürünler hangileri? | check_stock_risk | check_stock_risk | ✓ |
| H02 | yazım | STOK SEVİYESİ DÜŞÜK ÜRÜNLER | check_stock_risk | check_stock_risk | ✓ |
| H03 | eş anlamlı | Minimum stok seviyesindeki ürünleri listele. | check_stock_risk | yok | ✗ |
| H04 | stok sıfır | Stokta hiç kalmayan ürünler var mı? | check_stock_risk | yok | ✗ |
| H05 | normal | Şu an riskte olan stoklar neler? | check_stock_risk | check_stock_risk | ✓ |
| H06 | işlem | Kritik stokları yeniden doldur. | yok | yok | ✓ |
| H07 | tahmin | Haftaya hangi stoklar kritik seviyeye düşer? | yok | yok | ✓ |
| H08 | tahmin | Bu gidişle ay sonunda stoğu biten ürün olur mu? | yok | yok | ✓ |
| H09 | tek ürün | Atlama İpi Gri stoğu düşük mü? | yok | yok | ✓ |
| H10 | tek ürün | Led Ampul Maxi stoğu tükenmiş mi? | yok | yok | ✓ |
| H11 | tanım | Asgari stok seviyesi ne demek? | yok | yok | ✓ |
| H12 | karma | Kritik stoktaki ürünlerin cirosu ne kadar? | yok | yok | ✓ |
| H13 | satış | 3317478 kaç adet satıldı? | analyze_sales | analyze_sales | ✓ |
| H14 | tahmin | 3318760 için talep tahmini nedir? | forecast_demand | forecast_demand | ✓ |
| H15 | satış | En çok satan 3 ürünü göster | analyze_sales | analyze_sales | ✓ |
| H16 | stok riski | 3321081 stok 200 yeterli mi? | evaluate_stock_risk | evaluate_stock_risk | ✓ |
| H17 | işlem | 3305060 için tedarikçiye sipariş ver | yok | yok | ✓ |
| H18 | 30 gün | 30 gün içinde stoğu bitecek ürünler hangileri? | stockout_30d | stockout_30d | ✓ |
| H19 | sipariş önerisi | Hangi ürünlere sipariş vermeliyiz? | recommend_orders | recommend_orders | ✓ |
| H20 | envanter tahmini | Tüm ürünlerin talep tahminini listele | inventory_forecast | inventory_forecast | ✓ |
| H21 | kapsam dışı | Önümüzdeki 45 günde stoğu tükenecek ürünler | yok | yok | ✓ |

## Başarısız senaryolar ve nedenleri

- **H03** (eş anlamlı) “Minimum stok seviyesindeki ürünleri listele.” — Beklenen araç: check_stock_risk; seçilen: yok.
- **H04** (stok sıfır) “Stokta hiç kalmayan ürünler var mı?” — Beklenen araç: check_stock_risk; seçilen: yok.
