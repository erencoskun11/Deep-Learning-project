import pandas as pd
from fastapi import APIRouter, Query

from backend.app import ayarlar
from backend.app.hatalar import ProjeHatasi

rota = APIRouter(prefix="/api/fiyat", tags=["fiyat"])

VARLIKLAR = {
    "sp500": ("sp500.csv", "Date", "SP500"),
    "altin": ("altin.csv", "Date", "Price"),
    "y10": ("y10.csv", "Date", "Rate"),
    "vix": ("vix.csv", "DATE", "CLOSE"),
    "petrol": ("wti.csv", "Date", "Price"),
}
ARALIKLAR = {"1a": 1, "3a": 3, "6a": 6, "1y": 12, "5y": 60, "10y": 120, "20y": 240, "tumu": None}


@rota.get("/varliklar")
def varliklar():
    return {"varliklar": list(VARLIKLAR), "araliklar": list(ARALIKLAR)}


@rota.get("")
def fiyat(varlik: str = Query("sp500"), aralik: str = Query("5y")):
    if varlik not in VARLIKLAR:
        raise ProjeHatasi("hata.varlik_yok", 404, varlik=varlik)
    if aralik not in ARALIKLAR:
        raise ProjeHatasi("hata.aralik_gecersiz", 400, aralik=aralik)
    dosya, tarih, deger = VARLIKLAR[varlik]
    yol = ayarlar.VERI_DIZINI / dosya
    if not yol.exists():
        raise ProjeHatasi("hata.veri_dosyasi_yok", 404, dosya=dosya)
    df = pd.read_csv(yol)[[tarih, deger]].dropna()
    df[tarih] = pd.to_datetime(df[tarih])
    df = df.sort_values(tarih)
    ay = ARALIKLAR[aralik]
    if ay is not None:
        df = df[df[tarih] >= df[tarih].max() - pd.DateOffset(months=ay)]
    return {"varlik": varlik, "aralik": aralik, "tarih": df[tarih].dt.strftime("%Y-%m-%d").tolist(), "deger": [round(float(v), 4) for v in df[deger]]}
