# evaluation/ — SmartOps değerlendirmesi

Sorumlu: Sıla (Prompt Engineering & Evaluation)

Agent'ın doğru aracı seçip seçmediğini, yanıt formatına uyup uymadığını ve bozuk veride nasıl davrandığını sabit bir test setiyle ölçer.

| Dosya | Ne işe yarar |
|---|---|
| `golden_dataset.json` | 20 sabit test senaryosu |
| `run_eval.py` | Senaryoları çalıştırır, puanlar, rapor yazar |
| `test_run_eval.py` | Scriptin ve prompt kütüphanesinin testleri (internet ve Ollama gerekmez) |
| `reports/` | Üretilen raporlar: `<mod>_rapor.md` ve `<mod>_sonuclar.json` |

## Çalıştırma

Repo kök klasöründen:

    python3 -m evaluation.run_eval --mode demo
    python3 -m evaluation.run_eval --mode mock
    .venv/bin/python -m evaluation.run_eval --mode live
    python3 -m unittest -v

| Mod | Ne ölçer | Gerekenler |
|---|---|---|
| `demo` | Arif'in kelime filtresi tek başına ne kadar doğru? | Hiçbir şey |
| `mock` | Model kusursuz olsaydı sistem ne yapardı? Sahte model + gerçek LangGraph akışı. Kalan hatalar koddan gelir. | LangGraph |
| `live` | Gerçek sistem + üç prompt stratejisinin karşılaştırması | Ollama ve `qwen2.5:7b` (`SmartOps.command` kurar) |

`mock` modu scriptin ve akışın çalıştığını gösterir. Promptun gerçek kalitesini yalnızca `live` modu ölçer.

## Senaryo alanları

| Alan | Anlamı |
|---|---|
| `id`, `category`, `question` | Senaryonun kimliği, türü ve kullanıcı sorusu |
| `expected_tool` | Bugün beklenen araç; `null`, araç çağrılmamalı demek |
| `expected_products` | Aracın döndürmesi gereken ürün kodları, sırasıyla |
| `stock_csv` | Senaryoya özel stok verisi; yoksa `stock.csv` kullanılır |
| `expect_error` | `true` ise bozuk veri için anlaşılır hata (`ValueError`) beklenir |
| `future_tool` | İleride hangi planlı aracın cevaplayacağı: `analyze_sales`, `forecast_demand`, `generate_recommendations` |
| `note` | Senaryonun neden var olduğu |

Stok verisi JSON'un içinde durur, çünkü `.gitignore` CSV dosyalarını repoya almaz. Script her senaryo için geçici bir CSV üretir.

## Skorlar

| Ölçüt | Ne demek |
|---|---|
| Genel başarı | Tüm kontrolleri geçen senaryoların oranı |
| Doğru araç seçimi | Seçilen araç beklenenle aynı mı |
| Format uyumu | Yanıt `{tool, answer, data}` mi; `data` satırları `stock.csv` başlıklarında mı |
| Veri doğruluğu ve tutarlılık | Ürün listesi beklenenle aynı mı; cevap metni her ürünü anıyor mu |
| Hata yönetimi | Bozuk veride sistem çökmeden `ValueError` veriyor mu |

`live` modda ek olarak her prompt stratejisi için şunlar raporlanır: doğru araç oranı, geçersiz araç çağrısı (yanlış ad veya parametre), sayı uydurma şüphesi (modelin metninde soruda olmayan bir sayı), ortanca cevap süresi ve prompt uzunluğu. Süre için ortalama değil ortanca kullanılır: Ollama uzun promptu yalnızca ilk soruda işler, bu ilk çağrı çok yavaştır ve ortalamayı bozar. Canlı ölçüm her cevaptan sonra ilerleme satırı yazar.

Ollama Homebrew olmadan da kurulabilir: resmi GitHub sürümündeki `ollama-darwin.tgz` dosyası açılır ve `ollama serve` çalıştırılır. Agent pandas ve numpy da ister; bunlar `requirements.txt` dosyasına eklenene kadar `.venv` içine elle kurulmalı.

## Yeni senaryo eklerken

- Her `id` tek olmalı.
- `examples.md` içindeki örnek sorular test setine konmaz; tersi de geçerli.
- Ekledikten sonra `python3 -m unittest -v` çalıştır.
