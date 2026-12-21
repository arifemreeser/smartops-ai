# evaluation/ — SmartOps değerlendirmesi

Sorumlu: Sıla (Prompt Engineering & Evaluation)

Agent'ın doğru aracı seçip seçmediğini, yanıt formatına uyup uymadığını ve bozuk veride nasıl davrandığını sabit bir test setiyle ölçer.

| Dosya | Ne işe yarar |
|---|---|
| `golden_dataset.json` | 20 sabit test senaryosu |
| `holdout_dataset.json` | 12 soruluk kontrol seti; v2 yazılmadan önce hazırlandı, prompt ayarlarken bakılmaz |
| `run_eval.py` | Senaryoları çalıştırır, puanlar, rapor yazar |
| `test_run_eval.py` | Scriptin ve prompt kütüphanesinin testleri (internet ve Ollama gerekmez) |
| `reports/` | Üretilen raporlar: `<mod>_rapor.md` ve `<mod>_sonuclar.json` |

## Çalıştırma

Repo kök klasöründen:

    python3 -m evaluation.run_eval --mode demo
    python3 -m evaluation.run_eval --mode mock
    .venv/bin/python -m evaluation.run_eval --mode live
    .venv/bin/python -m evaluation.run_eval --mode live --dataset evaluation/holdout_dataset.json
    python3 -m unittest -v

Kontrol setinin raporu ayrı dosyaya yazılır: `live_holdout_dataset_rapor.md`.

## Neden kontrol seti?

Prompt, golden setteki hatalara bakılarak düzeltilir. Bu yüzden golden setteki skor iyimserdir, sınav sorularını görüp çalışmak gibi. Kontrol setindeki sorular prompt yazılırken kullanılmaz; asıl iyileşmeyi o gösterir. Testler, iki setteki soruların prompt örneklerine karışmadığını kontrol eder. Daha bağımsız bir ölçüm için kontrol setini ekipten başka biri yazabilir.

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

`live` modda her prompt stratejisi iki şekilde ölçülür:

- **Tek başına:** Soru kelime filtresi olmadan doğrudan modele sorulur. Yalnızca promptun etkisini gösterir.
- **Filtreyle birlikte:** Strateji Arif'in agent'ında uçtan uca çalışır: kelime filtresi, LangGraph ve araç. `agent.py` modele her zaman `prompt.txt` gönderdiği için, `PromptSwap` adlı sarmalayıcı modele giden metni seçilen stratejiyle değiştirir. Arif'in dosyasına dokunulmaz. Aynı soru modele ikinci kez sorulmaz, ilk cevap tekrar kullanılır.

Ayrıca her strateji için şunlar raporlanır: doğru araç oranı, geçersiz araç çağrısı (yanlış ad veya parametre), sayı uydurma şüphesi (modelin metninde soruda olmayan bir sayı), ortanca cevap süresi ve prompt uzunluğu. Süre için ortalama değil ortanca kullanılır: Ollama uzun promptu yalnızca ilk soruda işler, bu ilk çağrı çok yavaştır ve ortalamayı bozar. Canlı ölçüm her cevaptan sonra ilerleme satırı yazar.

Ollama Homebrew olmadan da kurulabilir: resmi GitHub sürümündeki `ollama-darwin.tgz` dosyası açılır ve `ollama serve` çalıştırılır. Agent pandas ve numpy da ister; bunlar `requirements.txt` dosyasına eklenene kadar `.venv` içine elle kurulmalı.

## Yeni senaryo eklerken

- Her `id` tek olmalı.
- `examples.md` içindeki örnek sorular test setine konmaz; tersi de geçerli.
- Ekledikten sonra `python3 -m unittest -v` çalıştır.
