import io
import json
import time
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

TON_SORGULARI = {
    "fed": '("federal reserve" OR fomc OR powell)',
    "hisse": '("stock market" OR nasdaq OR "wall street")',
    "teknoloji": '(semiconductor OR nvidia OR "tech stocks")',
    "altin": '("gold price" OR "gold prices")',
    "btc": '(bitcoin OR cryptocurrency)',
    "petrol": '("oil price" OR "oil prices")',
    "likidite": '("quantitative tightening" OR "quantitative easing" OR "fed balance sheet" OR "global liquidity")',
    "enflasyon": '(inflation OR cpi)',
}
VARLIK_KONU = {"nasdaq100": ("hisse", "teknoloji"), "sp500": ("hisse",), "altin": ("altin",), "btc": ("btc",)}
ORTAK_KONU = ("fed", "likidite", "petrol")
BASLANGIC = pd.Timestamp("2017-01-01")
DOSYA = "gdelt_ton.csv"
DURUM = "_gdelt_ton.json"
ARALIK_SN = 8
DENEME = 3
BEKLE_SN = 25
PES_ET = 3
GUNLUK_SINIR = 1.5
Z_PENCERE = 365
Z_MIN = 120


def url(sorgu, bas, bit):
    q = urllib.parse.quote(f"{sorgu} sourcelang:english")
    return f"https://api.gdeltproject.org/api/v2/doc/doc?query={q}&mode=timelinetone&format=csv&startdatetime={bas:%Y%m%d%H%M%S}&enddatetime={bit:%Y%m%d%H%M%S}"


def cozumle(metin):
    metin = (metin or "").lstrip("﻿").strip()
    if not metin or metin.startswith(("<", "{")) or "," not in metin.split("\n", 1)[0]:
        raise ValueError(metin[:120] or "bos yanit")
    df = pd.read_csv(io.StringIO(metin))
    tarih = df.iloc[:, 0].astype(str)
    t = pd.to_datetime(tarih, format="%Y%m%dT%H%M%SZ", errors="coerce")
    if t.isna().all():
        t = pd.to_datetime(tarih, errors="coerce")
    deger = pd.to_numeric(df.iloc[:, -1], errors="coerce")
    s = pd.Series(deger.to_numpy(), index=t).dropna()
    s = s[s.index.notna()]
    if s.empty:
        raise ValueError("ton verisi yok")
    return s.groupby(s.index.normalize()).mean()


def getir_ton(getir, sorgu, bas, bit, uyu):
    son = None
    for i in range(DENEME):
        try:
            return cozumle(getir(url(sorgu, bas, bit), deneme=1).decode("utf-8", errors="ignore"))
        except Exception as e:
            son = e
            uyu(BEKLE_SN * (i + 1))
    raise son


def oku(dizin):
    yol = Path(dizin) / DOSYA
    if not yol.exists():
        return pd.DataFrame(columns=["tarih", "konu", "ton"])
    df = pd.read_csv(yol)
    df["tarih"] = pd.to_datetime(df["tarih"], errors="coerce")
    return df.dropna(subset=["tarih"])


def topla(dizin, getir=None, uyu=time.sleep, simdi=None):
    if getir is None:
        from src.veri_cek import getir as _getir

        getir = _getir
    dizin = Path(dizin)
    dizin.mkdir(parents=True, exist_ok=True)
    simdi = pd.Timestamp(simdi or datetime.now(timezone.utc).replace(tzinfo=None))
    mevcut = oku(dizin)
    yeni, sonuc = [], []
    ust_uste = 0
    for konu, sorgu in TON_SORGULARI.items():
        if ust_uste >= PES_ET:
            sonuc.append({"kaynak": "haber", "ad": f"ton_{konu}", "durum": "hata", "satir": 0, "ilk": None, "son": None, "hata": "atlandi: GDELT yanit vermiyor"})
            continue
        eski = mevcut[mevcut["konu"] == konu]
        bas = BASLANGIC if eski.empty else eski["tarih"].max() - pd.Timedelta(days=10)
        try:
            s = getir_ton(getir, sorgu, bas, simdi, uyu)
            if len(s) > 30 and np.median(np.diff(s.index.values).astype("timedelta64[h]").astype(float)) / 24 > GUNLUK_SINIR:
                parcalar = []
                b = bas
                while b < simdi:
                    e = min(b + pd.DateOffset(years=1), simdi)
                    uyu(ARALIK_SN)
                    parcalar.append(getir_ton(getir, sorgu, b, e, uyu))
                    b = e
                s = pd.concat(parcalar)
                s = s.groupby(level=0).mean()
            yeni.append(pd.DataFrame({"tarih": s.index, "konu": konu, "ton": s.to_numpy()}))
            ust_uste = 0
            sonuc.append({"kaynak": "haber", "ad": f"ton_{konu}", "durum": "ok", "satir": int(len(s)), "ilk": str(s.index.min().date()), "son": str(s.index.max().date()), "hata": None})
        except Exception as e:
            ust_uste += 1
            sonuc.append({"kaynak": "haber", "ad": f"ton_{konu}", "durum": "hata", "satir": 0, "ilk": None, "son": None, "hata": str(e)[:160]})
        uyu(ARALIK_SN)
    if yeni:
        df = pd.concat([mevcut] + yeni, ignore_index=True)
        df = df.drop_duplicates(["tarih", "konu"], keep="last").sort_values(["konu", "tarih"])
        gecici = dizin / (DOSYA + ".tmp")
        df.assign(tarih=df["tarih"].dt.strftime("%Y-%m-%d")).to_csv(gecici, index=False)
        gecici.replace(dizin / DOSYA)
    (dizin / DURUM).write_text(json.dumps({"zaman": simdi.isoformat(timespec="seconds"), "sonuc": sonuc}, ensure_ascii=False, indent=1), encoding="utf-8")
    return sonuc


def gunluk_tablo(dizin):
    df = oku(dizin)
    if df.empty:
        return pd.DataFrame()
    t = df.pivot_table(index="tarih", columns="konu", values="ton", aggfunc="mean").sort_index()
    return t.asfreq("D")


def ozellikler(tablo):
    if tablo is None or tablo.empty:
        return pd.DataFrame()
    cikti = {}
    for konu in tablo.columns:
        s = tablo[konu]
        for p in (7, 30):
            m = s.rolling(p, min_periods=max(3, p // 2)).mean()
            ort = m.rolling(Z_PENCERE, min_periods=Z_MIN).mean().shift(1)
            sd = m.rolling(Z_PENCERE, min_periods=Z_MIN).std().shift(1)
            cikti[f"{konu}_ton{p}"] = (m - ort) / sd
    return pd.DataFrame(cikti)


def varlik_sinyalleri(ozl, varlik):
    if ozl is None or ozl.empty:
        return pd.DataFrame()
    cikti = {}
    konular = [k for k in VARLIK_KONU[varlik] if f"{k}_ton7" in ozl]
    for p in (7, 30):
        if konular:
            cikti[f"haber_ton{p}"] = ozl[[f"{k}_ton{p}" for k in konular]].mean(axis=1)
        for k in ORTAK_KONU:
            if f"{k}_ton{p}" in ozl:
                cikti[f"{k}_ton{p}"] = ozl[f"{k}_ton{p}"]
    df = pd.DataFrame(cikti)
    if "haber_ton30" in df:
        df["haber_ton30_olumlu"] = df["haber_ton30"].clip(lower=0)
        df["haber_ton30_olumsuz"] = df["haber_ton30"].clip(upper=0)
    return df


def ozet(dizin):
    t = gunluk_tablo(dizin)
    if t.empty:
        return {"durum": "veri_yok"}
    sonuc = {"durum": "ok", "ilk": t.index.min().strftime("%Y-%m-%d"), "son": t.index.max().strftime("%Y-%m-%d"), "konular": {}}
    for k in t.columns:
        s = t[k].dropna()
        if s.empty:
            continue
        son = s.index.max()
        def ort(g):
            x = s[s.index > son - pd.Timedelta(days=g)]
            return round(float(x.mean()), 3) if len(x) else None
        yil = s[s.index > son - pd.Timedelta(days=365)]
        sd = float(yil.std()) if len(yil) > 30 else None
        haftalik = s.rolling(7, min_periods=3).mean()
        h = haftalik[haftalik.index > son - pd.Timedelta(days=400)].dropna()
        sonuc["konular"][k] = {"son7": ort(7), "son14": ort(14), "son30": ort(30), "son90": ort(90), "son365": ort(365), "yil_sd": round(sd, 3) if sd else None,
                               "seri": {"tarih": [x.strftime("%Y-%m-%d") for x in h.index[::2]], "ton": [round(float(x), 3) for x in h.to_numpy()[::2]]}}
    return sonuc
