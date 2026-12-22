import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from src.analiz.kosullu_hareket import wilson

VARLIKLAR = ("nasdaq100", "sp500", "altin", "btc")
PENCERELER = {"hafta": 7, "ay": 30}
ESIKLER = {"hafta": (10, 15, 20), "ay": (20, 30, 40)}
UFUKLAR = {"1h": 7, "1a": 30, "3a": 91, "6a": 182}
MIN_OLAY = 5


def petrol_serisi(veri):
    veri = Path(veri)
    parcalar = []
    for dosya, tarih, deger in (("wti_gunluk.csv", "Date", "Price"), ("yf_petrol_vadeli.csv", "tarih", "kapanis")):
        yol = veri / dosya
        if not yol.exists():
            continue
        df = pd.read_csv(yol, usecols=[tarih, deger])
        s = pd.Series(pd.to_numeric(df[deger], errors="coerce").to_numpy(), index=pd.to_datetime(df[tarih], errors="coerce")).dropna()
        s = s[(s > 1) & s.index.notna()]
        parcalar.append(s[~s.index.duplicated(keep="last")].sort_index())
    if not parcalar:
        return None
    ana = parcalar[0]
    for ek in parcalar[1:]:
        sonra = ek[ek.index > ana.index[-1]]
        if len(sonra) and ana.index[-1] in ek.index:
            ana = pd.concat([ana, sonra * (ana.iloc[-1] / ek.loc[ana.index[-1]])])
        elif len(sonra):
            ana = pd.concat([ana, sonra])
    return ana.sort_index()


def takvim(s):
    return s.resample("D").last().ffill()


def olaylar(petrol, pencere_gun, esik, yon):
    k = takvim(petrol)
    deg = 100 * (k / k.shift(pencere_gun) - 1)
    kosul = deg >= esik if yon == "artis" else deg <= -esik
    tarihler = []
    son = None
    for t in deg.index[kosul.fillna(False).to_numpy()]:
        if t not in petrol.index:
            continue
        if son is not None and (t - son).days < pencere_gun + 30:
            continue
        tarihler.append(t)
        son = t
    return [(t, float(deg.loc[t])) for t in tarihler]


def ileri_getiri(s, t, gun):
    k = s.loc[:t]
    if k.empty or (t - k.index[-1]).days > 5:
        return None
    hedef = t + pd.Timedelta(days=gun)
    if hedef > s.index[-1]:
        return None
    return float(100 * (s.loc[:hedef].iloc[-1] / k.iloc[-1] - 1))


def taban(s, gun, bas, bit):
    k = takvim(s)
    r = (100 * (k.shift(-gun) / k - 1)).loc[bas:bit].dropna().iloc[::7]
    if len(r) < 30:
        return None
    return {"ortalama": round(float(r.mean()), 2), "pozitif": round(float((r > 0).mean()), 3)}


def calistir(veri, kutuphane):
    from src.veri import varliklar

    petrol = petrol_serisi(veri)
    cikti = {"uretim": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "ufuklar": list(UFUKLAR), "pencereler": {k: list(v) for k, v in ESIKLER.items()}, "senaryolar": {}}
    if petrol is None:
        cikti["durum"] = "veri_yok"
    else:
        seriler = {}
        for a in VARLIKLAR:
            s, meta = varliklar.yukle(Path(veri), a)
            if s is not None and meta.get("frekans") == "gunluk":
                seriler[a] = s
        k = takvim(petrol)
        cikti["petrol"] = {"ilk": petrol.index[0].strftime("%Y-%m-%d"), "son_tarih": petrol.index[-1].strftime("%Y-%m-%d"), "son": round(float(petrol.iloc[-1]), 2),
                           "hafta": round(float(100 * (k.iloc[-1] / k.iloc[-1 - 7] - 1)), 2), "ay": round(float(100 * (k.iloc[-1] / k.iloc[-1 - 30] - 1)), 2)}
        for pencere, gun in PENCERELER.items():
            for esik in ESIKLER[pencere]:
                for yon in ("artis", "dusus"):
                    ol = olaylar(petrol, gun, esik, yon)
                    anahtar = f"{pencere}_{yon}_{esik}"
                    kayit = {"olay_sayisi": len(ol), "varliklar": {}, "olaylar": []}
                    for t, d in ol:
                        satir = {"tarih": t.strftime("%Y-%m-%d"), "petrol": round(d, 1)}
                        for a, s in seriler.items():
                            for u, ug in UFUKLAR.items():
                                r = ileri_getiri(s, t, ug)
                                if r is not None:
                                    satir[f"{a}_{u}"] = round(r, 2)
                        kayit["olaylar"].append(satir)
                    for a, s in seriler.items():
                        kayit["varliklar"][a] = {}
                        for u, ug in UFUKLAR.items():
                            v = np.array([x[f"{a}_{u}"] for x in kayit["olaylar"] if f"{a}_{u}" in x])
                            if len(v) == 0:
                                continue
                            tb = taban(s, ug, s.index[0], s.index[-1])
                            pos = int((v > 0).sum())
                            kayit["varliklar"][a][u] = {"n": int(len(v)), "ortalama": round(float(v.mean()), 2), "ortanca": round(float(np.median(v)), 2), "pozitif": round(pos / len(v), 3),
                                                        "guven": wilson(pos, len(v)), "en_kotu": round(float(v.min()), 2), "en_iyi": round(float(v.max()), 2), "taban": tb,
                                                        "yeterli": bool(len(v) >= MIN_OLAY)}
                    kayit["olaylar"] = kayit["olaylar"][-40:]
                    cikti["senaryolar"][anahtar] = kayit
        cikti["su_an"] = [f"{p}_{y}_{e}" for p, g in PENCERELER.items() for e in ESIKLER[p] for y in ("artis", "dusus")
                          if (y == "artis" and cikti["petrol"][p] >= e) or (y == "dusus" and cikti["petrol"][p] <= -e)]
        cikti["durum"] = "ok"
    yol = Path(kutuphane) / "bulgular" / "petrol_soku.json"
    yol.parent.mkdir(parents=True, exist_ok=True)
    yol.write_text(json.dumps(cikti, ensure_ascii=False, indent=1), encoding="utf-8")
    return cikti
