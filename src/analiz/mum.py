import json
from pathlib import Path

import pandas as pd

from src.veri import varliklar

ARALIKLAR = {"1y": 1, "3y": 3, "10y": 10, "tum": None}
BAR = {"1y": "gun", "3y": "gun", "10y": "hafta", "tum": "ay"}
UFUKLAR = ("1", "3", "6", "12")
KANTILLER = ("0.05", "0.25", "0.5", "0.75", "0.95")


def ohlc_oku(veri, varlik):
    s, meta = varliklar.yukle(Path(veri), varlik)
    if s is None:
        return None, None, None
    yol = Path(veri) / meta["kaynak"]
    d = None
    try:
        d = pd.read_csv(yol)
    except (OSError, ValueError):
        d = None
    if d is not None and {"tarih", "acilis", "yuksek", "dusuk", "kapanis"}.issubset(d.columns):
        d["tarih"] = pd.to_datetime(d["tarih"], errors="coerce")
        d = d.dropna(subset=["tarih"]).drop_duplicates("tarih", keep="last").set_index("tarih").sort_index()
        d = d[["acilis", "yuksek", "dusuk", "kapanis"]].apply(pd.to_numeric, errors="coerce").dropna()
        d = d[(d > 0).all(axis=1)]
        d.columns = ["o", "h", "l", "c"]
        if len(d):
            return d, meta, True
    d = pd.DataFrame({"o": s, "h": s, "l": s, "c": s})
    return d, meta, False


def kes(d, aralik):
    yil = ARALIKLAR[aralik]
    if yil is None:
        return d
    return d[d.index >= d.index[-1] - pd.DateOffset(years=yil)]


def topla(d, bar):
    if bar == "gun" or d.empty:
        return d
    g = d.groupby(d.index.to_period("W-FRI" if bar == "hafta" else "M"))
    cikti = pd.DataFrame({"o": g["o"].first(), "h": g["h"].max(), "l": g["l"].min(), "c": g["c"].last()})
    cikti.index = pd.DatetimeIndex([x.index[-1] for _, x in g])
    return cikti


def mumlar(d):
    return [{"t": t.strftime("%Y-%m-%d"), "o": round(float(r.o), 4), "h": round(float(r.h), 4), "l": round(float(r.l), 4), "c": round(float(r.c), 4)} for t, r in zip(d.index, d.itertuples())]


def yelpaze(tahmin, varlik):
    v = (tahmin or {}).get("tahminler", {}).get(varlik)
    if not v:
        return None
    ufuklar = []
    for u in UFUKLAR:
        t = v["ufuklar"].get(u)
        if not t or not t.get("hedef_fiyat"):
            continue
        ufuklar.append({"ay": int(u), "tarih": t["hedef_tarih"], "fiyat": {k: t["hedef_fiyat"].get(k) for k in KANTILLER}, "yukselis": t.get("yukselis_olasiligi")})
    if not ufuklar:
        return None
    return {"son_tarih": v["son_tarih"], "son_fiyat": v["son_fiyat"], "ufuklar": ufuklar}


def hazirla(veri, kutuphane, varlik, aralik):
    d, meta, ohlc = ohlc_oku(veri, varlik)
    if d is None:
        return None
    bar = BAR[aralik]
    k = topla(kes(d, aralik), bar)
    yol = Path(kutuphane) / "bulgular" / "tahmin_gunluk.json"
    tahmin = json.loads(yol.read_text(encoding="utf-8")) if yol.exists() else None
    return {"varlik": varlik, "aralik": aralik, "bar": bar, "ohlc": bool(ohlc), "kaynak": meta["kaynak"], "son_tarih": d.index[-1].strftime("%Y-%m-%d"), "mumlar": mumlar(k), "yelpaze": yelpaze(tahmin, varlik)}
