# İddia Kütüphanesi ve İddiayla Ayarlı Tahmin (Modül H)

Tarih: 23 Ekim 2026. Kararlar: `KARARLAR.md` K63-K72. Gereksinimler: `GEREKSINIMLER.md` G28-G35.

## 1. Amaç

Proje ekibinin birlikte kabul ettiği piyasa iddiaları (örn. "Nasdaq-100 2 yıl üst üste yıllık %10'dan fazla yükselirse 3. yıl düşüşle kapanma olasılığı %70") bir kütüphanede tutulur. İddianın koşulu bugün gerçekleşiyorsa sistem tahmin olasılıklarını ve bulut grafiğini iddiaya doğru, kontrollü bir ağırlıkla kaydırır.

## 2. İddianın yaşam döngüsü

```
Taslak → Geçmiş veriyle test (Modül D) → Ekip onayı → Aktif → Canlı karne → (Ağırlık azalır / Askıya alınır)
```

1. **Taslak:** iddia yapılandırılmış biçimde yazılır (bkz. bölüm 3).
2. **Test:** Modül D geçmiş veride iddiayı ölçer: koşul kaç kez oluştu, sonuç kaç kez tuttu, duyarlılık tablosu (eşik ve endeks değişince sonuç).
3. **Onay:** ekip test sonucunu görür ve karar verir:
   - İddia edilen oran ile tarihsel oran arasındaki fark 15 puandan fazlaysa sistem uyarır ve tarihsel oranı kullanmayı önerir.
   - Ekip yine de kendi oranını kullanabilir; bu durumda iddia "uzman görüşü" olarak işaretlenir.
4. **Aktif:** koşul gerçekleştiğinde tahmine katılır.
5. **Canlı karne:** iddiayla ayarlı tahminler ile saf model tahminleri ayrı ayrı tahmin defterine yazılır ve karşılaştırılır.
6. **Otomatik düzeltme:** iddia son 10 sonuçlanmış tahminde saf modelden kötü kaldıysa ağırlığı yarıya iner ve ekibe bildirim gider. İki kez üst üste yarıya inen iddia askıya alınır.

## 3. İddia kayıt formatı

Her iddia `kutuphane/iddialar/` klasöründe bir YAML dosyasıdır ve git ile sürümlenir (arayüzden eklenenler de buraya yazılır). Kod: `src/analiz/iddialar.py`, sayfa: `/sayfa/iddialar`.

```yaml
id: IDD-001
baslik: Nasdaq iki güçlü yıldan sonra düşer
varlik: NASDAQ100
kosul:
  tip: ust_uste_yillik_getiri
  yil_sayisi: 2
  esik_yuzde: 10
  yon: uzeri
sonuc:
  tip: sonraki_yil_kapanis
  yon: dusus
iddia_olasiligi: 0.70
kullanici_agirligi: 0.50
kaynak: ekip görüşü
durum: test_bekliyor
test_sonucu:
  olay_sayisi: null
  tarihsel_oran: null
  guven_araligi: null
onaylayanlar: []
olusturma_tarihi: 2026-10-23
```

Desteklenen koşul tipleri (başlangıç): `ust_uste_yillik_getiri`, `son_n_ay_getiri`, `zirveden_dusus`, `secim_yili`, `reel_faiz_isareti`, `faiz_dongusu`. Yeni tip eklemek kod değişikliği ister (serbest metin değil).

## 4. Tahmini nasıl kaydırır?

### 4.1 Ağırlık hesabı
- Etkin ağırlık = kullanıcı ağırlığı × güven
- Güven = n / (n + 5), n = iddianın geçmişteki bağımsız olay sayısı (az örnekli iddia az etki eder)
- Üst sınır: etkin ağırlık en fazla 0,50 (model hiçbir zaman tamamen devre dışı kalmaz)

Örnek: kullanıcı ağırlığı 0,50, geçmişte 5 olay → güven 5/10 = 0,50 → etkin ağırlık 0,25.

### 4.2 Olasılığın kaydırılması
- Son olasılık = etkin ağırlık × iddia olasılığı + (1 − etkin ağırlık) × model olasılığı
- Örnek: model "3. yıl düşüş" olasılığına %45 diyor, iddia %70, etkin ağırlık 0,25 → 0,25 × 0,70 + 0,75 × 0,45 = **%51,25**

### 4.3 Bulutun kaydırılması
- Model dağılımından 10.000 örnek çekilir.
- İddia dağılımı: koşulun geçmişte gerçekleştiği yıllardaki getirilerden oluşturulur ve düşüş olasılığı iddia olasılığına eşitlenecek şekilde yeniden ağırlıklandırılır.
- Karışım: örneklerin %75'i modelden, %25'i iddia dağılımından alınır (etkin ağırlık 0,25 ise).
- Bulut bantları (±%5, ±%10, P5-P95) bu karışımdan yeniden hesaplanır. Sonuç: medyan ve bantlar iddia yönüne doğru kayar, ama tamamen iddiaya dönmez.

### 4.4 Birden fazla iddia aynı anda aktifse
- Etkin ağırlıkların toplamı 0,50'yi geçemez; geçerse orantılı küçültülür.
- Birbiriyle çelişen iddialar (biri düşüş, biri yükseliş) ekranda uyarıyla gösterilir.

### 4.5 Model içine öğretme (ikinci yol)
- Her iddianın koşulu modele ayrıca bir bayrak özelliği olarak girer (koşul gerçekleşiyor: 1, değil: 0).
- Böylece model iddianın gerçekten işe yarayıp yaramadığını veriden kendisi öğrenir. SHAP değeri bu bayrağın ne kadar önemli olduğunu gösterir.
- Ablation: iddia bayraklı ve bayraksız model karşılaştırılır.

## 5. Arayüz

- Grafikte iki bulut seçilebilir: "Saf model" ve "İddiayla ayarlı". Varsayılan: iddiayla ayarlı, saf model kesikli çizgi olarak üstte.
- Grafiğin üstünde etiket: "Bu tahmin IDD-001 ile ayarlandı (etkin ağırlık %25)". Etikete tıklayınca iddianın test sonucu ve canlı karnesi açılır.
- İddia kütüphanesi sayfası: tüm iddialar, durumları, test sonuçları, canlı isabetleri. Ekleme, düzenleme, onaylama, askıya alma.
- Her iddia tek tıkla kapatılabilir; kapatılınca grafik anında saf modele döner.

## 6. Gerçekçi sınırlar

- İddia yanlışsa tahmini bozar. Bunu önleyen üç kural var: geçmiş veri testi, güven çarpanı, 0,50 üst sınırı. Bunlara canlı karneyle otomatik ağırlık düşürme de eklenir.
- Büyük olaylarla ilgili iddiaların çoğunda geçmişte 10'dan az bağımsız olay vardır. Güven aralıkları geniş olur ve ekranda gösterilir.
- İddiayla ayarlı tahmin "uzman görüşü katılmış senaryo"dur, saf istatistiksel tahmin değildir. Raporda ve ekranda bu ayrım açıkça yazılır.

## 7. İlk iddia listesi (test bekliyor)

| ID | İddia | Durum |
|---|---|---|
| IDD-001 | Nasdaq-100 2 yıl üst üste yıllık %10'dan fazla yükselirse 3. yıl düşüşle kapanma olasılığı %70 | Test bekliyor |
| IDD-002 | ABD borsası (S&P 500) her 10 yılda bir zirveden %30'dan fazla düşer | Test bekliyor |
