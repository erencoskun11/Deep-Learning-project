import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

VARLIKLAR = ("nasdaq100", "sp500", "altin", "btc")
ESIKLER = (3, 5, 10)
UFUKLAR = {"1": 1, "3": 3}
SON_YIL = 20
VOL_GUN = 21
VOL_GECMIS_GUN = 2520
VOL_MIN_GUN = 750
DUSUS_KOSULU = -5.0
MIN_BAGIMSIZ = 20
FARK_ESIGI = 0.03


def wilson(k, n, z=1.96):
    if n == 0:
        return None, None
    p = k / n
    m = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    o = (p + z * z / (2 * n)) / (1 + z * z / n)
    return round(float(max(0.0, o - m)), 3), round(float(min(1.0, o + m)), 3)


def gunluk_seri(veri, anahtar):
    from src.veri import varliklar

    s, meta = varliklar.yukle(Path(veri), anahtar)
    if s is None or meta["frekans"] != "gunluk":
        return None
    return s[s > 0].sort_index()


def durum_serileri(s):
    getiri = np.log(s).diff()
    vol = getiri.rolling(VOL_GUN).std() * np.sqrt(252) * 100
    yuzdelik = vol.rolling(VOL_GECMIS_GUN, min_periods=VOL_MIN_GUN).rank(pct=True)
    gecmis_ay = 100 * (s / s.shift(VOL_GUN) - 1)
    return vol, yuzdelik, gecmis_ay


def aylik_pencereler(s, ay):
    sonlar = s.groupby(s.index.to_period("M")).tail(1)
    vol, yuzdelik, gecmis_ay = durum_serileri(s)
    satirlar = []
    donemler = list(sonlar.index)
    for i, t in enumerate(donemler[:-ay]):
        bit = donemler[i + ay]
        pencere = s[(s.index > t) & (s.index <= bit)]
        if len(pencere) < 5 * ay:
            continue
        p0 = float(sonlar.loc[t])
        satirlar.append({
            "tarih": t, "p0": p0,
            "en_dusuk": 100 * (float(pencere.min()) / p0 - 1),
            "en_yuksek": 100 * (float(pencere.max()) / p0 - 1),
            "sonda": 100 * (float(pencere.iloc[-1]) / p0 - 1),
            "vol_yuzdelik": float(yuzdelik.loc[t]) if pd.notna(yuzdelik.loc[t]) else np.nan,
            "gecmis_ay": float(gecmis_ay.loc[t]) if pd.notna(gecmis_ay.loc[t]) else np.nan,
        })
    return pd.DataFrame(satirlar).set_index("tarih") if satirlar else pd.DataFrame()


def oranlar(d, ay):
    n = len(d)
    nb = max(1, n // ay)
    cikti = {"ay_sayisi": n, "bagimsiz": nb}
    for x in ESIKLER:
        kd = int((d["en_dusuk"] <= -x).sum())
        ky = int((d["en_yuksek"] >= x).sum())
        cikti[f"dusus_{x}"] = {"kez": kd, "oran": round(kd / n, 3) if n else None, "guven": wilson(round(kd / ay), nb)}
        cikti[f"yukselis_{x}"] = {"kez": ky, "oran": round(ky / n, 3) if n else None, "guven": wilson(round(ky / ay), nb)}
    cikti["sonda_yukselis"] = round(float((d["sonda"] > 0).mean()), 3) if n else None
    return cikti


def kosul_maskeleri(d):
    return {
        "sakin": d["vol_yuzdelik"] < 1 / 3,
        "normal": (d["vol_yuzdelik"] >= 1 / 3) & (d["vol_yuzdelik"] <= 2 / 3),
        "oynak": d["vol_yuzdelik"] > 2 / 3,
        "son_ay_dusus": d["gecmis_ay"] <= DUSUS_KOSULU,
    }


def kosul_testi(d, ay):
    d = d.dropna(subset=["vol_yuzdelik", "gecmis_ay"])
    if len(d) < 60:
        return {}
    orta = d.index[len(d) // 2]
    cikti = {}
    for ad, m in kosul_maskeleri(d).items():
        k = d[m]
        if len(k) // ay < MIN_BAGIMSIZ:
            cikti[ad] = {"durum": "az", "ay_sayisi": int(len(k))}
            continue
        sonuc = {"durum": "ok", **oranlar(k, ay), "tutarli": {}}
        for x in ESIKLER:
            farklar = []
            for parca, tum in ((k[k.index < orta], d[d.index < orta]), (k[k.index >= orta], d[d.index >= orta])):
                if len(parca) < 5:
                    farklar.append(None)
                    continue
                farklar.append(float((parca["en_dusuk"] <= -x).mean() - (tum["en_dusuk"] <= -x).mean()))
            tutarli = all(f is not None and abs(f) >= FARK_ESIGI for f in farklar) and np.sign(farklar[0]) == np.sign(farklar[1])
            sonuc["tutarli"][f"dusus_{x}"] = {"yari_farklari": [None if f is None else round(f, 3) for f in farklar], "tutarli": bool(tutarli)}
        cikti[ad] = sonuc
    return cikti


def strateji(d):
    cikti = []
    for x in ESIKLER:
        doldu = d["en_dusuk"] <= -x
        giris = np.where(doldu, 1 - x / 100, 1 + d["sonda"] / 100)
        iyilesme = 100 * (1 - giris)
        cikti.append({
            "esik": x, "ay_sayisi": int(len(d)), "doldu_oran": round(float(doldu.mean()), 3),
            "ortalama_iyilesme": round(float(iyilesme.mean()), 2),
            "dolmayinca_kacan": round(float(d.loc[~doldu, "sonda"].mean()), 2) if (~doldu).any() else None,
            "lehte_oran": round(float((iyilesme > 0).mean()), 3),
        })
    return cikti


def simdiki_durum(s):
    vol, yuzdelik, gecmis_ay = durum_serileri(s)
    y = yuzdelik.dropna()
    if y.empty:
        return None
    yp = float(y.iloc[-1])
    rejim = "sakin" if yp < 1 / 3 else ("oynak" if yp > 2 / 3 else "normal")
    return {"tarih": s.index[-1].strftime("%Y-%m-%d"), "vol": round(float(vol.iloc[-1]), 1), "vol_yuzdelik": round(yp * 100), "rejim": rejim,
            "gecmis_ay": round(float(gecmis_ay.iloc[-1]), 2), "son_ay_dusus": bool(gecmis_ay.iloc[-1] <= DUSUS_KOSULU)}


def simdi_tahmini(taban, kosullar, durum):
    cikti = {f"yukselis_{x}": {**taban[f"yukselis_{x}"], "kaynak": "taban"} for x in ESIKLER}
    adaylar = []
    if durum is not None:
        adaylar = ["son_ay_dusus", durum["rejim"]] if durum["son_ay_dusus"] else [durum["rejim"]]
    for x in ESIKLER:
        secim = {**taban[f"dusus_{x}"], "kaynak": "taban"}
        for ad in adaylar:
            k = kosullar.get(ad) or {}
            if k.get("durum") == "ok" and k["tutarli"][f"dusus_{x}"]["tutarli"]:
                secim = {**k[f"dusus_{x}"], "kaynak": ad, "ay_sayisi": k["ay_sayisi"]}
                break
        cikti[f"dusus_{x}"] = secim
    return cikti


def varlik_analizi(s):
    cikti = {"veri_baslangic": s.index[0].strftime("%Y-%m-%d"), "veri_bitis": s.index[-1].strftime("%Y-%m-%d"), "simdi_durum": simdiki_durum(s), "ufuklar": {}}
    sinir = s.index[-1] - pd.DateOffset(years=SON_YIL)
    for u, ay in UFUKLAR.items():
        d = aylik_pencereler(s, ay)
        if d.empty:
            continue
        son = d[d.index >= sinir]
        taban = oranlar(son, ay)
        kosullar = kosul_testi(d, ay)
        cikti["ufuklar"][u] = {"son_20_yil": taban, "tum_gecmis": oranlar(d, ay), "kosullar": kosullar,
                               "simdi": simdi_tahmini(taban, kosullar, cikti["simdi_durum"]), "strateji": strateji(son)}
    return cikti


def calistir(veri, kutuphane):
    veri, kutuphane = Path(veri), Path(kutuphane)
    cikti = {"uretim": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "esikler": list(ESIKLER), "son_yil": SON_YIL, "varliklar": {}}
    for a in VARLIKLAR:
        s = gunluk_seri(veri, a)
        if s is None or len(s) < 500:
            continue
        cikti["varliklar"][a] = varlik_analizi(s)
    yol = kutuphane / "bulgular" / "ay_ici.json"
    yol.parent.mkdir(parents=True, exist_ok=True)
    yol.write_text(json.dumps(cikti, ensure_ascii=False, indent=1), encoding="utf-8")
    return cikti
