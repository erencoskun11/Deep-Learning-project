from datetime import date

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, Field

from backend.app import ayarlar
from backend.app.hatalar import ProjeHatasi
from backend.app.i18n import cevir
from src.analiz import piyasa
from src.veri import varliklar

rota = APIRouter(prefix="/api/piyasa", tags=["piyasa"])


def hepsi():
    m = varliklar.mevcut(ayarlar.VERI_DIZINI)
    if not m:
        raise ProjeHatasi("hata.veri_dosyasi_yok", 404, dosya="data/ham")
    return m


def etiket(meta, dil):
    return {"ad": cevir(f"varlik.{meta['anahtar']}", dil), "vekil_ad": cevir(f"vekil.{meta['vekil']}", dil) if meta["vekil"] else None}


def aralik_kontrol(aralik):
    if aralik not in piyasa.ARALIKLAR:
        raise ProjeHatasi("hata.aralik_gecersiz", 400, aralik=aralik)


@rota.get("/ozet")
def ozet(request: Request):
    dil = request.state.dil
    return {"varliklar": [{**piyasa.ozet_satiri(s, m), **etiket(m, dil)} for s, m in hepsi().values()], "araliklar": list(piyasa.ARALIKLAR)}


@rota.get("/seri")
def seri(request: Request, varlik: str = Query("nasdaq100"), aralik: str = Query("1y")):
    aralik_kontrol(aralik)
    m = hepsi()
    if varlik not in m:
        raise ProjeHatasi("hata.varlik_yok", 404, varlik=varlik)
    s, meta = m[varlik]
    k = piyasa.kes(s, aralik)
    g = piyasa.seyrelt(k, 1500)
    fmt = piyasa.tarih_bicimi(meta)
    return {
        **meta, **etiket(meta, request.state.dil), "aralik": aralik, "son_tarih": s.index[-1].strftime(fmt), "veri_yasi_gun": piyasa.veri_yasi(s, meta),
        "tarih": [t.strftime(fmt) for t in g.index], "deger": [round(float(v), 4) for v in g],
        "istatistik": piyasa.istatistik(k, meta["tur"], fmt),
    }


@rota.get("/karsilastir")
def karsilastir(request: Request, varliklar_: str = Query("nasdaq100,altin", alias="varliklar"), aralik: str = Query("5y")):
    aralik_kontrol(aralik)
    m = hepsi()
    secim = [a for a in dict.fromkeys(varliklar_.split(",")) if a]
    eksik = [a for a in secim if a not in m]
    if eksik:
        raise ProjeHatasi("hata.varlik_yok", 404, varlik=", ".join(eksik))
    if not 2 <= len(secim) <= 6:
        raise ProjeHatasi("hata.karsilastir_sayi", 400)
    k = piyasa.karsilastir({a: m[a] for a in secim}, aralik)
    if k is None:
        raise ProjeHatasi("hata.ortak_veri_yok", 400)
    dil = request.state.dil
    k["adlar"] = {a: cevir(f"varlik.{a}", dil) for a in secim}
    k["vekiller"] = {a: cevir(f"vekil.{m[a][1]['vekil']}", dil) for a in secim if m[a][1]["vekil"]}
    return k


class YatirimGirdisi(BaseModel):
    varlik: str = "nasdaq100"
    tutar: float = Field(1000, gt=0, le=1e9)
    baslangic: str = Field("2016-01", pattern=r"^\d{4}-\d{2}$")
    aylik_ek: float = Field(0, ge=0, le=1e8)


@rota.post("/hesapla")
def hesapla(request: Request, g: YatirimGirdisi):
    dil = request.state.dil
    m = hepsi()
    yatirilabilir = {a: v for a, v in m.items() if v[1]["yatirilabilir"]}
    if g.varlik not in yatirilabilir:
        raise ProjeHatasi("hata.varlik_yok", 404, varlik=g.varlik)
    if g.baslangic > date.today().strftime("%Y-%m"):
        raise ProjeHatasi("hata.tarih_gelecekte", 400)
    s, meta = yatirilabilir[g.varlik]
    ana = piyasa.yatirim(s, g.tutar, g.baslangic, g.aylik_ek)
    if ana is None:
        raise ProjeHatasi("hata.tarih_veri_disi", 400, varlik=cevir(f"varlik.{g.varlik}", dil), ilk=s.index[0].strftime("%Y-%m"), son=s.index[-1].strftime("%Y-%m"))
    digerleri = []
    for a, (s2, m2) in yatirilabilir.items():
        r = piyasa.yatirim(s2, g.tutar, g.baslangic, g.aylik_ek, bitis=ana["bitis"])
        if r:
            digerleri.append({"varlik": a, "ad": cevir(f"varlik.{a}", dil), "deger": r["deger"], "getiri_yuzde": r["getiri_yuzde"], "yillik_getiri": r["yillik_getiri"], "en_dusuk_deger": r["en_dusuk_deger"], "tarih": r["tarih"], "seri_deger": r["seri_deger"]})
    digerleri.sort(key=lambda r: -r["deger"])
    return {**ana, "varlik": g.varlik, **etiket(meta, dil), "tutar": g.tutar, "aylik_ek": g.aylik_ek, "karsilastirma": digerleri, "ilk_tarih": s.index[0].strftime("%Y-%m")}
