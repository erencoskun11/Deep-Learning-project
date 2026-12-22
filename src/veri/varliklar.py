from pathlib import Path

import pandas as pd

TANIMLAR = {
    "nasdaq100": {"tur": "fiyat", "yatirilabilir": True, "kaynaklar": [("yf_nasdaq100.csv", "tarih", "kapanis", "gunluk", None), ("fred_nasdaq100.csv", "tarih", "deger", "gunluk", None), ("sp500.csv", "Date", "SP500", "aylik", "sp500_aylik")]},
    "sp500": {"tur": "fiyat", "yatirilabilir": True, "kaynaklar": [("yf_sp500_gunluk.csv", "tarih", "kapanis", "gunluk", None), ("fred_sp500.csv", "tarih", "deger", "gunluk", None), ("sp500.csv", "Date", "SP500", "aylik", None)]},
    "altin": {"tur": "fiyat", "yatirilabilir": True, "kaynaklar": [("yf_altin_vadeli.csv", "tarih", "kapanis", "gunluk", None), ("altin.csv", "Date", "Price", "aylik", None)]},
    "btc": {"tur": "fiyat", "yatirilabilir": True, "kaynaklar": [("yf_btc.csv", "tarih", "kapanis", "gunluk", None), ("fred_btc.csv", "tarih", "deger", "gunluk", None)]},
    "petrol": {"tur": "fiyat", "yatirilabilir": True, "kaynaklar": [("yf_petrol_vadeli.csv", "tarih", "kapanis", "gunluk", None), ("fred_petrol_gunluk.csv", "tarih", "deger", "gunluk", None), ("wti.csv", "Date", "Price", "aylik", None)]},
    "dolar": {"tur": "fiyat", "yatirilabilir": False, "kaynaklar": [("yf_dolar_endeksi.csv", "tarih", "kapanis", "gunluk", None), ("fred_dolar_endeksi.csv", "tarih", "deger", "gunluk", None)]},
    "y10": {"tur": "oran", "yatirilabilir": False, "kaynaklar": [("fred_faiz_10y_gunluk.csv", "tarih", "deger", "gunluk", None), ("yf_faiz_10y.csv", "tarih", "kapanis", "gunluk", None), ("y10.csv", "Date", "Rate", "aylik", None)]},
    "vix": {"tur": "gosterge", "yatirilabilir": False, "kaynaklar": [("yf_vix.csv", "tarih", "kapanis", "gunluk", None), ("fred_vix_gunluk.csv", "tarih", "deger", "gunluk", None), ("vix.csv", "DATE", "CLOSE", "gunluk", None)]},
}
SIRA = list(TANIMLAR)


def _oku(yol, tarih, deger):
    df = pd.read_csv(yol, usecols=[tarih, deger])
    s = pd.Series(pd.to_numeric(df[deger], errors="coerce").to_numpy(), index=pd.to_datetime(df[tarih], errors="coerce"))
    s = s[s.index.notna()].dropna()
    s = s[s > 0] if len(s) else s
    return s[~s.index.duplicated(keep="last")].sort_index()


def yukle(veri, anahtar):
    tanim = TANIMLAR[anahtar]
    adaylar = []
    for sira, (dosya, tarih, deger, frekans, vekil) in enumerate(tanim["kaynaklar"]):
        yol = Path(veri) / dosya
        if not yol.exists():
            continue
        try:
            s = _oku(yol, tarih, deger)
        except (ValueError, KeyError):
            continue
        if len(s) < 3:
            continue
        if frekans == "aylik":
            s.index = s.index.to_period("M").to_timestamp(how="start")
        son = s.index[-1] if frekans == "gunluk" else s.index[-1] + pd.offsets.MonthEnd(0)
        puan = (vekil is None, frekans == "gunluk", son - pd.Timedelta(days=7 * sira))
        adaylar.append((puan, s, {"anahtar": anahtar, "tur": tanim["tur"], "yatirilabilir": tanim["yatirilabilir"], "frekans": frekans, "kaynak": dosya, "vekil": vekil}))
    if not adaylar:
        return None, None
    _, s, meta = max(adaylar, key=lambda a: a[0])
    return s, meta


def mevcut(veri):
    sonuc, gorulen = {}, set()
    for anahtar in SIRA:
        s, meta = yukle(veri, anahtar)
        if s is None or meta["kaynak"] in gorulen:
            continue
        gorulen.add(meta["kaynak"])
        sonuc[anahtar] = (s, meta)
    return sonuc
