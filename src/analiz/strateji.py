import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from src.analiz import ay_ici

VARLIKLAR = ("nasdaq100", "sp500", "altin", "btc")
BASLANGIC = pd.Timestamp("2000-01-01")
MALIYET = 0.001
OYNAK_ESIK = 2 / 3
DUSUS_ESIK = -5.0
YUKSELIS_ESIK = 5.0
TREND_AY = 10
KURALLAR = {
    "elde_tut": {"ad": "Hep elde tut", "aciklama": "Her zaman tamamı yatırımda (kıyas)."},
    "sabit_yarim": {"ad": "Hep yarı yarıya (kıyas)", "aciklama": "Her zaman yarısı yatırımda, yarısı nakit. Pozisyonu azaltmanın tek başına ne yaptığını gösterir; \"düşüşte ekle\" kuralının doğru kıyası budur."},
    "oynakta_yarisi": {"ad": "Oynak dönemde payı yarıya indir", "aciklama": "Kendi oynaklığı son 10 yılın en yüksek üçte birindeyse yarısı nakit."},
    "dusus_sonrasi_cik": {"ad": "Düşüşten sonra çık", "aciklama": "Son ay %5 ya da fazla düştüyse sonraki ay tamamı nakit (\"düşüş sürer\" varsayımı)."},
    "dusus_sonrasi_al": {"ad": "Düşüşte ekle", "aciklama": "Normalde yarısı yatırımda; son ay %5 ya da fazla düştüyse tamamı yatırımda (\"düşüş fırsattır\" varsayımı)."},
    "kar_al": {"ad": "Yükselişte kâr al", "aciklama": "Son ay %5 ya da fazla yükseldiyse sonraki ay yarısı nakit."},
    "karma_risk": {"ad": "Karma risk kuralı", "aciklama": "Oynak ve son ay düşüşlüyse tamamı nakit; yalnız oynaksa yarısı nakit; değilse tamamı yatırımda."},
    "trend": {"ad": "Trend kuralı (10 aylık ortalama)", "aciklama": "Fiyat 10 aylık ortalamanın altındaysa nakit (klasik kıyas kuralı)."},
}


def pozisyon(kural, vol_yuzdelik, gecmis_ay, ustunde):
    oynak = bool(pd.notna(vol_yuzdelik) and vol_yuzdelik > OYNAK_ESIK)
    dustu = bool(pd.notna(gecmis_ay) and gecmis_ay <= DUSUS_ESIK)
    cikti = bool(pd.notna(gecmis_ay) and gecmis_ay >= YUKSELIS_ESIK)
    if kural == "elde_tut":
        return 1.0
    if kural == "sabit_yarim":
        return 0.5
    if kural == "oynakta_yarisi":
        return 0.5 if oynak else 1.0
    if kural == "dusus_sonrasi_cik":
        return 0.0 if dustu else 1.0
    if kural == "dusus_sonrasi_al":
        return 1.0 if dustu else 0.5
    if kural == "kar_al":
        return 0.5 if cikti else 1.0
    if kural == "karma_risk":
        return 0.0 if (oynak and dustu) else (0.5 if oynak else 1.0)
    if kural == "trend":
        return 1.0 if ustunde else 0.0
    raise KeyError(kural)


def faiz_serisi(veri):
    yol = Path(veri) / "yf_faiz_3ay.csv"
    if not yol.exists():
        return None
    d = pd.read_csv(yol, usecols=["tarih", "kapanis"])
    s = pd.Series(pd.to_numeric(d["kapanis"], errors="coerce").to_numpy(), index=pd.to_datetime(d["tarih"], errors="coerce")).dropna()
    return s[~s.index.duplicated(keep="last")].sort_index()


def aylik_durum(s):
    sonlar = s.groupby(s.index.to_period("M")).tail(1)
    _, yuzdelik, _ = ay_ici.durum_serileri(s)
    d = pd.DataFrame({"fiyat": sonlar})
    d["vol_yuzdelik"] = yuzdelik.reindex(sonlar.index).to_numpy()
    d.index = d.index.to_period("M")
    if d.index[-1] == pd.Timestamp.now().to_period("M"):
        d = d.iloc[:-1]
    d["gecmis_ay"] = 100 * (d["fiyat"] / d["fiyat"].shift(1) - 1)
    ort = d["fiyat"].rolling(TREND_AY, min_periods=TREND_AY).mean()
    d["ustunde"] = d["fiyat"] > ort
    d["ort_var"] = ort.notna()
    return d


def pozisyon_tablosu(d):
    return pd.DataFrame({k: [pozisyon(k, r.vol_yuzdelik, r.gecmis_ay, r.ustunde) for r in d.itertuples()] for k in KURALLAR}, index=d.index)


def nakit_getirisi(tarihler, nakit):
    cikti = []
    for t in tarihler:
        y = nakit.asof(t.to_timestamp(how="end")) if nakit is not None else np.nan
        cikti.append(float(y) / 1200 if pd.notna(y) else 0.0)
    return np.array(cikti)


def getiri_serisi(d, poz, nakit, maliyet=MALIYET):
    fiyat = d["fiyat"].to_numpy()
    tarih = list(d.index)
    nk = nakit_getirisi(tarih, nakit)
    sonuc = {}
    for k in poz:
        p = poz[k].to_numpy()
        onceki = 0.0
        getiri = []
        for i in range(len(tarih) - 1):
            r = fiyat[i + 1] / fiyat[i] - 1
            getiri.append(p[i] * r + (1 - p[i]) * nk[i] - maliyet * abs(p[i] - onceki))
            onceki = p[i]
        sonuc[k] = pd.Series(getiri, index=pd.PeriodIndex(tarih[1:], freq="M"))
    return pd.DataFrame(sonuc), pd.Series(nk[:-1], index=pd.PeriodIndex(tarih[1:], freq="M"))


def olcutler(g, nakit_aylik=None):
    g = g.dropna()
    n = len(g)
    if n < 12:
        return None
    egri = (1 + g).cumprod()
    tepe = egri.cummax()
    dd = (egri / tepe - 1).min()
    yil = n / 12
    cagr = egri.iloc[-1] ** (1 / yil) - 1
    vol = g.std() * np.sqrt(12)
    fazla = g - (nakit_aylik.reindex(g.index).fillna(0) if nakit_aylik is not None else 0)
    sharpe = fazla.mean() * 12 / vol if vol > 0 else None
    return {"ay": int(n), "yillik_getiri": round(float(cagr) * 100, 2), "yillik_oynaklik": round(float(vol) * 100, 2), "sharpe": None if sharpe is None else round(float(sharpe), 2),
            "en_buyuk_dusus": round(float(dd) * 100, 1), "carpan": round(float(egri.iloc[-1]), 2), "en_kotu_ay": round(float(g.min()) * 100, 1)}


def parcalar(index):
    n = len(index)
    orta = index[n // 2]
    son5 = index[-60:][0] if n > 60 else index[0]
    return {"tum": (index[0], index[-1]), "ilk_yari": (index[0], index[n // 2 - 1]), "ikinci_yari": (orta, index[-1]), "son_5_yil": (son5, index[-1])}


def kural_karsilastirmasi(g, poz, nakit_aylik):
    cikti = {}
    for ad, (bas, bit) in parcalar(g.index).items():
        dilim = g.loc[bas:bit]
        o = {k: olcutler(dilim[k], nakit_aylik) for k in g.columns}
        for k in g.columns:
            if o[k] is None:
                continue
            pz = poz[k].reindex(dilim.index)
            o[k]["yatirimda_oran"] = round(float(pz.mean()) * 100)
            o[k]["degisim_sayisi"] = int((poz[k].reindex(dilim.index).diff().abs() > 0).sum())
        cikti[ad] = {"baslangic": str(bas), "bitis": str(bit), "kurallar": o}
    return cikti


def hukum(karsilastirma):
    h = {}
    for k in KURALLAR:
        if k == "elde_tut":
            continue
        yarilar = [karsilastirma[y]["kurallar"].get(k) for y in ("ilk_yari", "ikinci_yari")]
        taban = [karsilastirma[y]["kurallar"].get("elde_tut") for y in ("ilk_yari", "ikinci_yari")]
        if any(x is None for x in yarilar + taban):
            h[k] = {"durum": "veri_yok"}
            continue
        sharpe = [a["sharpe"] - b["sharpe"] for a, b in zip(yarilar, taban)]
        dusus = [a["en_buyuk_dusus"] - b["en_buyuk_dusus"] for a, b in zip(yarilar, taban)]
        getiri = [a["yillik_getiri"] - b["yillik_getiri"] for a, b in zip(yarilar, taban)]
        h[k] = {"sharpe_farki": [round(x, 2) for x in sharpe], "dusus_farki": [round(x, 1) for x in dusus], "getiri_farki": [round(x, 2) for x in getiri],
                "sharpe_iki_yarida_iyi": bool(all(x > 0 for x in sharpe)), "dusus_iki_yarida_az": bool(all(x > 0 for x in dusus)), "getiri_iki_yarida_iyi": bool(all(x > 0 for x in getiri))}
    return h


def simdi(s, d):
    vol, yuzdelik, _ = ay_ici.durum_serileri(s)
    y = yuzdelik.dropna()
    if y.empty:
        return None
    son = s.index[-1]
    onceki = s[s.index <= son - pd.DateOffset(months=1)]
    gecmis = 100 * (float(s.iloc[-1]) / float(onceki.iloc[-1]) - 1) if len(onceki) else np.nan
    ort = float(d["fiyat"].iloc[-TREND_AY:].mean()) if len(d) >= TREND_AY else np.nan
    ustunde = bool(float(s.iloc[-1]) > ort) if pd.notna(ort) else True
    kayit = {"tarih": son.strftime("%Y-%m-%d"), "vol_yuzdelik": round(float(y.iloc[-1]) * 100), "gecmis_ay": None if pd.isna(gecmis) else round(float(gecmis), 2), "trend_ustunde": ustunde, "pozisyonlar": {}}
    for k in KURALLAR:
        kayit["pozisyonlar"][k] = pozisyon(k, float(y.iloc[-1]), gecmis, ustunde)
    return kayit


def varlik_analizi(s, nakit):
    d = aylik_durum(s)
    d = d[(d.index.to_timestamp() >= BASLANGIC) & d["vol_yuzdelik"].notna() & d["gecmis_ay"].notna() & d["ort_var"]]
    if len(d) < 36:
        return None
    poz = pozisyon_tablosu(d)
    g, nakit_aylik = getiri_serisi(d, poz, nakit)
    poz = poz.iloc[:-1]
    poz.index = g.index
    karsilastirma = kural_karsilastirmasi(g, poz, nakit_aylik)
    egri = (1 + g).cumprod()
    return {"veri_baslangic": str(g.index[0]), "veri_bitis": str(g.index[-1]), "ay": int(len(g)), "karsilastirma": karsilastirma, "hukum": hukum(karsilastirma), "simdi": simdi(s, aylik_durum(s)),
            "egri": {"ay": [str(x) for x in egri.index], **{k: [round(float(v), 4) for v in egri[k]] for k in egri.columns}}}


def calistir(veri, kutuphane):
    veri, kutuphane = Path(veri), Path(kutuphane)
    nakit = faiz_serisi(veri)
    cikti = {"uretim": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "maliyet": MALIYET, "kurallar": KURALLAR,
             "esikler": {"oynak": round(OYNAK_ESIK, 3), "dusus": DUSUS_ESIK, "yukselis": YUKSELIS_ESIK, "trend_ay": TREND_AY}, "varliklar": {}}
    for a in VARLIKLAR:
        s = ay_ici.gunluk_seri(veri, a)
        if s is None or len(s) < 1000:
            continue
        r = varlik_analizi(s, nakit)
        if r is not None:
            cikti["varliklar"][a] = r
    yol = kutuphane / "bulgular" / "strateji.json"
    yol.parent.mkdir(parents=True, exist_ok=True)
    yol.write_text(json.dumps(cikti, ensure_ascii=False, indent=1), encoding="utf-8")
    return cikti
