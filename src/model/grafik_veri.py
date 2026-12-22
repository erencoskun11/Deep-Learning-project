from pathlib import Path

import numpy as np
import pandas as pd

TEMEL_DOSYALAR = {"sp500": "yf_sp500_gunluk.csv", "nasdaq100": "yf_nasdaq100.csv", "altin": "yf_altin_vadeli.csv", "btc": "yf_btc.csv"}
EK_VARLIKLAR = ("m7_aapl", "m7_msft", "m7_googl", "m7_amzn", "m7_meta", "m7_tsla", "m7_nvda", "sektor_xlk", "sektor_xlf", "sektor_xle", "sektor_xlv", "sektor_xli", "sektor_xlp", "sektor_xly", "sektor_xlu", "sektor_xlb")
DOSYALAR = {**TEMEL_DOSYALAR, **{v: f"yf_{v}.csv" for v in EK_VARLIKLAR}}
PENCERE = 20
UFUK = 20
ADIM = 5
YUKSEKLIK = 64
GENISLIK = 3 * PENCERE
FIYAT_ALANI = 51
HACIM_ALANI = 12
ORT_GUN = 20
HUCRE = 4
YON = 8
SINIFLAR = ("dusus", "yatay", "yukselis")


def ohlc_oku(veri, varlik):
    yol = Path(veri) / DOSYALAR[varlik]
    if not yol.exists():
        return None
    d = pd.read_csv(yol, parse_dates=["tarih"]).set_index("tarih").sort_index()
    d = d[~d.index.duplicated(keep="last")]
    for c in ("acilis", "yuksek", "dusuk", "kapanis", "hacim"):
        d[c] = pd.to_numeric(d[c], errors="coerce")
    d = d.dropna(subset=["acilis", "yuksek", "dusuk", "kapanis"])
    d = d[(d["kapanis"] > 0) & (d["yuksek"] >= d["dusuk"])]
    d = d[(d["kapanis"] >= d["dusuk"] * 0.995) & (d["kapanis"] <= d["yuksek"] * 1.005)]
    d["hacim"] = d["hacim"].fillna(0).clip(lower=0)
    d["ort"] = d["kapanis"].rolling(ORT_GUN).mean()
    return d


def gecerli_pencere(p):
    return (p["yuksek"] > p["dusuk"]).mean() >= 0.9


def satir(deger, alt, ust):
    oran = (deger - alt) / (ust - alt) if ust > alt else 0.5
    return int(round((FIYAT_ALANI - 1) * (1 - np.clip(oran, 0, 1))))


def ciz(p):
    g = np.zeros((YUKSEKLIK, GENISLIK), dtype=np.uint8)
    alt = float(min(p["dusuk"].min(), p["ort"].min()))
    ust = float(max(p["yuksek"].max(), p["ort"].max()))
    onceki = None
    for i, (a, y, d, k, o) in enumerate(p[["acilis", "yuksek", "dusuk", "kapanis", "ort"]].itertuples(index=False)):
        x = 3 * i
        ry, rd = satir(y, alt, ust), satir(d, alt, ust)
        g[ry : rd + 1, x + 1] = 255
        g[satir(a, alt, ust), x] = 255
        g[satir(k, alt, ust), x + 2] = 255
        ro = satir(o, alt, ust)
        if onceki is not None:
            yol = np.round(np.linspace(onceki, ro, 4)).astype(int)
            for c in range(4):
                r0, r1 = sorted((yol[max(c - 1, 0)], yol[c]))
                s = g[r0 : r1 + 1, x - 2 + c]
                s[s == 0] = 128
        if g[ro, x + 1] == 0:
            g[ro, x + 1] = 128
        onceki = ro
    h = p["hacim"].to_numpy(dtype=float)
    if h.max() > 0:
        boy = np.round(h / h.max() * HACIM_ALANI).astype(int)
        for i, b in enumerate(boy):
            if b > 0:
                g[YUKSEKLIK - b :, 3 * i + 1] = 255
    return g


def varlik_ornekleri(d, varlik):
    kap = d["kapanis"].to_numpy()
    tarih = d.index
    goruntu, bilgi = [], []
    son = len(d) - 1
    for t in range(ORT_GUN + PENCERE - 2, son + 1, ADIM):
        p = d.iloc[t - PENCERE + 1 : t + 1]
        if p["ort"].isna().any() or not gecerli_pencere(p):
            continue
        ileri = t + UFUK
        getiri = float(kap[ileri] / kap[t] - 1) if ileri <= son else np.nan
        goruntu.append(ciz(p))
        bilgi.append({"tarih": tarih[t], "varlik": varlik, "getiri": getiri, "hedef_tarih": tarih[ileri] if ileri <= son else pd.NaT, "gecmis": float(kap[t] / kap[t - PENCERE + 1] - 1)})
    return goruntu, bilgi


def veri_seti(veri, varliklar=None):
    goruntuler, bilgiler = [], []
    for v in varliklar or DOSYALAR:
        d = ohlc_oku(veri, v)
        if d is None or len(d) < ORT_GUN + PENCERE + UFUK:
            continue
        g, b = varlik_ornekleri(d, v)
        goruntuler += g
        bilgiler += b
    if not goruntuler:
        return np.zeros((0, YUKSEKLIK, GENISLIK), dtype=np.uint8), pd.DataFrame(columns=["tarih", "varlik", "getiri", "hedef_tarih", "gecmis"])
    b = pd.DataFrame(bilgiler)
    sira = np.argsort(b["tarih"].to_numpy(), kind="stable")
    return np.stack(goruntuler)[sira], b.iloc[sira].reset_index(drop=True)


def esikler(bilgi, maske, sutun="getiri"):
    e = {}
    for v, k in bilgi[maske & bilgi[sutun].notna()].groupby("varlik"):
        e[v] = (float(k[sutun].quantile(1 / 3)), float(k[sutun].quantile(2 / 3)))
    return e


def etiketle(bilgi, esik, sutun="getiri"):
    y = np.full(len(bilgi), -1, dtype=int)
    for i, (v, r) in enumerate(zip(bilgi["varlik"], bilgi[sutun])):
        if v not in esik or pd.isna(r):
            continue
        a, u = esik[v]
        y[i] = 0 if r <= a else (2 if r >= u else 1)
    return y


def gradyan_histogrami(goruntu):
    A = goruntu.astype(np.float32) / 255.0
    n, h, w = A.shape
    gx = np.zeros_like(A)
    gy = np.zeros_like(A)
    gx[:, :, 1:] = A[:, :, 1:] - A[:, :, :-1]
    gy[:, 1:, :] = A[:, 1:, :] - A[:, :-1, :]
    guc = np.abs(gx) + np.abs(gy)
    aci = np.degrees(np.arctan2(gy, gx)) % 360
    kutu = np.minimum((aci / (360 / YON)).astype(int), YON - 1)
    hy, hx = h // HUCRE, w // HUCRE
    oz = np.zeros((n, HUCRE, HUCRE, YON), dtype=np.float32)
    for i in range(HUCRE):
        for j in range(HUCRE):
            g = guc[:, i * hy : (i + 1) * hy, j * hx : (j + 1) * hx].reshape(n, -1)
            k = kutu[:, i * hy : (i + 1) * hy, j * hx : (j + 1) * hx].reshape(n, -1)
            for b in range(YON):
                oz[:, i, j, b] = (g * (k == b)).sum(axis=1)
    oz = oz.reshape(n, -1)
    return oz / np.maximum(np.linalg.norm(oz, axis=1, keepdims=True), 1e-9)


def son_pencereler(veri, varliklar=None):
    cikti = {}
    for v in varliklar or DOSYALAR:
        d = ohlc_oku(veri, v)
        if d is None or len(d) < ORT_GUN + PENCERE:
            continue
        p = d.iloc[-PENCERE:]
        if p["ort"].isna().any() or not gecerli_pencere(p):
            continue
        cikti[v] = {"tarih": d.index[-1], "goruntu": ciz(p)}
    return cikti
