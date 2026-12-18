# SmartOps AI • Arif / 1. hafta

Python 3.12 ile proje klasöründe çalış. İlk hedef, kritik stok listesini bir araç çağrısıyla almak. Örnek veriler kurgusaldır.

## 1. Hesaplamayı model olmadan dene

    python3 agent.py --demo "Hangi ürünlerin stoğu kritik?"
    python3 agent.py --demo "En çok satılan 5 ürün hangisi?"
    python3 -m unittest -v

İlk soruda P03, P04 ve P01 beklenir. İkincisinde araç çağrılmaz. Demo basit anahtar kelimeler kullanır ve her soru biçimini anlayamaz. LangGraph yoksa grafik testi atlanır.

## 2. Yerel modeli bağla

Mac için https://ollama.com/download adresinden Ollama'yı kurup aç. Aşağıdaki komutlar internet bağlantısı gerektirir. Model indirmesi birkaç GB yer kaplayabilir.

    python3 -m venv .venv
    source .venv/bin/activate
    python -m pip install -r requirements.txt
    ollama pull qwen2.5:7b
    python -m unittest -v
    python agent.py "Hangi ürünlerin stoğu kritik?"
    python agent.py "En çok satılan 5 ürün hangisi?"

Son iki komut canlı denemedir. Araç satırını ilk bölümdeki sonuçla karşılaştır. Grafik birim testi sahte model kullanır. Farklı bir araç çağırma destekli yerel model için SMARTOPS_MODEL ortam değişkenini ayarla.

## 3. Kodda izlenecek sıra

1. agent.py içindeki build_graph soruyu ve prompt.txt içeriğini Ollama'ya gönderir. CSV modelle paylaşılmaz.
2. valid_call yalnızca tek ve parametresiz check_stock_risk çağrısını kabul eder. Diğer yanıtlar kapsam dışı dalına gider.
3. execute sayıları doğrudan CSV'den alır. Sevinç ile kesinleştirilecek geçici kural current_stock <= min_stock. Bu liste geleceğe yönelik tahmin içermez.
4. stock.csv içinde P04 stok miktarını 3 yerine 4 yapıp ilk komutu tekrarla. Monitör listeden çıkmalı. Testlerden önce değeri 3 yap.

## 4. Ekip için entegrasyon önerisi

- Sevinç, check_stock_risk(path) işlevini kendi hesabıyla değiştirebilir. Çıktı stock.csv başlıklarıyla aynı anahtarlara sahip sözlük listesidir. Geçmiş satışlar ayrı tutulur.
- Ebrar, POST /chat için {"message":"Kritik stoklar hangileri?"} alıp sunucunun kullanıcıya ait yüklemeden belirlediği dosya yoluyla chat(message, path) çağırabilir. İstemciden dosya yolu alma. Yanıt alanları tool (ad veya null), answer (metin) ve data (liste). Bu paket API sunucusu içermez.
- Sıla, prompt.txt taslağını ve iki örnek soruyu genişletebilir. Özellikle satış, gelecek dönem tahmini ve sipariş sorularında araç çağrılmadığını kontrol edin.
