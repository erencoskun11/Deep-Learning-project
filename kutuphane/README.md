# Bilgi Kütüphanesi

Modelin karar verirken kullandığı, analizlerden üretilmiş makine tarafından okunabilir çıktılar. Her dosya bir üretici script tarafından yazılır; elle düzenlenmez.

## Kurallar

1. **Geleceği görme yok:** `ozellikler/` altındaki her satır, yalnızca o ay ve öncesindeki veriyle hesaplanır. Ölçekleme (z-skor) da o aya kadar olan veriyle yapılır.
2. **Kullanılabilir tarih:** Ay `t` satırı, `t` ayının bitiminden 15 gün sonra kullanılabilir. Bunun nedeni CPI'nın bir sonraki ayın ortasında açıklanmasıdır. Model eğitiminde bu satırlar 1 ay gecikmeli bağlanır.
3. **Sabit şema:** Sütun adı veya birimi değişirse dosya adına yeni sürüm eki verilir (`_v2`), eski dosya silinmez. Sadece yeni sütun veya alan eklemek sürüm gerektirmez.
4. **Birimler:** Tüm getiri ve değişimler yüzde veya yüzde puandır. Faiz ve enflasyon seviyeleri yüzdedir.

## İçerik

### `ozellikler/durum_vektoru_aylik.csv`
Üretici: `src/analiz/donem_benzerligi.py`. Aralık: 1973-01'den son tam aya kadar.

| Sütun | Anlamı | Birim |
|---|---|---|
| enf | Yıllık CPI enflasyonu | % |
| enf_ivme | Enflasyonun 12 aylık değişimi | puan |
| y10 | ABD 10 yıllık tahvil faizi | % |
| y10_deg | 10 yıllık faizin 12 aylık değişimi | puan |
| reel10 | 10 yıllık faiz − enflasyon | % |
| sp_get12 | S&P 500 12 aylık getiri | % |
| sp_dd | S&P 500 zirveden uzaklık | % (≤0) |
| sp_vol | S&P 500 12 aylık gerçekleşen oynaklık (yıllık) | % |
| altin_get12 | Altın 12 aylık getiri | % |
| altin_reel_sapma | Enflasyondan arındırılmış altının 10 yıllık ortalamasından sapması | % |
| dolar_get12 | Basit dolar endeksi (JPY, CAD, CHF, GBP, DEM/EUR sepeti) 12 aylık değişim | % |
| petrol_get12 | WTI 12 aylık değişim (1987+) | % |
| vix | VIX aylık ortalama (1990+) | puan |

### `ozellikler/analog_ozellikleri_aylik.csv`
Her ay `t` için, o aya en çok benzeyen 5 geçmiş dönem (aralarında en az 12 ay olacak şekilde) ve o dönemlerden sonra ne olduğu. Adaylar en geç `t − 12` aydır; böylece adayların 12 aylık sonucu `t` anında bilinir. Aralık: 1988-01'den son tam aya kadar.

| Sütun | Anlamı |
|---|---|
| analog_mesafe_min | En benzer dönemin uzaklığı (z-skor uzayında, grup ağırlıklı) |
| analog_mesafe_ort5 | 5 analogun ortalama uzaklığı |
| analog1_grup_fark_{grup} | En benzer dönemle grup bazında ortalama mutlak z farkı (enflasyon, faiz, hisse_risk, altin, dolar) |
| analog_{varlik}_{ufuk}_ort | Analoglardan sonraki getirinin benzerlik ağırlıklı ortalaması (sp, altin; 3a, 6a, 12a) |
| analog_{varlik}_{ufuk}_yukselis_orani | Analogların kaçında yükseliş olduğu (0-1) |
| analog_y10_12a_ort | Analoglardan sonra 10 yıllık faizdeki 12 aylık değişim ortalaması |
| analog_enf_12a_ort | Analoglardan sonra enflasyondaki 12 aylık değişim ortalaması |
| analog_aylari | Seçilen 5 analog ay (noktalı virgülle) |
| senaryo_olasilik_{senaryo} | En benzer 10 dönemin sonraki 12 ayına göre senaryo olasılığı (ham, 0-1): risk_istahi_devam, likidite_her_sey_yukselir, riskten_kacis, sikilasma_her_sey_duser |
| benzersizlik_yuzdelik | O ayın en yakın analog uzaklığının geçmiş aylara göre yüzdeliği (1'e yakın = tarihte benzeri az) |

### `bulgular/donem_benzerligi_{ay}.json`
O ayın anlık özeti. Arayüz ve rapor üreticisi (`src/rapor/donem_raporu.py`) bu dosyayı okur.

| Alan | İçerik |
|---|---|
| bugun, ozellikler_bugun, yuzdelik_bugun, z_bugun | Bugünkü değerler, tarihsel yüzdelikler, z-skorlar |
| gruplar | Grup → gösterge listesi |
| analoglar | En benzer 5 dönem: uzaklık, grup farkı ve etiketi, o ayın değerleri, sonrası |
| analog_ozeti | 5 dönemin benzerlik ağırlıklı sonrası ortalamaları ve yükseliş oranları |
| analog_karsilastirma | Bugün + 5 dönemin uzaklık matrisi, en yakın ve en farklı çift, dönemler arası yayılımı en büyük göstergeler |
| olasilik_analoglari | Olasılık hesabındaki 10 dönem: uzaklık, ağırlık, senaryo, S&P ve altın 12 ay |
| senaryolar | 4 senaryo: olasılık (ham ve yumuşatılmış, α=0,2), dönemler, tipik sonuç, destekleyen ve zayıflatan göstergeler |
| yukselis_olasiligi_3a, yukselis_olasiligi_12a | S&P ve altın yükseliş olasılıkları |
| bugune_uzaklik_tum_gecmis | Bugünün tüm geçmiş aylara uzaklığı (grafik için) |

## Modelin kullanımı

- Modül B: `analog_ozellikleri_aylik.csv` sütunları ek özellik olarak girer (1 ay gecikmeli). Ablation: analog özellikli ve özelliksiz model karşılaştırılır.
- Modül E: `bulgular/` altındaki son JSON "Bugün hangi döneme benziyor" kartını besler.
- Analog sinyali ile model arasındaki ağırlık K75 kuralıyla walk-forward'da öğrenilir.

## Bilinen eksikler

- Fed faiz oranı, aylık işsizlik, kredi spread'i, M2 ve getiri eğrisi henüz yok (FRED erişimi gelince eklenecek; şema `_v2` olacak).
- Veri kaynağı: GitHub `datasets` organizasyonundaki açık veri setleri (aylık ortalama fiyatlar). Gerçek hatta FRED / ALFRED ilk açıklanan değerleriyle değiştirilecek.
- BTC ve Nasdaq-100 bu analizde yok (geçmişleri kısa). Bu varlıklar için analog sonuçları sadece makro durumu taşır.
