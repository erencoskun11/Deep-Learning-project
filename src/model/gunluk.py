import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from joblib import Parallel, delayed
from threadpoolctl import threadpool_limits

from src.model import dusus_modeli, temel
from src.veri import varliklar

SURUM = "gunluk-1"
VARLIKLAR = ("nasdaq100", "sp500", "altin", "btc")
EN_ERKEN = {"altin": pd.Timestamp("1975-01-01"), "nasdaq100": pd.Timestamp("1950-01-01"), "sp500": pd.Timestamp("1950-01-01")}
UFUKLAR = {"1": 30, "3": 91, "6": 182, "12": 365}
KILITLI_BASLANGIC = pd.Timestamp("2025-01-01")
MIN_EGITIM_YIL = 5
TEST_EN_ERKEN = pd.Timestamp("2000-01-01")
YENIDEN_EGITIM = pd.DateOffset(months=12)
MIN_KAPSAMA = 0.8
MIN_AGAC_ORNEGI = 80
KISA_SOK = ("petrol", "vix")
SAKINLIK_TABANI = 0.7
SOK_ESIGI = -5.0
SOK_HARMAN = {"1": 0.0, "3": 0.5, "6": 0.35, "12": 0.2}
SON_TAHMIN_SAYISI = 30
YON_SAPMA_TAVAN = 0.2
DUSUS_ESIKLERI = {"1": -5.0, "3": -10.0, "6": -15.0, "12": -20.0}
YON_SINIR = (0.05, 0.95)
YON_MODELLERI = ("taban", "momentum", "lojistik")
FAN_MODELLERI = ("iklim", "gbm_uyumlu")
IS_SAYISI = int(os.environ.get("MODEL_IS_SAYISI", "4"))
PARALEL_TURU = os.environ.get("MODEL_PARALEL", "processes")


def takvim(s):
    return s.resample("D").last().ffill()


def ornek_tarihleri(s, frekans):
    if frekans == "gunluk":
        haftalik = s.resample("W-FRI").last().dropna()
        tarihler = [s.index[s.index <= t][-1] for t in haftalik.index if (s.index <= t).any()]
        tarihler = sorted(set(tarihler))
        if s.index[-1] not in tarihler:
            tarihler.append(s.index[-1])
        return pd.DatetimeIndex(tarihler)
    return s.index


def kaydir(k, tarihler, gun):
    return k.reindex(tarihler - pd.Timedelta(days=gun)).to_numpy()


def ozellikler(s, frekans, yardimci, tarihler):
    o = pd.DataFrame(index=tarihler)
    if frekans == "aylik":
        for ad, ay in (("r1", 1), ("r3", 3), ("r6", 6), ("r12", 12)):
            o[ad] = (s / s.shift(ay) - 1).reindex(tarihler).to_numpy()
        o["oyn3"] = np.log(s).diff().rolling(12, min_periods=8).std().mul(np.sqrt(12)).reindex(tarihler).to_numpy()
        o["zirve_uzaklik"] = (s / s.rolling(12, min_periods=6).max() - 1).reindex(tarihler).to_numpy()
        o["ort200"] = (s / s.rolling(10, min_periods=6).mean() - 1).reindex(tarihler).to_numpy()
    else:
        k = takvim(s)
        p = k.reindex(tarihler).to_numpy()
        for ad, gun in (("r1", 30), ("r3", 91), ("r6", 182), ("r12", 365)):
            o[ad] = p / kaydir(k, tarihler, gun) - 1
        o["oyn3"] = np.log(s).diff().rolling(63, min_periods=40).std().mul(np.sqrt(252)).reindex(tarihler, method="ffill").to_numpy()
        o["zirve_uzaklik"] = p / k.rolling(365, min_periods=60).max().reindex(tarihler).to_numpy() - 1
        o["ort200"] = p / k.rolling(280, min_periods=120).mean().reindex(tarihler).to_numpy() - 1
    k_ = takvim(s)
    p_ = k_.reindex(tarihler).to_numpy()
    o["r1h"] = p_ / kaydir(k_, tarihler, 7) - 1
    for ad, (seri, tur) in yardimci.items():
        ky = takvim(seri)
        o[ad] = ky.reindex(tarihler).to_numpy()
        o[f"{ad}_d3"] = o[ad] - kaydir(ky, tarihler, 91) if tur == "oran" else o[ad] / kaydir(ky, tarihler, 91) - 1
        if ad in KISA_SOK:
            o[f"{ad}_d2h"] = o[ad] - kaydir(ky, tarihler, 14) if tur == "oran" else o[ad] / kaydir(ky, tarihler, 14) - 1
    return o


def hedefler(s, tarihler, frekans="gunluk"):
    cikti = {}
    if frekans == "aylik":
        for u in UFUKLAR:
            cikti[u] = (100 * (s.shift(-int(u)) / s - 1)).reindex(tarihler)
        return cikti
    k = takvim(s)
    son = s.index[-1]
    for u, gun in UFUKLAR.items():
        ileri = tarihler + pd.Timedelta(days=gun)
        deger = k.reindex(ileri).to_numpy() / k.reindex(tarihler).to_numpy() - 1
        deger[ileri > son] = np.nan
        cikti[u] = pd.Series(deger * 100, index=tarihler)
    return cikti


def fred_oku(veri, dosya):
    yol = Path(veri) / dosya
    if not yol.exists():
        return None
    d = pd.read_csv(yol)
    s = pd.Series(pd.to_numeric(d["deger"], errors="coerce").to_numpy(), index=pd.to_datetime(d["tarih"], errors="coerce")).dropna()
    return s[~s.index.duplicated(keep="last")].sort_index() if len(s) else None


def yf_oku(veri, dosya):
    yol = Path(veri) / dosya
    if not yol.exists():
        return None
    d = pd.read_csv(yol)
    s = pd.Series(pd.to_numeric(d["kapanis"], errors="coerce").to_numpy(), index=pd.to_datetime(d["tarih"], errors="coerce")).dropna()
    return s if len(s) else None


def faiz_beklentisi(veri):
    fed = fred_oku(veri, "fred_fed_faizi.csv")
    iki = fred_oku(veri, "fred_faiz_2y.csv")
    bir = fred_oku(veri, "fred_faiz_1y.csv")
    kaynak = "fred"
    if fed is None or (iki is None and bir is None):
        uc_ay = yf_oku(veri, "yf_faiz_3ay.csv")
        bes = yf_oku(veri, "yf_faiz_5y.csv")
        if uc_ay is None or bes is None:
            return None
        fed, iki, bir, kaynak = uc_ay, None, (uc_ay + bes) / 2, "yahoo_yaklasik"
    sonuc = {"fed_faizi": round(float(fed.iloc[-1]), 2), "fed_tarih": fed.index[-1].strftime("%Y-%m"), "kaynak": kaynak}
    for ad, t in (("2y", iki), ("1y", bir)):
        if t is not None:
            sonuc[f"faiz_{ad}"] = round(float(t.iloc[-1]), 2)
            sonuc[f"fark_{ad}"] = round(float(t.iloc[-1] - fed.iloc[-1]), 2)
            sonuc["tarih"] = t.index[-1].strftime("%Y-%m-%d")
    fark = sonuc.get("fark_1y", sonuc.get("fark_2y"))
    sonuc["beklenti"] = "indirim" if fark <= -0.25 else ("artis" if fark >= 0.25 else "sabit")
    sonuc["tahmini_adim"] = round(abs(fark) / 0.25)
    return sonuc


def yardimci_seriler(veri, kutuphane):
    cikti = {}
    for anahtar, ad in (("vix", "vix"), ("y10", "y10"), ("dolar", "dolar"), ("petrol", "petrol")):
        s, meta = varliklar.yukle(veri, anahtar)
        if s is not None:
            cikti[ad] = (s, "oran" if meta["tur"] == "oran" else "seviye")
    fed = fred_oku(veri, "fred_fed_faizi.csv")
    for vade, dosya in (("2y", "fred_faiz_2y.csv"), ("1y", "fred_faiz_1y.csv")):
        t = fred_oku(veri, dosya)
        if fed is not None and t is not None:
            birlesik = pd.concat([takvim(t), takvim(fed)], axis=1).ffill().dropna()
            cikti["faiz_beklentisi"] = ((birlesik.iloc[:, 0] - birlesik.iloc[:, 1]).resample("W-FRI").last().dropna(), "oran")
            break
    sp = Path(veri) / "sp500.csv"
    if sp.exists():
        d = pd.read_csv(sp, usecols=["Date", "PE10"])
        cape = pd.Series(pd.to_numeric(d["PE10"], errors="coerce").to_numpy(), index=pd.to_datetime(d["Date"], errors="coerce")).dropna()
        cape = cape[cape > 0]
        if len(cape):
            cikti["cape"] = (cape, "oran")
    yol = Path(kutuphane) / "ozellikler" / "durum_vektoru_aylik.csv"
    if yol.exists():
        d = pd.read_csv(yol, index_col=0)
        d.index = pd.PeriodIndex(d.index, freq="M").to_timestamp(how="end").normalize() + pd.Timedelta(days=15)
        for kol in ("enf", "reel10"):
            if kol in d:
                cikti[kol] = (d[kol].dropna(), "oran")
    return cikti


def sutun_sec(X):
    return [c for c in X.columns if X[c].notna().mean() >= MIN_KAPSAMA]


def olcek(X, gun):
    o = X["oyn3"].to_numpy(dtype=float) * np.sqrt(gun / 365) * 100
    return np.where(np.isfinite(o) & (o > 0.5), o, np.nan)


def egit_tahmin(X_egitim, y_egitim, X_test, ufuk_satir, gun=30):
    sutunlar = sutun_sec(X_egitim)
    tam = X_egitim[sutunlar].notna().all(axis=1) & y_egitim.notna()
    Xe, ye = X_egitim.loc[tam, sutunlar], y_egitim[tam].to_numpy()
    Xt = X_test[sutunlar].ffill().fillna(Xe.median())
    mom = sutunlar.index("r12") if "r12" in sutunlar else 0
    yon = {}
    for ad in YON_MODELLERI:
        m = temel.Taban() if ad == "taban" else (temel.Momentum(mom) if ad == "momentum" else temel.Lojistik())
        yon[ad] = m.fit(Xe.to_numpy(), ye).olasilik(Xt.to_numpy())
    se = olcek(Xe, gun)
    st = olcek(Xt, gun)
    st = np.where(np.isnan(st), np.nanmedian(se), st)
    st = np.maximum(st, SAKINLIK_TABANI * np.nanmedian(se))
    gecerli = ~np.isnan(se)
    se = np.where(gecerli, se, np.nanmedian(se))
    z = ye / se
    fan = {}
    for ad in FAN_MODELLERI:
        yeterli = len(ye) - max(int(len(ye) * temel.KALIBRASYON_PAYI), 36) - ufuk_satir >= MIN_AGAC_ORNEGI
        m = temel.Iklim() if ad == "iklim" or not yeterli else temel.GbmUyumlu(ufuk_satir)
        fan[ad] = np.sort(m.fit(Xe.to_numpy(), z).kantiller(Xt.to_numpy()) * st[:, None], axis=1)
    return yon, fan, len(ye)


def ileri_yuruyen(X, y, gun, adim_satir, baslangic):
    test_tarihleri = X.index[(X.index >= baslangic) & y.notna().to_numpy()]
    if len(test_tarihleri) == 0:
        return None
    noktalar = []
    r = test_tarihleri[0]
    while r <= test_tarihleri[-1]:
        noktalar.append(r)
        r = r + YENIDEN_EGITIM
    kayit = {"tarih": [], "y": [], **{f"yon_{a}": [] for a in YON_MODELLERI}, **{f"fan_{a}": [] for a in FAN_MODELLERI}}
    for i, r in enumerate(noktalar):
        bitis = noktalar[i + 1] if i + 1 < len(noktalar) else test_tarihleri[-1] + pd.Timedelta(days=1)
        parca = test_tarihleri[(test_tarihleri >= r) & (test_tarihleri < bitis)]
        egitim = X.index[(X.index + pd.Timedelta(days=gun) <= r) & y.notna().to_numpy()]
        if len(parca) == 0 or len(egitim) < 30:
            continue
        yon, fan, _ = egit_tahmin(X.loc[egitim], y.loc[egitim], X.loc[parca], adim_satir, gun)
        kayit["tarih"] += list(parca)
        kayit["y"] += list(y.loc[parca])
        for a in YON_MODELLERI:
            kayit[f"yon_{a}"].append(yon[a])
        for a in FAN_MODELLERI:
            kayit[f"fan_{a}"].append(fan[a])
    if not kayit["tarih"]:
        return None
    sonuc = {"tarih": pd.DatetimeIndex(kayit["tarih"]), "y": np.array(kayit["y"])}
    for a in YON_MODELLERI:
        sonuc[f"yon_{a}"] = np.concatenate(kayit[f"yon_{a}"])
    for a in FAN_MODELLERI:
        sonuc[f"fan_{a}"] = np.vstack(kayit[f"fan_{a}"])
    return sonuc


def puanla(w, maske):
    y = w["y"][maske]
    if len(y) < 10:
        return None
    b_taban = temel.brier(w["yon_taban"][maske], y)
    p_iklim = temel.pinball(w["fan_iklim"][maske], y)
    return {
        "ornek": int(len(y)),
        "yon": {a: {"beceri": round(1 - temel.brier(w[f"yon_{a}"][maske], y) / b_taban, 4), "isabet": round(float(np.mean((w[f"yon_{a}"][maske] > 0.5) == (y > 0))), 3)} for a in YON_MODELLERI},
        "fan": {a: {"beceri": round(1 - temel.pinball(w[f"fan_{a}"][maske], y) / p_iklim, 4), "kapsama_90": round(temel.kapsama(w[f"fan_{a}"][maske], y, 0.05, 0.95), 3)} for a in FAN_MODELLERI},
        "gercek_yukselis_orani": round(float(np.mean(y > 0)), 3),
    }


def son_tahminler(w, yon_ad, fan_ad, gun, adet=SON_TAHMIN_SAYISI):
    q = w[f"fan_{fan_ad}"]
    p = w[f"yon_{yon_ad}"]
    i50, i05, i95 = temel.KANTILLER.index(0.5), 0, len(temel.KANTILLER) - 1
    satirlar = []
    for j in range(max(0, len(w["y"]) - adet), len(w["y"])):
        y = float(w["y"][j])
        satirlar.append({
            "tarih": w["tarih"][j].strftime("%Y-%m-%d"), "hedef_tarih": (w["tarih"][j] + pd.Timedelta(days=gun)).strftime("%Y-%m-%d"),
            "yukselis_olasiligi": round(float(p[j]), 3), "ortanca": round(float(q[j, i50]), 2), "alt": round(float(q[j, i05]), 2), "ust": round(float(q[j, i95]), 2),
            "gercek": round(y, 2), "yon_dogru": bool((p[j] > 0.5) == (y > 0)), "aralikta": bool(q[j, i05] <= y <= q[j, i95]),
        })
    return satirlar


def ozet_isabet(w, yon_ad, fan_ad, maske):
    y = w["y"][maske]
    if len(y) == 0:
        return None
    p = w[f"yon_{yon_ad}"][maske]
    q = w[f"fan_{fan_ad}"][maske]
    return {"ornek": int(len(y)), "hep_yukselir_isabet": round(float(np.mean(y > 0)), 3), "yon_isabet": round(float(np.mean((p > 0.5) == (y > 0))), 3), "aralik_isabet": round(float(np.mean((q[:, 0] <= y) & (y <= q[:, -1]))), 3), "ortanca_hata": round(float(np.median(np.abs(q[:, temel.KANTILLER.index(0.5)] - y))), 2)}


BANT_KENARLARI = {"1": (-5, -2, 0, 2, 5), "3": (-10, -5, 0, 5, 10), "6": (-20, -10, 0, 10, 20), "12": (-20, -10, 0, 10, 20)}


def dusus_kalibrasyonu(w, fan_ad, u):
    esik = DUSUS_ESIKLERI[u]
    q = w[f"fan_{fan_ad}"]
    y = w["y"]
    if len(y) < 30:
        return None
    p = np.array([temel.cdf(q[i], esik) for i in range(len(y))])
    o = (y <= esik).astype(float)
    med = float(np.median(p))
    yuksek = p > max(med, 1e-9)
    brier = float(np.mean((p - o) ** 2))
    taban_p = float(o.mean())
    brier_taban = float(np.mean((taban_p - o) ** 2))
    return {"esik": esik, "n": int(len(y)), "taban_oran": round(taban_p, 3), "ortalama_tahmin": round(float(p.mean()), 3),
            "beceri": round(1 - brier / brier_taban, 3) if brier_taban > 1e-9 else None,
            "yuksek_tahmin_gercek": round(float(o[yuksek].mean()), 3) if yuksek.any() else None,
            "dusuk_tahmin_gercek": round(float(o[~yuksek].mean()), 3) if (~yuksek).any() else None, "yuksek_esigi": round(med, 3)}


def dusus_riski_ekle(tahminler):
    for v in tahminler.values():
        for u, t in v["ufuklar"].items():
            q = np.array([t["kantiller"][str(k)] for k in temel.KANTILLER])
            p_fan = temel.cdf(q, DUSUS_ESIKLERI[u])
            kayit = {"esik": DUSUS_ESIKLERI[u], "olasilik": round(p_fan, 3), "mevcut": round(p_fan, 3), "kullanilan": "mevcut"}
            dm = t.pop("_dusus_modeli", None)
            if dm and dm.get("model"):
                p_yeni = dusus_modeli.canli_olasilik(dm["model"], p_fan)
                kayit.update(gelismis=round(p_yeni, 3), hukum=dm["hukum"])
                if dm["hukum"] == "gecti":
                    kayit.update(olasilik=round(p_yeni, 3), kullanilan="gelismis")
            t["dusus_riski"] = kayit


def yon_sinirla(p, taban):
    return float(np.clip(np.clip(p, taban - YON_SAPMA_TAVAN, taban + YON_SAPMA_TAVAN), *YON_SINIR))


def bant_dagilimi(q, u):
    kenar = BANT_KENARLARI[u]
    c = [temel.cdf(q, k) for k in kenar]
    sinir = [None, *kenar, None]
    p = [c[0]] + [c[i + 1] - c[i] for i in range(len(kenar) - 1)] + [1 - c[-1]]
    bantlar = [{"alt": sinir[i], "ust": sinir[i + 1], "p": round(float(max(0, x)), 3)} for i, x in enumerate(p)]
    en = max(bantlar, key=lambda b: b["p"])
    i25, i75 = temel.KANTILLER.index(0.25), temel.KANTILLER.index(0.75)
    return {"bantlar": bantlar, "en_olasi": en, "merkez50": {"alt": round(float(q[i25]), 2), "ust": round(float(q[i75]), 2)}}


def sok_sonrasi_dagilim(s, gun, esik=SOK_ESIGI):
    k = takvim(s)
    r1 = (k / k.shift(30) - 1) * 100
    ileri = (k.shift(-gun) / k - 1) * 100
    secim = ileri[(r1 <= esik) & ileri.notna()]
    if len(secim) < 60:
        return None
    return np.quantile(secim.to_numpy(), temel.KANTILLER)


def sok_duzelt(q, s, u, gun):
    k = takvim(s)
    son_r1 = float(k.iloc[-1] / k.loc[: k.index[-1] - pd.Timedelta(days=30)].iloc[-1] - 1) * 100
    agirlik = SOK_HARMAN.get(u, 0.0)
    if son_r1 > SOK_ESIGI or agirlik == 0:
        return q, None
    sok_q = sok_sonrasi_dagilim(s, gun)
    if sok_q is None:
        return q, None
    yeni = np.sort((1 - agirlik) * q + agirlik * sok_q)
    return yeni, {"son_30_gun": round(son_r1, 2), "harman": agirlik, "sok_ortanca": round(float(sok_q[temel.KANTILLER.index(0.5)]), 2)}


def varlik_ufuk(anahtar, s, meta, yardimci, u, gun):
    with threadpool_limits(1):
        tarihler = ornek_tarihleri(s, meta["frekans"])
        X = ozellikler(s, meta["frekans"], yardimci, tarihler)
        y = hedefler(s, tarihler, meta["frekans"])[u]
        adim_satir = int(np.ceil(gun / (7 if meta["frekans"] == "gunluk" else 30)))
        baslangic = max(tarihler[0] + pd.DateOffset(years=MIN_EGITIM_YIL), TEST_EN_ERKEN)
        w = ileri_yuruyen(X, y, gun, adim_satir, baslangic)
        degerlendirme, yon_ad, fan_ad = None, "taban", "iklim"
        if w is not None:
            secim = w["tarih"] < KILITLI_BASLANGIC - pd.Timedelta(days=gun)
            if secim.sum() < 10:
                secim = np.ones(len(w["y"]), dtype=bool)
            gel = puanla(w, secim)
            if gel:
                yon_ad = temel.sampiyon_sec(gel["yon"], "taban")
                fan_ad = temel.sampiyon_sec(gel["fan"], "iklim")
            son12 = w["tarih"] >= w["tarih"][-1] - pd.Timedelta(days=365)
            kilitli = w["tarih"] >= KILITLI_BASLANGIC
            degerlendirme = {
                "test_baslangic": w["tarih"][0].strftime("%Y-%m-%d"), "test_bitis": w["tarih"][-1].strftime("%Y-%m-%d"),
                "secim_donemi": gel, "sampiyon_yon": yon_ad, "sampiyon_fan": fan_ad,
                "isabet_tum": ozet_isabet(w, yon_ad, fan_ad, np.ones(len(w["y"]), dtype=bool)),
                "isabet_2025_sonrasi": ozet_isabet(w, yon_ad, fan_ad, kilitli),
                "isabet_son_12_ay": ozet_isabet(w, yon_ad, fan_ad, son12),
                "son_tahminler": son_tahminler(w, yon_ad, fan_ad, gun),
                "dusus_riski": dusus_kalibrasyonu(w, fan_ad, u),
            }
            try:
                degerlendirme["dusus_modeli"] = dusus_modeli.degerlendir(w, X, fan_ad, DUSUS_ESIKLERI[u], gun)
            except Exception as e:
                degerlendirme["dusus_modeli"] = {"durum": "hata", "hata": str(e)[:200]}
        gecerli = y.notna().to_numpy()
        yon, fan, n = egit_tahmin(X.loc[gecerli], y.loc[gecerli], X.iloc[[-1]], adim_satir, gun)
        q, sok = sok_duzelt(fan[fan_ad][0], s, u, gun)
        rejim = None
        if w is not None and len(w["y"]) >= 6:
            son_q = w[f"fan_{fan_ad}"][-6:]
            son_y = w["y"][-6:]
            disari = int(np.sum((son_y < son_q[:, 0]) | (son_y > son_q[:, -1])))
            rejim = {"son_6_tahminde_aralik_disi": disari, "uyari": disari >= 2, "son_gercek": round(float(son_y[-1]), 2), "son_aralik": [round(float(son_q[-1, 0]), 2), round(float(son_q[-1, -1]), 2)]}
        tahmin = {
            "ufuk_ay": int(u), "gun": gun, "hedef_tarih": (s.index[-1] + pd.Timedelta(days=gun)).strftime("%Y-%m-%d"),
            "yukselis_olasiligi": round(yon_sinirla(float(yon[yon_ad][0]), float(yon["taban"][0])), 3), "yon_ham": round(float(yon[yon_ad][0]), 3), "yon_modeli": yon_ad, "fan_modeli": fan_ad,
            "kantiller": {str(k): round(float(v), 2) for k, v in zip(temel.KANTILLER, q)}, "bantlar": temel.bant_olasiliklari(q), "dagilim": bant_dagilimi(q, u),
            "hedef_fiyat": {str(k): round(float(s.iloc[-1] * (1 + v / 100)), 2) for k, v in zip(temel.KANTILLER, q)}, "egitim_ornegi": n, "rejim": rejim, "sok": sok,
        }
        if w is not None and meta["frekans"] == "gunluk":
            try:
                cm = dusus_modeli.canli_model(w, X, fan_ad, DUSUS_ESIKLERI[u], gun, s.index[-1])
            except Exception:
                cm = None
            if cm is not None:
                tahmin["_dusus_modeli"] = {"model": cm, "hukum": ((degerlendirme or {}).get("dusus_modeli") or {}).get("hukum", "yetersiz")}
        kars = None
        if w is not None:
            kars = {"tarih": w["tarih"], "y": w["y"], "q_sampiyon": w[f"fan_{fan_ad}"], "q_iklim": w["fan_iklim"], "p_sampiyon": w[f"yon_{yon_ad}"]}
        return anahtar, u, tahmin, degerlendirme, kars


def derin_yaris(seriler, metalar, yardimci, tahminler, degerlendirme, karsilastirma):
    from src.model import derin

    if not derin.kullanilabilir():
        return {"durum": "kapali"}
    ozet = {"durum": "calisti", "surum": derin.SURUM, "varliklar": {}}
    for a, s in seriler.items():
        meta = metalar[a]
        if meta["frekans"] != "gunluk":
            continue
        try:
            tarihler = ornek_tarihleri(s, meta["frekans"])
            X = ozellikler(s, meta["frekans"], yardimci, tarihler)
            H = hedefler(s, tarihler, meta["frekans"])
            Q = derin.ileri_yuruyen(X, H, UFUKLAR, olcek)
            q_son = derin.son_tahmin(X, H, UFUKLAR, olcek)
        except Exception as h:
            ozet["varliklar"][a] = {"hata": str(h)[:200]}
            continue
        ozet["varliklar"][a] = {}
        for j, (u, gun) in enumerate(UFUKLAR.items()):
            k = karsilastirma.get((a, u))
            if k is None:
                continue
            konum = pd.Series(np.arange(len(tarihler)), index=tarihler)
            idx = konum.reindex(k["tarih"]).to_numpy()
            gecerli = ~np.isnan(idx)
            if gecerli.sum() < 20:
                continue
            qd = Q[idx[gecerli].astype(int), j, :]
            tamam = ~np.isnan(qd).any(axis=1)
            y = k["y"][gecerli][tamam]
            qd, qs, qi = qd[tamam], k["q_sampiyon"][gecerli][tamam], k["q_iklim"][gecerli][tamam]
            tarih_k = k["tarih"][gecerli][tamam]
            secim = tarih_k < KILITLI_BASLANGIC - pd.Timedelta(days=gun)
            if secim.sum() < 20:
                continue
            pd_ = np.array([1 - temel.cdf(r, 0) for r in qd])
            skor = {
                "ornek": int(len(y)), "secim_ornek": int(secim.sum()),
                "pinball_derin": round(temel.pinball(qd[secim], y[secim]), 3), "pinball_sampiyon": round(temel.pinball(qs[secim], y[secim]), 3), "pinball_iklim": round(temel.pinball(qi[secim], y[secim]), 3),
                "kapsama_90_derin": round(temel.kapsama(qd, y, 0.05, 0.95), 3), "kapsama_90_sampiyon": round(temel.kapsama(qs, y, 0.05, 0.95), 3),
                "yon_isabet_derin": round(float(np.mean((pd_ > 0.5) == (y > 0))), 3), "yon_isabet_sampiyon": round(float(np.mean((k["p_sampiyon"][gecerli][tamam] > 0.5) == (y > 0))), 3),
                "kilitli_pinball_derin": round(temel.pinball(qd[~secim], y[~secim]), 3) if (~secim).sum() >= 10 else None,
                "kilitli_pinball_sampiyon": round(temel.pinball(qs[~secim], y[~secim]), 3) if (~secim).sum() >= 10 else None,
            }
            qt = np.sort((qd + qs) / 2, axis=1)
            skor["pinball_topluluk"] = round(temel.pinball(qt[secim], y[secim]), 3)
            skor["kapsama_90_topluluk"] = round(temel.kapsama(qt, y, 0.05, 0.95), 3)
            skor["kilitli_pinball_topluluk"] = round(temel.pinball(qt[~secim], y[~secim]), 3) if (~secim).sum() >= 10 else None
            skor["beceri_iklime_gore"] = round(1 - skor["pinball_derin"] / skor["pinball_iklim"], 4)
            esik = skor["pinball_sampiyon"] * (1 - temel.MIN_BECERI)
            adaylar = [(skor["pinball_derin"], "lstm", skor["kapsama_90_derin"]), (skor["pinball_topluluk"], "topluluk", skor["kapsama_90_topluluk"])]
            uygun = [a for a in adaylar if a[0] < esik and abs(a[2] - 0.9) <= temel.KAPSAMA_TOLERANSI]
            secilen = min(uygun)[1] if uygun else None
            skor["sampiyonu_gecti"] = secilen is not None
            skor["secilen"] = secilen
            ozet["varliklar"][a][u] = skor
            if degerlendirme[a].get(u) is not None:
                degerlendirme[a][u]["derin"] = skor
            if skor["sampiyonu_gecti"] and q_son is not None:
                t = tahminler[a]["ufuklar"][u]
                q_eski = np.array([t["kantiller"][str(kk)] for kk in temel.KANTILLER])
                q = q_son[j] if secilen == "lstm" else np.sort((q_son[j] + q_eski) / 2)
                t["fan_modeli"] = secilen
                t["kantiller"] = {str(kk): round(float(v), 2) for kk, v in zip(temel.KANTILLER, q)}
                t["bantlar"] = temel.bant_olasiliklari(q)
                t["dagilim"] = bant_dagilimi(q, u)
                t["hedef_fiyat"] = {str(kk): round(float(s.iloc[-1] * (1 + v / 100)), 2) for kk, v in zip(temel.KANTILLER, q)}
    return ozet


def mlflow_kaydet(cikti):
    if not os.environ.get("MLFLOW_TRACKING_URI"):
        return False
    try:
        import mlflow

        mlflow.set_experiment("gunluk_tahmin")
        with mlflow.start_run(run_name=f"{SURUM}_{cikti['uretim'][:10]}"):
            mlflow.log_param("surum", SURUM)
            for a, v in cikti["degerlendirme"].items():
                for u, d in v.items():
                    if not d:
                        continue
                    i = d.get("isabet_tum") or {}
                    for k in ("yon_isabet", "aralik_isabet", "ortanca_hata"):
                        if i.get(k) is not None:
                            mlflow.log_metric(f"{a}_{u}a_{k}", i[k])
                    dr = d.get("derin") or {}
                    for k in ("pinball_derin", "pinball_sampiyon", "pinball_topluluk"):
                        if dr.get(k) is not None:
                            mlflow.log_metric(f"{a}_{u}a_{k}", dr[k])
        return True
    except Exception:
        return False


def iddia_uygula(KUTUPHANE, tahminler):
    from src.analiz import iddialar

    try:
        return iddialar.tahmine_uygula(tahminler, KUTUPHANE, bant_dagilimi)
    except Exception as e:
        return {"durum": "hata", "hata": str(e)[:200]}


def sinyal_uygula(VERI, KUTUPHANE, tahminler, karsilastirma):
    from src.model import sinyal_katmani

    try:
        return sinyal_katmani.uygula(VERI, KUTUPHANE, Path(VERI).parent / "haber", tahminler, karsilastirma, KILITLI_BASLANGIC, bant_dagilimi)
    except Exception as e:
        return {"durum": "hata", "hata": str(e)[:200]}


def haber_ayari_uygula(VERI, KUTUPHANE, tahminler, seriler):
    from src.model import haber_ayari

    try:
        yol = Path(KUTUPHANE) / "tahminler" / "tahmin_defteri_gunluk.csv"
        k = haber_ayari.karne_hesapla(defter_puanla(pd.read_csv(yol), seriler)) if yol.exists() else {"ornek": 0, "carpan": 1.0}
        ozet = haber_ayari.uygula(tahminler, KUTUPHANE, Path(VERI).parent / "haber", bant_dagilimi, k["carpan"])
        ozet["karne"] = k
        return ozet
    except Exception as e:
        return {"durum": "hata", "hata": str(e)[:200]}


def defter_yaz(kutuphane, uretim, tahminler):
    yol = Path(kutuphane) / "tahminler" / "tahmin_defteri_gunluk.csv"
    yol.parent.mkdir(parents=True, exist_ok=True)
    satirlar = []
    for anahtar, v in tahminler.items():
        for u, t in v["ufuklar"].items():
            satirlar.append({"uretim": uretim, "veri_tarihi": v["son_tarih"], "hedef_tarih": t["hedef_tarih"], "varlik": anahtar, "ufuk_ay": int(u), "surum": SURUM, "baz_fiyat": v["son_fiyat"], "yukselis_olasiligi": t["yukselis_olasiligi"], "q05": t["kantiller"]["0.05"], "q50": t["kantiller"]["0.5"], "q95": t["kantiller"]["0.95"], "q50_saf": (t.get("haber_ayari") or {}).get("saf", {}).get("ortanca"), "yukselis_saf": (t.get("haber_ayari") or {}).get("saf", {}).get("yukselis_olasiligi"), "haber_etkisi": (t.get("haber_ayari") or {}).get("toplam")})
    yeni = pd.DataFrame(satirlar)
    if yol.exists():
        eski = pd.read_csv(yol)
        anahtar = ["veri_tarihi", "varlik", "ufuk_ay", "surum"]
        eski = eski.merge(yeni[anahtar], on=anahtar, how="left", indicator=True)
        yeni = pd.concat([eski[eski["_merge"] == "left_only"].drop(columns="_merge"), yeni], ignore_index=True)
    yeni.to_csv(yol, index=False)
    return yeni


def defter_puanla(defter, seriler):
    sonuc = []
    for _, r in defter.iterrows():
        s = seriler.get(r["varlik"])
        kayit = {k: (r[k].item() if hasattr(r[k], "item") else r[k]) for k in ("veri_tarihi", "hedef_tarih", "varlik", "ufuk_ay", "baz_fiyat", "yukselis_olasiligi", "q05", "q50", "q95", "q50_saf", "yukselis_saf", "haber_etkisi") if k in r}
        kayit = {k: (None if isinstance(x, float) and np.isnan(x) else x) for k, x in kayit.items()}
        hedef = pd.Timestamp(r["hedef_tarih"])
        if s is None or hedef > s.index[-1]:
            kayit["durum"] = "bekliyor"
        else:
            gercek_fiyat = float(s.loc[:hedef].iloc[-1])
            g = 100 * (gercek_fiyat / r["baz_fiyat"] - 1)
            kayit.update(durum="sonuclandi", gercek=round(g, 2), yon_dogru=bool((r["yukselis_olasiligi"] > 0.5) == (g > 0)), aralikta=bool(r["q05"] <= g <= r["q95"]))
        sonuc.append(kayit)
    return sonuc


def calistir(VERI, KUTUPHANE):
    from src.model import derin

    derin.kullanilabilir()
    saat = time.time()
    VERI, KUTUPHANE = Path(VERI), Path(KUTUPHANE)
    yardimci = yardimci_seriler(VERI, KUTUPHANE)
    seriler, metalar = {}, {}
    for a in VARLIKLAR:
        s, meta = varliklar.yukle(VERI, a)
        if s is not None:
            s = s[s.index >= EN_ERKEN.get(a, s.index[0])]
        if s is not None and len(s) > 60:
            seriler[a], metalar[a] = s, meta
    isler = [(a, u, g) for a in seriler for u, g in UFUKLAR.items()]
    sonuclar = Parallel(n_jobs=IS_SAYISI, prefer=PARALEL_TURU)(delayed(varlik_ufuk)(a, seriler[a], metalar[a], yardimci, u, g) for a, u, g in isler)
    uretim = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    tahminler, degerlendirme = {}, {}
    for a, s in seriler.items():
        m = metalar[a]
        tahminler[a] = {"son_tarih": s.index[-1].strftime("%Y-%m-%d" if m["frekans"] == "gunluk" else "%Y-%m"), "son_fiyat": round(float(s.iloc[-1]), 2), "frekans": m["frekans"], "kaynak": m["kaynak"], "vekil": m["vekil"], "ufuklar": {}}
        degerlendirme[a] = {}
    karsilastirma = {}
    for a, u, t, d, k in sonuclar:
        tahminler[a]["ufuklar"][u] = t
        degerlendirme[a][u] = d
        karsilastirma[(a, u)] = k
    derin_ozet = derin_yaris(seriler, metalar, yardimci, tahminler, degerlendirme, karsilastirma)
    sinyal_ozet = sinyal_uygula(VERI, KUTUPHANE, tahminler, karsilastirma)
    haber_ozet = haber_ayari_uygula(VERI, KUTUPHANE, tahminler, seriler)
    iddia_ozet = iddia_uygula(KUTUPHANE, tahminler)
    dusus_riski_ekle(tahminler)
    defter = defter_yaz(KUTUPHANE, uretim, tahminler)
    canli = defter_puanla(defter, seriler)
    cikti = {"uretim": uretim, "surum": SURUM, "ufuklar": list(UFUKLAR), "kilitli_baslangic": KILITLI_BASLANGIC.strftime("%Y-%m-%d"), "tahminler": tahminler, "degerlendirme": degerlendirme, "canli_defter": canli, "eksik_varliklar": [a for a in VARLIKLAR if a not in seriler], "derin": derin_ozet, "haber_ayari": haber_ozet, "sinyal_katmani": sinyal_ozet, "iddialar": iddia_ozet, "faiz_beklentisi": faiz_beklentisi(VERI), "sure_sn": round(time.time() - saat, 1)}
    cikti["mlflow"] = mlflow_kaydet(cikti)
    hedef = KUTUPHANE / "bulgular" / "tahmin_gunluk.json"
    hedef.parent.mkdir(parents=True, exist_ok=True)
    hedef.write_text(json.dumps(cikti, ensure_ascii=False, indent=1), encoding="utf-8")
    return cikti


def main():
    kok = Path(__file__).resolve().parents[2]
    c = calistir(kok / "data" / "ham", kok / "kutuphane")
    print(f"sure={c['sure_sn']}sn eksik={c['eksik_varliklar']}")
    for a, v in c["tahminler"].items():
        for u, t in v["ufuklar"].items():
            d = c["degerlendirme"][a][u] or {}
            i = d.get("isabet_tum") or {}
            print(f"{a:9s} {u:>2}a son={v['son_tarih']} p={t['yukselis_olasiligi']:.2f} q50={t['kantiller']['0.5']:+.1f}% [{t['kantiller']['0.05']:+.1f},{t['kantiller']['0.95']:+.1f}] model={t['yon_modeli']}/{t['fan_modeli']} isabet={i.get('yon_isabet')} aralik={i.get('aralik_isabet')} n={i.get('ornek')}")


if __name__ == "__main__":
    sys.exit(main())


def geri_test(VERI, KUTUPHANE, anahtar, kesim):
    VERI, KUTUPHANE = Path(VERI), Path(KUTUPHANE)
    kesim = pd.Timestamp(kesim)
    s_tam, meta = varliklar.yukle(VERI, anahtar)
    if s_tam is None:
        return None
    s_tam = s_tam[s_tam.index >= EN_ERKEN.get(anahtar, s_tam.index[0])]
    s = s_tam[s_tam.index <= kesim]
    if len(s) < 300:
        return None
    yard = {k: (v[0][v[0].index <= kesim], v[1]) for k, v in yardimci_seriler(VERI, KUTUPHANE).items()}
    tarihler = ornek_tarihleri(s, meta["frekans"])
    X = ozellikler(s, meta["frekans"], yard, tarihler)
    hedef_hepsi = hedefler(s, tarihler, meta["frekans"])
    cikti = {"varlik": anahtar, "kesim": s.index[-1].strftime("%Y-%m-%d"), "baz_fiyat": round(float(s.iloc[-1]), 2), "frekans": meta["frekans"], "ufuklar": {}}
    for u, gun in UFUKLAR.items():
        y = hedef_hepsi[u]
        g = y.notna().to_numpy()
        adim = int(np.ceil(gun / (7 if meta["frekans"] == "gunluk" else 30)))
        yon, fan, n = egit_tahmin(X.loc[g], y.loc[g], X.iloc[[-1]], adim, gun)
        yon_ad = "lojistik" if "lojistik" in yon else "taban"
        fan_ad = "gbm_uyumlu" if "gbm_uyumlu" in fan else "iklim"
        p = float(yon[yon_ad][0])
        q = fan[fan_ad][0]
        hedef = s.index[-1] + pd.Timedelta(days=gun)
        ger = s_tam[s_tam.index <= hedef]
        kayit = {"hedef_tarih": hedef.strftime("%Y-%m-%d"), "yukselis_olasiligi": round(p, 3), "kantiller": {str(k): round(float(v), 2) for k, v in zip(temel.KANTILLER, q)}, "p_dusus_5": round(temel.cdf(q, -5), 3), "p_yukselis_5": round(1 - temel.cdf(q, 5), 3), "gercek": None}
        if len(ger) and ger.index[-1] >= hedef - pd.Timedelta(days=5):
            gr = 100 * (float(ger.iloc[-1]) / float(s.iloc[-1]) - 1)
            kayit.update(gercek=round(gr, 2), gercek_tarih=ger.index[-1].strftime("%Y-%m-%d"), yon_dogru=bool((p > 0.5) == (gr > 0)), aralikta=bool(q[0] <= gr <= q[-1]), merkezde=bool(q[2] <= gr <= q[4]))
        cikti["ufuklar"][u] = kayit
    return cikti
