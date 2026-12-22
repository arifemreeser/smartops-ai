# evaluation/ — SmartOps değerlendirmesi

Sorumlu: Sıla (Prompt Engineering & Evaluation)

Agent'ın sekiz araçtan doğru olanı seçip seçmediğini, yanıt formatına uyup uymadığını, sayıların doğru gelip gelmediğini, hatalı girişte doğru mesajı verip vermediğini ve bozuk veride nasıl davrandığını sabit bir test setiyle ölçer.

| Dosya | Ne işe yarar |
|---|---|
| `golden_dataset.json` | 34 sabit test senaryosu (sekiz aracın hepsi + araç gerektirmeyen sorular) |
| `holdout_dataset.json` | 21 soruluk kontrol seti; her prompt sürümünden önce yazıldı, prompt ayarlarken bakılmaz |
| `run_eval.py` | Senaryoları çalıştırır, puanlar, rapor yazar |
| `test_run_eval.py` | Scriptin ve prompt kütüphanesinin testleri (internet ve Ollama gerekmez) |
| `reports/` | Üretilen raporlar: `<mod>_rapor.md` ve `<mod>_sonuclar.json` |

## Çalıştırma

Repo kök klasöründen:

    .venv/bin/python -m evaluation.run_eval --mode demo
    .venv/bin/python -m evaluation.run_eval --mode mock
    .venv/bin/python -m evaluation.run_eval --mode live
    .venv/bin/python -m evaluation.run_eval --mode live --dataset evaluation/holdout_dataset.json
    .venv/bin/python -m evaluation.run_eval --mode live --strategies v4_few_shot v5_few_shot
    .venv/bin/python -m unittest discover -s . -p "test_*.py"

Kontrol setinin raporu ayrı dosyaya yazılır: `live_holdout_dataset_rapor.md`. Canlı modda varsayılan olarak `baseline`, `v5_zero_shot` ve `v5_few_shot` denenir; `--strategies` ile başka strateji seçilebilir, `baseline` her zaman eklenir.

## Canlı ölçüm sonuçları (Qwen 2.5 7B, 22.12.2026)

| Rapor | Ne ölçüldü | Sistem, uçtan uca |
|---|---|---|
| `reports/live_v4_oncesi_rapor.md` | Golden, 1. ölçüm: v4 promptlar, kural katmanı güncellenmeden önce | 22/34 |
| `reports/live_rapor.md` | Golden, 2. ölçüm: v5 promptlar, son kod | 29/34 |
| `reports/live_tekrar_rapor.md` | Golden, 2. ölçümün tekrarı (İngilizce destekten sonra) | 29/34, aynı beş hata |
| `reports/live_holdout_dataset_rapor.md` | Holdout, ilk canlı ölçüm | 16/21 |
| `reports/live_ingilizce_rapor.md` | 29 İngilizce soru, kural moduyla karşılaştırma | 24/29 aynı, 5 ret |

Sıcaklık 0 olsa da tekrar ölçümde promptların tek başına skorları 1–2 soru oynadı. Bu yüzden tek ölçümde promptlar arasındaki 1–2 soruluk fark anlamlı sayılmaz.

## Neden kontrol seti?

Prompt, golden setteki hatalara bakılarak düzeltilir. Bu yüzden golden setteki skor iyimserdir, sınav sorularını görüp çalışmak gibi. Kontrol setindeki sorular prompt yazılırken kullanılmaz; asıl iyileşmeyi o gösterir. Testler, iki setteki soruların hiçbir prompt dosyasına karışmadığını kontrol eder. Daha bağımsız bir ölçüm için kontrol setini ekipten başka biri yazabilir.

| Mod | Ne ölçer | Gerekenler |
|---|---|---|
| `demo` | Arif'in kural katmanı tek başına ne kadar doğru? | pandas, numpy |
| `mock` | Model kusursuz olsaydı sistem ne yapardı? Sahte model + gerçek LangGraph akışı. Kalan hatalar koddan gelir. | LangGraph |
| `live` | Gerçek sistem + prompt stratejilerinin karşılaştırması | Ollama ve `qwen2.5:7b` (`SmartOps.command` kurar) |

`mock` modu scriptin ve akışın çalıştığını gösterir. Promptun gerçek kalitesini yalnızca `live` modu ölçer.

## Agent nasıl karar veriyor?

Arif'in agent'ında önce kural katmanı (`parse_request`) soruyu okur ve bir araç seçer ya da kullanıcıya yönlendirme mesajı döndürür. Araç seçtiyse model aynı aracı, parametresiz tek bir çağrıyla onaylamalıdır; onaylamazsa "Modelin araç seçimi doğrulanamadı" mesajı gelir. Yani model, kuralın yanlış seçtiği bir aracı durdurabilir ama kuralın kaçırdığı bir soruyu kurtaramaz.

İki model yolu var. Ollama yolunda model "araç yok" diyebilir. Qwen CPU yolunda (`SMARTOPS_GGUF`, `Dashboard.command` varsayılanı) model yalnızca araç adlarından birini yazabilir, reddetme kararı tamamen kurallara kalır. Prompt karşılaştırması bu yüzden Ollama ile yapılır.

Araç çalıştıktan sonra grafik Data → Forecast → Advisor rollerinden gerekenleri çalıştırır; yanıttaki `agents` alanı hangilerinin çalıştığını gösterir.

## Veri

Senaryolar proje veri setini kullanır: Kaggle Product Backorder'dan 250 ürünlük 4 ilişkisel CSV (`data/`, bkz. `data/DATA_DICTIONARY.md`). Agent da aynı veriyi okur: stok `data/agent_stock.csv`'den (eksi stok 0 yazılır), satış ve tahmin `data/sales.csv`'den gelir. Senaryoda `stock_csv` yoksa agent'ın bu stok dosyası kullanılır.

## Senaryo alanları

| Alan | Anlamı |
|---|---|
| `id`, `category`, `question` | Senaryonun kimliği, türü ve kullanıcı sorusu |
| `expected_tool` | Beklenen araç; `null`, araç çağrılmamalı demek. Agent'ta olmayan bir araç yazılırsa veri seti yüklenmez. |
| `expected_products` | Aracın döndürmesi gereken ürün kodları, sırasıyla (`product_id` veya `stock_code`) |
| `expected_values` | Satır satır kontrol edilecek değerler, ör. `[{"risk_level": "High", "recommended_order_qty": 120}]` |
| `check_data` | `false` ise veri kontrolü yapılmaz (ör. bir araç henüz proje verisini okumuyorsa); raporda "veri kontrolü bekleyen" diye listelenir. Şu an hiçbir senaryoda kullanılmıyor |
| `answer_contains` | Cevap metninde geçmesi gereken ifade, ör. hatalı girişte "negatif" (büyük/küçük harf fark etmez) |
| `prompt_layer` | `false` ise kural katmanı bu soruyu modele hiç sormaz (ör. stok miktarı eksik); prompt karşılaştırmasında atlanır |
| `stock_csv` | Senaryoya özel stok verisi (gerçek ürünlerin satırları); yoksa proje veri seti kullanılır |
| `expect_error` | `true` ise bozuk veri için anlaşılır hata (`ValueError`) beklenir |
| `future_tool` | Soruyu ileride hangi aracın cevaplayabileceği |
| `note` | Senaryonun neden var olduğu |

Bütün beklentiler (kritik stok, satış toplamları, tahminler, risk, tükenme ve sipariş listeleri) agent kodu kullanılmadan, doğrudan veri dosyalarından ve ana README'deki kurallardan hesaplandı; sonra agent'ın çıktısıyla karşılaştırıldı. Senaryoya özel stok verisi JSON'un içinde durur; script her senaryo için geçici bir CSV üretir.

## Skorlar

| Ölçüt | Ne demek |
|---|---|
| Genel başarı | Tüm kontrolleri geçen senaryoların oranı |
| Doğru araç seçimi | Seçilen araç beklenenle aynı mı |
| Format uyumu | Yanıt `{tool, answer, data}` (araç çalıştıysa `agents` da) mi; `data` satırlarında o aracın alanları var mı (kritik stokta stok CSV başlıkları, satışta `stock_code, description, quantity, period`, tahminde tahmin alanları, risk/toplu/30 gün/sipariş/envanter araçlarında ayrıca `risk_level, recommended_order_qty, days_left`; veride olmayan kodda `stock_code, error`) |
| Veri doğruluğu ve tutarlılık | Ürün listesi ve `expected_values` beklenenle aynı mı; cevap metni her ürünü anıyor mu (risk, toplu, 30 gün, sipariş ve envanter raporları metinde ilk 50 ürünü yazar; bu araçlarda ilk 50'ye bakılır) |
| Doğru yönlendirme mesajı | `answer_contains` verilen senaryoda kullanıcıya doğru mesaj gösteriliyor mu |
| Hata yönetimi | Bozuk veride sistem çökmeden `ValueError` veriyor mu |

Canlı modda prompt stratejileri ayrıca tek başına (kural katmanı olmadan) karşılaştırılır:

| Sütun | Ne demek |
|---|---|
| Tek başına: doğru araç | Model doğru aracı geçerli bir çağrıyla (tek çağrı) seçti mi; agent yalnızca bunu kabul eder. Modelin eklediği argümanlar yok sayılır, çünkü ürün kodu ve miktar sorudan okunur (22.12.2026 akşamından önceki raporlarda argümanlı çağrı geçersizdi) |
| Karar (biçim hariç) | Model aracın adını düz metne yazdıysa (ör. `recommend_orders()`) o da karar sayılır; kararın mı biçimin mi yanlış olduğunu ayırır |
| Biçim hatası | Model bir araç seçti ama geçerli çağrı üretmedi |
| Filtreyle birlikte | Strateji kural katmanı ve LangGraph akışıyla uçtan uca çalıştığında genel başarı |

`live` modda her prompt stratejisi iki şekilde ölçülür:

- **Tek başına:** Soru kural katmanı olmadan doğrudan modele sorulur. Model beş araçtan doğru olanı tek ve parametresiz bir çağrıyla seçmeli ya da araç gerekmiyorsa hiç çağırmamalı. Yalnızca promptun etkisini gösterir.
- **Filtreyle birlikte:** Strateji Arif'in agent'ında uçtan uca çalışır: kural katmanı, LangGraph ve araç. `agent.py` modele her zaman `prompt.txt` gönderdiği için, `PromptSwap` adlı sarmalayıcı modele giden metni seçilen stratejiyle değiştirir. Arif'in dosyasına dokunulmaz. Aynı soru modele ikinci kez sorulmaz, ilk cevap tekrar kullanılır.

Ayrıca her strateji için şunlar raporlanır: doğru araç oranı, geçersiz araç çağrısı (yanlış ad, birden fazla çağrı veya bozuk argüman), sayı uydurma şüphesi (modelin metninde soruda olmayan bir sayı), ortanca cevap süresi ve prompt uzunluğu. Süre için ortalama değil ortanca kullanılır: Ollama uzun promptu yalnızca ilk soruda işler, bu ilk çağrı çok yavaştır ve ortalamayı bozar. Canlı ölçüm her cevaptan sonra ilerleme satırı yazar.

Ollama Homebrew olmadan da kurulabilir: resmi GitHub sürümündeki `ollama-darwin.tgz` dosyası açılır ve `ollama serve` çalıştırılır.

## Yeni senaryo eklerken

- Her `id` tek olmalı.
- Test sorularını hiçbir prompt dosyasına koyma; tersi de geçerli.
- Satış veya tahmin değeri eklerken sayıyı veriden ayrıca hesapla; agent'ın çıktısını kopyalama.
- Baseline (`prompt.txt`) S15'i neredeyse birebir içeriyor; baseline'ın S15 sonucu bu yüzden iyimserdir.

## Arif'in `evaluate.py` dosyasıyla farkı

Arif'in kök klasördeki `evaluate.py`'si 20 desteklenen soruyu tam akıştan geçirip iki promptu karşılaştırır (`evaluation/results.tsv`). Bu klasördeki değerlendirme ayrıca araç gerektirmeyen, hatalı girişli ve bozuk veri senaryolarını, sayıları ve mesajları da ölçer; promptu kurallar olmadan tek başına da dener ve ayrı bir kontrol seti kullanır.
- Ekledikten sonra testleri çalıştır.
