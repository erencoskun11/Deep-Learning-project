# Araştırma: Benzer Projeler, Literatür ve Veri Kaynakları

Tarih: 23 Ekim 2026

## 1. Sonuç (özet)

Projenin parçaları (coin fiyat tahmini, haber sentiment, altın + makro) tek tek GitHub'da ve literatürde var; ama **altın + coin + ABD seçimi/reel faiz olay analizi + haber etkisi + yön tahmini kombinasyonu tek projede yok**. Bu yüzden proje hem yapılabilir (hazır örnek çok) hem de özgün (kombinasyon yeni).

## 2. Benzer GitHub projeleri

### Coin fiyat tahmini (LSTM)
- **jonaac/Bitcoin-price-prediction-with-LSTM** — İki LSTM modeli: biri doğrudan fiyat, biri günlük fiyat farkı tahmin ediyor. Trendi doğru yakalıyor ama mutlak değerde sapma var. Ders: fiyat yerine getiri/yön tahmin etmek daha sağlıklı.
  https://github.com/jonaac/Bitcoin-price-prediction-with-LSTM
- **Rayyanafie/Bitcoin-Prediction-Model** — HMM ile piyasa rejimi (boğa/ayı/yatay) tespit edip LSTM'e ek girdi veriyor. Tek LSTM'e göre MAE %27 düşmüş (1471 → 1074). Ders: modele "piyasa durumu" bilgisi eklemek işe yarıyor.
  https://github.com/Rayyanafie/Bitcoin-Prediction-Model
- **sidgolangade/BitCoin-Price-Prediction-Using-LSTM-Project** — Yahoo Finance verisiyle stacked LSTM, basit başlangıç örneği.
  https://github.com/sidgolangade/BitCoin-Price-Prediction-Using-LSTM-Project

### Haber / sentiment + fiyat (Modül A'nın benzerleri)
- **AMAAI-Lab/PreBit** — FinBERT embedding + fiyat verisiyle BTC'nin ertesi gün ±%2/%5 sert hareketlerini sınıflandırıyor. 9,4 milyon tweet'lik veri seti Kaggle'da açık. Ders: tahmini sınıflandırma problemi olarak kurup alım-satım stratejisine bağlıyor; bizim Modül B kurgusu da bu.
  https://github.com/AMAAI-Lab/PreBit — makale: https://arxiv.org/pdf/2206.00648
- **Moozzart/Bitcoin-Price-Prediction-Using-Twitter-Sentiments-And-Currency-Fundamentals-LSTM** — Twitter sentiment (polarite) + RSI/SMA teknik göstergeleri + LSTM.
  https://github.com/Moozzart/Bitcoin-Price-Prediction-Using-Twitter-Sentiments-And-Currency-Fundamentals-LSTM-
- **FinBERT-BiLSTM makalesi** (arXiv 2411.12748) — FinBERT sentiment + BiLSTM ile volatil kripto fiyat tahmini. FinBERT finans metinleri için eğitildiğinden kripto haberlerinde VADER gibi sözlük yöntemlerinden daha iyi.
  https://arxiv.org/pdf/2411.12748
- **FinEntity makalesi** (arXiv 2310.12406) — Varlık bazlı sentiment; BTC fiyatı ile sentiment skoru arasında pozitif korelasyon gösteriyor (örnek: FTX iflasında ikisi birlikte çakılıyor). Modül A'daki korelasyon grafiğimizin birebir örneği.
  https://arxiv.org/pdf/2310.12406

### Altın + makro göstergeler (Modül B/C'nin benzerleri)
- **Stanford CS230 ders projesi** — Altın fiyatını enflasyon, dolar endeksi ve ABD tahvil faiziyle LSTM'de tahmin ediyor. Bir ders projesinin kapsamı nasıl olur sorusuna iyi örnek.
  https://cs230.stanford.edu/projects_spring_2021/reports/34.pdf
- **CNN-GRU hibrit makalesi** (Sisfokom 2025) — Kur + merkez bankası faizi + enflasyon girdili altın tahmini; CNN özellik çıkarıyor, GRU zaman serisini öğreniyor.
  https://jurnal.atmaluhur.ac.id/index.php/sisfokom/article/view/2406
- **Inflation hedging makalesi** (Emerging Science Journal 2026) — Enflasyon, faiz, kur, petrol, borsa endeksi girdileriyle ensemble (XGBoost vb.) ve DL modellerini kıyaslıyor. Ders: tablo-tipi aylık veride ensemble modeller DL'i geçebiliyor; DL'in avantajı günlük/dizisel veride.
  https://ijournalse.org/index.php/ESJ/article/view/3452

### Boşluk (bizim katkı)
- "ABD seçimi öncesi/sonrası altın" konusunu deep learning projesi olarak işleyen repo yok; finans literatüründe event-study olarak var. Modül C bu boşluğu dolduruyor.
- Altın ve coin'i aynı çatıda, reel faiz + haber sentiment ile birleştiren proje yok.

## 3. Veri kaynakları (hepsi ücretsiz)

| Veri | Kaynak | Erişim | Not |
|---|---|---|---|
| Altın (20+ yıl, günlük) | Yahoo Finance | `yfinance` paketi, sembol `GC=F` | 2000'den bugüne var |
| BTC/ETH fiyat | Binance API veya CoinGecko | REST, anahtarsız | BTC için `yfinance` ile `BTC-USD` de olur (2014+) |
| Fed faiz oranı | FRED | API anahtarı ücretsiz, seri `FEDFUNDS` | aylık |
| Enflasyon (CPI) | FRED | seri `CPIAUCSL` | aylık; yıllık enflasyon = 12 ay önceki CPI'a göre % değişim |
| Reel faiz | türetilecek | FEDFUNDS − yıllık enflasyon | Modül C'nin ana değişkeni |
| Kripto haberleri (canlı) | CryptoPanic | cryptopanic.com/developers/api — ücretsiz developer token | başlık + coin etiketi + topluluk oyu (bullish/bearish) |
| Kripto haber/tweet (geçmiş, hazır) | PreBit Kaggle veri seti | kaggle.com/datasets/zyz5557585/prebit-multimodal-dataset-for-bitcoin-price | 9,4M tweet, etiketli; kendi toplamaya gerek yok |
| ABD seçim tarihleri | sabit liste | 2004-11-02, 2008-11-04, 2012-11-06, 2016-11-08, 2020-11-03, 2024-11-05 | koda gömülür |

## 4. Seçim / faiz döngüsü / senaryo kaynakları (Modül C, D, E için)

Bu bölüm "projeleri birleştirme" notudur: hangi kaynaktan hangi yaklaşım alınacak.

### Seçim event-study (G4, G9)
- **Forex.com 40 yıllık seçim çalışması** — Metodoloji şablonu: seçim günü = 0 kabul edilip öncesi/sonrası pencerelerde 5 piyasanın ortalama getirisi hesaplanıyor. Modül C ve E'deki "geçmiş seçimlerde ortalama %X" hesabının birebir örneği; biz bunu Python koduna dökeceğiz.
  https://www.forex.com/en-us/news-and-analysis/how-could-the-us-presidential-election-impact-markets-a-40-year-study-looking-at-5-key-markets/
- **Forex.com "US Elections & Gold"** — Altın özelinde seçim etkisi analizi.
  https://www.forex.com/en-ca/news-and-analysis/how-have-us-elections-impacted-gold/
- **Livewire "Stocks, bonds, gold after US elections"** — Seçim sonrası varlık sınıfı karşılaştırması, Modül C grafik formatına örnek.
  https://livewiremarkets.com/wires/stocks-bonds-gold-this-is-what-to-expect-after-us-presidential-elections

### Event-study kodu (G4 için hazır araç)
- **event-study-toolkit (PyPI)** — hazır Python event-study paketi. https://pypi.org/project/event-study-toolkit
- **zrxbeijing/EventStudy (GitHub)** — Python event-study örnek kodu. https://github.com/zrxbeijing/EventStudy
- **eventstudytools.com** — metodoloji rehberi (normal getiri, anormal getiri, CAR hesapları). https://www.eventstudytools.com/event-study-in-python

### Faiz indirim döngüsü (G10'un "faiz inme eğiliminde" girdisi)
- **Westwood "Asset Performance During Fed Rate-Cutting Cycles"** — indirim döngülerinde varlık sınıfı performans tabloları; "faiz inme eğilimi" koşulunun tarihsel karşılığını hesaplama şablonu.
  https://westwoodgroup.com/?p=20022
- **Franklin Templeton easing-cycle analizleri** — indirim döngüsü başlangıcından sonraki 12 ayın getiri karşılaştırması; Modül E'nin 12 aylık ufku ile aynı kurgu.
  https://www.franklintempleton.com/articles/2024/institute/global-equities-performance-prior-fed-easing-cycles

### Benzer dönem bulma (G10 senaryo birleştirme)
- **TradingView "Pattern Match Price Projection" (açık kaynak script)** — geçmişte benzer fiyat örüntüsünü bulup ileriye projeksiyon çizme fikri; Modül E'nin "tarihsel benzerler" kısmının ilhamı.
  https://www.tradingview.com/script/zzwiM7w8-Pattern-Match-Price-Projection/

### Birleştirme planı
1. Modül C = forex.com seçim metodolojisi + event-study-toolkit/EventStudy kodu, 3 varlığa uygulanır.
2. Modül E = aynı event-study motoru + Westwood/FT faiz döngüsü yaklaşımı; kullanıcının girdiği koşulların **kesişimine** uyan geçmiş dönemler bulunur, o dönemlerin 12 ay sonrası getirisi sayılır → yüzde; her yeni koşul kesişimi daraltır ve oranı günceller.
3. Modül B'nin LSTM'i bu koşulları statik özellik olarak alır → DL olasılığı istatistiğin yanına konur (G11).

## 5. Varlıkları etkileyen etkenler (K10-K14)

- **T. Rowe Price — ABD seçimleri ve hisse performansı (1927-2023, 24 seçim):** seçim yıllarında getiri biraz düşük; seçim öncesi daha güçlü, sonrası 1-6-12 ayda daha zayıf; oynaklık oylamadan 1 ve 3 ay önce zirve; seçim sonrası 12 ayın %54'ü resesyonla çakışıyor. Sonuç: asıl belirleyici ekonomi.
  https://www.troweprice.com/institutional/uk/en/insights/articles/2024/q3/how-do-us-elections-affect-stock-market-performance.html
- **Pepperstone — altın analiz çerçevesi:** altın ile 10 yıllık reel faiz regresyonunda R² %85+; mevsimsellik, kripto rotasyonu, jeopolitik risk diğer etkenler.
  https://pepperstone.com/en-au/analysis/a-framework-for-analyzing-gold
- **Natixis (FXStreet):** altın ve BTC uzun vadeli faizle ters, para arzıyla aynı yönde; ikisi de enflasyonla doğrudan bağlantılı değil; BTC dolarla da bağlantısız.
  https://www.fxstreet.com/amp/news/gold-and-bitcoin-rise-when-long-term-interest-rates-are-low-and-central-bank-money-supply-increases-natixis-202201271315

## 6. Haberlerden faiz ve enflasyon tahmini (Modül G, K38-K42)

- **Trillion Dollar Words (ACL 2023)** — 1996-2022 FOMC tutanak, basın toplantısı ve konuşmalarından ~2.480 etiketli cümle; şahin/güvercin/nötr sınıflandırma. En iyi model RoBERTa-large, F1 ≈ 0,72 (ChatGPT sıfır-atış 0,59). Belge skoru = (şahin − güvercin) / cümle. Skor sonraki yıllık CPI ile 0,54 korelasyonlu (Powell döneminde 0,81); 1 yıllık tahvil faizi en duyarlı vade. Model: Hugging Face `gtfintechlab/FOMC-RoBERTa`, kod: github.com/gtfintechlab/fomc-hawkish-dovish, lisans CC BY-NC 4.0.
  https://arxiv.org/abs/2305.07972
- **Enhancing Inflation Nowcasting with LLM (InflaBERT, 2024)** — FNSPID finans haber setinden enflasyon haberleri; GPT-4 ile yükselir/düşer/nötr etiketleme; en iyi sınıflandırıcı Fin-distill-RoBERTa (F1 0,57). Aylık haber endeksi Cleveland Fed modeline eklenince RMSE 0,0409 → 0,0407, istatistiksel olarak anlamlı değil. Yazarlar daha büyük veri ve LSTM gibi doğrusal olmayan modeller öneriyor; bizim Modül G tam olarak bu öneriyi deniyor.
  https://arxiv.org/html/2410.20198v1
- **Bank of England — Machine learning the news for better macroeconomic forecasting** — ~500 bin gazete makalesi; kelime sayımları + standart veri sinir ağına giriyor; 9 aya kadar ufukta GDP, işsizlik, enflasyon tahminini standart veriye göre iyileştiriyor; en büyük katkı kriz dönemlerinde. Hazır duygu endeksleri tek başına katkı yapmıyor.
  https://bankunderground.co.uk/2020/10/20/machine-learning-the-news-for-better-macroeconomic-forecasting/

Çıkarım: metin sinyali tek başına değil, sayısal verilerle birlikte ve doğrusal olmayan modelde kullanılmalı; başarı kıyas modellerine göre ve özellikle kriz dönemlerinde ölçülmeli.

## 6.1 Haber iklimi ve getiriler (Modül I, K73-K81)

- **Business News and Business Cycles — Bybee, Kelly, Manela, Xiu (NBER w29344)** — 1984-2017 arası 763.887 WSJ makalesi, 180 konu; konu ilgisi S&P 500 aylık getirilerinin yaklaşık dörtte birini yakalıyor; resesyon haberleri sanayi üretimi ve istihdamı güçlü öngörüyor.
  https://www.nber.org/system/files/working_papers/w29344/w29344.pdf
  Özet: https://www.niemanlab.org/2021/12/how-researchers-used-decades-of-wall-street-journal-articles-to-predict-stock-market-returns/
- **Media Makes Momentum — Hillert, Jacobs, Müller (RFS 2014)** — 1989-2010 arası 2,2 milyon makale; çok haber alan hisselerde momentum daha güçlü, etki tona bağlı ve uzun vadede tersine dönüyor.
  https://ideas.repec.org/a/oup/rfinst/v27y2014i12p3467-3501..html
- **Attention-return relation in the gold market and market states — Piccoli, de Castro (Resources Policy 2021)** — altında ilgi (Google Trends) boğa piyasasında getiriyle pozitif, ayı piyasasında negatif ilişkili; fiyat trendleri ilgiyi artırıyor (ters nedensellik).
  https://ideas.repec.org/a/eee/jrpoli/v74y2021ics0301420721003421.html

## 7. MLOps şablonları (K25-K35)

- **DataTalksClub MLOps Zoomcamp müfredatı** — aşamalar: deney takibi ve model yönetimi (MLflow), orkestrasyon, servis, izleme (Evidently, Prometheus, Grafana, Prefect), en iyi uygulamalar (GitHub Actions, testler, pre-commit).
  https://datatalksclub.github.io/docs/courses/mlops-zoomcamp/curriculum/
- **benitomartin/mlops-car-prices** — Zoomcamp bitirme projesi; MLflow + Prefect + Docker + Grafana + birim/entegrasyon testleri + GitHub Actions; klasör yapısı şablon olarak alındı.
  https://github.com/benitomartin/mlops-car-prices
- **Evidently — Zoomcamp izleme dersi** — sütun ve veri seti kayması (ColumnDriftMetric, DatasetDriftMetric), Prefect ile hesaplanıp PostgreSQL'e yazılıyor, Grafana'da panoya dönüşüyor; toplu (batch) izleme şeması bizim günlük döngüye birebir uyuyor.
  https://www.evidentlyai.com/blog/mlops-zoomcamp-monitoring

## 8. Model seçimi (literatürden çıkan dersler)

1. Fiyatın kendisini değil **yönü** tahmin et (sınıflandırma): hem literatür standardı (PreBit) hem savunması kolay; %55-60 doğruluk bile rastgeleden (%50) anlamlı derecede iyi.
2. Sentiment için hazır **FinBERT** kullan, sıfırdan NLP modeli eğitme: ders projesi süresinde bitmesinin tek yolu bu.
3. Zaman serisi için **LSTM baz model**, üstüne GRU veya BiLSTM kıyaslaması ekle: "model karşılaştırması" bölümü hazır olur.
4. Rejim/makro bilgisi (reel faiz pozitif/negatif) ek girdi olarak ver: Rayyanafie reposundaki HMM fikrinin basitleştirilmiş hali, metrikleri iyileştirmesi beklenir.
