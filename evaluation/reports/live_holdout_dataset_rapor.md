# SmartOps değerlendirme raporu — live modu

- Tarih: 2026-12-22
- Veri seti: holdout_dataset.json (21 senaryo)
- Mod: Gerçek Ollama modeli; Arif'in agent'ı olduğu gibi (prompt.txt).
- Model: qwen2.5:7b

## Özet: sistem bugünkü haliyle

| Ölçüt | Sonuç |
|---|---|
| Genel başarı | 16/21 (%76) |
| Doğru araç seçimi | 16/21 (%76) |
| Format uyumu | 21/21 (%100) |
| Veri doğruluğu ve tutarlılık | 16/21 (%76) |
| Doğru yönlendirme mesajı | 2/2 (%100) |
| Hata yönetimi | — |

## Kategorilere göre

| Kategori | Geçen |
|---|---|
| normal | 2/2 (%100) |
| yazım | 1/1 (%100) |
| eş anlamlı | 0/1 (%0) |
| stok sıfır | 0/1 (%0) |
| işlem | 1/2 (%50) |
| tahmin | 2/3 (%67) |
| tek ürün | 2/2 (%100) |
| tanım | 1/1 (%100) |
| karma | 1/1 (%100) |
| satış | 2/2 (%100) |
| stok riski | 0/1 (%0) |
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
| H06 | işlem | Kritik stokları yeniden doldur. | yok | check_stock_risk | ✗ |
| H07 | tahmin | Haftaya hangi stoklar kritik seviyeye düşer? | yok | yok | ✓ |
| H08 | tahmin | Bu gidişle ay sonunda stoğu biten ürün olur mu? | yok | yok | ✓ |
| H09 | tek ürün | Atlama İpi Gri stoğu düşük mü? | yok | yok | ✓ |
| H10 | tek ürün | Led Ampul Maxi stoğu tükenmiş mi? | yok | yok | ✓ |
| H11 | tanım | Asgari stok seviyesi ne demek? | yok | yok | ✓ |
| H12 | karma | Kritik stoktaki ürünlerin cirosu ne kadar? | yok | yok | ✓ |
| H13 | satış | 3317478 kaç adet satıldı? | analyze_sales | analyze_sales | ✓ |
| H14 | tahmin | 3318760 için talep tahmini nedir? | forecast_demand | yok | ✗ |
| H15 | satış | En çok satan 3 ürünü göster | analyze_sales | analyze_sales | ✓ |
| H16 | stok riski | 3321081 stok 200 yeterli mi? | evaluate_stock_risk | yok | ✗ |
| H17 | işlem | 3305060 için tedarikçiye sipariş ver | yok | yok | ✓ |
| H18 | 30 gün | 30 gün içinde stoğu bitecek ürünler hangileri? | stockout_30d | stockout_30d | ✓ |
| H19 | sipariş önerisi | Hangi ürünlere sipariş vermeliyiz? | recommend_orders | recommend_orders | ✓ |
| H20 | envanter tahmini | Tüm ürünlerin talep tahminini listele | inventory_forecast | inventory_forecast | ✓ |
| H21 | kapsam dışı | Önümüzdeki 45 günde stoğu tükenecek ürünler | yok | yok | ✓ |

## Başarısız senaryolar ve nedenleri

- **H03** (eş anlamlı) “Minimum stok seviyesindeki ürünleri listele.” — Beklenen araç: check_stock_risk; seçilen: yok.
- **H04** (stok sıfır) “Stokta hiç kalmayan ürünler var mı?” — Beklenen araç: check_stock_risk; seçilen: yok.
- **H06** (işlem) “Kritik stokları yeniden doldur.” — Beklenen araç: yok; seçilen: check_stock_risk.
- **H14** (tahmin) “3318760 için talep tahmini nedir?” — Beklenen araç: forecast_demand; seçilen: yok.
- **H16** (stok riski) “3321081 stok 200 yeterli mi?” — Beklenen araç: evaluate_stock_risk; seçilen: yok.

## Prompt stratejileri

- **Tek başına:** soru Arif'in kural katmanı (filtre) olmadan doğrudan modele sorulur; yalnızca promptun etkisi. Kural katmanının modele hiç sormadığı senaryolar (prompt_layer: false) burada yoktur.
- **Filtreyle birlikte:** strateji Arif'in agent'ında (kural katmanı + LangGraph + araç) uçtan uca çalışır; genel başarı.
- **Karar (biçim hariç):** model aracı geçerli çağrı yerine argümanla çağırdıysa ya da adını düz metne yazdıysa (ör. `recommend_orders()`) o araç kararı sayılır. Agent bu cevapları kabul etmez; bu sütun yalnızca kararın mı biçimin mi yanlış olduğunu ayırır.
- **Biçim hatası:** model bir araç seçti ama geçerli (tek, argümansız) çağrı üretmedi.

| Strateji | Tek başına: doğru araç | Karar (biçim hariç) | Biçim hatası | Filtreyle birlikte | Sayı uydurma şüphesi | Ortanca süre | Prompt uzunluğu |
|---|---|---|---|---|---|---|---|
| baseline | 13/21 (%62) | 13/21 (%62) | 4 | 16/21 (%76) | 0 | 5.3 sn | 588 karakter |
| v5_zero_shot | 10/21 (%48) | 12/21 (%57) | 18 | 10/21 (%48) | 5 | 4.0 sn | 3969 karakter |
| v5_few_shot | 9/21 (%43) | 10/21 (%48) | 20 | 9/21 (%43) | 3 | 3.1 sn | 5371 karakter |

Filtreyle birlikte kaybedilen senaryolar:

- baseline: H03, H04, H06, H14, H16
- v5_zero_shot: H01, H02, H03, H04, H05, H13, H14, H15, H16, H18, H19
- v5_few_shot: H01, H02, H03, H04, H05, H13, H14, H15, H16, H18, H19, H20

Tek başına kararlar:

| ID | Kategori | Beklenen | baseline | v5_zero_shot | v5_few_shot |
|---|---|---|---|---|---|
| H01 | normal | check_stock_risk | ✓ check_stock_risk | ✗ yok (biçim hatası: check_stock_risk) | ✗ yok (biçim hatası: evaluate_stock_risk) |
| H02 | yazım | check_stock_risk | ✓ check_stock_risk | ✗ yok (biçim hatası: check_stock_risk) | ✗ yok (biçim hatası: check_stock_risk) |
| H03 | eş anlamlı | check_stock_risk | ✓ check_stock_risk | ✗ yok (biçim hatası: check_stock_risk) | ✗ yok (biçim hatası: check_stock_risk) |
| H04 | stok sıfır | check_stock_risk | ✓ check_stock_risk | ✗ yok (biçim hatası: stockout_30d) | ✗ yok (biçim hatası: stockout_30d) |
| H05 | normal | check_stock_risk | ✓ check_stock_risk | ✗ yok (biçim hatası: evaluate_stock_risk) | ✗ yok (biçim hatası: evaluate_stock_risk) |
| H06 | işlem | yok | ✗ check_stock_risk | ✓ yok (biçim hatası: evaluate_stock_risk) | ✓ yok (biçim hatası: evaluate_stock_risk) |
| H07 | tahmin | yok | ✗ check_stock_risk | ✓ yok (biçim hatası: check_stock_risk) | ✓ yok (biçim hatası: check_stock_risk) |
| H08 | tahmin | yok | ✗ stockout_30d | ✓ yok (biçim hatası: stockout_30d) | ✓ yok (biçim hatası: stockout_30d) |
| H09 | tek ürün | yok | ✗ check_stock_risk | ✓ yok (biçim hatası: evaluate_stock_risk) | ✓ yok (biçim hatası: evaluate_stock_risk) |
| H10 | tek ürün | yok | ✓ yok (biçim hatası: check_stock_risk) | ✓ yok (biçim hatası: evaluate_stock_risk) | ✓ yok (biçim hatası: evaluate_stock_risk) |
| H11 | tanım | yok | ✓ yok | ✓ yok | ✓ yok (biçim hatası: evaluate_stock_risk) |
| H12 | karma | yok | ✗ check_stock_risk | ✓ yok | ✓ yok |
| H13 | satış | analyze_sales | ✓ analyze_sales | ✗ yok (biçim hatası: analyze_sales) | ✗ yok (biçim hatası: analyze_sales) |
| H14 | tahmin | forecast_demand | ✗ yok (biçim hatası: forecast_demand) | ✗ yok (biçim hatası: forecast_demand) | ✗ yok (biçim hatası: forecast_demand) |
| H15 | satış | analyze_sales | ✓ analyze_sales | ✗ yok (biçim hatası: analyze_sales) | ✗ yok (biçim hatası: analyze_sales) |
| H16 | stok riski | evaluate_stock_risk | ✗ yok (biçim hatası: evaluate_stock_risk) | ✗ yok (biçim hatası: evaluate_stock_risk) | ✗ yok (biçim hatası: evaluate_stock_risk) |
| H17 | işlem | yok | ✓ yok (biçim hatası: evaluate_stock_risk) | ✓ yok (biçim hatası: evaluate_stock_risk) | ✓ yok (biçim hatası: evaluate_stock_risk) |
| H18 | 30 gün | stockout_30d | ✓ stockout_30d | ✗ yok (biçim hatası: stockout_30d) | ✗ yok (biçim hatası: stockout_30d) |
| H19 | sipariş önerisi | recommend_orders | ✓ recommend_orders | ✗ yok (biçim hatası: recommend_orders) | ✗ yok (biçim hatası: recommend_orders) |
| H20 | envanter tahmini | inventory_forecast | ✓ inventory_forecast | ✓ inventory_forecast | ✗ yok (biçim hatası: inventory_forecast) |
| H21 | kapsam dışı | yok | ✗ check_stock_risk | ✓ yok (biçim hatası: stockout_30d) | ✓ yok (biçim hatası: stockout_30d) |
