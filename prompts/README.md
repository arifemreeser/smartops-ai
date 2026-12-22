# prompts/ — SmartOps prompt kütüphanesi

Sorumlu: Sıla (Prompt Engineering & Evaluation)

Agent'ın ana talimatı (system prompt) burada parçalara bölünmüş olarak durur. Her parça tek bir iş yapar. Böylece hangi parçanın sonucu değiştirdiği ölçülebilir.

| Dosya | Ne işe yarar |
|---|---|
| `system_v4.md` | Rol ve görev: agent kim, hangi kararı veriyor (v4 ve v5 ortak) |
| `rules_v3.md` | Veri uydurmama, tek ve parametresiz araç çağrısı, yanıt formatı kuralları (v3, v4 ve v5 ortak) |
| `tools_v5.md` | Sekiz aracın tanımı ve sırayla uygulanan karar adımları |
| `examples_v5.md` | Örnek soru ve karar çiftleri (few-shot) |
| `build_prompt.py` | Parçaları birleştirip strateji üretir; `CURRENT` bugün ölçülen stratejilerdir |
| `tools_v4.md`, `examples_v4.md` | Önceki sürüm (ilk canlı ölçüm bununla yapıldı) |
| `*_v3.md`, `system.md`, `rules*.md`, `tools*.md`, `examples*.md` | Emekli v1, v2, v3 parçaları |

## Stratejiler

| Strateji | İçerik | Durum |
|---|---|---|
| `baseline` | Arif'in kök klasördeki `prompt.txt` dosyası. Karşılaştırma için okunur, değiştirilmez. | Güncel |
| `v5_zero_shot` | system_v4 + rules_v3 + tools_v5 (örneksiz) | Güncel |
| `v5_few_shot` | v5_zero_shot + examples_v5 (örnekli) | Güncel |
| `v4_zero_shot`, `v4_few_shot` | v5'ten önceki sürüm; risk aracı için stok miktarını şart koşar | Önceki |
| `v3_zero_shot`, `v3_few_shot` | Beş araçlı agent için; yeni üç aracı tanımaz | Emekli |
| `zero_shot`, `few_shot`, `v2` | Tek araçlı agent için yazılmış eski sürümler | Emekli |

v1 ve v2, agent'ta yalnızca `check_stock_risk` varken yazıldı. Satış ve tahmin sorularında "araç çağırma" dedikleri için beş araçlı agent'la uyumsuzlar. Karşılaştırma kaydı olarak duruyorlar.

v4, sekiz araçlı agent için yazıldı (v3'ün devamı):

- Araçlar iki gruba ayrılır: tek ürün için (soruda ürün kodu olur) ve envanterin tamamı için (kod olmaz). Her araç tek cümleyle tanıtılır.
- Beş karar adımı sırayla uygulanır: işlem mi → toplu rapor mu → ürün kodu var mı → kodsuz envanter soruları (envanter tahmini, 30 gün, sipariş önerisi, en çok satılanlar, kritik stok) → değilse araç yok.
- 30 günlük tükenme aracı yalnızca 30 gün içindir; "yarın", "gelecek hafta", "iki ay" gibi başka süreler araç dışıdır.
- Sipariş *önerisi* (araç) ile sipariş *verme* (işlem, araç yok) ayrılır.
- v2 ve v3'ten gelenler: veri uydurmama, yazım biçiminin kararı değiştirmemesi, kritik stok eş anlamlıları.
- Örnekler test sorularında geçmeyen ürün kodlarıyla yazıldı (3287788, 3295615, 3308543, 3310620, 3312817, 3315999): 10 "araç çağır", 5 "araç çağırma". Kontrol setindeki kalıplar kullanılmadı.

v5, v4'ün yalnızca araç ve örnek parçasını değiştirir (sistem ve kural parçaları aynı). Neden: agent'ın yeteneği değişti.

- Agent artık tek ürün risk sorusunda stok miktarı verilmezse envanterdeki güncel stoğu kullanıyor ("3285284 stok riski nedir?"). v4 modele "stok miktarı da verilmişse evaluate_stock_risk" dediği için bu soruda model araç çağırmaz ve kural katmanıyla uyuşmazdı.
- Golden setteki iki bulgu karar adımlarına genel kural olarak eklendi: "sipariş vermem gereken ürünler" öneri sorusudur; 30 günlük tükenme sorusunda "stok" kelimesi geçmesi gerekmez.
- examples_v5, v4'e tek örnek ekler: stok miktarı olmayan risk sorusu (3428644).
- Qwen CPU yolunda bağlam 3072 token; v5 few-shot yaklaşık 5.250 karakterdir, bu sınırın altında kalmalıdır.

Birleşmiş promptu görmek için repo kök klasöründen:

    .venv/bin/python -m prompts.build_prompt v5_few_shot

## Değişiklik yaparken

- Prompt dosyalarına `evaluation/` altındaki test sorularını koyma. Test soruları prompta sızarsa skor yapay olarak yükselir. Testler bunu bütün `.md` dosyalarında ve baseline'da (`prompt.txt`, `evaluation/zero.txt`) kontrol eder.
- Kontrol setindeki (`holdout_dataset.json`) ürün kodlarını ve kalıpları örneklerde kullanma.
- Bir parçayı değiştirdikten sonra değerlendirmeyi yeniden çalıştır (bkz. `evaluation/README.md`).

## Agent'a nasıl geçer?

Arif'in agent'ı kök klasördeki `prompt.txt` dosyasını okuyor. Canlı değerlendirmede en iyi strateji belli olunca iki yol var:

1. Seçilen promptu ayrı ve küçük bir PR ile `prompt.txt` dosyasına kopyalamak.
2. Arif'in `build_graph` fonksiyonuna `prompt` parametresi eklemesi.
