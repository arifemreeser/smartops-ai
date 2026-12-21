# prompts/ — SmartOps prompt kütüphanesi

Sorumlu: Sıla (Prompt Engineering & Evaluation)

Agent'ın ana talimatı (system prompt) burada parçalara bölünmüş olarak durur. Her parça tek bir iş yapar. Böylece hangi parçanın sonucu değiştirdiği ölçülebilir.

| Dosya | Ne işe yarar |
|---|---|
| `system.md` | Rol ve görev: agent kim, hangi kararı veriyor |
| `rules.md` | Veri uydurmama, araç çağırma ve yanıt formatı kuralları |
| `tools.md` | Hangi soruda araç çağrılır; henüz araç olmayan konular |
| `examples.md` | Örnek soru ve karar çiftleri (few-shot) |
| `rules_v2.md`, `tools_v2.md`, `examples_v2.md` | v2 parçaları |
| `build_prompt.py` | Parçaları birleştirip strateji üretir |

## Stratejiler

| Strateji | İçerik |
|---|---|
| `baseline` | Arif'in kök klasördeki `prompt.txt` dosyası. Karşılaştırma için okunur, değiştirilmez. |
| `zero_shot` | system + rules + tools (örneksiz) |
| `few_shot` | system + rules + tools + examples (örnekli) |
| `v2` | system + rules_v2 + tools_v2 + examples_v2 |

v2, few_shot'ın canlı ölçümdeki hatalarına göre yazıldı:

- Aşırı temkin azaltıldı. "Emin değilsen çağırma" kuralı kaldırıldı. Yerine "büyük harf ve Türkçe karaktersiz yazım normal sorudur" kuralı ve kritik stok için eş anlamlılar listesi eklendi.
- Dört karar adımı eklendi: işlem mi, gelecek mi, tek ürün mü, liste dışı mı? Birine "evet" çıkarsa araç çağrılmaz.
- Örnekler dengelendi: 7 "çağır", 9 "çağırma".

Birleşmiş promptu görmek için repo kök klasöründen:

    python3 -m prompts.build_prompt v2

## Değişiklik yaparken

- `examples.md` içine `evaluation/golden_dataset.json` sorularını koyma. Test soruları örneklere sızarsa skor yapay olarak yükselir. Testler bunu kontrol eder.
- Bir parçayı değiştirdikten sonra değerlendirmeyi yeniden çalıştır (bkz. `evaluation/README.md`).

## Agent'a nasıl geçer?

Arif'in agent'ı şu an kök klasördeki `prompt.txt` dosyasını okuyor. Canlı değerlendirmede en iyi strateji belli olunca iki yol var:

1. Seçilen promptu ayrı ve küçük bir PR ile `prompt.txt` dosyasına kopyalamak. Arif README'de bu dosyayı genişletmeye izin veriyor.
2. Arif'in `build_graph` fonksiyonuna `prompt` parametresi eklemesi.
