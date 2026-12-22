# Makro Tahmin + Varlık Tahmini MLOps Sistemi (Deep Learning Bitirme Projesi)

Haberlerden ve verilerden önümüzdeki 1 ay, 3 ay, 6 ay ve 12 ayın ABD faiz ve enflasyonunu tahmin eden; bu tahmine ve kullanıcının görüşüne göre Nasdaq-100 ve S&P 500'ün (ana varlıklar) ve altın ile BTC'nin (ikincil) yönünü ve yüzde değişimini veren; her gün kendini gerçekle karşılaştırıp yeniden eğiten deep learning MLOps sistemi.

## Derin öğrenme kısmı (Keras)

Projenin derin öğrenme dersi için hazırlanan kısmı iki modelden oluşur. İkisi de Keras 3 ile yazıldı (arka uç PyTorch) ve aynı girdiyi kullanır: son 20 işlem gününün 64×60 piksellik gri tonlu fiyat grafiği (günlük çubuklar, 20 günlük ortalama çizgisi, altta hacim).

| Model | Dosya | Soru | Sayfa |
|---|---|---|---|
| Grafik sınıflandırma (LeNet-5 tipi CNN) | `src/model/siniflandirici.py` | Sonraki 20 günde düşüş / yatay / yükseliş? | `/sayfa/siniflandirma` |
| Düşüş riski (grafik + 14 sayısal gösterge, çok girdili) | `src/model/risk_modeli.py` | Sonraki 20 günde sert düşüş olur mu? | `/sayfa/risk_modeli` |

Görüntüler `src/model/grafik_veri.py` içinde fiyat verisinden üretilir. Değerlendirme: 2020 öncesi veride araya 30 gün boşluk bırakılan 5 katlı bloklu çapraz doğrulama, 2020 sonrası hiç dokunulmayan test. CNN'in yanında taban oran, KNN, lineer softmax, MLP ve lojistik regresyon da aynı veride çalıştırılır. Risk modelinde Grad-CAM ısı haritaları üretilir.

```
docker compose exec backend python -m src.model.siniflandirici
docker compose exec backend python -m src.model.risk_modeli
docker compose exec backend pytest -q tests/test_siniflandirici.py tests/test_risk_modeli.py
```

Hızlı deneme için komutların sonuna `--hizli` eklenebilir. Sonuçlar `kutuphane/bulgular/siniflandirma.json` ve `kutuphane/bulgular/risk_modeli.json` dosyalarına yazılır, sayfalar bu dosyaları okur.

## Hızlı başlangıç (Docker)

Gereksinim: Docker Desktop.

```
docker compose up -d --build
```

| Adres | Ne |
|---|---|
| http://localhost:8000 | Arayüz (ana sayfa, dönem benzerliği raporu, fiyat grafiği) |
| http://localhost:8000/docs | API belgesi (OpenAPI) |
| http://localhost:5000 | MLflow (deney ve model kaydı) |
| http://localhost:4200 | Prefect (akışlar) |
| http://localhost:3000 | Grafana (admin / admin) |
| localhost:5432 | PostgreSQL (proje / proje) |

Toplam bellek sınırı yaklaşık 4 GB (servis başına `docker-compose.yml` içinde; backend 2,5 GB, FinBERT ve LSTM için). Sunucuya kurulum: `docs/KURULUM.md`.

| make | Komut (make yoksa) |
|---|---|
| `make up` | `docker compose up -d --build` |
| `make down` | `docker compose down` |
| `make logs` | `docker compose logs -f backend` |
| `make test` | `docker compose exec backend pytest -q` |
| `make analiz` | `docker compose exec backend python -m src.akislar.aylik_donem_akisi` |
| `make veri` | `python src/veri_cek.py` (bilgisayarında, Docker dışında) |
| `make model` | `docker compose exec backend python -m src.model.temel` (temel modelleri eğitir, ~5 dk) |

`backend/`, `src/`, `data/`, `kutuphane/`, `raporlar/` klasörleri konteynere bağlıdır: kodu değiştirince API kendiliğinden yeniden yüklenir.

## Veri indirme

```
pip install pandas yfinance
python src/veri_cek.py
```

Üç kaynaktan `data/ham/` altına indirir: GitHub açık veri setleri (aylık, 1833+), FRED (anahtarsız CSV: Fed faizi, CPI, 10Y reel faiz, M2, işsizlik, kredi spread'i, beklentiler), Yahoo (BTC, Nasdaq-100, altın vadeli, S&P günlük). Tek kaynak için: `python src/veri_cek.py fred`.

## Ana akış (3 adım)

1. **Sistem etkenleri tahmin eder:** Fed faizi, enflasyon, reel faiz, dolar, likidite, risk iştahı; 1/3/6/12 ay; aralıkla ve gerekçe haberleriyle
2. **Kullanıcı görüşünü verir:** katılır veya kendi değerini girer, seçime kalan ayı belirtir
3. **Varlık tahmini:** BTC / altın / Nasdaq için yön olasılığı + beklenen yüzde değişim; sistem ve kullanıcı senaryosu yan yana

Sonra her tahmin kayda geçer, süresi dolunca gerçekle kıyaslanır, yanlışların nedeni analiz edilir, model haftalık yeniden eğitilir.

## Modüller

| Modül | İş | Durum |
|---|---|---|
| Veri hattı | Yahoo/FRED/GitHub indirme, 24 saatte bir otomatik, en güncel kaynak seçimi | Çalışıyor |
| Piyasa / Karşılaştır | Fiyat, % değişim, bulut grafiği, korelasyon, "yatırsaydım" hesabı | Çalışıyor |
| C+ — Dönem Benzerliği | Her ay seçilebilir, grup seçimi, son 3 ay gidişatı, gerçekleşenle kıyas | Çalışıyor |
| C — Koşullu hareket | 1 haftada %X düşüş sonrası eski seviyeye dönüş / ek düşüş; petrol şoku sonrası varlık tepkisi | Çalışıyor |
| Senaryo | 6 soru + "fark etmez", geçmişte aynı koşullar | Çalışıyor |
| B — Varlık tahmini (temel) | Günlük model: 1/3/6/12 ay, %50/%90 aralık, sert düşüş riski + kalibrasyonu, zımni oynaklık (VXN/GVZ/DVOL) aralık ayarı, bant şeridi, rejim uyarısı, dönem testi | Çalışıyor (yön zayıf; aralıklar çoğunlukla kalibre; düşüş riski Nasdaq 1a'da becerili) |
| Sinyal katmanı | Benzer dönem, haber tonu 7/30 gün, iyi/kötü haber, Fed/likidite/petrol tonu, haber iklimi, likidite ölçüleri tek tek geçmişte test edilir; yalnız işe yarayan tahmine girer; aralık genişletme testi | Çalışıyor |
| Likidite | Fed net likiditesi, M2, Euro M2, stablecoin; geçmiş rejim analizi; 3/12 ay tahmini; likidite haberleri | Çalışıyor (ABD M2 FRED'e bağlı) |
| F — Model karnesi | İleri yürüyen isabet tablosu, doğru/yanlış listesi, canlı defter | Çalışıyor |
| G — Makro tahmin | Fed faiz beklentisi; 10Y faiz, enflasyon, reel faiz 1/3/6/12 ay tahmini | Çalışıyor (beceri ≈ 0, aralıklar kalibre) |
| A — Haberler | Google News (91 gün geri doldurma) + GDELT (2017+ ton geçmişi) + RSS, FinBERT puanı, 0–100 haber havası, 22 kurumun görüşü ve hedef defteri | Çalışıyor |
| B — Derin model | Çok görevli LSTM + topluluk, şampiyonla yarış | Çalışıyor (yalnız topluluk 3 yerde kazandı) |
| I — Haber iklimi | 8 konunun ton vektörüne göre benzer aylar; sinyal katmanında test edilir | Çalışıyor |
| D / H — Piyasa sözleri, iddia kütüphanesi | YAML iddialar, 5 koşul tipi, geçmiş testi, duyarlılık, şu an aktif mi, tahmine sınırlı ağırlık, sayfadan ekleme/aç-kapa | Çalışıyor |
| MLOps | MLflow kaydı, tahmin defteri + izleme metrikleri PostgreSQL'de, Grafana panosu (otomatik), 24 saatte bir güncelleme | Çalışıyor (sunucuya taşıma rehberi hazır) |

## Klasör yapısı

```
backend/          FastAPI uygulaması (app/main.py, rotalar/, statik/)
src/analiz/       analizler (donem_benzerligi, kosullu_hareket, petrol_soku, iddialar, senaryo)
src/model/        tahmin modelleri (gunluk, temel, derin, makro, sinyal_katmani, haber_ayari, donem_testi, izleme) ve Keras modelleri (grafik_veri, siniflandirici, risk_modeli)
src/haber/        haber toplama, FinBERT/sözlük puanı, kurumlar, GDELT ton geçmişi, haber iklimi
src/veri/         varlık kaydı (varliklar), likidite
src/rapor/        rapor üreticileri (donem_raporu.py)
src/akislar/      Prefect akışları
src/veri_cek.py   veri indirme
kutuphane/        modelin okuduğu bilgi kütüphanesi (ozellikler/, bulgular/, tahminler/, iddialar/)
raporlar/         otomatik üretilen raporlar
data/ham/         ham veri
docker/           PostgreSQL şeması, Grafana ayarları
tests/            pytest
docs/             kararlar, gereksinimler, plan, araştırma
```

## MLOps

MLflow (deney + model kaydı) · Prefect (günlük akışlar, haftalık yeniden eğitim) · Evidently + PostgreSQL + Grafana (izleme) · ONNX + FastAPI (servis) · Docker Compose · GitHub Actions (CI)

## Belgeler

- `docs/TESLIM_RAPORU.md` — bitirme projesi teslim raporu (özet, yöntemler, sonuçlar)
- `docs/KARARLAR.md` — tüm kararlar ve gerekçeleri
- `docs/GEREKSINIMLER.md` — madde madde gereksinimler
- `docs/PROJE_PLANI.md` — mimari, katmanlar, 12 haftalık plan
- `docs/ARASTIRMA.md` — örnek alınan projeler ve makaleler
- `docs/ARAYUZ_GEREKSINIMLERI.md` — grafik ve arayüz şartları
- `docs/IDDIA_KUTUPHANESI.md`, `docs/HABER_IKLIMI.md` — Modül H ve I
- `kutuphane/README.md` — bilgi kütüphanesi şeması
