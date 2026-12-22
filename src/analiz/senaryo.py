from pathlib import Path

import numpy as np
import pandas as pd

SECIMLER = ["1972-11", "1976-11", "1980-11", "1984-11", "1988-11", "1992-11", "1996-11", "2000-11", "2004-11", "2008-11", "2012-11", "2016-11", "2020-11", "2024-11", "2028-11"]

GIRDILER = {
    "faiz_degisimi": {"ad": "10 yıllık faiz, 12 ayda değişim", "birim": "puan", "tolerans": 0.5, "kaynak": "y10_ileri12", "min": -4.0, "max": 4.0, "adim": 0.25},
    "enflasyon_degisimi": {"ad": "Enflasyon, 12 ayda değişim", "birim": "puan", "tolerans": 0.75, "kaynak": "enf_ileri12", "min": -8.0, "max": 8.0, "adim": 0.25},
    "petrol_degisimi": {"ad": "Petrol, 12 ayda değişim", "birim": "%", "tolerans": 15.0, "kaynak": "petrol_ileri12", "min": -80.0, "max": 200.0, "adim": 5.0},
    "dolar_degisimi": {"ad": "Dolar, 12 ayda değişim", "birim": "%", "tolerans": 4.0, "kaynak": "dolar_ileri12", "min": -30.0, "max": 30.0, "adim": 1.0},
    "vix": {"ad": "Risk iştahı (VIX) bugün", "birim": "puan", "tolerans": 4.0, "kaynak": "vix", "min": 9.0, "max": 80.0, "adim": 1.0},
    "reel_faiz": {"ad": "Reel 10 yıllık faiz bugün", "birim": "%", "tolerans": 1.0, "kaynak": "reel10", "min": -6.0, "max": 10.0, "adim": 0.25},
    "likidite_degisimi": {"ad": "Fed net likiditesi, 12 ayda değişim", "birim": "%", "tolerans": 8.0, "kaynak": "likidite_ileri12", "min": -50.0, "max": 300.0, "adim": 5.0},
}
ONBELLEK = {"anahtar": None, "tablo": None}
KATEGORILER = {
    "faiz_degisimi": {"duser": (None, -0.5), "ayni": (-0.5, 0.5), "yukselir": (0.5, None)},
    "enflasyon_degisimi": {"duser": (None, -0.5), "ayni": (-0.5, 0.5), "yukselir": (0.5, None)},
    "petrol_degisimi": {"duser": (None, -15.0), "ayni": (-15.0, 15.0), "yukselir": (15.0, None)},
    "dolar_degisimi": {"duser": (None, -4.0), "ayni": (-4.0, 4.0), "yukselir": (4.0, None)},
    "vix": {"sakin": (None, 16.0), "normal": (16.0, 25.0), "korku": (25.0, None)},
    "reel_faiz": {"negatif": (None, 0.0), "dusuk": (0.0, 2.0), "yuksek": (2.0, None)},
    "likidite_degisimi": {"azalir": (None, -5.0), "ayni": (-5.0, 5.0), "artar": (5.0, None)},
}
LIKIDITE_DOSYALARI = ("fred_fed_bilanco.csv", "nyfed_soma.csv", "hazine_tga.csv", "nyfed_ters_repo.csv")


def _aylik(df, tarih, deger):
    s = df[[tarih, deger]].dropna()
    s.index = pd.PeriodIndex(pd.to_datetime(s[tarih]), freq="M")
    return s[deger].astype(float).groupby(level=0).mean()


def tablo_hazirla(kutuphane, veri):
    dosyalar = [Path(kutuphane) / "ozellikler" / "durum_vektoru_aylik.csv"] + [Path(veri) / f for f in ("sp500.csv", "altin.csv", "wti.csv", "kur.csv")]
    anahtar = tuple(f.stat().st_mtime for f in dosyalar) + tuple((Path(veri) / f).stat().st_mtime if (Path(veri) / f).exists() else 0 for f in LIKIDITE_DOSYALARI)
    if ONBELLEK["anahtar"] != anahtar:
        ONBELLEK.update(anahtar=anahtar, tablo=_tablo_hazirla(kutuphane, veri))
    return ONBELLEK["tablo"]


def _tablo_hazirla(kutuphane, veri):
    d = pd.read_csv(Path(kutuphane) / "ozellikler" / "durum_vektoru_aylik.csv", index_col=0)
    d.index = pd.PeriodIndex(d.index, freq="M")
    sp = _aylik(pd.read_csv(Path(veri) / "sp500.csv"), "Date", "SP500").reindex(d.index)
    al = _aylik(pd.read_csv(Path(veri) / "altin.csv"), "Date", "Price").reindex(d.index)
    wti = _aylik(pd.read_csv(Path(veri) / "wti.csv"), "Date", "Price").reindex(d.index)
    d["y10_ileri12"] = d["y10"].shift(-12) - d["y10"]
    d["enf_ileri12"] = d["enf"].shift(-12) - d["enf"]
    d["petrol_ileri12"] = (wti.shift(-12) / wti - 1) * 100
    kur = pd.read_csv(Path(veri) / "kur.csv")
    kur["Date"] = pd.PeriodIndex(pd.to_datetime(kur["Date"]), freq="M")
    kur = kur.pivot_table(index="Date", columns="Country", values="Exchange rate")
    eur = kur["Germany"].where(kur.index < pd.Period("1999-01", "M"), kur["Euro"] * 1.95583)
    sepet = pd.concat([kur["Japan"], kur["Canada"], kur["Switzerland"], kur["United Kingdom"], eur], axis=1)
    dolar = np.exp(np.log(sepet).mean(axis=1, skipna=False)).reindex(d.index)
    d["dolar_ileri12"] = (dolar.shift(-12) / dolar - 1) * 100
    secim = pd.PeriodIndex(SECIMLER, freq="M")
    d["secime_kalan_ay"] = [min((s - t).n for s in secim if (s - t).n >= 0) for t in d.index]
    d["likidite_ileri12"] = np.nan
    try:
        from src.veri import likidite

        g, _ = likidite.tablo(veri)
        lik = g.get("net_likidite")
        if lik is None:
            lik = g.get("kuresel_mb")
        if lik is not None:
            aylik = lik.resample("MS").mean()
            aylik.index = aylik.index.to_period("M")
            aylik = aylik.reindex(d.index)
            d["likidite_ileri12"] = (aylik.shift(-12) / aylik - 1) * 100
    except Exception:
        pass
    ndx = pd.Series(np.nan, index=d.index)
    if (Path(veri) / "yf_nasdaq100.csv").exists():
        ndx = _aylik(pd.read_csv(Path(veri) / "yf_nasdaq100.csv"), "tarih", "kapanis").reindex(d.index)
    for ad, seri in (("ndx", ndx), ("sp", sp), ("altin", al)):
        for u in (3, 6, 12):
            d[f"{ad}_ileri{u}"] = (seri.shift(-u) / seri - 1) * 100
    return d


def aralik_disi(girdiler):
    hatalar = []
    for anahtar, deger in girdiler.items():
        g = GIRDILER.get(anahtar)
        if isinstance(deger, str):
            continue
        if g is not None and deger is not None and not g["min"] <= float(deger) <= g["max"]:
            hatalar.append((anahtar, g["min"], g["max"]))
    return hatalar


def gecmis_dagilim(tablo):
    cikti = {}
    for anahtar, g in GIRDILER.items():
        s = tablo[g["kaynak"]].dropna()
        if s.empty:
            cikti[anahtar] = {"n": 0, "ilk": None, "min": None, "p10": None, "medyan": None, "p90": None, "max": None}
            continue
        cikti[anahtar] = {"n": int(len(s)), "ilk": str(s.index[0]) if len(s) else None, "min": round(float(s.min()), 2), "p10": round(float(s.quantile(0.1)), 2), "medyan": round(float(s.median()), 2), "p90": round(float(s.quantile(0.9)), 2), "max": round(float(s.max()), 2)}
    return cikti


def tek_tek_eslesme(tablo, girdiler, tolerans_carpani=1.0):
    cikti = {}
    for anahtar, deger in girdiler.items():
        if deger is None or anahtar not in GIRDILER:
            continue
        g = GIRDILER[anahtar]
        s = tablo[g["kaynak"]]
        if isinstance(deger, str):
            maske = kategori_maskesi(tablo, anahtar, deger) & tablo["sp_ileri12"].notna()
            cikti[anahtar] = {"eslesen_ay": int(maske.sum()), "bagimsiz_donem": len(bagimsiz_donemler(tablo.index[maske])), "gecmiste_var": bool(maske.any())}
            continue
        maske = ((s - float(deger)).abs() <= g["tolerans"] * tolerans_carpani) & tablo["sp_ileri12"].notna()
        cikti[anahtar] = {"eslesen_ay": int(maske.sum()), "bagimsiz_donem": len(bagimsiz_donemler(tablo.index[maske])), "gecmiste_var": bool(s.min() - g["tolerans"] <= float(deger) <= s.max() + g["tolerans"])}
    return cikti


def kategori_maskesi(tablo, anahtar, kategori):
    alt, ust = KATEGORILER[anahtar][kategori]
    kol = tablo[GIRDILER[anahtar]["kaynak"]]
    m = kol.notna()
    if alt is not None:
        m &= kol >= alt
    if ust is not None:
        m &= kol < ust
    return m


def eslestir(tablo, girdiler, tolerans_carpani=1.0):
    maske = pd.Series(True, index=tablo.index)
    kullanilan = {}
    for anahtar, deger in girdiler.items():
        if deger is None or anahtar not in GIRDILER:
            continue
        g = GIRDILER[anahtar]
        kol = g["kaynak"]
        if isinstance(deger, str):
            maske &= kategori_maskesi(tablo, anahtar, deger)
            kullanilan[anahtar] = {"kategori": deger, "aralik": list(KATEGORILER[anahtar][deger]), "ad": g["ad"], "birim": g["birim"]}
            continue
        tol = g["tolerans"] * tolerans_carpani
        maske &= (tablo[kol] - float(deger)).abs() <= tol
        kullanilan[anahtar] = {"deger": float(deger), "tolerans": tol, "ad": g["ad"], "birim": g["birim"]}
    maske &= tablo["sp_ileri12"].notna()
    return tablo[maske], kullanilan


def _ozet(sec, tum):
    cikti = {}
    for varlik in ("ndx", "sp", "altin"):
        for u in (3, 6, 12):
            kol = f"{varlik}_ileri{u}"
            s = sec[kol].dropna()
            t = tum[kol].dropna()
            if len(s) == 0:
                continue
            cikti[f"{varlik}_{u}a"] = {
                "n": int(len(s)),
                "yukselis_orani": round(float((s > 0).mean()), 3),
                "ortalama": round(float(s.mean()), 2),
                "medyan": round(float(s.median()), 2),
                "p10": round(float(s.quantile(0.1)), 2),
                "p90": round(float(s.quantile(0.9)), 2),
                "tum_yukselis_orani": round(float((t > 0).mean()), 3),
                "tum_ortalama": round(float(t.mean()), 2),
            }
    return cikti


def bagimsiz_donemler(index, aralik=12):
    secilen = []
    for t in index:
        if all(abs((t - s).n) >= aralik for s in secilen):
            secilen.append(t)
    return secilen


def hesapla(kutuphane, veri, girdiler, tolerans_carpani=1.0):
    tablo = tablo_hazirla(kutuphane, veri)
    sec, kullanilan = eslestir(tablo, girdiler, tolerans_carpani)
    bagimsiz = bagimsiz_donemler(sec.index)
    return {
        "girdiler": kullanilan,
        "tek_tek": tek_tek_eslesme(tablo, girdiler, tolerans_carpani),
        "eslesen_ay": int(len(sec)),
        "bagimsiz_donem": len(bagimsiz),
        "bagimsiz_donem_listesi": [str(t) for t in bagimsiz][:40],
        "yeterli": len(bagimsiz) >= 5,
        "sonuclar": _ozet(sec, tablo) if len(sec) else {},
        "ornek_donemler": [
            {"ay": str(t), "ndx_12a": round(float(r["ndx_ileri12"]), 1) if pd.notna(r["ndx_ileri12"]) else None, "sp_12a": round(float(r["sp_ileri12"]), 1), "altin_12a": round(float(r["altin_ileri12"]), 1) if pd.notna(r["altin_ileri12"]) else None}
            for t, r in sec.loc[bagimsiz].iterrows()
        ][:20],
    }


def kategori_bul(anahtar, deger):
    for ad, (alt, ust) in KATEGORILER[anahtar].items():
        if (alt is None or deger >= alt) and (ust is None or deger < ust):
            return ad
    return None


def guncel(kutuphane, veri):
    tablo = tablo_hazirla(kutuphane, veri)
    son = tablo.iloc[-1]
    return {
        "kategori": {"vix": kategori_bul("vix", float(son["vix"])) if pd.notna(son["vix"]) else None, "reel_faiz": kategori_bul("reel_faiz", float(son["reel10"]))},
        "ay": str(tablo.index[-1]),
        "vix": round(float(son["vix"]), 1) if pd.notna(son["vix"]) else None,
        "reel_faiz": round(float(son["reel10"]), 2),
        "secime_kalan_ay": int(son["secime_kalan_ay"]),
        "y10": round(float(son["y10"]), 2),
        "enf": round(float(son["enf"]), 2),
    }
