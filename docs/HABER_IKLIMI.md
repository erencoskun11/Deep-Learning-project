# Haber İklimi Benzerliği (Modül I)

Tarih: 23 Ekim 2026. Kararlar: `KARARLAR.md` K73-K81. Gereksinimler: `GEREKSINIMLER.md` G36-G42.

## 1. Fikir

"2 yıl önce altın hakkında çok sayıda olumlu haber vardı ve altın iyi gitti. Bu yıl benzer bir haber havası oluşursa benzer bir sonuç görülebilir."

Sistem her ay için bir **haber iklimi** çıkarır. Bugünkü iklime en çok benzeyen geçmiş ayları bulur ve o aylardan sonra varlıkların ne yaptığına bakar. Bu bilgiyle tahmini, veriden öğrenilmiş sınırlı bir ağırlıkla değiştirir.

## 2. Literatür dayanağı ve uyarılar

- **Business News and Business Cycles (Bybee, Kelly, Manela, Xiu):** 1984-2017 arasındaki 763.887 WSJ makalesi 180 konuya ayrılmış. Konu ağırlıkları S&P 500 aylık getirilerinin yaklaşık dörtte birini açıklıyor; resesyon haberleri sanayi üretimini ve istihdamı güçlü şekilde öngörüyor. Sonuç: haber iklimi gerçek bilgi taşıyor.
- **Media Makes Momentum (Hillert, Jacobs, Müller, RFS 2014):** 2,2 milyon gazete makalesi. Haberlerde çok yer alan hisselerde momentum daha güçlü, ancak etki **uzun vadede tersine dönüyor**. Sonuç: aynı sinyal kısa vadede "devam" (momentum), uzun vadede "tersine dönüş" anlamına gelebilir.
- **Altında ilgi-getiri ilişkisi (Piccoli ve de Castro, Resources Policy 2021):** İlgi boğa piyasasında getiriyle pozitif, ayı piyasasında negatif ilişkili. Ayrıca **fiyat trendleri ilgiyi artırıyor**. Sonuç: haberlerin bir kısmı fiyatı yönlendirmiyor, fiyatın peşinden geliyor (ters nedensellik).

Bu üç bulgu tasarıma doğrudan yansır (bölüm 4):
1. Sinyalin yönü sabitlenmez, ufka göre veriden öğrenilir.
2. Geçmiş getiri kontrol edilir; haber, fiyatın kendisinin zaten söylediğinin ötesinde bilgi taşımalıdır.
3. Sinyalin piyasa durumuna göre (boğa/ayı rejimi, K12) farklı davranmasına izin verilir.

## 3. Haber iklimi nasıl ölçülür?

Her varlık ve her ay için:

| Bileşen | Açıklama |
|---|---|
| Hacim | Varlıktan bahseden haber sayısı (toplam habere oranla) |
| Hacim trendi | Son 3 aydaki değişim |
| Ton | FinBERT ortalama skoru (−1..+1) |
| Ton dağılımı | Olumlu / olumsuz / nötr oranları |
| Konu profili | Haber başlıklarının anlam vektörlerinin (sentence embedding, 384 boyut) ortalaması; PCA ile 20 boyuta indirgenir |
| Konu payları | Enflasyon, faiz, jeopolitik, merkez bankası alımı, ETF girişi, regülasyon, halving gibi etiket oranları |

## 4. Tahmine nasıl katılır?

### 4.1 Benzer dönemleri bulma (analog)
- Bugünkü iklim vektörü ile geçmiş tüm ayların vektörü kosinüs benzerliğiyle karşılaştırılır.
- Sadece sonucu bugünden önce belli olmuş aylar kullanılır (ufuk kadar boşluk; sızıntı yok).
- En benzer 10 ay seçilir. Bu ayları izleyen 1/3/6/12 aylık getiriler, benzerlik ağırlıklı bir "analog dağılım" oluşturur.

### 4.2 Ağırlığın öğrenilmesi
- Analog tahmin ile model tahmininin karışım ağırlığı walk-forward testte veriden öğrenilir (stacking). Elle verilmez.
- Ağırlık her varlık ve ufuk için ayrı öğrenilir. Örneğin altın 1 ayda pozitif (momentum), 12 ayda sıfır ya da negatif (tersine dönüş) çıkabilir.
- Üst sınır 0,30. Modül H (iddialar) ile birlikte toplam dış ayar en fazla 0,50 olur.
- Walk-forward testte katkı yoksa ağırlık 0'a iner. Sistem bu durumda "haber iklimi bu varlıkta öngörü gücü göstermedi" diye raporlar.

### 4.3 Model içine özellik olarak
- Haber iklimi vektörü Modül B'ye de girdi olarak verilir.
- Ablation: haber iklimli ve haber iklimsiz model karşılaştırılır.

### 4.4 Ters nedensellik kontrolü
- Analog arama, son 3 ve 12 aylık getiriyi de içeren ve içermeyen iki biçimde yapılır.
- Haber iklimi, geçmiş getiri sabitken de katkı veriyorsa "haber ek bilgi taşıyor" denir. Vermiyorsa "haber fiyatı izliyor, ek bilgi yok" diye raporlanır.

### 4.5 Örnek hesap
- Model altının 3 ayda yükselme olasılığına %55 diyor.
- En benzer 10 analog ayın 7'sinde altın 3 ay sonra yükselmiş (benzerlik ağırlıklı oran %72).
- Öğrenilmiş ağırlık 0,20 → 0,20 × 72 + 0,80 × 55 = **%58,4**.

## 5. Arayüz

- "Haber iklimi" kartı: "Bu ayın altın haber iklimi en çok Ağustos 2024'e benziyor (benzerlik 0,87). O dönemden sonraki 3 ayda altın +%8."
- En benzer 5 dönemin listesi ve her birinden sonra ne olduğu
- Bugünkü iklim ile en benzer dönemin yan yana karşılaştırması (hacim, ton, konu payları)
- Bulut grafiğinde etiket: "Haber iklimi ayarı: +3,4 puan (ağırlık %20)"; tek tıkla kapatılabilir

## 6. Veri ve hesaplama

- **Geçmiş haber:** FNSPID finans haber veri seti, PreBit (kripto), CryptoPanic (güncel). GDELT (küresel haber veritabanı, ton skorlu) aday kaynak olarak değerlendirilecek.
- **Tek seferlik toplu işleme:** Milyonlarca başlığın FinBERT ve embedding'den geçirilmesi Colab GPU'sunda yapılır. Sonuçlar dosyaya kaydedilir.
- **Bellek:** 1 milyon başlık × 384 boyut × 4 bayt ≈ 1,5 GB embedding. Fazla RAM'in en somut faydası bu adımdadır. Aylık özet vektörler ise çok küçüktür (KB düzeyinde).
- **Sunucuda:** Sadece o günün yeni başlıkları işlenir ve aylık vektör güncellenir. 4 GB sunucuda rahatça çalışır.

## 7. Gerçekçi sınırlar

- Haber verisi yaklaşık 2010'dan itibaren yoğun. Bu ~180 aylık geçmiş demek; analog havuzu sınırlı. Benzerlik 0,6'nın altındaysa "benzer dönem yok" uyarısı verilir.
- Benzer haber iklimi benzer sonucu garanti etmez. Bu modül tahmini yönlendirmez, sadece sınırlı ve veriden öğrenilmiş bir ayar yapar.
- Haberlerin bir kısmı fiyatın peşinden gelir. Bölüm 4.4'teki kontrol bu yüzden zorunludur.
