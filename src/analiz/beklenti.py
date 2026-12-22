import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ADIM = 0.25
VARLIKLAR = ("nasdaq100", "sp500", "altin", "btc")
HEDEF_VEKIL = {"nasdaq100": "sp500", "sp500": "sp500", "altin": "altin", "btc": "btc"}
UFUKLAR = (1, 3, 6, 12)
LIK_OLCEK = 3.0
MIN_HEDEF = 2


def dosya_yolu(kutuphane):
    return Path(kutuphane) / "beklentiler" / "kurum_beklentileri.json"


def oku(kutuphane):
    yol = dosya_yolu(kutuphane)
    if not yol.exists():
        return None
    try:
        return json.loads(yol.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def orta(aralik):
    return (float(aralik[0]) + float(aralik[1])) / 2


def medyan(liste):
    x = [v for v in liste if v is not None]
    return float(np.median(x)) if x else None


def ay_farki(bugun, hedef):
    bugun, hedef = pd.Timestamp(bugun), pd.Timestamp(hedef)
    return max((hedef - bugun).days / 30.4375, 0.0)


def fed_beklentisi(k, bugun):
    fed = k["fed"]
    simdi = orta(fed["mevcut_aralik"])
    nokta = (fed.get("nokta_grafigi") or {}).get("medyan") or {}
    s26, s27 = [], []
    nokta_adim = {}
    if nokta.get("2026") is not None:
        nokta_adim["2026"] = round((float(nokta["2026"]) - simdi) / ADIM)
        s26.append(nokta_adim["2026"])
        if nokta.get("2027") is not None:
            nokta_adim["2027"] = round((float(nokta["2027"]) - float(nokta["2026"])) / ADIM)
            s27.append(nokta_adim["2027"])
    satirlar = []
    for x in fed.get("kurumlar", []):
        satirlar.append({"kurum": x["kurum"], "tarih": x["tarih"], "adim_2026": x.get("adim_2026_kalan"), "adim_2027": x.get("adim_2027"), "not": x.get("not", ""), "kaynak": x.get("kaynak"), "guven": x.get("guven")})
        if x.get("adim_2026_kalan") is not None:
            s26.append(x["adim_2026_kalan"])
        if x.get("adim_2027") is not None:
            s27.append(x["adim_2027"])
    a26, a27 = medyan(s26) or 0.0, medyan(s27) or 0.0
    seviye26 = simdi + ADIM * a26
    seviye27 = seviye26 + ADIM * a27
    return {
        "simdi": simdi, "mevcut_aralik": fed["mevcut_aralik"], "karar_tarihi": fed.get("karar_tarihi"), "karar": fed.get("karar"), "karar_kaynak": fed.get("kaynak"),
        "nokta_grafigi": {"tarih": (fed.get("nokta_grafigi") or {}).get("tarih"), "medyan": nokta, "adim": nokta_adim, "kaynak": (fed.get("nokta_grafigi") or {}).get("kaynak")},
        "kurumlar": satirlar,
        "bizim": {"adim_2026": a26, "adim_2027": a27, "seviye_2026": round(seviye26, 3), "seviye_2027": round(seviye27, 3), "n_2026": len(s26), "n_2027": len(s27),
                  "en_az_2027": min(s27) if s27 else None, "en_cok_2027": max(s27) if s27 else None, "ay_2026": round(ay_farki(bugun, "2026-12-31"), 1), "ay_2027": round(ay_farki(bugun, "2027-12-31"), 1)},
    }


def yol_adimi(f, ay):
    b = f["bizim"]
    a26, a27 = b["adim_2026"], b["adim_2027"]
    m26, m27 = max(b["ay_2026"], 0.0), max(b["ay_2027"], 0.0)
    if ay <= m26:
        return a26 * (ay / m26) if m26 > 0 else a26
    if m27 <= m26:
        return a26 + a27
    w = min(1.0, (ay - m26) / (m27 - m26))
    return a26 + a27 * w


def faiz_z(f, ay):
    return float(np.clip(-yol_adimi(f, ay) / 2.0, -1.0, 1.0))


def piyasa_gostergesi(veri, simdi):
    yol = Path(veri) / "yf_faiz_3ay.csv"
    if not yol.exists():
        return None
    d = pd.read_csv(yol, usecols=["tarih", "kapanis"])
    s = pd.to_numeric(d["kapanis"], errors="coerce").dropna()
    if s.empty:
        return None
    t = pd.to_datetime(d["tarih"], errors="coerce").dropna()
    son = float(s.iloc[-1])
    return {"bono_3ay": round(son, 2), "tarih": t.iloc[-1].strftime("%Y-%m-%d"), "fark": round(son - simdi, 2), "not": "3 aylık ABD bono faizi; Fed aralığının ortasından fark."}


def m2_dosyadan(veri):
    yol = Path(veri) / "fred_m2.csv"
    if not yol.exists():
        return None
    try:
        d = pd.read_csv(yol)
        s = pd.Series(pd.to_numeric(d.iloc[:, -1], errors="coerce").to_numpy(), index=pd.to_datetime(d.iloc[:, 0], errors="coerce")).dropna()
        s = s[s.index.notna()].sort_index()
    except (OSError, ValueError, IndexError):
        return None
    if len(s) < 15:
        return None
    return {"seri": "ABD M2", "deger_milyar": round(float(s.iloc[-1]), 1), "ay": s.index[-1].strftime("%Y-%m"), "yillik_yuzde": round(100 * (float(s.iloc[-1]) / float(s.iloc[-13]) - 1), 2),
            "uc_ay_yuzde": round(100 * (float(s.iloc[-1]) / float(s.iloc[-4]) - 1), 2), "kaynak": "fred_m2.csv"}


def likidite_z(m2, normal=6.5):
    if not m2 or m2.get("yillik_yuzde") is None:
        return None
    hiz = float(m2["yillik_yuzde"])
    if m2.get("uc_ay_yuzde") is not None:
        hiz = (hiz + 4 * float(m2["uc_ay_yuzde"])) / 2
    return float(np.clip((hiz - normal) / LIK_OLCEK, -1.0, 1.0))


def hedef_ozeti(k, varlik, fiyatlar, bugun):
    kaynak_varlik = HEDEF_VEKIL[varlik]
    fiyat = fiyatlar.get(kaynak_varlik)
    liste = [h for h in k.get("hedefler", []) if h["varlik"] == kaynak_varlik]
    cikti = {"vekil": kaynak_varlik if kaynak_varlik != varlik else None, "fiyat": fiyat, "hedefler": [], "yeterli": False}
    if fiyat is None or not liste:
        return cikti
    son = {}
    for h in sorted(liste, key=lambda x: x["tarih"]):
        son[h["kurum"]] = h
    yillik = []
    for h in son.values():
        ay = ay_farki(bugun, h["hedef_tarih"])
        if ay <= 0:
            continue
        uz = 100 * (float(h["hedef"]) / fiyat - 1)
        esdeger = 100 * ((float(h["hedef"]) / fiyat) ** (12 / max(ay, 3)) - 1)
        yillik.append(esdeger)
        cikti["hedefler"].append({"kurum": h["kurum"], "tarih": h["tarih"], "hedef": float(h["hedef"]), "hedef_tarih": h["hedef_tarih"], "uzaklik": round(uz, 1), "ay": round(ay, 1), "yillik_esdeger": round(esdeger, 1), "baslik": h.get("baslik"), "kaynak": h.get("kaynak")})
    if len(yillik) >= MIN_HEDEF:
        cikti["yeterli"] = True
        cikti["medyan_uzaklik"] = round(float(np.median([h["uzaklik"] for h in cikti["hedefler"]])), 1)
        cikti["medyan_yillik"] = round(float(np.median(yillik)), 1)
    return cikti


def son_fiyatlar(veri):
    from src.analiz import ay_ici

    cikti = {}
    for a in VARLIKLAR:
        s = ay_ici.gunluk_seri(veri, a)
        if s is not None and len(s):
            cikti[a] = float(s.iloc[-1])
    return cikti


def hesapla(k, veri, bugun):
    f = fed_beklentisi(k, bugun)
    f["piyasa"] = piyasa_gostergesi(veri, f["simdi"])
    m2 = m2_dosyadan(veri) or k.get("para_arzi")
    zl = likidite_z(m2)
    fiyatlar = son_fiyatlar(veri)
    z = {"faiz": {str(u): round(faiz_z(f, u), 3) for u in UFUKLAR}, "likidite": None if zl is None else round(zl, 3)}
    adimlar = {str(u): round(yol_adimi(f, u), 2) for u in UFUKLAR}
    varliklar = {a: hedef_ozeti(k, a, fiyatlar, bugun) for a in VARLIKLAR}
    return {"uretim": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "derleme_tarihi": k.get("derleme_tarihi"), "bugun": pd.Timestamp(bugun).strftime("%Y-%m-%d"), "fed": f,
            "para_arzi": {**(m2 or {}), "z": z["likidite"], "normal_yillik_yuzde": (k.get("para_arzi") or {}).get("normal_yillik_yuzde", 6.5)}, "z": z, "yol_adimi": adimlar, "varliklar": varliklar, "yetersiz": k.get("yetersiz_varliklar", {})}


def calistir(veri, kutuphane, bugun=None):
    veri, kutuphane = Path(veri), Path(kutuphane)
    k = oku(kutuphane)
    if k is None:
        return None
    if bugun is None:
        bugun = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    cikti = hesapla(k, veri, bugun)
    yol = kutuphane / "bulgular" / "beklenti.json"
    yol.parent.mkdir(parents=True, exist_ok=True)
    yol.write_text(json.dumps(cikti, ensure_ascii=False, indent=1), encoding="utf-8")
    return cikti
