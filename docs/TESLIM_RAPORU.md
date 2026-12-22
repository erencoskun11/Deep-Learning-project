# Makro Etkenlere Dayalı Varlık Tahmin Sistemi — Bitirme Projesi Teslim Raporu

**Proje:** Haber ve makro verilerden Nasdaq-100 ve S&P 500 (ana varlıklar) ile altın ve BTC (ikincil) için olasılıksal tahmin üreten, her tahminini kayda geçirip gerçekle karşılaştıran ve kendini düzelten MLOps sistemi
**Tarih:** 24 Ekim 2026
**Teslim kapsamı:** Çalışan sistem (Docker), kaynak kod, testler, belge seti (`docs/`), bu rapor

---

## 1. Özet

Bu projede, Bitcoin, altın ve Nasdaq-100 için 1, 3, 6 ve 12 aylık ufuklarda **olasılıksal** tahmin üreten uçtan uca bir sistem geliştirilmiştir. Sistem tek bir sayı ("fiyat şu olacak") yerine, her vade için yükselme olasılığı, %50 ve %90 güvenle fiyat aralığı ve sert düşüş riski verir; bu çıktıların geçmişte ne kadar tuttuğunu kullanıcıya açıkça gösterir.

Sistemin ayırt edici tarafı **dürüstlük mimarisidir**: her ek bilgi kaynağı (benzer dönemler, haber tonu, likidite, kredi riski, zımni oynaklık, kurum hedefleri, piyasa iddiaları) tahmine katılmadan önce "o tarihte yalnızca o güne kadar bilinenlerle kullanılsaydı hatayı azaltır mıydı?" sorusuyla sınanır; sınavı geçemeyen bilgi gösterilir ama tahmini değiştirmez. Tüm tahminler bir deftere yazılır, süresi dolunca gerçekle karşılaştırılır ve karne arayüzde yayımlanır.

Ana bulgular literatürle uyumludur: **yön** tahmini "her zaman yükselir" tabanını anlamlı biçimde geçememiştir (aylık getirilerin öngörülebilirliği bilinen bir açık problemdir); buna karşılık **aralıklar** büyük ölçüde kalibredir, **sert düşüş riski** tahmini Nasdaq'ta gerçek beceri göstermiştir ve haber şoklarının 3–6 aylık getiriler üzerindeki etkisi ölçülüp modele yansıtılmıştır.

## 2. Amaç ve Hedefler

1. Üç varlık için 1/3/6/12 aylık olasılıksal tahmin (yön olasılığı + fiyat aralığı + düşüş riski).
2. Tahminlerin **doğruluğunun ölçülebilir** olması: tahmin defteri, canlı karne, geçmişe dönük tarafsız testler.
3. Makro etkenlerin (faiz, enflasyon, risk iştahı, likidite, petrol, dolar) ve **haber akışının** tahmine denetimli biçimde katılması.
4. Kullanıcının anlayacağı bir arayüz: Midas benzeri piyasa ekranı, senaryo soruları, dönem benzerliği, "tahmine hangi bilgiler girdi?" şeffaflığı.
5. MLOps pratikleri: Docker ile tek komutla kurulum, günlük otomatik veri/model güncellemesi, deney kaydı (MLflow), izleme (PostgreSQL + Grafana), otomatik testler.

Madde madde gereksinim listesi `docs/GEREKSINIMLER.md`, tüm tasarım kararları ve gerekçeleri `docs/KARARLAR.md` (K1–K174) dosyasındadır.

## 3. Sistem Mimarisi

```
veri kaynakları ──► src/veri_cek.py ──► data/ham/*.csv
                                            │
                     ┌──────────────────────┼───────────────────────┐
                     ▼                      ▼                       ▼
              src/haber/*           src/analiz/*             src/model/*
         (toplama, duygu,      (dönem benzerliği,      (temel kantil modelleri,
          kurumlar, GDELT       koşullu hareket,         LSTM, makro, sinyal
          ton, haber iklimi)    petrol şoku, senaryo,    katmanı, haber ayarı,
                                iddialar, likidite)      düşüş riski, izleme)
                     └──────────────────────┬───────────────────────┘
                                            ▼
                               kutuphane/bulgular/*.json
                                            ▼
                    backend/app (FastAPI) ──► 10 sayfalık arayüz (TR/EN)
                                            ▼
                    PostgreSQL (defter+metrikler) ──► Grafana panosu
```

**Docker servisleri:** backend (FastAPI + modeller), PostgreSQL, MLflow, Prefect, Grafana. Tek komut: `docker compose up -d --build`. Backend açılınca zamanlayıcı 24 saatte bir tam güncelleme çalıştırır (veri → haber → analizler → modeller → izleme kaydı). Kurulum ve sunucuya taşıma: `docs/KURULUM.md`.

## 4. Veri Katmanı

| Grup | Kaynak | İçerik | Dayanıklılık |
|---|---|---|---|
| Fiyat | Yahoo chart API (anahtarsız, doğrudan) | BTC, Nasdaq-100 (1985+), altın vadeli, S&P 500 (1927+), VIX, petrol, dolar endeksi, tahvil faizleri, Fed vadeli, EURUSD, VXN, GVZ, HYG, LQD | 30 sn zaman aşımı, 2 deneme |
| Uzun geçmiş | GitHub açık veri setleri | Altın 1833+, S&P 1871+ (Shiller, CAPE dahil), TÜFE 1913+, 10Y faiz 1953+, WTI günlük 1986+, kurlar | — |
| Makro | FRED (anahtarsız CSV) | Fed faizi, TÜFE, reel faiz, M2, bilanço, TGA, ters repo, işsizlik, kredi spreadi, beklentiler | Kullanıcı ağında engelli → üst üste 2 hatada kalanlar atlanır |
| FRED yedekleri | NY Fed, ABD Hazinesi, ECB, Yahoo | SOMA bilançosu, ters repo, TGA, Euro M2, ECB bilançosu; faiz beklentisi ^IRX/^FVX/ZQ=F'den | Kayıtlı kaynak sırası: gerçek > vekil, günlük > aylık, güncel > eski (`src/veri/varliklar.py`) |
| Kripto likiditesi | DefiLlama | Stablecoin toplam arzı (2017+) | — |
| Zımni oynaklık | Yahoo + Deribit public API | VXN (2001+), GVZ (2008+), DVOL (2021+) | DVOL yıllık pencereli indirme |
| Haber | 7 RSS + Google News (44 sorgu) + GDELT DOC 2.0 | Başlıklar; son 91 gün Google'dan hafta hafta geri doldurma; GDELT `timelinetone` ile 2017'den bugüne 8 konunun günlük tonu | GDELT 429'da üstel bekleme, üst üste hatada atlama |

Önemli mühendislik dersi: üniversite/ev ağlarında FRED ve bazı API'ler engellenebiliyor. Sistem her seri için sıralı yedek kaynak tutar ve hangi kaynağın kullanıldığını arayüzde gösterir; hiçbir adımın hatası pipeline'ı durdurmaz (her adım kendi try/except'iyle kayıt düşer).

## 5. Yöntemler

### 5.1 Temel olasılıksal model
- Haftalık örneklenmiş günlük veride özellikler: 1/3/6/12 aylık getiriler, 63 günlük oynaklık, zirveden uzaklık, 200 günlük ortalamaya oran; yardımcı seriler (VIX, 10Y faiz, faiz beklentisi, dolar, petrol, CAPE, enflasyon, reel faiz) seviye + 3 aylık değişim (+ petrol/VIX için 2 haftalık şok terimi).
- **Yön** adayları: taban oran, momentum, lojistik regresyon. **Aralık (fan)** adayları: tarihsel dağılım (iklim) ve oynaklık-ölçekli kantil ağaçları (7 kantil, pinball kaybı), konformal kalibrasyon payıyla.
- **İleri yürüyen (walk-forward) test:** 2000'den bugüne, 12 ayda bir yeniden eğitim, eğitim kümesi her zaman tahmin tarihinden `ufuk` kadar önce biter (sızıntı yok). Şampiyon seçimi yalnız 2025 öncesi dönemde; **2025+ kilitli dönemdir** ve yalnız raporlanır.
- Koruma mekanizmaları: yön olasılığı taban orandan en çok ±20 puan sapabilir (K163); sakin dönem tabanı (oynaklık medyanın 0,7 katının altına inmez); son 30 günde ≤ −%5 şok varsa 3/6/12 ay dağılımları geçmiş şok-sonrası dağılımla %50/35/20 harmanlanır (K137); son 6 tahminden ≥2'si aralık dışıysa **rejim uyarısı**.

### 5.2 Derin model (LSTM) ve topluluk
Çok görevli LSTM (26 haftalık pencere → 4 ufuk × 7 kantil, pinball kaybı, erken durdurma) şampiyonla aynı walk-forward düzeninde yarışır. Sonuç (kullanıcı verisi): LSTM tek başına hiçbir varlık×vadede şampiyonu geçemedi; **LSTM+şampiyon topluluğu** Nasdaq 6 ay ile BTC 3 ve 6 ayda kazandı ve o hücrelerde tahmini topluluk verir. Nasdaq'ta kilitli 2025+ döneminde LSTM şampiyondan iyiydi — seçim dönemi/kilitli dönem ayrımının değeri burada görülür. Tüm koşular MLflow'a yazılır.

### 5.3 Sinyal katmanı: "test et, geçerse kullan"
Modelin walk-forward artıkları `e=(y−q50)/σ` üzerinde, her aday bilgi için genişleyen pencerede ridge regresyon yalnız gerçekleşmiş geçmişle öğrenilir; kaydırma ±0,5σ ile sınırlıdır. **Kabul şartları:** seçim döneminde pinball hatasını ≥%1 azaltmak, dönemin iki yarısında da ≥%0,5 azaltmak, iki yarıda ayrı öğrenilen katsayıların işaret tutarlılığı, ≥20 bağımsız dönem (K161, K171). Denenen adaylar: benzer dönem analogları, haber tonu (7/30 gün; iyi/kötü ayrı), Fed/likidite/petrol haber tonu, haber iklimi benzerliği, 8 likidite ölçüsü, kredi riski (HYG/LQD). Kullanıcı verisinde yalnız **benzer dönemler** (Nasdaq 1 ay) geçti; kalanlar arayüzde "işe yaramadı" olarak dürüstçe listelenir. Sentetik doğrulama: rastgele üretilmiş sinyaller testi geçmedi, bilgi taşıyan yapay sinyal geçti (birim testlerinde).

### 5.4 Aralık düzeltmeleri
- **Uyarlanır genişletme:** son 26 tahminde %90 aralık dışı oranı hedef %10'u aşarsa aralık λ ile genişler; λ aynı walk-forward sınavından geçerse uygulanır (kullanıcı verisinde hiçbir hücrede geçmedi → uygulanmıyor, her güncellemede yeniden denenir) (K167).
- **Zımni oynaklık (yeni):** çarpan = (zımni / genişleyen 252 günlük medyan)^g, g∈{0; 0,5; 1}; aynı sınav. Piyasanın kendi oynaklık beklentisi ileriye dönük olduğundan, 2026 baharı gibi dönemlerde aralığı önceden genişletmesi beklenir; gerçek VXN/GVZ/DVOL verisiyle ilk güncellemede test edilecektir (K172).

### 5.5 Sert düşüş riski (yeni)
Her varlık×vade için P(getiri ≤ eşik) (1a −%5, 3a −%10, 6a −%15, 12a −%20) son dağılımdan verilir; geçmiş kalibrasyonu walk-forward'dan raporlanır. Kullanıcı verisi: Nasdaq 1 ayda Brier becerisi +0,045; model "risk yüksek" dediğinde düşüş %21,4, "düşük" dediğinde %10,2 oranında gerçekleşti (taban %15,8). BTC 3 ayda beceri yoktur ve kart bunu saklamaz (K173). Bu, projenin "yön zor, risk öğrenilebilir" tezinin doğrudan kanıtıdır.

### 5.6 Haber modülü
- **Toplama:** 7 RSS + Google News 44 sorgu + GDELT; ilk çalıştırmada son 3 ay, sonra artımlı; 91 günlük Google geri doldurması. Kullanıcı kurulumunda arşiv 125 → 2.735+ başlığa çıktı.
- **Puanlama:** finans sözlüğü (olumsuzlama destekli) veya `FINBERT=1` ile ProsusAI/FinBERT (önbellekli; model inmezse sözlüğe düşer, iki yöntemin uyumu raporlanır) (K169). Puan kullanıcıya 0–100 "haber havası" olarak gösterilir (50 nötr).
- **Kurum görüşleri:** 22 kurum (Fed, ECB, IMF, Goldman, JPMorgan, Morgan Stanley, ARK, Standard Chartered, Barclays, HSBC, Deutsche Bank, Commerzbank, RBC, TD…) başlıklardan güvercin/şahin ve varlık görüşü; sayısal hedefler (ör. "altın 4.900 $") sıkı filtrelerle (hedef kelimesi şartı, makullük, güncel fiyat bandı, merkez bankası istisnası) **hedef defterine** yazılır ve vadesi gelince isabetleri otomatik puanlanır (K152, K156).
- **Kurum hedefi → tahmin:** bekleyen hedefler ufka log-doğrusal indirgenir, Black–Litterman tarzı güven ağırlığıyla (tavan 0,35) ortancaya katılır; saf ve ayarlı tahmin defterde ayrı tutulur, ≥20 sonuçta ayarlı kötüyse çarpan otomatik küçülür (K156).
- **GDELT ton geçmişi (2017+):** 8 konu için günlük ton; 7/30 günlük z-puanları sinyal katmanının adaylarıdır; **haber iklimi benzerliği** (Modül I) bugünün ton vektörüne en yakın geçmiş ayların sonrasını gösterir (K158, K166).
- **Haber şoku analizi:** Eylül–Ekim 2026 Nasdaq düşüşü (−%4,96) vaka çalışması olarak incelendi: çip satışları, yapay zekâ finansmanı endişesi ve petrolün ~110 $'a çıkışıyla gelen bir haber şokuydu ve bir ay önceden hiçbir özellikte öngörü izi yoktu. Şokların 3–6 aylık getirilere güçlü, 12 aylığa zayıf yansıdığı ölçüldü; şok-sonrası harmanlama buna göre tasarlandı (K137).

### 5.7 Likidite
Fed net likiditesi (bilanço − TGA − ters repo), ABD M2, Euro M2 (USD), Fed+ECB bilançosu, küresel M2, stablecoin arzı; yayın gecikmeleri uygulanır. Üç kullanım: (1) Göstergeler sayfasında seviye/değişim + "likidite artarken/azalırken varlıklar ne yaptı" + **öncülük analizi** (0–26 hafta gecikmeli sıra korelasyonları; Nasdaq↔net likidite 13 hafta önden r=0,17; BTC r=0,23; hiçbiri sıkı anlamlılık eşiğini geçmedi) + likidite haber olayları; (2) senaryo sorusu ("12 ayda likidite artarsa…" → S&P 6 ayda %80 yükselmiş, azalırsa %49); (3) sinyal katmanı adayları — kullanıcı verisinde tahmin hatasını azaltmadılar, bu yüzden tahmine **girmediler** (K159, K170). Dış iddiaların ("küresel M2 BTC'yi 12 hafta önden gösterir", "5–6 yıllık likidite döngüsü") literatür taraması yapılmış, kanıtın zayıf/istikrarsız olduğu not edilmiştir.

### 5.8 Analiz modülleri
- **Dönem benzerliği (C+):** faiz/enflasyon/risk iştahı/hisse trendi gruplarında z-uzaklıkla analog aylar (1973+); gruplar açılıp kapanabilir; Nasdaq (1985+) ve BTC (2014+) analogları yalnız verili yıllardan; geçmiş ay seçilince gerçekleşen gösterilir.
- **Koşullu hareket:** "1 haftada %X düşüşten sonra eski seviyeye mi döndü, %X daha mı düştü?" — eşik/süre matrisi, Wilson güven aralıkları, rastgele gün kıyası.
- **Petrol şoku:** 1 haftada %10/15/20, 1 ayda %20/30/40 hareket sonrası 4 varlığın 1h/1a/3a/6a getirileri (1986+). Örn. haftalık +%15 petrol şoku sonrası Nasdaq 3 ayda ortalama +%6,6 ve %83 yükselme (29 olay).
- **Senaryo:** 7 soru (faiz, enflasyon, VIX, petrol, dolar, reel faiz, likidite); kategori eşleşmeli geçmiş dağılım, bağımsız dönem sayısı ve "neden sonuç yok" açıklaması. ABD seçimi girdisi Wilcoxon testiyle (p≈0,26–0,78) anlamsız çıktığı için **kaldırıldı** (K: seçim).
- **İddialar (D+H):** piyasa sözleri YAML kütüphanesinde; 5 koşul tipi; geçmiş testi (olay sayısı, tutma oranı, Wilson aralığı, taban kıyas, eşik duyarlılığı); iddia ile tarih 15 puandan fazla ayrışırsa tarihsel oran kullanılır; koşulu bugün gerçekleşen iddialar güven×ağırlıkla (toplam ≤0,5) tahmine katılır; arayüzden ekleme/kapatma. Örnek sonuçlar: "Nasdaq iki güçlü yıldan sonra düşer" iddiası (%70) gerçekte 13 olayda %23; "VIX>30'da S&P 12 ayda yükselir" %82 (taban %69) (K165).
- **Makro (G):** 10Y faiz, enflasyon, reel faiz (+likidite) için 1/3/6/12 ay kantil tahmini; beceri ≈ 0 (değişmez modele yakın) ama aralıklar kalibre — bu da literatürdeki "piyasa beklentisini yenmek zordur" bulgusuyla uyumlu ve raporda açıkça söylenir.

### 5.9 Makro zincir analizi
Etkenlerin birbirini hangi gecikmeyle etkilediği ölçülür (ör. petrol → enflasyon → faiz → likidite): 3 aylık değişimler, 0/3/6/12 ay gecikmeli sıra korelasyonu, bağımsız örnek düzeltmeli anlamlılık ve iki-yarı tutarlılık şartı. Zincir uçlarında (6 aylık değişim en üst/alt çeyrekteyken) varlıkların sonraki 3/6/12 ay getirileri olay çalışmasıyla raporlanır. Üç bileşik gösterge (enflasyon baskısı, sıkılaşma, stres) günlük seriye çevrilip sinyal katmanına aday verilir (K175).

### 5.10 Ay içi ara hareket ve "düşüşte al" testi
`src/analiz/ay_ici.py` her ay başı kapanışına göre o ay (ve 3 ay) içindeki en düşük ve en yüksek fiyatı ölçer; %3, %5, %10 düşüş ve yükseliş görülme oranları son 20 yıl için verilir (Wilson %95 aralığı). Bugünkü durum (kendi oynaklığının son 10 yıldaki yüzdeliği; son 1 ayda %5+ düşüş) yalnız tarihin iki yarısında da aynı yönde en az 3 puan fark yarattıysa kullanılır. Kullanıcı verisi (son 20 yıl, 240 ay): Nasdaq-100 bir ay içinde %3 düşüşü 94 ayda (%39), %5'i 60 ayda (%25), %10'u 20 ayda (%8) gördü; S&P 500'de %33 / %18 / %5. Tutarlı şartlar: oynak dönemde ve son ay %5+ düşmüşken ara düşüş olasılığı belirgin artıyor (Nasdaq %5 düşüş: %37 ve %44), sakin dönemde azalıyor (%15). "Ay içinde %X düşerse al, yoksa ay sonunda al" kuralı dört varlıkta ve tüm eşiklerde ay başında almaktan ortalamada pahalıya geldi (Nasdaq 1 ay ≈ −1,2 puan): düşüş gelmeyen aylarda kaçan yükseliş, gelen aylardaki indirimden büyük.

### 5.11 Strateji testi, mum grafiği ve sanal portföy
**Strateji testi** (`src/analiz/strateji.py`): 2000'den bugüne her ay sonu yalnız o güne kadar bilinen veriyle pozisyon (%0, %50, %100) seçilir; nakit 3 aylık tahvil faizi kazanır, işlem maliyeti %0,1. Sekiz kural karşılaştırılır: hep elde tut, hep yarı yarıya (pozisyon azaltmanın tek başına etkisini gösteren adil kıyas), oynak dönemde payı yarıya indirme, düşüşten sonra çıkma, düşüşte ekleme, yükselişte kâr alma, karma risk kuralı, 10 aylık trend. Eşikler testten önce sabitlendi. Ana ölçüt Sharpe oranıdır, çünkü payı azaltmak en büyük kaybı zaten küçültür; bir kural ancak tarihin iki yarısında da elde tutmayı geçerse "geçti" sayılır. Bulgu: yalnız Nasdaq-100'de "oynak dönemde payı yarıya indir" ve BTC'de trend kuralı iki yarıda da Sharpe'ı artırdı; "düşüşten sonra çık", "düşüşte ekle" ve "yükselişte kâr al" iki yarıda tutarlı üstünlük göstermedi. Yani "düşüş sürer" ya da "düşüş fırsattır" varsayımlarının hiçbiri tek başına güvenilir bir kural çıkmadı.

**Mum grafiği** (Tahmin sayfası): günlük, haftalık ya da aylık mumlar ve sağda modelin 1, 3, 6, 12 ay sonrası için fiyat aralığı (%5, %25, %50, %75, %95). Yalnızca gösterimdir; tahmin değerlerini değiştirmez.

**Sanal portföy**: sahte parayla al/sat kaydı; her işlemde sistemin o günkü olasılığı saklanır, sonra fiyatın ne yaptığı, portföy değeri ve gerçekleşen kâr gösterilir. Gerçek emir yoktur. Az sayıda işlem istatistiksel bir şey kanıtlamaz; amaç sistemi canlı izlemektir.

### 5.12 Beklenti katmanı: kurum görüşleri, faiz yolu ve para arzı
Tahminler yalnız geçmiş verinin kalıbına değil, güncel kurum beklentilerine de bakar. `kutuphane/beklentiler/kurum_beklentileri.json` dosyası, büyük kurumların (Goldman Sachs, JPMorgan, Citi, UBS, Oxford Economics) ve Fed nokta grafiğinin faiz görüşlerini, S&P 500 ve altın fiyat hedeflerini kaynak bağlantısı ve tarihiyle tutar. Sistem bunlardan "bizim beklentimizi" üretir: 31 Ekim 2026 itibarıyla 2026'nın kalanında bir artırım, 2027'de net bir indirim, yani politika faizi 2027 sonunda yaklaşık %3,9. Kurumlar arası fark büyüktür (2027 için en iyimser 2 indirim, en şahin 1 artırım). ABD M2 para arzı rekor seviyede (yıllık %5,7) ama büyüme hızı uzun vadeli ortalamaya (%6,5) yakındır. Bu üç kaynak (faiz yolu, para arzı, fiyat hedefleri) modelin ortancasını küçük ve sınırlı biçimde kaydırır (toplam ayar modelin belirsizlik payının yarısını aşamaz; ayarlı yükselme olasılığı en çok %95). Sonuç hafif olumsuzdur: faiz yolu hafif artırım yönünde, para arzı nötr, Nasdaq-100'de S&P hedefleri modelin ortancasından düşük. Geçmişte test edilemez (kurumların geçmiş görüşleri elde yok); bu yüzden "Beklentiler" sayfası yalnız-model ve beklentili sonucu yan yana gösterir. "Faiz düşer, piyasa olumlu olur" varsayımı güncel kaynaklarca desteklenmediği için sisteme konmadı.

### 5.13 Düşüş riski modelini geliştirme denemesi (son 10 yıl testi)
Kartlardaki düşüş riski, model aralığından 1 ayda −%5, 3 ayda −%10, 6 ayda −%15, 12 ayda −%20 düşüş olasılığıdır. Bunu geliştirmek için mevcut olasılığın üstüne oynaklık, zirveden uzaklık, son ay getirisi ve VIX ile cezalı bir lojistik düzeltme eklendi; her hafta yalnız sonucu bilinen geçmişle eğitildi. Son 10 yılda (2016–2026, 522 haftalık tahmin) taban oran, mevcut model ve geliştirilmiş model Brier puanıyla karşılaştırıldı. Sonuç: geliştirilmiş model 4 varlık × 4 vadenin hiçbirinde iki yarıda da mevcut modeli geçemedi; çoğunda daha kötüydü (Nasdaq 3 ay: hata %10 arttı, güven aralığı tamamen sıfırın altında). Bu 10 yılda büyük düşüşler seyrek (Nasdaq 3 ayda −%10: haftaların %7'si) ve eğitimdeki 2000–2016 kriz ilişkileri sakin döneme taşınmadı. Kural gereği kartta mevcut model kalır. Bu, "daha çok değişken eklemek tahmini iyileştirir" varsayımının dürüstçe test edilip reddedildiği bir bulgudur.

### 5.14 Düşüş riski ortam puanı (dünya kanıtıyla kurulan katman)
Kısa vadeli yön tahmininin taban oranı geçemediği literatürde de sabittir (Welch–Goyal 2008/2024; aylık örneklem dışı R² ≤ %0,5). Buna karşılık büyük düşüşlerin ortamı kısmen ölçülebilir: güçlü yükselişten sonra sert düzeltme olasılığı artar (Greenwood–Shleifer–You 2019), trend kırılması ve yüksek oynaklık düşüşle kümelenir (Faber 2007; Christoffersen–Diebold 2006). `src/analiz/ortam_riski.py` bu kanıtla sekiz sabit bayrak tanımlar ve açık bayrak sayısına göre son 40 yılda gerçekleşen düşüş sıklığını olasılık olarak verir. 1950–2025 ileri yürüyen testte (kullanıcı verisi) S&P 500 için Brier becerisi 12 ayda ≥%10 düşüş +2,6 puan, ≥%20 +1,6, 6 ayda ≥%10 +3,3; üçünde de tarihin iki yarısında pozitif, %95 güven aralıkları sıfırı kapsıyor ('kısmen'). Nasdaq-100'de 12 ay hedefleri taban oranı geçemedi, 6 ay +2,3. Bayrak kümesi testten önce sabitlendi; getiri eğrisi bayrağı çıkarılınca beceri +4–5 puana çıkıyor (2022–24 ters eğri yanlış alarmı), ama sonradan bayrak seçmek aşırı uyum olacağı için yapılmadı, yalnız raporlandı. Aynı bilgilerle eğitilen lojistik regresyon taban orandan kötü çıktı (−34 puan): az sayıda büyük düşüşten öğrenen esnek modellerin aşırı uyumu, López de Prado ve M6 yarışması bulgularıyla uyumludur. Bugünkü ortamda (31 Ekim 2026) sekiz bayraktan yalnız CAPE açıktır; S&P 500 puanı 12 ayda ≥%10 düşüş için %20 (normal %31), ≥%20 için %5 (normal %14), 6 ayda ≥%10 için %12 (normal %22). Bu bir uyarı göstergesidir; düşük puan düşüş olmayacağı anlamına gelmez (Şubat 2020 öncesi de sakindi). Ayrıntılı kanıt ve ürün karşılaştırması `docs/ARASTIRMA_DUNYA.md` dosyasındadır.

### 5.15 Son 30 gün geriye bakış ve Ekim 2026 incelemesi
`src/analiz/geri_bakis.py` her güncellemede son 30 günü otomatik inceler: fiyat hareketi, o dönem için yapılmış tahminlerin karnesi, en kötü günlerin haberleri, dönem başındaki risk bayrakları ve kural tabanlı dersler. Ekim 2026: Nasdaq-100 6 Ekim zirvesinden −%9,1 düştü (S&P 500 yalnız −%3; altın zirveden −%27, BTC −%30). Haberler düşüşü sıcak enflasyon (14 Ekim, %3,7) ve faiz artırımı beklentisi, uzun süren çip/AI satışı ve zayıf Alphabet kârı (29 Ekim) ile açıklıyor. Sistemin 25 Eylül'deki 1 aylık tahmini %63 yükseliş dedi; gerçekleşen −%5,4 yön olarak yanlış, %90 aralığın içinde; 3 aylık tahminlerin 5/5'i doğru. Dönem başında yalnız CAPE ve 2 yıllık yükseliş bayrakları açıktı, fiyat 200 günlük ortalamanın %11 üstündeydi: ortam puanı bu düşüşü önceden göstermedi. Bu, sistemin bilinen sınırını bir kez daha doğrular: yön ve zamanlama taban oranda, aralıklar ve risk ortamı ölçülebilir. İncelemeden çıkan aday gösterge (Nasdaq'ın S&P'den bir ayda ≥5 puan geride kalması) geçmişte güçlü görünse de örneklerin çoğu 2000–2002'ye ait olduğu için bayrak yapılmadı, panelde "izlenen aday" olarak durur. VIX vade yapısı, SKEW ve sektör genişliği serileri anahtarsız Yahoo kaynaklarından veri toplamaya eklendi; test edilmeden tahmine girmeyecekler.

### 5.16 Piyasa yapısı: ayrışma, Muhteşem Yedili ve pozisyon kesintisi
`src/analiz/piyasa_yapisi.py` (sayfa `/sayfa/yapi`) düşüşlerin altındaki yapıyı üç ölçüyle gösterir. Nasdaq-100 bir ayda S&P 500'den ≥5 puan geride kaldığında (1986'dan beri 29 ay) sonraki ay ortalama −%3,0 (normal +%1,35) ve 3 ayda ≥%10 düşüş olasılığı %52 (normal %13) çıkar; ancak örneklerin 25'i ilk yarıda (2000–2002) olduğu için ölçü 'aday' olarak izlenir, ortam puanına girmez (Ekim 2026: −5,8 puan, koşul açık). Muhteşem Yedili (eşit ağırlık) Nasdaq-100'ün gerisinde kaldığı 5 yılın (2008, 2010, 2012, 2018, 2022) hepsinde ertesi yıl öne geçti (ortalama +38,7 puan); bu sonuç geriye dönük seçim yüzünden iyimserdir. Kaldıraçlı pozisyon kesintisi için kamuya açık vekil CFTC TFF 'Leveraged Funds' brüt vadeli pozisyonudur; veri bir sonraki güncellemede iner.

### 5.17 Fiyat grafiğinden sınıflandırma (Keras CNN, ders şartı)
Ders şartını (Keras, sınıflandırma, görü) karşılamak için son 20 işlem gününün OHLC grafiği 64×60 gri görüntüye çevrildi (Jiang–Kelly–Xiu 2023 kuralı) ve sonraki 20 günün Düşüş / Yatay / Yükseliş sınıfı tahmin edildi. 7.087 görüntü (1962–2026); KNN (ham piksel ve SIFT benzeri gradyan histogramı), lineer softmax, MLP ve LeNet5 tipi CNN aynı veride yarıştı; 1962–2019 blok 5-fold CV ile seçim, 2020–2026 kilitli test. CNN testte %36,0 accuracy (en sık sınıf %35,7) ve 1,0984 log loss (taban 1,0986), Düşüş AUC 0,523 aldı: grafik şekli sonraki ayı ayıramadı. Aynı ağ, görüntünün kendi geçmiş getirisini %83,3 doğrulukla öğrendi (kontrol deneyi), yani yöntem çalışıyor. Hiperparametre deneylerinde dropout'suz model en kötü çıktı; son modelin kayıp eğrilerinde overfitting ve erken durdurma görülüyor. Sayfa: `/sayfa/siniflandirma`; ayrıntılı ders raporu ayrı belgededir.

### 5.18 Düşüş riski: grafik + makro çok girdili Keras modeli (Grad-CAM)
Mentör isteğiyle yön tahmini yerine risk tahmini eklendi: sonraki 20 işlem gününde varlığın kendi geçmişine göre en kötü %25'lik sert düşüşü olacak mı? Model iki girdiyi birlikte kullanır: 64×60 grafik görüntüsü (CNN kolu) ve 14 sayısal gösterge (oynaklık, zirveden uzaklık, VIX, faiz, petrol, dolar). Aynı veride taban, lojistik regresyon, yalnız grafik CNN, yalnız sayısal MLP ve çok girdili model yarıştı (1990–2019 blok 5-fold CV, 2020–2026 kilitli test). 4 ana varlıkta (5.496 örnek) CV AUC 0,63 (yön modelinde 0,52) çıktı; risk yönden daha öngörülebilir. Kilitli testte çok girdili model AUC 0,561, log loss 0,5387 (taban 0,5426), en riskli %25'te olay oranı %27,9 (genel %23,2) aldı: tabanı geçiyor ama fark küçük ve yalnız sayısal MLP ile aynı düzeyde. En önemli gösterge VIX. Grad-CAM ısı haritaları modelin hacim çubuklarına ve son günlere eşit dağılımdan fazla baktığını gösteriyor. Veri düzeltmesi: Yahoo açılış/yüksek/düşük artık düzeltilmiş kapanışla aynı ölçekte; varlık listesi 20'ye çıktı (Muhteşem Yedili + 9 sektör ETF'i). Sayfa: `/sayfa/risk_modeli`.

## 6. Değerlendirme ve Sonuçlar (kullanıcı verisiyle)

### 6.1 İleri yürüyen test (2000–2026, haftalık, sızıntısız)
- **Yön:** 1 aylık yön isabeti taban oranla aynı düzeyde (Nasdaq ~%63 ≈ "hep yükselir" %63). Hiçbir varlık×vadede yön modeli tabanı anlamlı geçemedi; sistem bu yüzden olasılığı taban etrafında sınırlar.
- **Aralıklar:** %90 aralıklar düzeltmeler sonrası hedefe yakın (Nasdaq %90–100, altın 1a %90); %50 aralıklar vade kısaldıkça hedefin hafif üstü/altı.
- **Düşüş riski:** bkz. 5.5 — Nasdaq 1a'da pozitif beceri.

### 6.2 Tarafsız dönem testi (K162)
Sistem üç dönemde "o tarihte olsaydık" koşturuldu (model seçimi dahil her şey yalnız o güne kadar bilinenle): Eylül 2023, Ocak–Mart 2024, Aralık 2025–Mayıs 2026. Sonuçlanan 54 tahminde: yön 35 doğru ("hep yükselir": 36), %50 aralık 17/54 (beklenen ~27), %90 aralık 43/54 (beklenen ~49), iklim kıyasına göre pinball becerisi −%0,7. **Yorum:** yön ve büyüklük öngörülemedi; aralıklar güçlü trend/yüksek oynaklık dönemlerinde dar kaldı. Bu bulgu, zımni oynaklık düzeltmesinin (5.4) gerekçesidir. Test arayüzde "Dönem testi" bölümünde ham tablo olarak durur.

### 6.3 Canlı defter
Her güncellemede 12 tahmin (3 varlık × 4 vade) saf ve ayarlı halleriyle CSV deftere ve PostgreSQL'e yazılır; vade dolunca yön/aralık isabeti işlenir. Grafana'da 13 panellik pano (karne, kalibrasyon, veri yaşı, rejim uyarıları, likidite) otomatik kurulur. Projenin nihai, oynanamaz değerlendirmesi bu defterin birikmesidir.

## 7. İncelenen Konular ve Bulgular Kataloğu

Proje boyunca araştırılan, test edilen ya da bilinçli olarak reddedilen her konunun tam listesi. "Sonuç" sütunundaki tüm sayılar, aksi söylenmedikçe bu kurulumun kendi verisiyle, sızıntısız geriye dönük testlerden gelmektedir.

### 7.1 Test edilip sistemde kullanılanlar

| Konu | Ne bulduk | Projedeki yeri |
|---|---|---|
| Aralık kalibrasyonu | Oynaklık ölçekleme + konformal pay + sakinlik tabanı + şok harmanı sonrası %90 aralıklar hedefe yakın (Nasdaq %90–100, altın 1a %90) | Tüm tahmin kartları |
| Sert düşüş riski | Nasdaq 1a: Brier beceri +0,045; model "risk yüksek" derken düşüş %21,4, "düşük" derken %10,2 (taban %15,8). BTC 3a'da beceri yok ve bu açıkça gösteriliyor | Tahmin kartlarında risk satırı (K173) |
| Haber şokları | Son 30 günde ≤ −%5 düşüş sonrası gelecek, geçmiş şok-sonrası dağılımlara benziyor: 3 ve 6 aylık getirilere güçlü, 12 aylığa zayıf yansıma → %50/35/20 harman | Şok düzeltmesi (K137) + kart rozeti |
| Eyl–Eki 2026 Nasdaq vakası | −%4,96'lık düşüş haber şokuydu (çip satışları, yapay zekâ finansman endişesi, petrolün ~110 $'a çıkışı, banka not indirimleri); bir ay önceki hiçbir özellikte öngörü izi yok | Dönem testi + rapor 5.6 |
| Benzer dönemler (analoglar) | Nasdaq 1 ayda sinyal testini geçen tek ek bilgi (seçim döneminde hata −%1,4; 2025+ döneminde +%1,1 ile zayıfladı, tabloda görünür) | Sinyal katmanı + Dönem benzerliği sayfası |
| Benzerlik ölçütü seçimi | Dolar ve altın getirisiyle benzerlik anlamsız eşleşmeler veriyordu; faiz / enflasyon / risk iştahı / hisse trendi gruplarına geçildi | K: dönem benzerliği grupları |
| Koşullu hareket (momentum mu, dönüş mü?) | 1 haftada %5 düşüş sonrası 3 ayda eski seviyeye önce dönme: Nasdaq %53 (61 olay) → hafif toparlanma eğilimi; BTC %42 (204 olay) → düşüş devam eğilimi; altın belirsiz | Koşullu hareket sayfası (K155) |
| Petrol şokları | Haftada +%15 petrol → Nasdaq 3 ayda ort. +%6,6 ve %83 yükselme (29 olay; normalde +%4,2). Ayda +%30 petrol → altın 1 ayda yalnız %22 yükselme (9 olay). Ayda −%20 petrol → BTC 1 ayda ort. −%9,2 (10 olay) | Petrol şoku sayfası (K160) |
| Kurum hedefleri | 22 kurumun başlıklardan çıkarılan hedefleri (ör. altın 4.900–5.400 $) sıkı filtrelerle deftere; Black–Litterman tarzı sınırlı ağırlıkla tahmine; isabetleri vade dolunca otomatik puanlanacak | Haberler sayfası + haber ayarı (K152, K156) |
| Piyasa iddiaları | "Nasdaq 2 güçlü yıldan sonra düşer" iddiası %70 → gerçekte 13 olayda %23 (sistem tarihsel oranı kullanıyor). "VIX>30'da S&P 12 ayda yükselir" %82 (11 olay; taban %69). "S&P her 10 yılda %30+ düşer" → 10 yıllık pencerelerin %69'unda. "Reel faiz negatifken altın 12 ayda yükselir" %64 (14 olay; taban %60). "Halving sonrası BTC 12 ayda yükselir" 3/3 ama örnek çok az. "Seçim yılı sonrası Nasdaq yükselir" 10 olayda 9 | İddialar sayfası (K165) |
| LSTM ve topluluk | LSTM tek başına hiçbir hücrede şampiyonu geçemedi; LSTM+şampiyon topluluğu Nasdaq 6a ile BTC 3/6a'da kazandı ve orada tahmini veriyor; Nasdaq kilitli 2025+ döneminde LSTM şampiyondan iyiydi | Derin model tablosu (5.2) |
| Yön olasılığı aşırı güveni | Lojistik model 12 ayda %98–100 olasılık verebiliyordu; dönem testi bunu yakaladı → olasılık taban orandan en çok ±20 puan sapar, %5–95 bandında kalır | K163 |
| GDELT ton geçmişi | DOC 2.0 `timelinetone` ile 2017'den bugüne 8 konunun günlük tonu; 7/14/30/90 günlük pencereler artık gerçekten farklı sonuç veriyor (kısa arşiv sorunu böyle çözüldü) | Haberler sayfası (K157–K158) |
| Makro zincirler (etkenler arası) | **Petrol → enflasyon: 3 ay gecikmeyle r=+0,40, iki yarıda da tutarlı (0,42/0,38)** — zincirin önden gösteren tek güçlü halkası. Enflasyon→faiz ve faiz→dolar yalnız eşzamanlı (piyasa önceden fiyatlıyor); faiz→likidite (6 ay, −0,22) yarılar arasında tutarsız | Göstergeler sayfası "Makro zincirler" (K175) |

### 7.2 Test edilip reddedilenler / tahmine alınmayanlar

| Konu | Ne bulduk | Karar |
|---|---|---|
| ABD seçim etkisi | Seçim öncesi/sonrası oynaklık farkı Wilcoxon testinde anlamsız (p≈0,26–0,78) | Senaryo girdisinden kaldırıldı; yalnız iddia IDD-007 olarak izleniyor |
| Geçmiş likidite → gelecek fiyat | 8 likidite ölçüsü + 13 hafta gecikmeli halleri 12 varlık×vade hücresinde sinyal testine girdi; hiçbiri model hatasını azaltmadı. Eşzamanlı bağ ise güçlü: Fed likiditesi artarken BTC sonraki 3 ay ort. +%37,5, azalırken +%11,8; Nasdaq +%4,7 / +%1,7 (13 hafta gecikmeli r=0,17; anlamlılık eşiğinin altında) | Tahmine girmedi; senaryo sorusu, göstergeler ve kartlarda bağlam olarak duruyor (K170) |
| Gelecek likidite bilgisi | Likiditenin 12 ayda artacağı *bilinseydi* değerliydi: geçmişte likidite artarken S&P 6 ayda %80 yükseldi (ort. +%5,9), azalırken %49 (ort. −%0,7). Sorun: gelecek likidite de öngörülemiyor (makro model becerisi ≈0) | Senaryo sayfasında kullanıcının görüşüne bırakıldı |
| Stablecoin arzı → BTC | Öncü değil; fiyatı takip ediyor (en güçlü gecikmede bile korelasyon ters/istikrarsız, 2025+ −0,40) | Yalnız gösterge; BTC likidite endeksine bileşen olarak girer ama endeks de testi geçmedi |
| Dış likidite iddiaları | "Küresel M2, BTC'yi 12 hafta önden gösterir": korelasyon −0,90 ile +0,95 arasında savruluyor, iddia sahipleri bile "tahmin motoru değil" diyor. "5–6 yıllık likidite döngüsü" (Howell): kapalı endeks, 25 yılda ~4 döngü, bağımsız doğrulama yok. "Fed net likiditesi borsayı sürer": 2021 ortasına özgü, 2023–24'te ≈0 | Rapor 5.7 + K170; sisteme alınmadı |
| Haber tonu sinyalleri | 7/30 günlük ton, iyi/kötü haber ayrımı, Fed/likidite/petrol tonu, haber iklimi: hiçbiri henüz kabul şartlarını geçemedi (arşiv 2017+, örnek az) | Sayfada gösteriliyor; her güncellemede yeniden test |
| Uyarlanır aralık genişletme | Son 26 tahminin ıska oranına göre genişletme (λ) hiçbir hücrede tüm geçmişte pinball hatasını düşürmedi | Uygulanmıyor; test her güncellemede tekrarlanıyor (K167) |
| Zincir bileşikleri → tahmin | 3 bileşik (enflasyon baskısı, sıkılaşma, stres) sinyal sınavına girdi; hiçbiri iki yarıda tutarlı iyileşme veremedi → tahmine girmediler. İlginç yan bulgu: stres göstergesi +1 üstüne çıktıktan sonraki 6 ayda Nasdaq ort. +%14,2 ve %71 yükselme (21 olay; normal +%8,4) — strese aşırı tepkiden ortalamaya dönüş; ama bu da tahmin hatasını tutarlı azaltmadığından yalnız bilgi olarak sunulur | Göstergeler sayfası + sinyal tablosu |
| Sinyal kabulünde titizlik | Rastgele üretilmiş sahte haber tonu ilk kuralları 3 hücrede yanlışlıkla geçti → iki yarıda ayrı iyileşme + katsayı işaret tutarlılığı + ≥20 bağımsız dönem şartları eklendi; sahte sinyal artık geçmiyor, gerçek sinyal geçiyor | K171 + birim testleri |

### 7.3 İncelenip henüz test edilemeyenler (veri bekliyor)

| Konu | Durum |
|---|---|
| **BTC kaldıraç birikimi** ("fonlama oranı ve açık pozisyon aşırı artınca sert hareket/çöküş gelir") | Literatürde ve piyasa pratiğinde bilinen bir hipotez; **kendi verimizle henüz test edilmedi** çünkü fonlama/açık pozisyon geçmişi (Binance/Deribit türev verisi) sisteme bağlanmadı. Sinyal katmanı aday eklemeye hazır; veri bağlandığında diğer her bilgiyle aynı sınavdan geçecek. Gelecek işlerin ilk sırasında |
| Zımni oynaklık (VXN/GVZ/DVOL) aralık ayarı | Kod ve sınav hazır; gerçek seriler kullanıcı ortamında ilk güncellemeyle inip test edilecek (K172) |
| Kredi riski (HYG/LQD) | Sinyal adayı olarak eklendi; gerçek seriyle ilk güncellemede test edilecek (K174) |
| FinBERT'in katkısı | FinBERT puanlama çalışıyor; sözlükle uyumu raporlanıyor; "tahmini iyileştiriyor mu" sorusu haber arşivi büyüyünce ölçülecek |
| Kurum isabet karneleri | Hedef tarihleri geldikçe otomatik dolacak; Fed projeksiyon karnesi FRED verisi gerektiriyor |
| Haberin doğrudan model girdisi olması | En az 3–4 aylık kesintisiz haber arşivi şartı; arşiv birikiyor |

## 8. Arayüz

10 sayfa, TR/EN tek katalogdan (eksik anahtar testle yakalanır), 5 tema: **Ana sayfa** (tahmin kartları + güncelleme durumu), **Piyasa** ve **Karşılaştır** (Midas tarzı), **Tahmin** (kartlar; fiyat yolu bant grafiği — log eksenli; "tahmine hangi bilgiler girdi?" tablosu; dönem testi; derin model karşılaştırması; canlı defter; geriye dönük test), **Senaryo**, **Dönem benzerliği**, **Koşullu hareket + Petrol şoku**, **Göstergeler + Likidite**, **Haberler** (haber havası, GDELT uzun dönem tonu, haber iklimi, kurumlar ve hedef defteri), **İddialar**. Her sayede "bu neden böyle" açıklaması ve veri kaynağı yazar; hatalar tek biçimli JSON + kullanıcı diliyle gösterilir.

## 9. MLOps ve Kalite

- **Kurulum:** Docker Compose, 6 servis, tek komut; kod bağlı klasörlerden canlı yüklenir.
- **Otomasyon:** 24 saatte bir tam pipeline; her adım bağımsız hata toleranslı; durum `/api/veri/durum`.
- **Deney kaydı:** MLflow (günlük model + LSTM metrikleri).
- **İzleme:** tahmin defteri + sonuçlar + 11 metrik ailesi PostgreSQL'e; Grafana panosu provisioning ile.
- **Testler:** 68 pytest (model matematiği, sızıntı kontrolleri, sinyal kabul kuralları — rastgele sinyalin geçmediği testle garanti edilir —, i18n bütünlüğü, API uçları, haber ayrıştırma); ruff temiz. CI şablonu `elle_kopyala/ci.yml`.
- **Belgeler:** KARARLAR (170 karar, gerekçeli), GEREKSINIMLER, PROJE_PLANI, ARASTIRMA, KURULUM, IDDIA_KUTUPHANESI, HABER_IKLIMI, bu rapor.

## 10. Sınırlılıklar ve Dürüst Beklenti

1. **Yön öngörüsü yok denecek kadar azdır** ve bu saklanmaz; sistemin değeri kalibre olasılık, risk ölçümü ve şeffaflıktadır (Welch–Goyal 2008 ile uyumlu).
2. Ani haber şokları (Eylül 2026 örneği) hiçbir girdiden önceden görülemez; sistem ancak şok sonrası dağılımı düzeltir.
3. Haber/GDELT arşivi kısa (ton 2017+, başlıklar aylar); haber sinyallerinin gerçek sınavı defter biriktikçe verilecektir.
4. Kurum hedefi çıkarımı başlık metninden yapılır; nadir yanlış pozitifler mümkündür (filtreler K152'de).
5. FRED'e erişilemeyen ağlarda ABD M2 ve Fed projeksiyon karnesi eksik kalır (yedekleri yoktur).
6. BTC'nin 12 yıllık geçmişi uzun vadeli istatistikler için incedir; kartlarda örnek sayıları gösterilir.
7. Deribit DVOL erişimi ağ iznine bağlıdır; inmezse BTC zımni düzeltmesi devre dışı kalır ve bu görünür.

## 11. Gelecek Çalışmalar

Üç varlığı oynaklık-ölçekli tek modelde eğitmek; BTC kaldıraç verileri (fonlama oranı, açık pozisyon); kalibrasyon eğrisi görseli; canlı defterin 3–6 ay biriktirilip raporlanması; sunucu dağıtımı (rehber hazır) ve bildirimler.

Dünya taramasından (K185) çıkan aşamalı plan: (a) resmi RSS kaynakları (Fed, ECB, BIS, IMF basın; CNBC/Yahoo Finance) ile kurum metinlerinin doğrudan analizi; (b) literatürde tutarlı iddiaların (200 günlük ortalama, 2 yıllık yükseliş, getiri eğrisi, VIX rejimleri, Sahm kuralı) iddia motoruna kaynaklı eklenmesi; (c) tahmin aralıklarının uyarlanabilir konformal kalibrasyonu (Gibbs–Candès 2021) ile %50/%90 kapsamanın hedefe çekilmesi; (d) GDPNow tarzı dondurulmuş-kod karne sayfası (her tahmin tarih damgalı; vade bazında hata ve kapsama).

## 12. Depo Haritası ve Çalıştırma

```
docker compose up -d --build          # kurulum (ilk güncelleme otomatik başlar)
docker compose exec backend pytest -q # testler
```
Klasörler: `src/` (veri, haber, analiz, model), `backend/` (API + arayüz), `kutuphane/` (bulgular, tahmin defteri, iddialar), `docs/`, `docker/`, `tests/`. Ayrıntı: `README.md`, `docs/KURULUM.md`.

## 13. Başlıca Kaynaklar

- Welch & Goyal (2008), *A Comprehensive Look at the Empirical Performance of Equity Premium Prediction* — yön öngörüsünün sınırları.
- Gu, Kelly & Xiu (2020), *Empirical Asset Pricing via Machine Learning* — ağaç/NN kantil yaklaşımı.
- Romano, Patterson & Candès (2019), *Conformalized Quantile Regression* — aralık kalibrasyonu.
- Black & Litterman (1992) — görüş harmanlama (kurum hedefleri ve iddialar için uyarlandı).
- GDELT Project DOC 2.0 belgeleri — haber tonu zaman serileri.
- Araghi vd. ve FinBERT (ProsusAI) — finans haber duygu analizi.
- Fed H.4.1 / NY Fed SOMA / ECB ILM veri belgeleri — likidite hesapları.
- Ayrıntılı ve bağlantılı liste: `docs/ARASTIRMA.md`.
