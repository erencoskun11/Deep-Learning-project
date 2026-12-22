import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from src.haber import ton_gecmisi

ANALOG_SAYISI = 5
ARALIK_AY = 3
MIN_GECMIS_AY = 24
VARLIKLAR = ("nasdaq100", "sp500", "altin", "btc")
UFUKLAR = (1, 3, 6, 12)


def aylik_iklim(tablo):
    if tablo is None or tablo.empty:
        return pd.DataFrame()
    aylik = tablo.resample("ME").mean()
    aylik.index = aylik.index.to_period("M")
    cikti = {}
    for k in aylik.columns:
        s = aylik[k]
        ort = s.expanding(12).mean().shift(1)
        sd = s.expanding(12).std().shift(1)
        cikti[k] = (s - ort) / sd
        cikti[f"{k}_d3"] = (s - s.shift(3)) / sd
    return pd.DataFrame(cikti).dropna(how="all")


def analoglar(iklim, t, ufuk=12):
    gecmis = iklim.loc[iklim.index <= t].dropna(axis=1, how="all")
    if len(gecmis) < MIN_GECMIS_AY or t not in gecmis.index:
        return []
    hedef = gecmis.loc[t]
    aday = gecmis.loc[gecmis.index <= t - ufuk]
    ortak = [c for c in gecmis.columns if pd.notna(hedef.get(c))]
    if not ortak or aday.empty:
        return []
    fark = (aday[ortak] - hedef[ortak]) ** 2
    m = np.sqrt(fark.mean(axis=1, skipna=True)).dropna().sort_values()
    secilen = []
    for ay, d in m.items():
        if all(abs((ay - s).n) >= ARALIK_AY for s, _ in secilen):
            secilen.append((ay, float(d)))
        if len(secilen) == ANALOG_SAYISI:
            break
    return secilen


def aylik_fiyatlar(veri):
    from src.veri import varliklar

    cikti = {}
    for a in VARLIKLAR:
        s, _ = varliklar.yukle(Path(veri), a)
        if s is not None:
            m = s.resample("ME").last()
            m.index = m.index.to_period("M")
            cikti[a] = m
    return cikti


def sinyal_tablosu(veri, haber_dizini, varlik):
    iklim = aylik_iklim(ton_gecmisi.gunluk_tablo(haber_dizini))
    fiyat = aylik_fiyatlar(veri).get(varlik)
    if iklim.empty or fiyat is None:
        return None
    sonuc = {}
    for u in UFUKLAR:
        ileri = 100 * (fiyat.shift(-u) / fiyat - 1)
        degerler = {}
        for t in iklim.index:
            an = analoglar(iklim, t, max(u, 1))
            v = [ileri.get(a) for a, _ in an if a + u <= t and pd.notna(ileri.get(a))]
            degerler[t] = float(np.mean(v)) if len(v) >= 3 else np.nan
        sonuc[str(u)] = pd.Series(degerler)
    return sonuc


def ozet(veri, haber_dizini, kutuphane=None):
    iklim = aylik_iklim(ton_gecmisi.gunluk_tablo(haber_dizini))
    if iklim.empty:
        return {"durum": "veri_yok"}
    t = iklim.index[-1]
    if pd.Timestamp.now().to_period("M") == t and len(iklim) > 1:
        t = iklim.index[-2]
    an = analoglar(iklim, t, 3)
    fiyat = aylik_fiyatlar(veri)
    satirlar = []
    for a, d in an:
        satir = {"ay": str(a), "uzaklik": round(d, 3)}
        for v, s in fiyat.items():
            for u in (3, 12):
                if a in s.index and a + u in s.index:
                    satir[f"{v}_{u}a"] = round(float(100 * (s[a + u] / s[a] - 1)), 2)
        satirlar.append(satir)
    bugun = {k: round(float(iklim.loc[t, k]), 2) for k in iklim.columns if not k.endswith("_d3") and pd.notna(iklim.loc[t, k])}
    cikti = {"durum": "ok", "uretim": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "ay": str(t), "bugun": bugun, "analoglar": satirlar,
             "ortalama": {f"{v}_{u}a": round(float(np.mean([s[f"{v}_{u}a"] for s in satirlar if f"{v}_{u}a" in s])), 2) for v in fiyat for u in (3, 12) if any(f"{v}_{u}a" in s for s in satirlar)}}
    if kutuphane:
        yol = Path(kutuphane) / "bulgular" / "haber_iklimi.json"
        yol.parent.mkdir(parents=True, exist_ok=True)
        yol.write_text(json.dumps(cikti, ensure_ascii=False, indent=1), encoding="utf-8")
    return cikti
