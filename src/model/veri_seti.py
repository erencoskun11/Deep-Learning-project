import numpy as np
import pandas as pd

from src.analiz import donem_benzerligi as db

UFUKLAR = (1, 3, 6, 12)
VARLIKLAR = {
    "nasdaq100": {"kaynak": "sp", "vekil": "sp500_aylik"},
    "sp500": {"kaynak": "sp", "vekil": None},
    "altin": {"kaynak": "altin", "vekil": None},
}
TEMEL_OZELLIKLER = ["enf", "enf_ivme", "y10", "y10_deg", "reel10", "sp_get12", "sp_dd", "sp_vol", "altin_get12", "altin_reel_sapma", "dolar_get12"]
EK_OZELLIKLER = ["sp_get1", "sp_get3", "altin_get1", "altin_get3", "y10_deg3", "dolar_get3"]
OZELLIKLER = TEMEL_OZELLIKLER + EK_OZELLIKLER


def hedef_adi(varlik, ufuk):
    return f"hedef_{varlik}_{ufuk}a"


def tablo(VERI):
    h = db.veri_oku(VERI)
    o = pd.DataFrame(index=h.index)
    o["enf"] = 100 * (h["cpi"] / h["cpi"].shift(12) - 1)
    o["enf_ivme"] = o["enf"] - o["enf"].shift(12)
    o["y10"] = h["y10"]
    o["y10_deg"] = h["y10"] - h["y10"].shift(12)
    o["reel10"] = o["y10"] - o["enf"]
    getiri = np.log(h["sp"]).diff()
    o["sp_get12"] = 100 * (h["sp"] / h["sp"].shift(12) - 1)
    o["sp_dd"] = 100 * (h["sp"] / h["sp"].cummax() - 1)
    o["sp_vol"] = getiri.rolling(12).std() * np.sqrt(12) * 100
    o["altin_get12"] = 100 * (h["altin"] / h["altin"].shift(12) - 1)
    reel_altin = np.log(h["altin"] / h["cpi"])
    o["altin_reel_sapma"] = 100 * (reel_altin - reel_altin.rolling(120, min_periods=60).mean())
    o["dolar_get12"] = 100 * (h["dolar"] / h["dolar"].shift(12) - 1)
    o["sp_get1"] = 100 * (h["sp"] / h["sp"].shift(1) - 1)
    o["sp_get3"] = 100 * (h["sp"] / h["sp"].shift(3) - 1)
    o["altin_get1"] = 100 * (h["altin"] / h["altin"].shift(1) - 1)
    o["altin_get3"] = 100 * (h["altin"] / h["altin"].shift(3) - 1)
    o["y10_deg3"] = h["y10"] - h["y10"].shift(3)
    o["dolar_get3"] = 100 * (h["dolar"] / h["dolar"].shift(3) - 1)
    for varlik, v in VARLIKLAR.items():
        fiyat = h[v["kaynak"]]
        o[f"fiyat_{varlik}"] = fiyat
        for u in UFUKLAR:
            o[hedef_adi(varlik, u)] = 100 * (fiyat.shift(-u) / fiyat - 1)
    o[OZELLIKLER] = o[OZELLIKLER].ffill(limit=2)
    o = o.loc[o.index >= db.BASLANGIC]
    tam = o[OZELLIKLER].notna().all(axis=1)
    return o.loc[tam]


def egitim_satirlari(o, varlik, ufuk, son_ay):
    hedef = hedef_adi(varlik, ufuk)
    secim = o.loc[(o.index <= son_ay - ufuk) & o[hedef].notna()]
    return secim[OZELLIKLER].to_numpy(), secim[hedef].to_numpy()
