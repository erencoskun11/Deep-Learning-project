# Arayüz ve Grafik Gereksinimleri

Tarih: 23 Ekim 2026. Bu dosya fiyat grafiği ve tahmin bulutuyla ilgili tüm şartların tek kaynağıdır. Kararlar: `KARARLAR.md` K55, K57-K62.

## 1. Tahmin bulutu (bantlar)

### 1.1 Varsayılan gösterim: fiyat bantları
- **A1.** Grafik varsayılan olarak bugünkü fiyata göre iki dar bant gösterir:
  - **±%5 bandı** (koyu renk)
  - **±%10 bandı** (açık renk)
- **A2.** Her bandın yanında, fiyatın o bandın içinde kalma olasılığı yazar. Örnek: "1 ay sonra fiyatın ±%5 içinde kalma olasılığı %41, ±%10 içinde %68".
- **A3.** Bu olasılıklar modelin quantile çıktılarından (P5-P95) hesaplanır; ayrı bir model gerekmez.
- **A4.** Ortada medyan (P50) tahmin çizgisi her zaman görünür.

### 1.2 Ayarlardan açılabilen gösterim: olasılık bantları
- **A5.** Kullanıcı isterse "olasılık bantları" moduna geçer: %50 bant (P25-P75) ve %80 bant (P10-P90).
- **A6.** %90 bant (P5-P95) varsayılan olarak kapalıdır; sadece ayarlardan açılır.
- **A7.** Hangi bantların görüneceği tek tek açılıp kapatılabilir (onay kutuları).

### 1.3 Senaryo karşılaştırma
- **A8.** Sistem senaryosu mavi, kullanıcı senaryosu turuncu bulut olarak üst üste çizilebilir.
- **A9.** Kullanıcı senaryosu kesikli çizgiyle de ayrılır (renk körlüğü için renge ek ikinci işaret).

### 1.4 İddiayla ayarlı bulut (Modül H)
- **A32.** "Saf model" ve "İddiayla ayarlı" bulutlar seçilebilir; varsayılan iddiayla ayarlı, saf model medyanı kesikli çizgiyle üstte.
- **A33.** Grafiğin üstünde etiket: "Bu tahmin IDD-001 ile ayarlandı (etkin ağırlık %25)"; tıklayınca iddianın test sonucu ve canlı karnesi açılır.
- **A34.** Aktif iddialar onay kutularıyla tek tek kapatılabilir; kapatınca grafik anında güncellenir.
- **A35.** Çelişen iddialar aynı anda aktifse uyarı gösterilir.

## 2. Yakınlaştırma ve zaman ölçeği

- **A10.** Grafik fare tekerleği / iki parmakla yakınlaştırılabilir, sürükleyerek kaydırılabilir.
- **A11.** Çift tıklama veya "Sıfırla" düğmesi görünümü varsayılana döndürür.
- **A12.** Mum/çubuk aralığı seçilebilir: **1 saat, 4 saat, 1 gün, 1 hafta, 1 ay**.
- **A13.** Hızlı aralık düğmeleri: **1G, 1H, 1A, 3A, 6A, 1Y, 5Y, Tümü**.
- **A14.** Aralık değişince eksen etiketleri otomatik uyum sağlar (saatlik görünümde saat:dakika, aylık görünümde ay-yıl).
- **A15.** Fiyat ekseni doğrusal veya logaritmik seçilebilir (BTC'nin uzun geçmişi logaritmikte okunur).
- **A16.** Fare imleci üzerinde çapraz çizgi ve bilgi kutusu: tarih, fiyat, varsa o noktadaki medyan tahmin ve bant değerleri.

### 2.1 Saatlik görünümün sınırı
- **A17.** Tahmin bulutu en kısa 1 haftalık ufuktan başlar (model saatlik tahmin yapmaz). Saatlik ve 4 saatlik görünümde geçmiş fiyat saatlik çizilir; bulut günlük çözünürlükte devam eder.
- **A18.** Saatlik veri kaynakları: BTC için Binance API (tam geçmiş), Nasdaq ve altın için yfinance (saatlik veride son ~2 yıl sınırı var). Daha eski dönem günlük veriyle gösterilir.

## 3. Grafik üzerindeki işaretler

- **A19.** Tarihi bilinen olaylar dikey işaretle gösterilir: FOMC, CPI açıklaması, ABD seçimi, BTC halving. Simge üstüne gelince olay adı ve tarihi çıkar.
- **A20.** "Bugün" çizgisi dikey kesikli çizgi olarak gösterilir.
- **A21.** Oynaklık takvimi grafiğin altında ince bir şerit olarak gösterilir; beklenen hareketin normalden yüksek olduğu günler koyu renkle vurgulanır.
- **A22.** Geçmiş tahminler (tahmin defterinden) istenirse gösterilir: "3 ay önce sistem bu bulutu çizmişti, fiyat buraya geldi". Karne ekranıyla bağlantılıdır.

## 4. Genel arayüz şartları

- **A23.** Üç varlık için ayrı sekme veya yan yana küçük grafikler; bir varlığa tıklayınca büyük grafik açılır.
- **A24.** Açık ve koyu tema desteği.
- **A25.** Mobil ekranda düzgün görünür; dokunmatik yakınlaştırma çalışır.
- **A26.** Her tahmin ekranında "Senaryo analizidir, yatırım tavsiyesi değildir" notu bulunur.
- **A27.** Sayılar Türkçe biçimde gösterilir (ondalık virgül: %3,25).

## 4.1 Dönem benzerliği sayfası

Veri: `kutuphane/bulgular/donem_benzerligi_{ay}.json`. Üretici: `src/rapor/donem_raporu.py`. Örnek: `raporlar/donem_benzerligi_2026-08.html`.

- **A36.** Üstte tek cümlelik özet: "Bugüne en çok benzeyen dönem X (uzaklık Y)".
- **A37.** Uzaklık grafiği: 1973'ten bu yana her ayın bugüne uzaklığı (çizgi; düşük değer = benzer). En benzer 5 dönem turuncu noktayla ve ay-yıl etiketiyle işaretlenir. Yakın etiketler üst üste binmez, kenardaki etiketler kesilmez. İmleçle ay ve uzaklık görülür.
- **A38.** Bugünün durumu tablosu: her gösterge için bugünkü değer ve tarihsel yüzdelik; 85 ve üstü veya 15 ve altı "aykırı" rozetiyle işaretlenir.
- **A39.** Benzer dönemler tablosu: her dönemin uzaklığı ve 5 grup için (enflasyon, faiz, hisse/risk, altın, dolar) "çok benzer / benzer / farklı" renkli rozetleri.
- **A40.** "O dönemlerden sonra ne oldu" tablosu: S&P ve altın için 3 ve 12 ay, 10Y faiz ve enflasyon için 12 ay; altında benzerlik ağırlıklı ortalama ve yükseliş oranı.
- **A41.** Dönemlerin kendi aralarında karşılaştırması: bugün ve 5 dönem için uzaklık matrisi (renk: yeşil yakın, turuncu orta, kırmızı uzak). Altında üç cümle: en benzer çift, en farklı çift ve dönemleri birbirinden en çok ayıran göstergeler.
- **A42.** Senaryo kartları: 4 senaryo olasılığa göre sıralanır. Her kartta olasılık (büyük sayı ve çubuk), senaryodaki dönemler, tipik 12 ay sonrası, bugünkü göstergelerden senaryoyu destekleyenler (+) ve zayıflatanlar (−) z-skorlarıyla gösterilir.
- **A43.** Kartların üstünde 12 ve 3 aylık yükseliş olasılıkları (S&P, altın) yazılır; altında olasılık hesabına giren 10 dönemin tablosu bulunur.
- **A44.** Otomatik çıkarımlar listesi: tutarlı ve karışık sonuçlar, dağınıklık uyarısı, en olası iki senaryo, aykırı göstergeler, yakın geçmiş notu, enflasyon şoku uyarısı.
- **A45.** Açık ve koyu temada, mobil genişlikte (380 px) yatay taşma olmadan çalışır. Sayfa ayrıca tek dosya HTML olarak dışa aktarılabilir; çevrimdışı kullanım için Chart.js sayfaya gömülebilir (`--chartjs`).

## 4.2 Koşullu hareket tablosu (ana sayfa)
- **A46.** Eşik (%3/5/10/20) ve dönem (son 20 yıl / tüm geçmiş) seçicileri; seçim değişince tablo API'den yenilenir.
- **A47.** Satır = varlık; sütunlar: olay sayısı, önce %X yükseliş, önce %X daha düşüş, rastgele günden yükseliş (kıyas), 3 ayda +%X ve −%X görülme, şu an zirveden uzaklık (koşul aktifse kırmızı ve "koşul aktif").
- **A48.** Vekil veri kullanıldıysa varlık adının yanında küçük not; altta otomatik yorum cümleleri ve veri notları.

## 4.4 Dil ve hata gösterimi
- **A53.** Üst barda TR/EN düğmesi; seçim hatırlanır; sayfa yenilenmeden tüm metinler ve API verileri yeni dilde gelir.
- **A54.** Sayı biçimi dile göre: Türkçede ondalık virgül, İngilizcede nokta.
- **A55.** Hata kutusu: kırmızı çerçeve, "Hata" başlığı, mesaj, parantez içinde kod, istek numarası. Ağ hatası da aynı kutuyla.
- **A56.** Tahmin sayfası (`/sayfa/tahmin`): son 36 ay fiyat + 12 aylık bulut grafiği (%50 ve %90 bant, ortanca); ufuk tablosu (olasılık, ortanca, %90 aralık, ±%5/±%10 düşüş/yatay/yükseliş, seçilen model, kapsama); her ufuk için tek cümlelik yorum.
- **A57.** "Geçmiş test" grafiği: seçilen ufukta son 36 test ayının gerçekleşeni ve %90 bandı; bant dışı noktalar kırmızı.
- **A58.** Model karnesi tablosu: tüm modellerin becerisi ve kapsaması, seçilen model kalın; "Modelleri eğit" düğmesi arka planda çalışır ve durumu gösterir.

## 5. Teknoloji

- **A28.** Ana fiyat grafiği: **TradingView Lightweight Charts** (açık kaynak, Apache 2.0). Yakınlaştırma, kaydırma, zaman ölçeği ve çapraz çizgi hazır gelir; bantlar alan serisi veya bant eklentisiyle çizilir.
- **A29.** Yedek seçenek: Chart.js + `chartjs-plugin-zoom` (bant dolgusu `fill: '-1'`).
- **A30.** Korelasyon ısı haritası, karne grafikleri ve diğer analiz grafikleri: Chart.js.
- **A31.** Grafik verisi backend'den (`/fiyat?varlik=BTC&aralik=1h`, `/tahmin?varlik=BTC`) JSON olarak gelir; aralık değişince sadece ilgili veri yeniden çekilir.
- **A59.** Piyasa sayfası (`/sayfa/piyasa`): varlık listesi + büyük fiyat paneli + aralık sekmeleri + gradyanlı grafik + dönem kutucukları + istatistik kartları (K119).
- **A60.** Karşılaştır sayfası (`/sayfa/karsilastir`): varlık çipleri, normalize grafik, getiri/risk tablosu, korelasyon ısı tablosu, otomatik yorum; altında yatırım hesaplayıcı (K121-K122).
- **A61.** Senaryo sayfası: her girdi için onay kutusu + kaydırıcı + sayı kutusu, geçmiş bant göstergesi, açıklama, tek başına eşleşme sayısı, hazır senaryolar, canlı sonuç ve çubuk grafik (K123-K124).
- **A62.** Dönem benzerliği sayfası: zaman kaydırıcısı, grup çipleri, analog sayısı, 4 özet kartı, iki "sonraki 12 ay" grafiği, analog tablosu, senaryo çubukları, gösterge tablosu, uzaklık eğrisi (K125).
- **A63.** Ana sayfa: piyasa özet kartları (fiyat, 1A rozet, mini grafik, 1Y değişim, 12 ay yükselme olasılığı) ve "Şimdi güncelle" paneli (K126).
- **A64.** Koşullu hareket sayfası: varlık kartları + yığılmış olasılık çubuğu + ufuk grafiği + olay zaman çizgisi + olay listesi (K128).
- **A65.** Göstergeler sayfası: kartlarda yüzdelik çubuğu ve seviye etiketi; üstte normal bantlı uzun geçmiş grafiği (K129).

