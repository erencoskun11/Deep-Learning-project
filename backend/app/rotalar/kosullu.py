import json

import pandas as pd
from fastapi import APIRouter, Query, Request

from backend.app import ayarlar
from backend.app.hatalar import ProjeHatasi
from backend.app.i18n import cevir
from src.analiz import kosullu_hareket

rota = APIRouter(prefix="/api/kosullu-hareket", tags=["koşullu hareket"])
VEKIL_ANAHTAR = {"S&P 500 aylık": "vekil.sp500_aylik", "altın aylık": "vekil.aylik", "sp500_aylik": "vekil.sp500_aylik", "aylik": "vekil.aylik"}


def vekil_adi(v, dil):
    return cevir(VEKIL_ANAHTAR.get(v.get("vekil"), "vekil.aylik"), dil) if v.get("vekil") else None


def oku():
    yol = ayarlar.KUTUPHANE_DIZINI / "bulgular" / "kosullu_hareket.json"
    if not yol.exists():
        raise ProjeHatasi("hata.kosullu_yok", 404)
    return json.loads(yol.read_text(encoding="utf-8"))


def yorum(dil, anahtar, esik, oz):
    varlik = cevir(f"varlik.{anahtar}", dil)
    if oz.get("olay_sayisi", 0) < kosullu_hareket.MIN_OLAY:
        return cevir("kosullu.yetersiz", dil, varlik=varlik, esik=esik, n=oz.get("olay_sayisi", 0))
    p, t = oz["ilk_hangisi"], oz.get("taban") or {}
    fark = (p["yukselis"] - t.get("yukselis", p["yukselis"])) * 100
    egilim = cevir("kosullu.egilim.toparlanma" if fark > 5 else ("kosullu.egilim.momentum" if fark < -5 else "kosullu.egilim.yok"), dil)
    return cevir("kosullu.yorum", dil, varlik=varlik, esik=esik, n=oz["olay_sayisi"], yuk=round(p["yukselis"] * 100), dus=round(p["dusus"] * 100), hic=round(p["hicbiri"] * 100), taban=round(t.get("yukselis", 0) * 100), egilim=egilim)


def notlar(dil, c):
    cikti = []
    for anahtar, v in kosullu_hareket.VARLIKLAR.items():
        varlik = cevir(f"varlik.{anahtar}", dil)
        if anahtar not in c["varliklar"]:
            cikti.append(cevir("kosullu.not.veri_yok", dil, varlik=varlik, dosya=v["gunluk"]))
        elif c["varliklar"][anahtar].get("vekil"):
            vekil = vekil_adi(c["varliklar"][anahtar], dil)
            cikti.append(cevir("kosullu.not.vekil", dil, varlik=varlik, vekil=vekil))
    return cikti


@rota.get("")
def ozet(request: Request, esik: int = Query(5), donem: str = Query("son_20_yil")):
    dil = request.state.dil
    c = oku()
    if esik not in c["esikler"]:
        raise ProjeHatasi("hata.esik_gecersiz", 400, esikler=", ".join(map(str, c["esikler"])))
    if donem not in ("son_20_yil", "tum_gecmis"):
        raise ProjeHatasi("hata.donem_gecersiz", 400)
    satirlar, yorumlar = [], []
    for anahtar, v in c["varliklar"].items():
        oz = v["esikler"][str(esik)][donem]
        satirlar.append({
            "varlik": anahtar, "ad": cevir(f"varlik.{anahtar}", dil), "frekans": v["frekans"],
            "vekil": vekil_adi(v, dil),
            "guncel": v["guncel"], "olay_sayisi": oz.get("olay_sayisi", 0), "ilk_hangisi": oz.get("ilk_hangisi"),
            "guven_araligi_yukselis": oz.get("guven_araligi_yukselis"), "taban": oz.get("taban"), "ufuklar": oz.get("ufuklar", {}), "zirveye_donus": oz.get("zirveye_donus"),
        })
        yorumlar.append(yorum(dil, anahtar, esik, oz))
    return {"uretim": c["uretim"], "esik": esik, "donem": donem, "varliklar": satirlar, "yorumlar": yorumlar, "notlar": notlar(dil, c)}


@rota.get("/tam")
def tam():
    return oku()


@rota.post("/calistir")
def calistir(request: Request):
    c = kosullu_hareket.calistir(ayarlar.VERI_DIZINI, ayarlar.KUTUPHANE_DIZINI)
    return {"uretim": c["uretim"], "varliklar": list(c["varliklar"]), "notlar": notlar(request.state.dil, c)}


@rota.get("/detay")
def detay(request: Request, varlik: str = Query("nasdaq100"), esik: int = Query(5), donem: str = Query("son_20_yil")):
    dil = request.state.dil
    c = oku()
    if varlik not in c["varliklar"]:
        raise ProjeHatasi("hata.varlik_yok", 404, varlik=varlik)
    if esik not in c["esikler"]:
        raise ProjeHatasi("hata.esik_gecersiz", 400, esikler=", ".join(map(str, c["esikler"])))
    if donem not in ("son_20_yil", "tum_gecmis"):
        raise ProjeHatasi("hata.donem_gecersiz", 400)
    v = c["varliklar"][varlik]
    oz = v["esikler"][str(esik)][donem]
    s, _, _ = kosullu_hareket.seri_oku(ayarlar.VERI_DIZINI, varlik)
    if s is None:
        raise ProjeHatasi("hata.varlik_yok", 404, varlik=varlik)
    if donem == "son_20_yil":
        s = s[s.index >= s.index.max() - pd.DateOffset(years=c["son_yil"])]
    if len(s) > 1500:
        s = s.iloc[:: int(len(s) / 1500) + 1]
    return {
        "varlik": varlik, "ad": cevir(f"varlik.{varlik}", dil), "frekans": v["frekans"], "esik": esik, "donem": donem, "min_olay": kosullu_hareket.MIN_OLAY,
        "vekil": vekil_adi(v, dil), "guncel": v["guncel"],
        "ozet": {k: x for k, x in oz.items() if k != "olaylar"}, "olaylar": oz.get("olaylar", []), "yorum": yorum(dil, varlik, esik, oz),
        "matris": {str(e): v["esikler"][str(e)][donem].get("zirveye_donus") for e in c["esikler"]},
        "seri": {"tarih": [t.strftime("%Y-%m-%d") for t in s.index], "deger": [round(float(x), 2) for x in s]},
    }


@rota.get("/petrol")
def petrol():
    from src.analiz import petrol_soku

    yol = ayarlar.KUTUPHANE_DIZINI / "bulgular" / "petrol_soku.json"
    if yol.exists():
        return json.loads(yol.read_text(encoding="utf-8"))
    return petrol_soku.calistir(ayarlar.VERI_DIZINI, ayarlar.KUTUPHANE_DIZINI)
