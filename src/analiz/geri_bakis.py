import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from src.analiz import ay_ici, ortam_riski

VARLIKLAR = ("nasdaq100", "sp500", "altin", "btc")
GUN = 30
KOTU_GUN = 5
HABER_SAYISI = 4
KONU = {"nasdaq100": ("teknoloji_kazanc", "cip_ai", "buyume_istihdam", "faiz_fed"), "sp500": ("teknoloji_kazanc", "buyume_istihdam", "faiz_fed"), "altin": ("altin", "faiz_fed"), "btc": ("kripto",)}
AYRISMA_ESIK = -5.0


def haber_oku(haber_dizini):
    yol = Path(haber_dizini) / "basliklar_puanli.csv"
    if not yol.exists():
        return None
    p = pd.read_csv(yol, usecols=lambda c: c in {"tarih", "baslik", "net", "konular", "yayinci", "baglanti"})
    p["net"] = pd.to_numeric(p["net"], errors="coerce")
    p["_t"] = pd.to_datetime(p["tarih"], errors="coerce")
    return p.dropna(subset=["_t", "net"])


def gunun_haberleri(p, gun, konular):
    if p is None:
        return []
    k = p[(p["_t"].dt.normalize() == gun.normalize()) & p["konular"].fillna("").apply(lambda x: any(c in x.split(";") for c in konular))]
    if k.empty:
        k = p[p["_t"].dt.normalize() == gun.normalize()]
    return [{"baslik": str(r["baslik"])[:140], "net": round(float(r["net"]), 2), "yayinci": str(r.get("yayinci", "") or "")[:40], "baglanti": str(r.get("baglanti", "") or "")} for _, r in k.nsmallest(HABER_SAYISI, "net").iterrows()]


def haftalik_ton(p, bas, konular):
    if p is None:
        return []
    k = p[(p["_t"] >= bas) & p["konular"].fillna("").apply(lambda x: any(c in x.split(";") for c in konular))]
    if k.empty:
        return []
    h = k.set_index("_t").resample("W-FRI")["net"].agg(["mean", "count"])
    return [{"hafta": t.strftime("%Y-%m-%d"), "ton": round(float(r["mean"]), 2), "haber": int(r["count"])} for t, r in h.iterrows() if r["count"] > 0]


def fiyat_ozeti(s, bas):
    k = s[s.index >= bas]
    if len(k) < 5:
        return None
    g = s.pct_change() * 100
    zirve_t = s[s.index >= s.index[-1] - pd.DateOffset(years=1)].idxmax()
    sonuc = {"baslangic": k.index[0].strftime("%Y-%m-%d"), "bitis": k.index[-1].strftime("%Y-%m-%d"), "getiri": round(100 * (float(k.iloc[-1]) / float(k.iloc[0]) - 1), 2),
             "en_dusuk_gun": k.idxmin().strftime("%Y-%m-%d"), "en_dusuk_getiri": round(100 * (float(k.min()) / float(k.iloc[0]) - 1), 2),
             "zirve_52h": zirve_t.strftime("%Y-%m-%d"), "zirveden": round(100 * (float(s.iloc[-1]) / float(s.loc[zirve_t]) - 1), 2),
             "kotu_gunler": [{"tarih": t.strftime("%Y-%m-%d"), "getiri": round(float(v), 2)} for t, v in g[g.index >= bas].nsmallest(KOTU_GUN).sort_index().items()],
             "haftalik": [{"hafta": t.strftime("%Y-%m-%d"), "kapanis": round(float(v), 2)} for t, v in k.resample("W-FRI").last().dropna().items()]}
    return sonuc


def tahmin_karnesi(c, varlik, bas):
    d = ((c.get("degerlendirme") or {}).get(varlik) or {})
    cikti = {}
    for u in ("1", "3"):
        st = [r for r in (d.get(u) or {}).get("son_tahminler", []) if pd.Timestamp(r["hedef_tarih"]) >= bas]
        if not st:
            continue
        cikti[u] = {"tahminler": st, "yon_dogru": sum(1 for r in st if r["yon_dogru"]), "aralikta": sum(1 for r in st if r["aralikta"]), "n": len(st),
                    "ortalama_hata": round(float(np.mean([abs(r["ortanca"] - r["gercek"]) for r in st])), 2), "ortalama_p": round(float(np.mean([r["yukselis_olasiligi"] for r in st])), 3)}
    return cikti


def ortam_baslangic(veri, varlik, bas):
    if varlik not in ("sp500", "nasdaq100"):
        return None
    dosya = "yf_sp500_gunluk.csv" if varlik == "sp500" else "yf_nasdaq100.csv"
    s = ortam_riski.gunluk_oku(veri, dosya)
    if s is None:
        return None
    s = s[s.index < bas]
    if len(s) < 3000:
        return None
    d = ortam_riski.ozellik_tablosu(s, ortam_riski.cape_serisi(veri), ortam_riski.faiz_serisi(veri), ortam_riski.kisa_faiz_serisi(veri), ortam_riski.enflasyon_serisi(veri))
    son = d.iloc[-1]
    return {"tarih": d.index[-1].strftime("%Y-%m-%d"), "bayraklar": ortam_riski.bayrak_listesi(son), "vol_yuzdelik": None if pd.isna(son["vol_yuzdelik"]) else round(float(son["vol_yuzdelik"]), 2), "ma200": None if pd.isna(son["ma200"]) else round(float(son["ma200"]), 2)}


def ayrisma(veri, bas):
    n = ortam_riski.gunluk_oku(veri, "yf_nasdaq100.csv")
    s = ortam_riski.gunluk_oku(veri, "yf_sp500_gunluk.csv")
    if n is None or s is None:
        return None
    idx = n.index.intersection(s.index)
    n, s = n[idx], s[idx]
    ay_n, ay_s = n.resample("ME").last(), s.resample("ME").last()
    rel = 100 * ((ay_n / ay_n.shift(1)) / (ay_s / ay_s.shift(1)) - 1)
    ileri1 = 100 * (ay_n.shift(-1) / ay_n - 1)
    min3 = pd.Series([np.nan if len(ay_n[ay_n.index > t]) < 3 else 100 * (ay_n[ay_n.index > t].iloc[:3].min() / float(v) - 1) for t, v in ay_n.items()], index=ay_n.index)
    df = pd.DataFrame({"rel": rel, "ileri1": ileri1, "min3": min3}).dropna()
    df = df[df.index >= "1986-01-01"]
    m = df["rel"] <= AYRISMA_ESIK
    yari = df.index[len(df) // 2]
    parcalar = []
    for h in (df.index < yari, df.index >= yari):
        k, tum = df[m & h], df[h]
        parcalar.append({"n": int(len(k)), "sonraki_ay": None if len(k) < 3 else round(float(k["ileri1"].mean()), 2), "taban_ay": round(float(tum["ileri1"].mean()), 2), "dusus10_3ay": None if len(k) < 3 else round(float((k["min3"] <= -10).mean()), 2), "taban_dusus10": round(float((tum["min3"] <= -10).mean()), 2)})
    son_rel = rel.dropna()
    return {"esik": AYRISMA_ESIK, "simdi": round(float(son_rel.iloc[-1]), 2), "simdi_ay": son_rel.index[-1].strftime("%Y-%m"), "acik": bool(son_rel.iloc[-1] <= AYRISMA_ESIK), "n": int(m.sum()), "bagimsiz": int(m.sum() // 3),
            "sonraki_ay": round(float(df.loc[m, "ileri1"].mean()), 2), "taban_ay": round(float(df["ileri1"].mean()), 2), "pozitif_oran": round(float((df.loc[m, "ileri1"] > 0).mean()), 2),
            "dusus10_3ay": round(float((df.loc[m, "min3"] <= -10).mean()), 2), "taban_dusus10": round(float((df["min3"] <= -10).mean()), 2), "yarilar": parcalar,
            "olaylar": [{"ay": t.strftime("%Y-%m"), "rel": round(float(r["rel"]), 1), "sonraki_ay": round(float(r["ileri1"]), 1)} for t, r in df[m].iterrows()][-8:],
            "durum": "aday" if min(p["n"] for p in parcalar) < 20 else "tutarli"}


def dersler(varlik, fiyat, karne, ortam, ton):
    cikti = []
    if fiyat is None:
        return cikti
    k1 = karne.get("1")
    if k1:
        if k1["aralikta"] == k1["n"] and k1["yon_dogru"] < k1["n"]:
            cikti.append("aralik_dogru_yon_yanlis")
        if k1["aralikta"] < k1["n"]:
            cikti.append("aralik_disi")
    if fiyat["zirveden"] <= -8 and ortam and sum(1 for v in ortam["bayraklar"].values() if v) <= 1:
        cikti.append("sakin_ortamda_dusus")
    if fiyat["zirveden"] <= -8 and ortam and ortam.get("ma200") is not None and ortam["ma200"] > 0:
        cikti.append("ma200_ustunde_basladi")
    if ton and any(h["ton"] <= -0.15 for h in ton):
        cikti.append("haber_tonu_olumsuz")
    if fiyat["zirveden"] > -5:
        cikti.append("sakin_donem")
    return cikti


def calistir(veri, haber_dizini, kutuphane):
    veri, haber_dizini, kutuphane = Path(veri), Path(haber_dizini), Path(kutuphane)
    yol = kutuphane / "bulgular" / "tahmin_gunluk.json"
    c = json.loads(yol.read_text(encoding="utf-8")) if yol.exists() else {}
    p = haber_oku(haber_dizini)
    cikti = {"uretim": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "gun": GUN, "varliklar": {}, "ayrisma": None}
    for a in VARLIKLAR:
        s = ay_ici.gunluk_seri(veri, a)
        if s is None or len(s) < 300:
            continue
        bas = s.index[-1] - pd.Timedelta(days=GUN)
        fiyat = fiyat_ozeti(s, bas)
        if fiyat is None:
            continue
        for g in fiyat["kotu_gunler"]:
            g["haberler"] = gunun_haberleri(p, pd.Timestamp(g["tarih"]), KONU[a])
        karne = tahmin_karnesi(c, a, bas)
        ortam = ortam_baslangic(veri, a, bas)
        ton = haftalik_ton(p, bas - pd.Timedelta(days=14), KONU[a])
        cikti["varliklar"][a] = {"fiyat": fiyat, "karne": karne, "ortam_baslangic": ortam, "haber_tonu": ton, "dersler": dersler(a, fiyat, karne, ortam, ton)}
    try:
        cikti["ayrisma"] = ayrisma(veri, None)
    except Exception:
        cikti["ayrisma"] = None
    hedef = kutuphane / "bulgular" / "geri_bakis.json"
    hedef.parent.mkdir(parents=True, exist_ok=True)
    hedef.write_text(json.dumps(cikti, ensure_ascii=False, indent=1), encoding="utf-8")
    return cikti
