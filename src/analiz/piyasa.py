import numpy as np
import pandas as pd

ARALIKLAR = {"1a": pd.DateOffset(months=1), "3a": pd.DateOffset(months=3), "6a": pd.DateOffset(months=6), "yb": None, "1y": pd.DateOffset(years=1), "5y": pd.DateOffset(years=5), "10y": pd.DateOffset(years=10), "20y": pd.DateOffset(years=20), "tumu": None}
OZET_ARALIKLARI = ("1a", "3a", "6a", "yb", "1y", "5y")
YIL_GUN = 252


def baslangic_tarihi(s, aralik):
    son = s.index[-1]
    if aralik == "tumu":
        return s.index[0]
    if aralik == "yb":
        return pd.Timestamp(year=son.year - 1, month=12, day=31)
    return son - ARALIKLAR[aralik]


def deger_tarihinde(s, tarih):
    onceki = s.loc[:tarih]
    return (onceki.index[-1], float(onceki.iloc[-1])) if len(onceki) else (None, None)


def degisim(s, aralik, tur):
    t0, v0 = deger_tarihinde(s, baslangic_tarihi(s, aralik))
    if v0 is None or t0 == s.index[-1]:
        return None
    v1 = float(s.iloc[-1])
    return round(v1 - v0, 3) if tur == "oran" else round(100 * (v1 / v0 - 1), 2)


def seyrelt(s, n=120):
    if len(s) <= n:
        return s
    adim = int(np.ceil(len(s) / n))
    secim = s.iloc[::-1][::adim].iloc[::-1]
    return secim


def periyot_yili(s):
    if len(s) < 3:
        return YIL_GUN
    gun = (s.index[-1] - s.index[0]).days / max(len(s) - 1, 1)
    return 12 if gun > 20 else (52 if gun > 5 else YIL_GUN)


def istatistik(s, tur, fmt="%Y-%m-%d"):
    if len(s) < 2:
        return {}
    v0, v1 = float(s.iloc[0]), float(s.iloc[-1])
    yil = (s.index[-1] - s.index[0]).days / 365.25
    log_get = np.log(s).diff().dropna()
    zirve = s.cummax()
    dusus = s / zirve - 1
    dip_tarih = dusus.idxmin()
    zirve_tarih = s.loc[:dip_tarih].idxmax()
    sonuc = {
        "baslangic": {"tarih": s.index[0].strftime(fmt), "deger": round(v0, 4)},
        "bitis": {"tarih": s.index[-1].strftime(fmt), "deger": round(v1, 4)},
        "en_yuksek": {"tarih": s.idxmax().strftime(fmt), "deger": round(float(s.max()), 4)},
        "en_dusuk": {"tarih": s.idxmin().strftime(fmt), "deger": round(float(s.min()), 4)},
        "yil": round(yil, 2),
    }
    if tur == "oran":
        sonuc["degisim_puan"] = round(v1 - v0, 3)
        return sonuc
    sonuc["degisim_yuzde"] = round(100 * (v1 / v0 - 1), 2)
    sonuc["yillik_getiri"] = round(100 * ((v1 / v0) ** (1 / yil) - 1), 2) if yil >= 0.95 else None
    sonuc["yillik_oynaklik"] = round(float(log_get.std() * np.sqrt(periyot_yili(s)) * 100), 2) if len(log_get) > 2 else None
    sonuc["max_dusus"] = {"yuzde": round(float(dusus.min()) * 100, 2), "zirve": zirve_tarih.strftime(fmt), "dip": dip_tarih.strftime(fmt)}
    sonuc["zirveden_uzaklik"] = round(float(dusus.iloc[-1]) * 100, 2)
    return sonuc


def kes(s, aralik):
    t0, _ = deger_tarihinde(s, baslangic_tarihi(s, aralik))
    return s.loc[t0:] if t0 is not None else s


def tarih_bicimi(meta):
    return "%Y-%m" if meta["frekans"] == "aylik" else "%Y-%m-%d"


def veri_yasi(s, meta, bugun=None):
    bugun = pd.Timestamp(bugun or pd.Timestamp.now().normalize())
    son = s.index[-1] + pd.offsets.MonthEnd(0) if meta["frekans"] == "aylik" else s.index[-1]
    return max(0, int((bugun - son).days))


def ozet_satiri(s, meta):
    spark = seyrelt(kes(s, "1y"), 60)
    fmt = tarih_bicimi(meta)
    tum = istatistik(s, meta["tur"], fmt)
    return {
        **meta, "son": round(float(s.iloc[-1]), 4), "son_tarih": s.index[-1].strftime(fmt), "ilk_tarih": s.index[0].strftime(fmt), "veri_yasi_gun": veri_yasi(s, meta),
        "degisim": {a: degisim(s, a, meta["tur"]) for a in OZET_ARALIKLARI},
        "zirveden_uzaklik": tum.get("zirveden_uzaklik"), "tum_zamanlar_en_yuksek": tum["en_yuksek"],
        "spark": [round(float(v), 4) for v in spark],
    }


def aylik(s):
    return s.resample("ME").last().dropna()


def karsilastir(seriler, aralik):
    aylik_mi = aralik in ("5y", "10y", "20y", "tumu") or any(m["frekans"] == "aylik" for _, m in seriler.values())
    hazir = {}
    for a, (s, m) in seriler.items():
        k = kes(s, aralik)
        hazir[a] = aylik(k) if aylik_mi else k
    tablo = pd.DataFrame(hazir)
    if not aylik_mi:
        tablo = tablo.ffill(limit=3)
    tablo = tablo.dropna()
    if len(tablo) < 3:
        return None
    endeks = tablo / tablo.iloc[0] * 100
    getiriler = aylik(tablo).pct_change().dropna() if not aylik_mi else tablo.pct_change().dropna()
    korelasyon = getiriler.corr().round(2) if len(getiriler) >= 6 else None
    ozet = {}
    for a in tablo.columns:
        ist = istatistik(tablo[a], "fiyat")
        g = getiriler[a] if a in getiriler else pd.Series(dtype=float)
        ozet[a] = {
            "toplam_getiri": ist["degisim_yuzde"], "yillik_getiri": ist["yillik_getiri"], "yillik_oynaklik": ist["yillik_oynaklik"],
            "max_dusus": ist["max_dusus"]["yuzde"],
            "getiri_risk": round(ist["yillik_getiri"] / ist["yillik_oynaklik"], 2) if ist["yillik_getiri"] is not None and ist["yillik_oynaklik"] else None,
            "en_iyi_ay": round(float(g.max()) * 100, 2) if len(g) else None, "en_kotu_ay": round(float(g.min()) * 100, 2) if len(g) else None,
            "pozitif_ay_orani": round(float((g > 0).mean()), 3) if len(g) else None,
        }
    sirali = sorted(ozet, key=lambda a: -ozet[a]["toplam_getiri"])
    fmt = "%Y-%m" if aylik_mi else "%Y-%m-%d"
    return {
        "frekans": "aylik" if aylik_mi else "gunluk", "baslangic": tablo.index[0].strftime(fmt), "bitis": tablo.index[-1].strftime(fmt),
        "tarih": [t.strftime(fmt) for t in endeks.index], "endeks": {a: [round(float(v), 2) for v in endeks[a]] for a in endeks.columns},
        "ozet": ozet, "siralama": sirali,
        "korelasyon": {a: {b: float(korelasyon.loc[a, b]) for b in korelasyon.columns} for a in korelasyon.index} if korelasyon is not None else None,
    }


def irr_aylik(akislar):
    akislar = np.asarray(akislar, dtype=float)
    if akislar[-1] <= 0 or akislar[:-1].sum() >= 0:
        return None

    def npv(r):
        with np.errstate(all="ignore"):
            return float(np.sum(akislar * (1 + r) ** -np.arange(len(akislar), dtype=float)))

    alt, ust = -0.5, 1.0
    if npv(alt) * npv(ust) > 0:
        return None
    for _ in range(200):
        orta = (alt + ust) / 2
        if npv(alt) * npv(orta) <= 0:
            ust = orta
        else:
            alt = orta
    return (alt + ust) / 2


def yatirim(s, tutar, baslangic, aylik_ek=0.0, bitis=None):
    fiyat = aylik(s)
    bas = pd.Timestamp(baslangic).to_period("M").to_timestamp(how="end").normalize()
    fiyat = fiyat.loc[fiyat.index >= bas]
    if bitis:
        fiyat = fiyat.loc[fiyat.index <= pd.Timestamp(bitis).to_period("M").to_timestamp(how="end").normalize()]
    if len(fiyat) < 2:
        return None
    if (fiyat.index[0].to_pydatetime() - bas.to_pydatetime()).days > 45:
        return None
    son_fiyat = float(s.loc[: fiyat.index[-1] + pd.Timedelta(days=31)].iloc[-1])
    adet, yatirilan, seri_deger, seri_yatirilan, akis = 0.0, 0.0, [], [], []
    for i, (t, p) in enumerate(fiyat.items()):
        miktar = tutar if i == 0 else aylik_ek
        adet += miktar / p
        yatirilan += miktar
        akis.append(-miktar)
        seri_deger.append(round(adet * p, 2))
        seri_yatirilan.append(round(yatirilan, 2))
    deger = adet * son_fiyat
    seri_deger[-1] = round(deger, 2)
    akis[-1] += deger
    r = irr_aylik(akis)
    yil = (fiyat.index[-1] - fiyat.index[0]).days / 365.25
    return {
        "baslangic": fiyat.index[0].strftime("%Y-%m"), "bitis": fiyat.index[-1].strftime("%Y-%m"), "yil": round(yil, 2),
        "yatirilan": round(yatirilan, 2), "deger": round(deger, 2), "kar": round(deger - yatirilan, 2),
        "getiri_yuzde": round(100 * (deger / yatirilan - 1), 2), "yillik_getiri": round(100 * ((1 + r) ** 12 - 1), 2) if r is not None else None,
        "alis_fiyati": round(float(fiyat.iloc[0]), 4), "son_fiyat": round(son_fiyat, 4), "adet": round(adet, 6),
        "en_dusuk_deger": round(min(seri_deger), 2),
        "tarih": [t.strftime("%Y-%m") for t in fiyat.index], "seri_deger": seri_deger, "seri_yatirilan": seri_yatirilan,
    }
