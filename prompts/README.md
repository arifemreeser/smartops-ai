# prompts/ — SmartOps prompt kütüphanesi

Sorumlu: Sıla (Prompt Engineering & Evaluation)

Agent'ın ana talimatı (system prompt) burada parçalara bölünmüş olarak durur. Her parça tek bir iş yapar. Böylece hangi parçanın sonucu değiştirdiği ölçülebilir.

| Dosya | Ne işe yarar |
|---|---|
| `system.md` | Rol ve görev: agent kim, hangi kararı veriyor |
| `rules.md` | Veri uydurmama, araç çağırma ve yanıt formatı kuralları |
| `tools.md` | Hangi soruda araç çağrılır; henüz araç olmayan konular |
| `examples.md` | Örnek soru ve karar çiftleri (few-shot) |
| `build_prompt.py` | Parçaları birleştirip strateji üretir |

## Üç strateji

| Strateji | İçerik |
|---|---|
| `baseline` | Arif'in kök klasördeki `prompt.txt` dosyası. Karşılaştırma için okunur, değiştirilmez. |
| `zero_shot` | system + rules + tools (örneksiz) |
| `few_shot` | system + rules + tools + examples (örnekli) |

Birleşmiş promptu görmek için repo kök klasöründen:

    python3 -m prompts.build_prompt few_shot

## Değişiklik yaparken

- `examples.md` içine `evaluation/golden_dataset.json` sorularını koyma. Test soruları örneklere sızarsa skor yapay olarak yükselir. Testler bunu kontrol eder.
- Bir parçayı değiştirdikten sonra değerlendirmeyi yeniden çalıştır (bkz. `evaluation/README.md`).

## Agent'a nasıl geçer?

Arif'in agent'ı şu an kök klasördeki `prompt.txt` dosyasını okuyor. Canlı değerlendirmede en iyi strateji belli olunca iki yol var:

1. Seçilen promptu ayrı ve küçük bir PR ile `prompt.txt` dosyasına kopyalamak. Arif README'de bu dosyayı genişletmeye izin veriyor.
2. Arif'in `build_graph` fonksiyonuna `prompt` parametresi eklemesi.
