import json
from pathlib import Path

import numpy as np
import pandas as pd

from src.model import temel

SURUM = "haber-ayari-2"
KONULAR = {"nasdaq100": ("teknoloji_kazanc", "cip_ai"), "sp500": ("teknoloji_kazanc", "buyume_istihdam"), "altin": ("altin",), "btc": ("kripto",)}
MERKEZ_BANKASI = {"Fed", "ECB", "IMF", "OECD", "World Bank"}
KURUM_GUN = 120
KURUM_EN_UZAK_GUN = 1095
VEKIL_VARLIK = {"nasdaq100": ("nasdaq100", "sp500"), "sp500": ("sp500",), "altin": ("altin",), "btc": ("btc",)}
KURUM_YILLIK_HATA = 0.15
KURUM_TAVAN = 0.35
TEK_KURUM_CARPANI = 0.5
HABER_TAVAN = 0.15
HABER_OLCEK = 0.3
HABER_SON_GUN = 7
HABER_TABAN_GUN = 90
MIN_HABER = 20
FED_TAVAN = 0.10
FED_SON_GUN = 14
MIN_FED = 5
FAIZ_TAVAN = 0.15
LIK_TAVAN = 0.10
TOPLAM_TAVAN = 0.5
UFUK_SONUMU = {"1": 1.0, "3": 0.8, "6": 0.6, "12": 0.4}
KARNE_MIN = 20


def sigma(q):
    return max((q[-1] - q[0]) / 3.29, 1e-6)


def kurum_gorusu(hedefler, varlik, fiyat, bugun, gun, q):
    secim = []
    for h in hedefler:
        if h.get("varlik") not in VEKIL_VARLIK[varlik] or h.get("kurum") in MERKEZ_BANKASI or h.get("durum") != "bekliyor":
            continue
        t0, t1 = pd.Timestamp(h["tarih"]), pd.Timestamp(h["hedef_tarih"])
        if (bugun - t0).days > KURUM_GUN or t1 <= bugun or (t1 - bugun).days > KURUM_EN_UZAK_GUN:
            continue
        secim.append((t0, h))
    if not secim:
        return None
    son = {}
    for t0, h in sorted(secim, key=lambda x: x[0]):
        son[(h["kurum"], h["varlik"])] = h
    getiriler, liste = [], []
    for (k, hv), h in son.items():
        kalan = max((pd.Timestamp(h["hedef_tarih"]) - bugun).days, 30)
        taban = h.get("simdiki_fiyat") or (fiyat if hv == varlik else None)
        if not taban:
            continue
        r = 100 * (np.exp(np.log(h["hedef"] / taban) * min(1.0, gun / kalan)) - 1)
        getiriler.append(r)
        liste.append({"kurum": k, "varlik": hv, "hedef": h["hedef"], "hedef_tarih": h["hedef_tarih"], "ufuk_getiri": round(float(r), 2)})
    if not getiriler:
        return None
    g = np.array(getiriler)
    v = float(np.median(g))
    n = len(g)
    tau2 = (100 * KURUM_YILLIK_HATA) ** 2 * gun / 365 / n + (float(np.std(g)) ** 2 if n > 1 else 0.0)
    s2 = sigma(q) ** 2
    w = min(KURUM_TAVAN, s2 / (s2 + tau2)) * (TEK_KURUM_CARPANI if n == 1 else 1.0)
    m = float(q[temel.KANTILLER.index(0.5)])
    return {"kurum_sayisi": n, "uzlasi": round(v, 2), "model_ortanca": round(m, 2), "agirlik": round(w, 3), "etki": round(w * (v - m), 2), "kurumlar": liste}


def haber_havasi(puanli, varlik, bugun, q, u):
    if puanli is None or puanli.empty:
        return None
    konu = KONULAR[varlik]
    m = puanli[puanli["konular"].fillna("").apply(lambda x: any(k in x.split(";") for k in konu))]
    m = m[(m["_t"] > bugun - pd.Timedelta(days=HABER_TABAN_GUN)) & (m["_t"] <= bugun + pd.Timedelta(days=1))]
    son = m[m["_t"] > bugun - pd.Timedelta(days=HABER_SON_GUN)]
    if len(son) < MIN_HABER or len(m) < 2 * MIN_HABER:
        return {"durum": "yetersiz", "son_haber": int(len(son))}
    fark = float(son["net"].mean() - m["net"].mean())
    z = float(np.clip(fark / HABER_OLCEK, -1, 1))
    etki = z * HABER_TAVAN * sigma(q) * UFUK_SONUMU[u]
    return {"durum": "ok", "son_haber": int(len(son)), "son_ton": round(float(son["net"].mean()), 3), "normal_ton": round(float(m["net"].mean()), 3), "sinyal": round(z, 2), "etki": round(etki, 2)}


def fed_tonu(puanli, bugun, q, u):
    from src.haber.kurum import faiz_durusu, kurum_bul

    if puanli is None or puanli.empty:
        return None
    son = puanli[(puanli["_t"] > bugun - pd.Timedelta(days=FED_SON_GUN)) & (puanli["_t"] <= bugun + pd.Timedelta(days=1))]
    g = s = 0
    for metin in (son["baslik"].fillna("") + ". " + son["ozet"].fillna("")):
        if "Fed" not in kurum_bul(metin):
            continue
        d = faiz_durusu(metin)
        g += d == "guvercin"
        s += d == "sahin"
    if g + s < MIN_FED:
        return {"durum": "yetersiz", "guvercin": int(g), "sahin": int(s)}
    ton = (g - s) / (g + s)
    return {"durum": "ok", "guvercin": int(g), "sahin": int(s), "ton": round(float(ton), 2), "etki": round(float(ton * FED_TAVAN * sigma(q) * UFUK_SONUMU[u]), 2)}


def faiz_likidite(beklenti, q, u):
    z = (beklenti or {}).get("z") or {}
    zf = (z.get("faiz") or {}).get(u)
    zl = z.get("likidite")
    if zf is None and zl is None:
        return None
    s = sigma(q)
    ef = (zf or 0.0) * FAIZ_TAVAN * s
    el = (zl or 0.0) * LIK_TAVAN * s
    return {"durum": "ok", "faiz_z": zf, "likidite_z": zl, "faiz_etki": round(float(ef), 2), "likidite_etki": round(float(el), 2), "etki": round(float(ef + el), 2)}


def karne_hesapla(sonuclar):
    rows = [r for r in sonuclar if r.get("durum") == "sonuclandi" and r.get("q50_saf") is not None and not pd.isna(r.get("q50_saf"))]
    if len(rows) < KARNE_MIN:
        return {"ornek": len(rows), "carpan": 1.0}
    hata_ayarli = float(np.mean([abs(r["q50"] - r["gercek"]) for r in rows]))
    hata_saf = float(np.mean([abs(r["q50_saf"] - r["gercek"]) for r in rows]))
    carpan = float(np.clip(hata_saf / max(hata_ayarli, 1e-6), 0.25, 1.0))
    return {"ornek": len(rows), "hata_ayarli": round(hata_ayarli, 3), "hata_saf": round(hata_saf, 3), "carpan": round(carpan, 3)}


def puanli_oku(haber_dizini):
    yol = Path(haber_dizini) / "basliklar_puanli.csv"
    if not yol.exists():
        return None
    p = pd.read_csv(yol, usecols=lambda c: c in {"tarih", "baslik", "ozet", "net", "konular"})
    p["net"] = pd.to_numeric(p["net"], errors="coerce").fillna(0)
    p["_t"] = pd.to_datetime(p["tarih"], errors="coerce")
    return p.dropna(subset=["_t"])


def uygula(tahminler, kutuphane, haber_dizini, bant_dagilimi, carpan=1.0):
    yol = Path(kutuphane) / "bulgular" / "kurum_gorusleri.json"
    hedefler = json.loads(yol.read_text(encoding="utf-8")).get("hedefler", []) if yol.exists() else []
    puanli = puanli_oku(haber_dizini)
    byol = Path(kutuphane) / "bulgular" / "beklenti.json"
    beklenti = json.loads(byol.read_text(encoding="utf-8")) if byol.exists() else None
    ozet = {"surum": SURUM, "carpan": carpan, "varliklar": {}}
    for a, v in tahminler.items():
        if a not in KONULAR:
            continue
        bugun = pd.Timestamp(v["son_tarih"])
        fiyat = float(v["son_fiyat"])
        for u, t in v["ufuklar"].items():
            q = np.array([t["kantiller"][str(k)] for k in temel.KANTILLER])
            kur = kurum_gorusu(hedefler, a, fiyat, bugun, t["gun"], q)
            denenen = ((t.get("sinyaller") or {}).get("sinyaller") or {})
            if any(r.get("aile") == "haber" for r in denenen.values()):
                hab = {"durum": "dogrulandi", "not": "sinyal_katmani"}
                fed = {"durum": "dogrulandi", "not": "sinyal_katmani"}
            else:
                hab = haber_havasi(puanli, a, bugun, q, u)
                fed = fed_tonu(puanli, bugun, q, u)
            fl = faiz_likidite(beklenti, q, u)
            ham = sum((x or {}).get("etki", 0.0) or 0.0 for x in (kur, hab, fed, fl) if x and x.get("durum", "ok") == "ok")
            tavan = TOPLAM_TAVAN * sigma(q)
            delta = float(np.clip(ham, -tavan, tavan)) * carpan
            yeni = q + delta
            p_once = t["yukselis_olasiligi"]
            saf = t.get("saf_model") or {"ortanca": float(q[temel.KANTILLER.index(0.5)]), "yukselis_olasiligi": p_once, "kantiller": dict(t["kantiller"])}
            dp = (1 - temel.cdf(yeni, 0.0)) - (1 - temel.cdf(q, 0.0))
            t["haber_ayari"] = {"kurum": kur, "haber": hab, "fed": fed, "faiz_likidite": fl, "toplam": round(delta, 2), "tavan": round(tavan, 2), "carpan": carpan,
                                "saf": {"ortanca": round(float(saf["ortanca"]), 2), "yukselis_olasiligi": saf["yukselis_olasiligi"], "kantiller": saf["kantiller"]}}
            if abs(delta) < 1e-9:
                continue
            t["yukselis_olasiligi"] = round(float(np.clip(p_once + dp, min(0.05, p_once), max(0.95, p_once))), 3)
            t["kantiller"] = {str(k): round(float(x), 2) for k, x in zip(temel.KANTILLER, yeni)}
            t["bantlar"] = temel.bant_olasiliklari(yeni)
            t["dagilim"] = bant_dagilimi(yeni, u)
            t["hedef_fiyat"] = {str(k): round(fiyat * (1 + x / 100), 2) for k, x in zip(temel.KANTILLER, yeni)}
            ozet["varliklar"].setdefault(a, {})[u] = t["haber_ayari"]["toplam"]
    return ozet
