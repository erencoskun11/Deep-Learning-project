import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

from src.model import temel

SURUM = "makro-1"
HEDEFLER = {"y10": {"birim": "puan"}, "enf": {"birim": "puan"}, "reel10": {"birim": "puan"}, "fed": {"birim": "puan"}, "likidite_net": {"birim": "yuzde"}, "likidite_m2": {"birim": "yuzde"}, "likidite_kuresel": {"birim": "yuzde"}}
UFUKLAR = (1, 3, 6, 12)
TEST_BASLANGIC = pd.Period("2000-01", "M")
YENIDEN_EGITIM = 12
OZELLIK_ADAYLARI = ["enf", "enf_ivme", "y10", "y10_deg", "reel10", "sp_get12", "sp_dd", "sp_vol", "vix_vekil", "dolar_get12", "petrol_get12", "y10_d3", "enf_d3", "fed", "fed_d3", "beklenti"]


def fred_aylik(veri, dosya):
    yol = Path(veri) / dosya
    if not yol.exists():
        return None
    d = pd.read_csv(yol)
    s = pd.Series(pd.to_numeric(d["deger"], errors="coerce").to_numpy(), index=pd.to_datetime(d["tarih"], errors="coerce")).dropna()
    if s.empty:
        return None
    s.index = s.index.to_period("M")
    return s.groupby(level=0).mean()


def tablo(veri, kutuphane):
    d = pd.read_csv(Path(kutuphane) / "ozellikler" / "durum_vektoru_aylik.csv", index_col=0)
    d.index = pd.PeriodIndex(d.index, freq="M")
    fed = fred_aylik(veri, "fred_fed_faizi.csv")
    if fed is not None:
        d["fed"] = fed.reindex(d.index)
        d["fed_d3"] = d["fed"] - d["fed"].shift(3)
        bir = fred_aylik(veri, "fred_faiz_1y.csv")
        if bir is not None:
            d["beklenti"] = bir.reindex(d.index) - d["fed"]
    try:
        from src.veri import likidite

        g, _ = likidite.tablo(veri)
        for ad, kol in (("net_likidite", "likidite_net"), ("abd_m2", "likidite_m2"), ("kuresel_m2", "likidite_kuresel")):
            if ad in g:
                aylik = g[ad].resample("MS").mean()
                aylik.index = aylik.index.to_period("M")
                d[kol] = (100 * np.log(aylik)).reindex(d.index)
    except Exception:
        pass
    if "vix_vekil" not in d and "vix" in d:
        d["vix_vekil"] = d["vix"]
    return d


def egit_tahmin(X, y, Xt, ufuk):
    sut = [c for c in X.columns if X[c].notna().mean() >= 0.8]
    tam = X[sut].notna().all(axis=1) & y.notna()
    Xe, ye = X.loc[tam, sut].to_numpy(), y[tam].to_numpy()
    xt = Xt[sut].fillna(X.loc[tam, sut].median()).to_numpy()
    sonuc = {"iklim": temel.Iklim().fit(Xe, ye).kantiller(xt)}
    if len(ye) - max(int(len(ye) * temel.KALIBRASYON_PAYI), 36) - ufuk >= 80:
        sonuc["gbm_uyumlu"] = temel.GbmUyumlu(ufuk).fit(Xe, ye).kantiller(xt)
    else:
        sonuc["gbm_uyumlu"] = sonuc["iklim"]
    sonuc["sabit"] = np.tile(np.zeros(len(temel.KANTILLER)), (len(xt), 1)) + np.quantile(ye, temel.KANTILLER) - np.median(ye)
    return sonuc


def hedef_isle(d, hedef, u):
    seri = d[hedef]
    y = seri.shift(-u) - seri
    ozl = [c for c in OZELLIK_ADAYLARI if c in d.columns]
    X = d[ozl]
    gecerli = seri.notna()
    X, y = X[gecerli], y[gecerli]
    test = X.index[(X.index >= TEST_BASLANGIC) & y.notna().to_numpy()]
    kayit = {"y": [], "iklim": [], "gbm_uyumlu": [], "sabit": [], "ay": []}
    for i in range(0, len(test), YENIDEN_EGITIM):
        r = test[i]
        parca = test[i : i + YENIDEN_EGITIM]
        egitim = X.index[X.index <= r - u]
        if len(egitim) < 120:
            continue
        t = egit_tahmin(X.loc[egitim], y.loc[egitim], X.loc[parca], u)
        for k in ("iklim", "gbm_uyumlu", "sabit"):
            kayit[k].append(t[k])
        kayit["y"] += list(y.loc[parca])
        kayit["ay"] += [str(a) for a in parca]
    degerlendirme = None
    secilen = "iklim"
    if kayit["y"]:
        yy = np.array(kayit["y"])
        q = {k: np.vstack(kayit[k]) for k in ("iklim", "gbm_uyumlu", "sabit")}
        p_ik = temel.pinball(q["iklim"], yy)
        skor = {k: {"pinball": round(temel.pinball(v, yy), 4), "beceri": round(1 - temel.pinball(v, yy) / p_ik, 4), "kapsama_90": round(temel.kapsama(v, yy, 0.05, 0.95), 3), "yon_isabet": round(float(np.mean(np.sign(v[:, 3]) == np.sign(yy))), 3)} for k, v in q.items()}
        secilen = temel.sampiyon_sec({k: v for k, v in skor.items() if k != "sabit"}, "iklim")
        degerlendirme = {"ornek": len(yy), "test_baslangic": kayit["ay"][0], "skor": skor, "secilen": secilen}
    son = X.index[-1]
    t = egit_tahmin(X.loc[X.index <= son - u], y.loc[X.index <= son - u], X.loc[[son]], u)
    q = t[secilen][0]
    deger = float(seri.dropna().iloc[-1])
    return {
        "ufuk_ay": u, "hedef_ay": str(son + u), "model": secilen,
        "degisim": {str(k): round(float(v), 3) for k, v in zip(temel.KANTILLER, q)},
        "seviye": {str(k): round(deger + float(v), 3) for k, v in zip(temel.KANTILLER, q)},
        "p_dusus": round(temel.cdf(q, -0.0001), 3), "degerlendirme": degerlendirme,
    }


def calistir(veri, kutuphane):
    d = tablo(veri, kutuphane)
    cikti = {"uretim": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "surum": SURUM, "son_ay": str(d.index[-1]), "hedefler": {}}
    for h in HEDEFLER:
        if h not in d or d[h].notna().sum() < 200:
            continue
        seri = d[h].dropna()
        with threadpool_limits(1):
            ufuklar = {str(u): hedef_isle(d, h, u) for u in UFUKLAR}
        cikti["hedefler"][h] = {"son_deger": round(float(seri.iloc[-1]), 3), "son_ay": str(seri.index[-1]), "ufuklar": ufuklar}
    yol = Path(kutuphane) / "bulgular" / "makro_tahmin.json"
    yol.parent.mkdir(parents=True, exist_ok=True)
    yol.write_text(json.dumps(cikti, ensure_ascii=False, indent=1), encoding="utf-8")
    return cikti
