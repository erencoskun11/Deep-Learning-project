# Gereksinimler

Tarih: 23 Ekim 2026. Proje sahibinin isteklerinin madde madde kaydı. Gerekçeler: `docs/KARARLAR.md`.

## İş gereksinimleri

### Veri
- **G1.** BTC, altın ve Nasdaq-100 fiyat verisi internetten otomatik indirilecek (Nasdaq 1985+, altın 2000+, BTC 2014+).
- **G2.** ABD faiz, enflasyon, reel faiz, dolar endeksi, para arzı, VIX, tahvil faizleri, işsizlik ve petrol verisi indirilecek.
- **G3.** Kripto haberleri, finans/enflasyon haberleri ve Fed metinleri (FOMC açıklama, tutanak, konuşma) toplanacak.

### Etken (makro) tahmini — en yüksek öncelik
- **G4.** Sistem haberlere ve verilere göre önümüzdeki 1 ay, 3 ay, 6 ay ve 12 ayda Fed faizinin ve yıllık enflasyonun yüzde kaç olacağını tahmin edecek.
- **G5.** Varlıkları düşüren/yükselten diğer etkenlerin (reel faiz, dolar, likidite, risk iştahı) yönü de aynı ufuklarda tahmin edilecek.
- **G6.** Her etken tahmini yön + değer + aralık olarak gösterilecek ve tahmini sürükleyen haberler gerekçe olarak listelenecek.

### Varlık tahmini
- **G7.** Kullanıcı sistemin etken tahminlerine katılabilecek veya kendi değerini girebilecek (faiz, enflasyon, seçime kalan ay).
- **G8.** Sistem BTC, altın ve Nasdaq için aynı anda 1 hafta, 1 ay, 3 ay, 6 ay, 12 ayda yön olasılığı ve beklenen yüzde değişim (aralıkla) verecek.
- **G9.** Varlık tahmini hem sistemin değerleriyle hem kullanıcının değerleriyle hesaplanıp fark gösterilecek.
- **G10.** Varlıklar arası korelasyon hesaplanıp gösterilecek.
- **G24.** Yön tahmini yükseliş / yatay / düşüş olarak 3 sınıflı verilecek.
- **G25.** Beklenen oynaklık tahmin edilecek; tarihi bilinen olay günleri (FOMC, CPI, seçim, halving) için önümüzdeki 1-3 ayın oynaklık takvimi gösterilecek.
- **G26.** Fiyat tahmini arayüzde tek çizgi değil bulut olarak gösterilecek; varsayılan ±%5 ve ±%10 fiyat bantları ve her bandın olasılığı; olasılık bantları ayarlardan açılabilecek; sistem ve kullanıcı senaryosu üst üste karşılaştırılabilecek.
- **G27.** Grafik yakınlaştırılabilir, kaydırılabilir ve saat / 4 saat / gün / hafta / ay ölçeğinde ayarlanabilir olacak.
- Ayrıntılı grafik ve arayüz şartları (A1-A31): `docs/ARAYUZ_GEREKSINIMLERI.md`
- **G11.** Çıktıların yanında tarihsel benzer dönem istatistiği verilecek ("benzer 8 dönemin 6'sında yükseldi, %75"); her yeni koşul dönemleri daraltıp oranı güncelleyecek.

### Analizler
- **G12.** Haberlerin coin fiyatlarına etkisi analiz edilecek.
- **G13.** Son 20+ yılda ABD seçimleri öncesi/sonrası 3 varlığın performansı gösterilecek; seçime kalan ay sayısına göre yorum yapılacak.
- **G14.** Reel faiz negatif/pozitif dönemlerde ve faiz indirim döngülerinde (derinliğe göre) 3 varlığın performansı karşılaştırılacak.
- **G15.** Beklentinin aksi çıkmasının (sürpriz) 3 varlığa uzun vadeli etkisi analiz edilecek.
- **G16.** "Nasdaq 2 yıl üst üste yükselirse 3. yıl düşer" gibi piyasa sözlerinin tarihsel doğruluk yüzdesi arayüzden hesaplanacak.
- **G17.** Hangi etkenin hangi varlığı ne kadar etkilediği (etken önem analizi) gösterilecek.
- **G18.** Tüm analizler grafiklerle sunulacak.

### Kendini değerlendiren sistem (MLOps)
- **G19.** Sistem her gün güncel veriyi kendisi çekecek ve yeni tahmin üretecek.
- **G20.** Her tahmin kayda geçecek; süresi dolunca gerçekleşenle karşılaştırılacak.
- **G21.** Yanlış tahminlerde neden yanlış çıktığı analiz edilecek (haber şoku / rejim değişimi / model hatası).
- **G22.** Sistem belirli aralıklarla kendini yeniden eğitecek; yeni model daha iyiyse eskisinin yerine geçecek.
- **G23.** Model karnesi (doğruluk, kalibrasyon, sistem vs kullanıcı isabeti) ekranda gösterilecek.

### İddia kütüphanesi ve iddiayla ayarlı tahmin (Modül H, ayrıntı: `docs/IDDIA_KUTUPHANESI.md`)
- **G28.** Ekibin birlikte kabul ettiği piyasa iddiaları bir kütüphanede tutulacak (koşul, sonuç, iddia olasılığı, ağırlık, durum, onaylayanlar).
- **G29.** Her iddia aktif olmadan önce geçmiş veriyle test edilecek; olay sayısı, tarihsel oran, güven aralığı ve duyarlılık tablosu gösterilecek.
- **G30.** İddia edilen oran tarihsel orandan belirgin farklıysa sistem uyaracak ve tarihsel oranı önerecek.
- **G31.** Koşulu bugün gerçekleşen aktif iddialar tahmin olasılıklarını ve bulut grafiğini iddia yönüne kontrollü ağırlıkla kaydıracak.
- **G32.** Ağırlık iddianın örnek sayısına göre otomatik küçülecek ve tüm iddiaların toplam etkisi sınırlı kalacak.
- **G33.** Arayüzde saf model ve iddiayla ayarlı tahmin ayrı gösterilecek; hangi iddianın hangi ağırlıkla katıldığı yazacak; iddia tek tıkla kapatılabilecek.
- **G34.** Her iddianın canlı isabeti ölçülecek; tutmayan iddianın ağırlığı otomatik düşecek, gerekirse askıya alınacak.
- **G35.** "ABD borsası" iddiaları için S&P 500 geçmiş verisi kullanılacak.

### Haber iklimi benzerliği (Modül I, ayrıntı: `docs/HABER_IKLIMI.md`)
- **G36.** Her varlık ve ay için haber iklimi ölçülecek: haber hacmi, hacim trendi, ton, konu profili ve konu payları.
- **G37.** Sistem bugünkü haber iklimine en çok benzeyen geçmiş dönemleri bulacak ve o dönemlerden sonra varlıkların 1/3/6/12 ayda ne yaptığını gösterecek.
- **G38.** Bu bilgi tahminleri belirli bir miktar değiştirecek; değişim ağırlığı geçmiş testlerden öğrenilecek, sınırlı olacak, katkı yoksa sıfır olacak.
- **G39.** Haberin fiyatı mı yönlendirdiği yoksa fiyatın peşinden mi geldiği kontrol edilecek ve raporlanacak.
- **G40.** Arayüzde "en benzer dönem" kartı, benzer dönemler listesi ve haber iklimi ayarının büyüklüğü gösterilecek; ayar tek tıkla kapatılabilecek.
- **G41.** Benzer dönem yoksa (benzerlik düşük) sistem bunu söyleyecek ve ayar uygulamayacak.
- **G42.** Geçmiş haberler toplu olarak bir kez işlenecek; sunucu sadece günlük yeni haberleri işleyecek.

### Bilgi kütüphanesi ve dönem benzerliği (ayrıntı: `kutuphane/README.md`)
- **G43.** Varlıklar ve göstergeler arasındaki ilişkiler son ~50 yıl için hesaplanacak; bugüne en çok benzeyen geçmiş dönemler bulunacak.
- **G44.** Her benzer dönem için hangi açılardan benzer, hangi açılardan farklı olduğu grup bazında (enflasyon, faiz, hisse/risk, altın, dolar) gösterilecek.
- **G45.** Benzer dönemlerden sonra varlıkların 3/6/12 ayda ne yaptığı ve bundan çıkan sonuçlar raporlanacak.
- **G46.** Bu analizlerin çıktıları modelin karar verirken kullanacağı kütüphaneye, geleceği görmeyecek şekilde ve sabit şemayla kaydedilecek.

- **G47.** Sistem benzer dönemleri kendi aralarında karşılaştıracak: aralarındaki uzaklıklar, en benzer ve en farklı çift, dönemleri birbirinden ayıran göstergeler.
- **G48.** Benzer dönemler sonraki 12 ayda ne olduğuna göre senaryolara ayrılacak (risk iştahı devam, her şey yükselir, riskten kaçış, her şey düşer) ve her senaryonun olasılığı hesaplanacak.
- **G49.** Her senaryo için bugünkü göstergelerden hangilerinin o senaryoyu desteklediği ve hangilerinin zayıflattığı açıklanacak.
- **G50.** S&P 500 ve altının 3 ve 12 aylık yükseliş olasılıkları benzer dönemlerden hesaplanıp gösterilecek.
- **G51.** Bu sayfa (grafik, tablolar, senaryolar, çıkarımlar) sistem tarafından her ay otomatik üretilecek; ayrıntılı şartlar `ARAYUZ_GEREKSINIMLERI.md` A36-A45.
- **G52.** Senaryo olasılıkları her ay için geleceği görmeden hesaplanıp kütüphaneye özellik olarak yazılacak.

### Koşullu hareket (Modül C'nin parçası, `src/analiz/kosullu_hareket.py`)
- **G53.** Sistem her varlık (Nasdaq-100, altın, BTC) için "%X düştükten sonra önce %X daha düşüş mü, %X yükseliş mi geldi" olasılığını hesaplayacak; X = 3, 5, 10, 20.
- **G54.** Hesap son 20 yıl ve tüm geçmiş için ayrı yapılacak; olay sayısı ve güven aralığı gösterilecek; 5'ten az olayda "yetersiz" denecek.
- **G55.** Her olasılığın yanında kıyas (rastgele bir günden başlansaydı aynı olasılık ne olurdu) gösterilecek; fark 5 puandan büyükse "toparlanma" ya da "momentum" yorumu yapılacak.
- **G56.** Ek olarak 1/3/6/12 ay içinde +%X ve −%X görülme oranları ve ortalama getiri verilecek.
- **G57.** Varlığın şu an bu koşulda olup olmadığı (zirveden uzaklık) gösterilecek; koşul aktifse vurgulanacak.
- **G58.** Bu analiz proje her çalıştığında (aylık akış ve "analizleri çalıştır" düğmesi) otomatik yenilenecek ve ana sayfada tablo olarak görünecek.

### Yerelleştirme ve hata yönetimi
- **G63.** Arayüz ve API mesajları Türkçe ve İngilizce olacak; dil üst bardan ve API başlığından seçilecek.
- **G64.** Tüm hatalar tek biçimde, kodlu ve istek numaralı dönecek; arayüz her sayfada aynı biçimde gösterecek.
- **G65.** Her varlık ve ufuk (1/3/6/12 ay) için yükselme olasılığı, 7 kantilli fiyat aralığı ve ±%5/±%10 bant olasılıkları üretilecek.
- **G66.** Her model ileri yürüyen testle temel modellere karşı puanlanacak; karne arayüzde gösterilecek; beceri yoksa basit model kullanılacak.
- **G67.** Her tahmin tahmin defterine yazılacak (sonra gerçekleşenle kıyas için).
- **G68.** Her varlık için güncel fiyat ve 1A/3A/6A/YB/1Y/5Y yüzde değişimi açıkça gösterilecek (yeşil/kırmızı, ▲/▼).
- **G69.** Kullanıcı 2–6 varlığı aynı grafikte karşılaştırabilecek; getiri, risk ve korelasyon tablosu olacak.
- **G70.** "Şu tarihte şu kadar yatırsaydım" hesabı (aylık ek alım dahil) ve aynı planın diğer varlıklarla sonucu.
- **G71.** Kullanıcı girdilerinin hepsi sınırlı ve açıklamalı olacak; izin verilen aralık ve geçmişte görülen aralık yazacak.
- **G72.** Dönem benzerliği her ay için ve seçilen gösterge gruplarıyla yeniden hesaplanacak; geçmiş ayda gerçekleşenle kıyaslanacak.
- **G73.** Veriler arayüzden tek tuşla güncellenebilecek.
- **G74.** Veriler her 24 saatte bir, son güne kadar otomatik güncellenecek; her ekranda son veri tarihi görünecek.
- **G76.** Koşullu hareket: her eşik ve süre için 'eski zirveye dönme' ile '%X daha düşme' olasılıkları, dönüş süresi, rastgele gün kıyası ve tarihsel sinyal gösterilecek.
- **G77.** Ana sayfada ve tahmin sayfasında her varlık için 1/3/6/12 ay 'en olası sonuç' bandı, olasılık şeridi, ortanca ve tahmini fiyat; geçmiş tahminlerin doğru/yanlış listesi ve canlı defter.
- **G78.** Benzerlik yalnızca makro-finansal rejim göstergeleriyle (faiz, enflasyon, risk iştahı, hisse trendi) ve son 3 ayın gidişatıyla ölçülecek.
- **G75.** 5'ten az olaya dayanan oranlar gösterilmeyecek, "yetersiz örnek" yazacak.

## Teknik gereksinimler

- **T1.** Deep learning odaklı: sıfırdan eğitilen modeller (Modül B çok görevli LSTM, Modül G makro LSTM/GRU) + hazır modeller (FinBERT, FOMC-RoBERTa).
- **T2.** Model eğitimi Python + PyTorch.
- **T3.** Backend Python (FastAPI); modeller ONNX Runtime ile servis edilecek. Java/.NET kullanılmayacak (K95).
- **T4.** Veri kaynakları ücretsiz: yfinance, FRED, CryptoPanic, federalreserve.gov, PreBit ve FNSPID veri setleri.
- **T5.** Zaman serisinde train/test ayrımı tarihe göre; rastgele karıştırma yasak.
- **T6.** Deney takibi ve model kaydı MLflow.
- **T7.** Orkestrasyon Prefect (günlük veri, tahmin, değerlendirme; haftalık yeniden eğitim; FOMC/CPI tetiklemeli makro akış).
- **T8.** İzleme Evidently + PostgreSQL + Grafana.
- **T9.** Tüm servisler Docker Compose ile yerelde.
- **T10.** CI GitHub Actions: test, lint, eğitim duman testi.
- **T12.** Yerelleştirme tek katalogdan (`i18n.py`, `dil/*.json`); çeviri eksikleri testle yakalanır. Hata yönetimi `hatalar.py` ile merkezi (K105-K109).
- **T13.** Model eğitimi arka planda çalışır; 512 MB backend sınırında ≤ 200 MB bellek. Testte küçük ileri yürüyen çalışma (~20 sn).
- **T11.** Her model kıyas modelleriyle (değişmez, piyasa beklentisi, Ridge/XGBoost, MLP) karşılaştırılacak.

## Gereksinim ↔ modül eşlemesi

| Gereksinim | Modül |
|---|---|
| G1-G3 | Veri hattı (Katman 1) |
| G4-G6 | G — Makro Tahmin |
| G7-G11 | E — Tahmin sayfası + B — Varlık tahmini |
| G12 | A — Haber etkisi |
| G13-G15 | C — Olay analizi |
| G16 | D — Piyasa sözleri testi |
| G17 | B (SHAP / permutation importance) |
| G19-G23 | MLOps katmanları 5-7 + F — Model karnesi |
| G24, G25 | B (3 sınıflı yön, oynaklık çıktısı, olay takvimi) |
| G26, G27 | E (bulut grafiği, yakınlaştırma) → `ARAYUZ_GEREKSINIMLERI.md` |
| G28-G35 | H — İddia kütüphanesi (D ile test, B ile birleşim) → `IDDIA_KUTUPHANESI.md` |
| G36-G42 | I — Haber iklimi benzerliği (A'nın haber hattı, B ile birleşim) → `HABER_IKLIMI.md` |
| G43-G46 | C (dönem benzerliği) + bilgi kütüphanesi → `kutuphane/README.md` |
| G53-G58 | C (koşullu hareket) → `src/analiz/kosullu_hareket.py`, API `/api/kosullu-hareket` |
| G47-G52 | C (dönem karşılaştırması, senaryolar) + rapor üreticisi → `ARAYUZ_GEREKSINIMLERI.md` A36-A45 |
