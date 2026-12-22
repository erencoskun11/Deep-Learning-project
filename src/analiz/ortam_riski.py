import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from src.model import dusus_modeli as dm

VARLIKLAR = ("sp500", "nasdaq100")
HEDEFLER = (("12", 10), ("12", 20), ("6", 10))
UFUK_GUN = {"6": 126, "12": 252}
OZELLIKLER = ("cape_yuzdelik", "getiri_2y", "ma200", "faiz_degisim", "enflasyon", "vol_yuzdelik", "boga_yasi")
BAYRAKLAR = {
    "cape_yuzdelik": (">=", 0.8), "getiri_2y": (">=", 50.0), "faiz_degisim": (">=", 1.0), "enflasyon": (">=", 5.0),
    "vol_yuzdelik": (">=", 0.8), "ma200": ("<", 0.0), "boga_yasi": (">=", 60.0), "vade_farki": ("<=", 0.0),
}
TEST_BASLANGIC = {"sp500": pd.Timestamp("1950-01-01"), "nasdaq100": pd.Timestamp("1996-01-01")}
MIN_EGITIM_AY = 240
PENCERE_AY = 480
YENILEME_AY = 12
YUMUSATMA = 10
CEZA = 10.0
TOLERANS = pd.Timedelta(days=100)
MIN_CAPE_GECMIS = 240
VOL_GECMIS = 120
BAYRAK_GRUPLARI = (0, 1, 2, 3, 4)
MIN_BAGIMSIZ = 20
SECIM_FARKI = 0.03


def gunluk_oku(veri, dosya):
    yol = Path(veri) / dosya
    if not yol.exists():
        return None
    d = pd.read_csv(yol, usecols=["tarih", "kapanis"])
    s = pd.Series(pd.to_numeric(d["kapanis"], errors="coerce").to_numpy(), index=pd.to_datetime(d["tarih"], errors="coerce")).dropna()
    s = s[(s > 0) & s.index.notna()]
    return s[~s.index.duplicated(keep="last")].sort_index()


def aylik_oku(yol, tarih, deger):
    if not Path(yol).exists():
        return None
    d = pd.read_csv(yol, usecols=[tarih, deger])
    s = pd.Series(pd.to_numeric(d[deger], errors="coerce").to_numpy(), index=pd.to_datetime(d[tarih], errors="coerce")).dropna()
    s = s[s.index.notna()]
    s.index = s.index.to_period("M").to_timestamp(how="end").normalize()
    return s[~s.index.duplicated(keep="last")].sort_index()


def cape_serisi(veri):
    veri = Path(veri)
    sh = aylik_oku(veri / "sp500.csv", "Date", "PE10")
    sh = sh[sh > 0] if sh is not None else None
    ek = aylik_oku(veri / "cape_aylik.csv", "tarih", "cape")
    if sh is None and ek is None:
        return None
    if sh is None:
        return ek
    if ek is None:
        return sh
    return pd.concat([sh, ek[ek.index > sh.index[-1]]]).sort_index()


def faiz_serisi(veri):
    veri = Path(veri)
    uzun = aylik_oku(veri / "sp500.csv", "Date", "Long Interest Rate")
    uzun = uzun[uzun > 0] if uzun is not None else None
    y10 = aylik_oku(veri / "y10.csv", "Date", "Rate")
    parcalar = [x for x in (uzun, y10) if x is not None]
    if not parcalar:
        return None
    s = pd.concat(parcalar).sort_index()
    return s[~s.index.duplicated(keep="last")]


def kisa_faiz_serisi(veri):
    s = gunluk_oku(veri, "yf_faiz_3ay.csv")
    if s is None:
        return None
    return s.resample("ME").last().dropna()


def enflasyon_serisi(veri):
    cpi = aylik_oku(Path(veri) / "cpi.csv", "Date", "Index")
    if cpi is None:
        return None
    return (100 * (cpi / cpi.shift(12) - 1)).dropna()


def ayi_donemleri(s, esik=0.20):
    tepe_v, tepe_t, icinde, dip_v, dip_t, out = s.iloc[0], s.index[0], False, None, None, []
    for t, v in s.items():
        if not icinde:
            if v > tepe_v:
                tepe_v, tepe_t = v, t
            elif v / tepe_v - 1 <= -esik:
                icinde, dip_v, dip_t = True, v, t
        else:
            if v < dip_v:
                dip_v, dip_t = v, t
            if v >= tepe_v:
                out.append({"tepe": tepe_t, "tepe_fiyat": tepe_v, "dip": dip_t, "dip_fiyat": dip_v, "toparlanma": t})
                icinde, tepe_v, tepe_t = False, v, t
    if icinde:
        out.append({"tepe": tepe_t, "tepe_fiyat": tepe_v, "dip": dip_t, "dip_fiyat": dip_v, "toparlanma": None})
    return out


def boga_yasi_serisi(s):
    dd = s / s.cummax() - 1
    ayi = dd <= -0.20
    son = pd.Series(np.nan, index=s.index)
    son_t = None
    for t, a in ayi.items():
        if a:
            son_t = t
        son.loc[t] = np.nan if son_t is None else (t - son_t).days / 30.4375
    return son


def ozellik_tablosu(s, cape, faiz, kisa, enf):
    aylik = s.resample("ME").last().dropna()
    g = np.log(s).diff()
    vol = (g.rolling(21).std() * np.sqrt(252) * 100)
    vol_y = vol.rolling(VOL_GECMIS * 21, min_periods=750).rank(pct=True)
    ma200 = 100 * (s / s.rolling(200).mean() - 1)
    boga = boga_yasi_serisi(s)
    d = pd.DataFrame(index=aylik.index)
    d["fiyat"] = aylik
    d["getiri_1y"] = 100 * (aylik / aylik.shift(12) - 1)
    d["getiri_2y"] = 100 * (aylik / aylik.shift(24) - 1)
    d["ma200"] = ma200.reindex(aylik.index, method="ffill")
    d["vol21"] = vol.reindex(aylik.index, method="ffill")
    d["vol_yuzdelik"] = vol_y.reindex(aylik.index, method="ffill")
    d["boga_yasi"] = boga.reindex(aylik.index, method="ffill").fillna(120.0).clip(upper=120.0)
    if cape is not None:
        c = cape.reindex(aylik.index, method="ffill", tolerance=TOLERANS)
        d["cape"] = c
        d["cape_yuzdelik"] = cape.expanding(min_periods=MIN_CAPE_GECMIS).rank(pct=True).reindex(aylik.index, method="ffill", tolerance=TOLERANS)
    else:
        d["cape"] = np.nan
        d["cape_yuzdelik"] = np.nan
    if faiz is not None:
        f = faiz.reindex(aylik.index, method="ffill", tolerance=TOLERANS)
        d["faiz10"] = f
        d["faiz_degisim"] = f - faiz.shift(12).reindex(aylik.index, method="ffill", tolerance=TOLERANS)
    else:
        d["faiz10"] = np.nan
        d["faiz_degisim"] = np.nan
    if kisa is not None and faiz is not None:
        k = kisa.reindex(aylik.index, method="ffill", tolerance=TOLERANS)
        d["vade_farki"] = d["faiz10"] - k
    else:
        d["vade_farki"] = np.nan
    d["enflasyon"] = enf.reindex(aylik.index, method="ffill", tolerance=TOLERANS) if enf is not None else np.nan
    return d


def hedef_tablosu(s, d):
    fiyat = s.to_numpy()
    idx = s.index
    cikti = {}
    for u, gun in UFUK_GUN.items():
        en_dusuk = np.full(len(d), np.nan)
        for j, t in enumerate(d.index):
            i = idx.searchsorted(t, side="right")
            if i + gun > len(fiyat):
                continue
            p = fiyat[i - 1]
            en_dusuk[j] = 100 * (fiyat[i:i + gun].min() / p - 1)
        cikti[u] = pd.Series(en_dusuk, index=d.index)
    return cikti


def bayrak_sayisi(d):
    toplam = pd.Series(0.0, index=d.index)
    for ad, (op, esik) in BAYRAKLAR.items():
        if ad not in d:
            continue
        x = d[ad]
        if x.notna().mean() < 0.5:
            continue
        m = (x >= esik) if op == ">=" else ((x < esik) if op == "<" else (x <= esik))
        toplam = toplam + m.fillna(False).astype(float)
    return toplam


def bayrak_listesi(satir):
    cikti = {}
    for ad, (op, esik) in BAYRAKLAR.items():
        x = satir.get(ad)
        if x is None or pd.isna(x):
            cikti[ad] = None
            continue
        cikti[ad] = bool(x >= esik) if op == ">=" else (bool(x < esik) if op == "<" else bool(x <= esik))
    return cikti


def grup(k):
    return int(min(k, BAYRAK_GRUPLARI[-1]))


def bayrak_olasiligi(sayi_egitim, y_egitim, sayi_simdi):
    if len(y_egitim) < MIN_EGITIM_AY:
        return np.nan, np.nan
    taban = float((y_egitim.sum() + 0.5) / (len(y_egitim) + 1))
    g = grup(sayi_simdi)
    m = np.array([grup(b) == g for b in sayi_egitim])
    n = int(m.sum())
    p = (float(y_egitim[m].sum()) + YUMUSATMA * taban) / (n + YUMUSATMA)
    return p, taban


def bilinen_maske(tarih, simdi, gun, gecerli):
    return (tarih + pd.Timedelta(days=gun * 1.5) <= simdi) & (tarih >= simdi - pd.DateOffset(months=PENCERE_AY)) & gecerli


def egitim_kumesi(tarih, sayi, y, simdi, gun, dis):
    m = bilinen_maske(tarih, simdi, gun, ~np.isnan(y))
    se, ye = sayi[m], y[m]
    if dis is not None:
        dm_ = bilinen_maske(dis["tarih"], simdi, gun, ~np.isnan(dis["y"]))
        se, ye = np.concatenate([dis["sayi"][dm_], se]), np.concatenate([dis["y"][dm_], ye])
    return se, ye


def yurut(tarih, x, sayi, y, gun, test_bas, dis=None):
    n = len(y)
    p_loj, p_bay, p_tab = np.full(n, np.nan), np.full(n, np.nan), np.full(n, np.nan)
    gecerli_x = ~np.isnan(y) & ~np.isnan(x).any(axis=1)
    model, son = None, -YENILEME_AY
    for i in range(n):
        if tarih[i] < test_bas or np.isnan(y[i]):
            continue
        se, ye = egitim_kumesi(tarih, sayi, y, tarih[i], gun, dis)
        p_bay[i], p_tab[i] = bayrak_olasiligi(se, ye, sayi[i])
        if model is None or i - son >= YENILEME_AY:
            bx = bilinen_maske(tarih, tarih[i], gun, gecerli_x)
            xe, yx = x[bx], y[bx]
            model = dm.egit(xe, yx, CEZA) if len(yx) >= MIN_EGITIM_AY and min(yx.sum(), len(yx) - yx.sum()) >= 10 else None
            son = i
        if model is not None and not np.isnan(x[i]).any():
            p_loj[i] = float(dm.tahmin(model, x[i])[0])
    return p_loj, p_bay, p_tab


def bayrak_etkileri(d, bayrak_df, y):
    cikti = {}
    gecerli = ~np.isnan(y)
    n = int(gecerli.sum())
    if n < 120:
        return cikti
    yari = np.zeros(len(y), dtype=bool)
    yari[np.where(gecerli)[0][n // 2:]] = True
    for ad in bayrak_df.columns:
        m = bayrak_df[ad].to_numpy() & gecerli
        if m.sum() < 24 or (~m & gecerli).sum() < 24:
            cikti[ad] = {"n": int(m.sum())}
            continue
        satir = {"n": int(m.sum()), "bagimsiz": int(m.sum() // 12), "bayrakli": round(float(y[m].mean()), 3), "bayraksiz": round(float(y[~m & gecerli].mean()), 3)}
        farklar = []
        for h in (~yari, yari):
            a, b = m & h, ~m & gecerli & h
            farklar.append(None if a.sum() < 12 or b.sum() < 12 else round(float(y[a].mean() - y[b].mean()), 3))
        satir["fark_yarilar"] = farklar
        satir["tutarli"] = bool(all(f is not None for f in farklar) and np.sign(farklar[0]) == np.sign(farklar[1]) and all(abs(f) >= SECIM_FARKI for f in farklar))
        cikti[ad] = satir
    return cikti


def bayrak_tablosu(d):
    cikti = pd.DataFrame(index=d.index)
    for ad, (op, esik) in BAYRAKLAR.items():
        if ad not in d or d[ad].notna().mean() < 0.5:
            continue
        x = d[ad]
        m = (x >= esik) if op == ">=" else ((x < esik) if op == "<" else (x <= esik))
        cikti[ad] = m.fillna(False)
    return cikti


def olcutler(p, pt, y, tarih, gun):
    m = ~np.isnan(p) & ~np.isnan(pt) & ~np.isnan(y)
    if m.sum() < 60:
        return None
    p, pt, y, tarih = p[m], pt[m], y[m], tarih[m]
    n = len(y)
    ay = max(1, int(round(gun / 21)))
    yari = n // 2
    parca = [slice(0, yari), slice(yari, n)]
    son20 = tarih >= tarih[-1] - pd.DateOffset(years=20)
    bt, bm = dm.brier(pt, y), dm.brier(p, y)
    sk = dm.oran(bm, bt)
    cikti = {"n": int(n), "bagimsiz": int(n // ay), "baslangic": tarih[0].strftime("%Y-%m"), "bitis": tarih[-1].strftime("%Y-%m"), "gercek_oran": round(float(y.mean()), 3),
             "ort_taban": round(float(pt.mean()), 3), "ort_model": round(float(p.mean()), 3), "brier_taban": round(bt, 4), "brier_model": round(bm, 4),
             "beceri": None if sk is None else round(sk, 3),
             "beceri_yarilar": [None if dm.oran(dm.brier(p[s], y[s]), dm.brier(pt[s], y[s])) is None else round(dm.oran(dm.brier(p[s], y[s]), dm.brier(pt[s], y[s])), 3) for s in parca],
             "beceri_son20": None if son20.sum() < 60 or dm.oran(dm.brier(p[son20], y[son20]), dm.brier(pt[son20], y[son20])) is None else round(dm.oran(dm.brier(p[son20], y[son20]), dm.brier(pt[son20], y[son20])), 3),
             "guven": dm.blok_guven(p, pt, y, max(24, 2 * ay)), "auc": dm.auc(p, y)}
    sira = np.argsort(p)
    cikti["kovalar"] = [{"ad": ad, "tahmin": round(float(p[i].mean()), 3), "gercek": round(float(y[i].mean()), 3), "n": int(len(i))} for ad, i in zip(("dusuk", "orta", "yuksek"), np.array_split(sira, 3)) if len(i)]
    cikti["hukum"] = hukum(cikti)
    return cikti


def hukum(c):
    if c is None or c["bagimsiz"] < MIN_BAGIMSIZ or c["beceri"] is None or any(v is None for v in c["beceri_yarilar"]):
        return "yetersiz"
    if c["beceri"] > 0 and all(v > 0 for v in c["beceri_yarilar"]):
        return "gecti" if c["guven"] and c["guven"][0] > 0 else "kismen"
    return "gecmedi"


def kosullu_tablo(d, hedef, ufuk="12"):
    y = hedef[ufuk]
    kosullar = {
        "cape_yuksek": d["cape_yuzdelik"] >= 0.8, "cape_dusuk": d["cape_yuzdelik"] <= 0.2, "getiri_2y_50": d["getiri_2y"] >= 50, "getiri_2y_eksi": d["getiri_2y"] < 0,
        "ma200_alti": d["ma200"] < 0, "ma200_15_ustu": d["ma200"] >= 15, "faiz_artis_1": d["faiz_degisim"] >= 1, "faiz_dusus_1": d["faiz_degisim"] <= -1,
        "enflasyon_5": d["enflasyon"] >= 5, "vol_yuksek": d["vol_yuzdelik"] >= 0.8, "vol_dusuk": d["vol_yuzdelik"] <= 0.2, "boga_5yil": d["boga_yasi"] >= 60,
        "vade_ters": d["vade_farki"] <= 0, "cape_yuksek_ve_getiri_50": (d["cape_yuzdelik"] >= 0.8) & (d["getiri_2y"] >= 50), "cape_yuksek_ve_faiz_artis": (d["cape_yuzdelik"] >= 0.8) & (d["faiz_degisim"] >= 1),
    }
    gecerli = y.notna()
    taban = {"n": int(gecerli.sum()), "p10": round(float((y[gecerli] <= -10).mean()), 3), "p20": round(float((y[gecerli] <= -20).mean()), 3)}
    cikti = {}
    for ad, m in kosullar.items():
        m = m.fillna(False) & gecerli
        n = int(m.sum())
        if n < 24:
            cikti[ad] = {"n": n}
            continue
        cikti[ad] = {"n": n, "bagimsiz": n // 12, "p10": round(float((y[m] <= -10).mean()), 3), "p20": round(float((y[m] <= -20).mean()), 3)}
    return {"taban": taban, "kosullar": cikti}


def ayi_tablosu(s, d):
    cikti = []
    for e in ayi_donemleri(s):
        t = e["tepe"]
        ay = d.index[d.index <= t]
        satir = d.loc[ay[-1]] if len(ay) else None
        kayit = {"tepe": t.strftime("%Y-%m-%d"), "dusus": round(100 * (e["dip_fiyat"] / e["tepe_fiyat"] - 1), 1), "dip": e["dip"].strftime("%Y-%m-%d"), "sure_gun": int((e["dip"] - t).days),
                 "toparlanma": None if e["toparlanma"] is None else e["toparlanma"].strftime("%Y-%m-%d")}
        if satir is not None:
            for k in ("getiri_1y", "getiri_2y", "cape", "cape_yuzdelik", "faiz10", "faiz_degisim", "enflasyon", "vol21", "vol_yuzdelik", "ma200", "boga_yasi", "vade_farki"):
                v = satir.get(k)
                kayit[k] = None if v is None or pd.isna(v) else round(float(v), 2)
            kayit["bayrak"] = int(bayrak_sayisi(d.loc[[ay[-1]]]).iloc[0])
        cikti.append(kayit)
    return cikti


def simdiki_durum(d):
    son = d.iloc[-1]
    cikti = {"tarih": d.index[-1].strftime("%Y-%m-%d"), "degerler": {k: (None if pd.isna(son.get(k)) else round(float(son.get(k)), 3)) for k in list(OZELLIKLER) + ["cape", "faiz10", "vol21", "getiri_1y", "vade_farki", "fiyat"]},
             "bayraklar": bayrak_listesi(son), "bayrak_sayisi": int(bayrak_sayisi(d.iloc[[-1]]).iloc[0])}
    return cikti


def varlik_analizi(ad, s, cape, faiz, kisa, enf, dis=None):
    d = ozellik_tablosu(s, cape, faiz, kisa, enf)
    hedef = hedef_tablosu(s, d)
    ozellikler = [o for o in OZELLIKLER if d[o].notna().mean() >= 0.5]
    x = d[ozellikler].to_numpy(dtype=float)
    bayraklar_df = bayrak_tablosu(d)
    adlar = list(bayraklar_df.columns)
    sayi = bayraklar_df.sum(axis=1).to_numpy(dtype=float)
    tarih = d.index
    sonuc = {"veri_baslangic": s.index[0].strftime("%Y-%m-%d"), "veri_bitis": s.index[-1].strftime("%Y-%m-%d"), "ozellikler": ozellikler, "kullanilan_bayraklar": adlar,
             "test_baslangic": TEST_BASLANGIC[ad].strftime("%Y-%m"), "pencere_yil": PENCERE_AY // 12, "havuz": "sp500" if dis is not None else None,
             "simdi": simdiki_durum(d), "ayi_piyasalari": ayi_tablosu(s, d), "kosullu": kosullu_tablo(d, hedef), "hedefler": {}, "seri": {}}
    secilen_seri = None
    for u, esik in HEDEFLER:
        y_ham = hedef[u]
        y = (y_ham <= -esik).astype(float).where(y_ham.notna(), np.nan).to_numpy()
        gun = UFUK_GUN[u]
        dis_u = None
        if dis is not None and dis["adlar"] == adlar:
            dh = dis["hedef"][u]
            dis_u = {"tarih": dis["d"].index, "sayi": dis["sayi"], "y": (dh <= -esik).astype(float).where(dh.notna(), np.nan).to_numpy()}
        p_loj, p_bay, p_tab = yurut(tarih, x, sayi, y, gun, TEST_BASLANGIC[ad], dis_u)
        o_loj = olcutler(p_loj, p_tab, y, tarih, gun)
        o_bay = olcutler(p_bay, p_tab, y, tarih, gun)
        h_bay = (o_bay or {}).get("hukum", "yetersiz")
        secim = "bayrak" if h_bay in ("gecti", "kismen") else "taban"
        se, ye = egitim_kumesi(tarih, sayi, y, tarih[-1], gun, dis_u)
        bay_simdi, taban_simdi = bayrak_olasiligi(se, ye, sayi[-1])
        kullanilan = bay_simdi if secim == "bayrak" else taban_simdi
        anahtar = f"{u}ay_{esik}"
        sonuc["hedefler"][anahtar] = {"ufuk_ay": int(u), "esik": esik, "test": {"bayrak": o_bay, "lojistik_denemesi": o_loj}, "secim": secim,
                                     "bayrak_etkileri": bayrak_etkileri(d, bayraklar_df, y),
                                     "simdi": {"taban": None if pd.isna(taban_simdi) else round(float(taban_simdi), 3), "bayrak": None if pd.isna(bay_simdi) else round(float(bay_simdi), 3),
                                               "kullanilan": None if pd.isna(kullanilan) else round(float(kullanilan), 3)}}
        if anahtar == "12ay_10":
            secilen_seri = (p_bay if secim == "bayrak" else p_tab, p_tab, y_ham.to_numpy())
    if secilen_seri is not None:
        p, pt, yh = secilen_seri
        m = ~np.isnan(p)
        sonuc["seri"] = {"ay": [t.strftime("%Y-%m") for t in tarih[m]], "olasilik": [round(float(v), 3) for v in p[m]], "taban": [round(float(v), 3) for v in pt[m]],
                         "ileri_en_dusuk": [None if np.isnan(v) else round(float(v), 1) for v in yh[m]], "bayrak": [int(v) for v in sayi[m]]}
    return sonuc, {"d": d, "hedef": hedef, "sayi": sayi, "adlar": adlar}


def calistir(veri, kutuphane):
    veri, kutuphane = Path(veri), Path(kutuphane)
    cape, faiz, kisa, enf = cape_serisi(veri), faiz_serisi(veri), kisa_faiz_serisi(veri), enflasyon_serisi(veri)
    cikti = {"uretim": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "bayraklar": {k: {"op": v[0], "esik": v[1]} for k, v in BAYRAKLAR.items()}, "hedefler": [f"{u}ay_{e}" for u, e in HEDEFLER],
             "pencere_yil": PENCERE_AY // 12, "cape_son": None if cape is None else {"tarih": cape.index[-1].strftime("%Y-%m"), "deger": round(float(cape.iloc[-1]), 2)}, "varliklar": {}}
    sp = gunluk_oku(veri, "yf_sp500_gunluk.csv")
    dis = None
    if sp is not None and len(sp) > 3000:
        r, dis = varlik_analizi("sp500", sp, cape, faiz, kisa, enf)
        cikti["varliklar"]["sp500"] = r
    ndx = gunluk_oku(veri, "yf_nasdaq100.csv")
    if ndx is not None and len(ndx) > 3000:
        r, _ = varlik_analizi("nasdaq100", ndx, cape, faiz, kisa, enf, dis)
        cikti["varliklar"]["nasdaq100"] = r
    yol = kutuphane / "bulgular" / "ortam_riski.json"
    yol.parent.mkdir(parents=True, exist_ok=True)
    yol.write_text(json.dumps(cikti, ensure_ascii=False, indent=1), encoding="utf-8")
    return cikti
