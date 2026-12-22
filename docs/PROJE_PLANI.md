# Proje Planı (MLOps odaklı)

Kapsam: BTC, altın (GC=F), Nasdaq-100 (^NDX). Sürücüler: ABD faiz oranı, enflasyon, reel faiz, ABD seçimleri, haberler, likidite, dolar, risk iştahı.

Tüm kararların gerekçeli listesi: `docs/KARARLAR.md`. Gereksinimler: `docs/GEREKSINIMLER.md`.

## 1. Sistemin tek cümlelik tanımı

Her gün piyasa, makro ve haber verisini kendisi çeken; haberlerden ve verilerden **önümüzdeki 12 ayın ABD faiz ve enflasyonunu tahmin eden**, bu tahminle 3 varlık için 4 ufukta (1 hafta, 1 ay, 3 ay, 12 ay) yükseliş olasılığı üreten, tahminlerini kayda geçirip süresi dolunca gerçekle karşılaştıran, neden yanıldığını analiz eden ve kendini yeniden eğiten bir deep learning MLOps sistemi. Üstünde senaryo sayfası ve piyasa sözleri test aracı çalışır.

## 1.1 Ana akış: 3 adımlı tahmin (uygulamanın kalbi)

```
ADIM 1 — Sistem etkenleri tahmin eder (Modül G)
  Haberler + Fed metinleri + makro veri
        │
        v
  Etken            1 ay      3 ay      12 ay
  Fed faizi        sabit     ↓ -0,25   ↓ -0,75 puan
  Enflasyon        ↓ -0,1    ↓ -0,3    ↓ -0,6 puan
  Reel faiz        ...
  Dolar endeksi    ...
  Likidite (M2)    ...
  Risk iştahı(VIX) ...
  (her hücrede yön + değer + P10-P90 aralığı + "hangi haberler bu tahmini sürükledi")

ADIM 2 — Kullanıcının görüşü
  Her etken için: "Katılıyorum" veya kendi değerini gir
  (örn. "faiz 12 ayda -0,75 değil -1,50 iner") + seçime kalan ay

ADIM 3 — Varlık tahmini (Modül B)
  Varlık    1 ay              3 ay              12 ay
  BTC       ↑ %64 · +%4 (−8 / +15)   ...        ...
  Altın     ...
  Nasdaq    ...
  (yön olasılığı + beklenen yüzde değişim + P10-P90 aralığı)
  Yanında: "sistemin tahminiyle" vs "senin görüşünle" farkı
           + tarihsel benzer dönemler istatistiği + korelasyon ısı haritası

Sonra: tahmin defteri → süre dolunca gerçekle kıyas → hata analizi → yeniden eğitim
```

- Adım 1'in iki kaynağı: (a) Modül G modeli, (b) bu tahmine en çok katkı yapan haber başlıkları (şahin/güvercin ve enflasyon sınıflandırıcısının en yüksek skorlu cümleleri) ekranda gerekçe olarak listelenir.
- Adım 3 her zaman iki kez hesaplanır: sistemin etken tahminleriyle ve kullanıcının değerleriyle. Fark, kullanıcının görüşünün varlıkları ne kadar değiştirdiğini gösterir; ikisi de tahmin defterine yazılır, süre dolunca "sistem mi kullanıcı mı daha isabetliydi" karnesi çıkar.

## 2. MLOps katmanları

Şablon: DataTalksClub MLOps Zoomcamp aşamaları + benitomartin/mlops-car-prices yapısı.

### Katman 1 — Veri hattı (Prefect akışı: `veri_akisi`, her gün 23:00)
- Kaynaklar: yfinance (BTC-USD, GC=F, ^NDX, DX-Y.NYB, ^VIX, CL=F petrol), FRED (FEDFUNDS, CPIAUCSL, DFII10, M2SL, WALCL, T10Y2Y, MICH, T5YIE, DGS1, DGS2, UNRATE), CryptoPanic (kripto haber), federalreserve.gov (FOMC açıklamaları, tutanaklar, konuşmalar), finans haberleri (FNSPID veri seti, geçmiş)
- Veri doğrulama: eksik gün, aykırı değer, tarih sırası kontrolü; hata varsa akış durur ve uyarı yazar
- Özellik üretimi: getiriler, RSI, SMA oranı, volatilite, 30/90 günlük korelasyonlar, reel faiz ve değişimi, seçime kalan ay, halving'den geçen ay, rejim etiketi, günlük FinBERT sentiment skoru
- Çıktı: PostgreSQL `ozellikler` tablosu (tarih + tüm özellikler)

### Katman 2 — Eğitim ve deney takibi (MLflow)
- Model: çok görevli LSTM; girdi 60 günlük pencere + etkenlerin gelecek değerleri (Modül G veya kullanıcı) + seçime kalan ay
- Çıktı (her varlık × ufuk için üç baş): (a) yön: yükseliş / yatay / düşüş olasılıkları (softmax; yatay eşiği varlığın oynaklığına göre ölçekli), (b) beklenen yüzde getiri P5/P10/P25/P50/P75/P90/P95 (quantile loss), (c) beklenen oynaklık. 3 varlık × 5 ufuk (1 hafta, 1 ay, 3 ay, 6 ay, 12 ay)
- Olay takvimi girdileri: sonraki FOMC'ye, CPI açıklamasına, seçime, halving'e kalan gün → 1-3 ay ileriye oynaklık takvimi
- Oynaklık kıyasları: GARCH(1,1), VIX (Nasdaq), Deribit DVOL (BTC)
- Eğitimde etkenlerin gelecek değerleri olarak gerçekleşmiş tarihsel değerler kullanılır; tahminde Modül G'nin veya kullanıcının değerleri girilir ("bilinen gelecek" yaklaşımı). Bu sayede "faiz −1,5 puan inerse" sorusuna model doğrudan cevap verir.
- Baseline'lar: MLP, GRU, "her zaman yükselir" saf model, lojistik regresyon
- Her deney MLflow'a yazılır: parametreler, metrikler (accuracy, F1, ROC-AUC, Brier), grafikler, model dosyası
- Ablation deneyleri: sentimentli/sentimentsiz, seçimli/seçimsiz, rejimli/rejimsiz
- Etken önem: SHAP + permutation importance, varlık bazında grafik

### Katman 3 — Model kaydı (MLflow Model Registry)
- Aşamalar: `None` → `Staging` (aday) → `Production` (şampiyon) → `Archived`
- Production'a geçen model otomatik ONNX'e çevrilir

### Katman 4 — Servis (Python FastAPI)
- FastAPI + Uvicorn; Production modeli ONNX Runtime ile çalıştırır (PyTorch sunucuda yüklenmez, bellek düşük kalır)
- Analiz kodu (`src/analiz`, `src/rapor`) doğrudan içe aktarılır; aynı kod hem rapor hem API için kullanılır
- Uç noktalar: `/tahmin` (varlık × ufuk olasılıkları), `/makro` (Modül G), `/senaryo` (Modül E), `/soz-testi` (Modül D), `/iddialar` (Modül H), `/haber-iklimi` (Modül I), `/donem-benzerligi?ay=YYYY-MM`, `/karne` (model karnesi), `/fiyat?varlik=&aralik=`
- Doğrulama: Pydantic şemaları; otomatik API belgesi `/docs` (OpenAPI)
- Arayüz: FastAPI'nin sunduğu statik sayfalar; fiyat grafiği TradingView Lightweight Charts, analiz grafikleri Chart.js
- Testler: pytest + FastAPI TestClient

### Katman 5 — Tahmin defteri ve değerlendirme (Prefect akışları)
- `tahmin_akisi` (her gün): Production modelle 12 tahmin üretir; tahmin, o günün özellikleri, SHAP değerleri, model sürümü PostgreSQL `tahmin_defteri` tablosuna yazılır, asla güncellenmez
- `degerlendirme_akisi` (her gün): süresi dolan tahminleri gerçekle karşılaştırır, doğru/yanlış işaretler
- Hata analizi: yanlış tahminde tahmin günü ↔ sonuç günü arası en çok değişen etkenler bulunur, aradaki haberler FinBERT'ten geçer; yanlış 3 sınıftan birine atanır: haber şoku / rejim değişimi / model hatası

### Katman 6 — İzleme (Evidently + PostgreSQL + Grafana)
- Veri kayması: güncel özellik dağılımı eğitim verisiyle kıyaslanır (Evidently DatasetDriftMetric, ColumnDriftMetric)
- Model karnesi: son 30 sonuçlanmış tahminde doğruluk, Brier skoru, kalibrasyon (model "%70 eminim" dediğinde 10'da ~7 tutuyor mu)
- Grafana panosu: karne, kayma alarmı, hata sınıflarının dağılımı

### Katman 7 — Otomatik yeniden eğitim (Prefect akışı: `yeniden_egitim_akisi`)
- Haftada bir: genişleyen pencereyle aday model eğitilir → son 8 haftada şampiyonla kıyaslanır → daha iyiyse Production'a alınır
- Kayma alarmı varsa haftayı beklemeden tetiklenir
- Her terfi ve red MLflow'a gerekçesiyle yazılır

### Katman 8 — En iyi uygulamalar
- Docker Compose: PostgreSQL, MLflow, Prefect, Grafana, backend tek komutla kalkar
- GitHub Actions: her push'ta pytest birim testleri, lint (ruff), küçük veriyle eğitim duman testi
- Makefile: `make veri`, `make egit`, `make simulasyon`, `make up`

## 3. Modül G — Makro Tahmin: 12 ay sonra faiz ve enflasyon (en yüksek öncelik)

Soru: Haberlere ve verilere göre 12 ay sonra Fed faizi yüzde kaç olacak, yıllık enflasyon yüzde kaç olacak?

### 3.1 Metin sinyalleri (deep learning, hazır modeller)
- **Fed şahin/güvercin skoru:** FOMC açıklamaları, tutanakları ve konuşmaları `gtfintechlab/FOMC-RoBERTa` ile cümle cümle sınıflandırılır (şahin = sıkılaştırma, güvercin = gevşeme, nötr). Belge skoru = (şahin − güvercin) / cümle sayısı. Kaynak çalışmada bu skor bir sonraki yıllık CPI değişimiyle 0,54 korelasyonlu (Powell döneminde 0,81), 1 yıllık tahvil faizini anlamlı açıklıyor.
- **Enflasyon haber endeksi:** Enflasyonla ilgili haber başlıkları "enflasyon yükselecek / düşecek / nötr" diye sınıflandırılır (FinBERT veya Fin-RoBERTa ince ayarı; InflaBERT yaklaşımı), aylık ortalama alınır.

### 3.2 Sayısal sinyaller
- Güncel faiz (FEDFUNDS), 1 ve 2 yıllık tahvil faizi (DGS1, DGS2: piyasanın faiz beklentisini taşır), enflasyon trendi (CPI), piyasa enflasyon beklentisi (T5YIE), hane beklentisi (MICH), işsizlik (UNRATE), petrol (CL=F)

### 3.3 Model
- Aylık veri (1996+, ~350 ay). Küçük LSTM/GRU
- Tahmin edilen etkenler (varlıkları düşüren/yükselten veriler): Fed faizi, yıllık enflasyon, reel faiz, dolar endeksi, likidite (M2 değişimi), risk iştahı (VIX)
- Ufuklar: 1 ay, 3 ay, 12 ay. Her etken × ufuk için yön (↑ / ↓ / sabit) ve değer
- Tek sayı değil aralık verir: quantile loss ile P10 / P50 / P90. Örnek ekran: "12 ay sonra faiz: %3,25 (aralık %2,75 – %3,75)"
- Öncelik: faiz ve enflasyon zorunlu; dolar, M2, VIX süre kalırsa (yoksa son değer sabit kabul edilir)
- Kıyas modelleri (bunları geçmek zorunda):
  1. Değişmez model: 12 ay sonra bugünkü değer
  2. Piyasa beklentisi: faiz için 1 yıllık tahvil faizi, enflasyon için T5YIE / MICH
  3. Ridge regresyon ve XGBoost (aynı girdilerle)
- Ablation: metin sinyalli ve metin sinyalsiz model; "haberler tahmini ne kadar iyileştiriyor" sorusunun cevabı
- Metrikler: MAE (puan), aralık kapsama oranı (gerçek değer P10-P90 arasına %80 düşüyor mu)

### 3.4 Sisteme bağlanması
- Modül E senaryo girdilerini (faiz değişimi, enflasyon değişimi) otomatik doldurur; kullanıcı isterse değiştirir
- Modül B'ye özellik olarak girer
- Kendi tahmin defteri var: her FOMC toplantısı ve CPI açıklamasından sonra yeni tahmin; 12 ay dolunca gerçekle kıyas, karne
- Prefect `makro_akisi`: FOMC metni veya yeni CPI geldiğinde tetiklenir

### 3.5 Dürüst beklenti
- Literatür: haber metni en çok kriz dönemlerinde katkı yapıyor (Bank of England), güçlü bir kıyas modeline eklenince katkı küçük kalabiliyor (InflaBERT çalışmasında anlamlı değil). Piyasa beklentisini (tahvil faizi) yenmek zor.
- Başarı tanımı: değişmez modeli geçmek, piyasa beklentisine yakın olmak, kriz dönemlerinde (2020-2022) metin sinyalinin katkısını göstermek.

## 4. Analiz modülleri (sistemin üstünde çalışan özellikler)

- **A — Haber etkisi:** FinBERT sentiment ↔ 1/3/7 günlük getiri korelasyonu, büyük haber günü grafikleri (BTC odaklı)
- **B — Yön tahmini:** Katman 2'deki çok görevli LSTM
- **C — Olay analizi:** 6 ABD seçimi (2004-2024) ve reel faiz dönemlerinde 3 varlık; faiz döngüsü derinliği; enflasyon beklenti sürprizi (en son öncelik)
- **D — Piyasa sözleri testi:** 4 şablon, tarihsel doğruluk yüzdesi + grafik
- **E — Tahmin sayfası (3 adımlı sihirbaz, bkz. 1.1):** Adım 1 sistemin etken tahminleri ve gerekçe haberleri; Adım 2 kullanıcının görüşü (katılıyorum / kendi değeri, seçime kalan ay, opsiyonel sürpriz senaryosu); Adım 3 her varlık × ufuk için yükseliş/yatay/düşüş olasılığı + beklenen yüzde değişim + oynaklık, sistem vs kullanıcı farkı, tarihsel benzer dönem istatistiği, korelasyon ısı haritası
- **Bulut grafiği:** varsayılan ±%5 ve ±%10 fiyat bantları + her bandın olasılığı + P50 medyan; olasılık bantları (%50, %80, %90) ayarlardan; sistem ve kullanıcı senaryosu üst üste; yakınlaştırma/kaydırma; 1 saat-1 ay zaman ölçeği; olay işaretleri. Kütüphane TradingView Lightweight Charts. Tüm şartlar: `docs/ARAYUZ_GEREKSINIMLERI.md`
- **Oynaklık takvimi:** önümüzdeki 1-3 ay için gün gün beklenen hareket genişliği; olay günleri vurgulu
- **C+ — Dönem benzerliği ve senaryolar:** aylık akış `veri → src/analiz/donem_benzerligi.py → kutuphane/ → src/rapor/donem_raporu.py → raporlar/donem_benzerligi_{ay}.html`. Benzer dönemlerin kendi aralarında karşılaştırması, 4 senaryo ve olasılıkları, destekleyen ve zayıflatan göstergeler. Backend uç noktası: `/donem-benzerligi?ay=YYYY-MM` (JSON). Prefect `aylik_donem_akisi`: her ay CPI açıklandıktan sonra çalışır
- **H — İddia kütüphanesi ve iddiayla ayarlı tahmin:** ekibin kabul ettiği iddialar (YAML, git'te) → Modül D ile geçmiş testi → onay → koşul gerçekleşince olasılık ve bulut kontrollü ağırlıkla (en fazla 0,50) iddia yönüne kayar → canlı karne, tutmayan iddianın ağırlığı otomatik düşer. Ayrıntı: `docs/IDDIA_KUTUPHANESI.md`. Plan: 10. haftada Modül D ile birlikte
- **I — Haber iklimi benzerliği:** her ay için haber iklimi vektörü → bugüne en benzer 10 geçmiş ay → onlardan sonraki getiriler → walk-forward'da öğrenilmiş ağırlıkla (en fazla 0,30; H ile toplam 0,50) tahmine katılır; ters nedensellik kontrolü zorunlu. Ayrıntı: `docs/HABER_IKLIMI.md`. Plan: 4. hafta haber hattıyla birlikte veri, 7. hafta B ile birleşim
- **F — Model karnesi:** Katman 5-6'nın ekranı: son tahminler, doğru/yanlış, yanlışların nedeni

## 4. Walk-forward simülasyon (raporun ana sonuçları)

- Aynı günlük döngü (veri → tahmin → değerlendirme → haftalık yeniden eğitim) 2018-2025 verisinde gün gün oynatılır; model her gün sadece o güne kadarki veriyi görür
- Sonuç: yüzlerce sonuçlanmış tahmin, gerçekçi karne, hata sınıfı dağılımı, yeniden eğitimin katkısı (sabit model vs kendini güncelleyen model)
- Canlı sistem son haftalarda çalışır; 1 haftalık tahminlerle sunumda canlı demo yapılır

## 5. Klasör yapısı

```
bitirme_projesi/
├── README.md
├── Makefile
├── docker-compose.yml
├── requirements.txt
├── .github/workflows/ci.yml
├── docs/                    KARARLAR, GEREKSINIMLER, PROJE_PLANI, ARASTIRMA
├── data/                    ham ve işlenmiş veri (git dışı)
├── notebooks/               keşif ve analiz (Modül A, C, D grafikleri)
├── src/
│   ├── veri/                indirme, doğrulama, özellik üretimi
│   ├── model/               LSTM, baseline'lar, eğitim, SHAP
│   ├── akislar/             Prefect akışları (veri, tahmin, değerlendirme, yeniden eğitim)
│   ├── izleme/              Evidently raporları, karne metrikleri
│   └── simulasyon/          walk-forward oynatma
├── backend/                 FastAPI uygulaması (API + ONNX Runtime + statik arayüz sayfaları)
├── grafana/                 pano tanımları
└── tests/                   birim ve entegrasyon testleri
```

## 6. Haftalık plan (12 hafta)

| Hafta | İş |
|---|---|
| 1 | Klasör yapısı, Docker Compose (PostgreSQL, MLflow, Prefect, Grafana), CI iskeleti |
| 2 | Veri hattı: indirme + doğrulama + özellik üretimi, Prefect `veri_akisi`; Fed metinlerinin indirilmesi; keşif grafikleri |
| 3 | Modül C: seçim, faiz döngüsü, reel faiz analizleri (erken somut çıktı) |
| 4 | Metin hattı: FOMC-RoBERTa şahin/güvercin skoru, enflasyon haber endeksi, FinBERT kripto sentiment (Modül A) |
| 5 | Modül G: faiz ve enflasyon 12 ay tahmin modeli, kıyas modelleri, ablation |
| 6-7 | Modül B: çok görevli LSTM (Modül G çıktıları girdi), baseline'lar, MLflow, ablation, SHAP |
| 8 | Tahmin defteri (G ve B) + değerlendirme akışı + hata analizi |
| 9 | Walk-forward simülasyon 2018-2025, champion/challenger yeniden eğitim |
| 10 | Model Registry → ONNX → FastAPI servis; Modül D, E, G uç noktaları ve arayüz |
| 11 | Evidently kayma izleme, Grafana karne panosu, canlı sistemi başlat |
| 12 | Rapor + sunum + canlı demo |

## 7. Riskler ve önlemler

| Risk | Önlem |
|---|---|
| Canlı sistemde 12 haftada az sonuçlanmış tahmin | Walk-forward simülasyon (K32); canlıda 1 haftalık ufuk |
| Araç sayısı fazla, kurulum zaman yer | Docker Compose ilk hafta; Zoomcamp örnek dosyaları uyarlanır |
| CryptoPanic geçmiş haber vermez | Geçmiş için PreBit Kaggle veri seti |
| Yön doğruluğu düşük | %55-60 başarı sayılır; ablation ve kalibrasyonla katkı gösterilir |
| Senaryo kesişiminde çok az geçmiş dönem kalır | Uyan dönem sayısı ekranda gösterilir; 3'ün altındaysa "yetersiz örnek" uyarısı |
| GPU yok | Model küçük; Colab ücretsiz GPU yedek |
| Süre daralır | Öncelik sırası: veri hattı → G → B → tahmin defteri → simülasyon → servis → izleme → E → D → sürpriz analizi |
| Makro tahmin piyasa beklentisini yenemez | Başarı tanımı değişmez modeli geçmek + kriz dönemlerinde metin katkısı; piyasa beklentisi kıyas olarak dürüstçe raporlanır |
| Aylık veri az (~350 örnek), DL ezberler | Küçük model, dropout, erken durdurma; Ridge/XGBoost ile kıyas zorunlu |
| FOMC-RoBERTa lisansı CC BY-NC 4.0 | Akademik, ticari olmayan kullanım; uygun |

## 8. İlk yapılacaklar

1. FRED API anahtarı al (fred.stlouisfed.org, ücretsiz) → `FRED_API_KEY`
2. CryptoPanic token al (cryptopanic.com/developers/api, ücretsiz)
3. Kaggle'dan PreBit veri setini indir
4. Docker Desktop kur
5. GitHub repo erişimini Claude'a ver, iskelet push'lansın
