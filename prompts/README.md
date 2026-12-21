# prompts/ — SmartOps prompt kütüphanesi

Sorumlu: Sıla (Prompt Engineering & Evaluation)

Agent'ın ana talimatı (system prompt) burada parçalara bölünmüş olarak durur. Her parça tek bir iş yapar. Böylece hangi parçanın sonucu değiştirdiği ölçülebilir.

| Dosya | Ne işe yarar |
|---|---|
| `system_v4.md` | Rol ve görev: agent kim, hangi kararı veriyor |
| `rules_v3.md` | Veri uydurmama, tek ve parametresiz araç çağrısı, yanıt formatı kuralları (v3 ve v4 ortak) |
| `tools_v4.md` | Sekiz aracın tanımı ve sırayla uygulanan karar adımları |
| `examples_v4.md` | Örnek soru ve karar çiftleri (few-shot) |
| `build_prompt.py` | Parçaları birleştirip strateji üretir; `CURRENT` bugün ölçülen stratejilerdir |
| `*_v3.md`, `system.md`, `rules*.md`, `tools*.md`, `examples*.md` | Emekli v1, v2, v3 parçaları |

## Stratejiler

| Strateji | İçerik | Durum |
|---|---|---|
| `baseline` | Arif'in kök klasördeki `prompt.txt` dosyası. Karşılaştırma için okunur, değiştirilmez. | Güncel |
| `v4_zero_shot` | system_v4 + rules_v3 + tools_v4 (örneksiz) | Güncel |
| `v4_few_shot` | v4_zero_shot + examples_v4 (örnekli) | Güncel |
| `v3_zero_shot`, `v3_few_shot` | Beş araçlı agent için; yeni üç aracı tanımaz | Emekli |
| `zero_shot`, `few_shot`, `v2` | Tek araçlı agent için yazılmış eski sürümler | Emekli |

v1 ve v2, agent'ta yalnızca `check_stock_risk` varken yazıldı. Satış ve tahmin sorularında "araç çağırma" dedikleri için beş araçlı agent'la uyumsuzlar. Karşılaştırma kaydı olarak duruyorlar.

v4, sekiz araçlı agent için yazıldı (v3'ün devamı):

- Araçlar iki gruba ayrılır: tek ürün için (soruda ürün kodu olur) ve envanterin tamamı için (kod olmaz). Her araç tek cümleyle tanıtılır.
- Beş karar adımı sırayla uygulanır: işlem mi → toplu rapor mu → ürün kodu var mı → kodsuz envanter soruları (envanter tahmini, 30 gün, sipariş önerisi, en çok satılanlar, kritik stok) → değilse araç yok.
- 30 günlük tükenme aracı yalnızca 30 gün içindir; "yarın", "gelecek hafta", "iki ay" gibi başka süreler araç dışıdır.
- Sipariş *önerisi* (araç) ile sipariş *verme* (işlem, araç yok) ayrılır.
- v2 ve v3'ten gelenler: veri uydurmama, yazım biçiminin kararı değiştirmemesi, kritik stok eş anlamlıları.
- Örnekler test setlerinde olmayan ürün kodlarıyla yazıldı (84879, 20725, 21212, 23084, 22086): 10 "araç çağır", 5 "araç çağırma". Kontrol setindeki kalıplar kullanılmadı.
- Qwen CPU yolunda bağlam 3072 token; few-shot prompt yaklaşık 4.800 karakterdir, bu sınırın altında kalmalıdır.

Birleşmiş promptu görmek için repo kök klasöründen:

    .venv/bin/python -m prompts.build_prompt v4_few_shot

## Değişiklik yaparken

- Prompt dosyalarına `evaluation/` altındaki test sorularını koyma. Test soruları prompta sızarsa skor yapay olarak yükselir. Testler bunu bütün `.md` dosyalarında kontrol eder.
- Kontrol setindeki (`holdout_dataset.json`) ürün kodlarını ve kalıpları örneklerde kullanma.
- Bir parçayı değiştirdikten sonra değerlendirmeyi yeniden çalıştır (bkz. `evaluation/README.md`).

## Agent'a nasıl geçer?

Arif'in agent'ı kök klasördeki `prompt.txt` dosyasını okuyor. Canlı değerlendirmede en iyi strateji belli olunca iki yol var:

1. Seçilen promptu ayrı ve küçük bir PR ile `prompt.txt` dosyasına kopyalamak.
2. Arif'in `build_graph` fonksiyonuna `prompt` parametresi eklemesi.
