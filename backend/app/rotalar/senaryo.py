from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from backend.app import ayarlar
from backend.app.hatalar import ProjeHatasi
from backend.app.i18n import cevir
from src.analiz import senaryo

rota = APIRouter(prefix="/api/senaryo", tags=["senaryo"])
BIRIM = {"puan": "birim.puan", "%": "birim.yuzde", "ay": "birim.ay"}


class SenaryoGirdisi(BaseModel):
    faiz_degisimi: float | str | None = Field(None, description="puan ya da duser/ayni/yukselir")
    enflasyon_degisimi: float | str | None = Field(None, description="puan ya da duser/ayni/yukselir")
    petrol_degisimi: float | str | None = Field(None, description="% ya da duser/ayni/yukselir")
    dolar_degisimi: float | str | None = Field(None, description="% ya da duser/ayni/yukselir")
    vix: float | str | None = Field(None, description="puan ya da sakin/normal/korku")
    reel_faiz: float | str | None = Field(None, description="% ya da negatif/dusuk/yuksek")
    likidite_degisimi: float | str | None = Field(None, description="% ya da azalir/ayni/artar")
    tolerans_carpani: float = Field(1.0, ge=0.25, le=4)


def alanlar(dil):
    return {k: {"ad": cevir(f"senaryo.{k}", dil), "aciklama": cevir(f"senaryo.{k}.aciklama", dil), "birim": cevir(BIRIM[g["birim"]], dil), "tolerans": g["tolerans"], "min": g["min"], "max": g["max"], "adim": g["adim"], "kategoriler": {ad: {"ad": cevir(f"kat.{k}.{ad}", dil), "aralik": list(a)} for ad, a in senaryo.KATEGORILER[k].items()}} for k, g in senaryo.GIRDILER.items()}


@rota.get("/girdiler")
def girdiler(request: Request):
    try:
        g = senaryo.guncel(ayarlar.KUTUPHANE_DIZINI, ayarlar.VERI_DIZINI)
        dagilim = senaryo.gecmis_dagilim(senaryo.tablo_hazirla(ayarlar.KUTUPHANE_DIZINI, ayarlar.VERI_DIZINI))
    except FileNotFoundError:
        raise ProjeHatasi("hata.kutuphane_yok", 404)
    a = alanlar(request.state.dil)
    for k in a:
        a[k]["gecmis"] = dagilim[k]
    return {"alanlar": a, "guncel": g}


@rota.post("")
def hesapla(request: Request, girdi: SenaryoGirdisi):
    dil = request.state.dil
    d = girdi.model_dump()
    carpan = d.pop("tolerans_carpani")
    if all(v is None for v in d.values()):
        raise ProjeHatasi("hata.senaryo_bos", 400)
    for k, v in d.items():
        if isinstance(v, str) and v not in senaryo.KATEGORILER.get(k, {}):
            raise ProjeHatasi("hata.kategori_yok", 400, alan=cevir(f"senaryo.{k}", dil), secenekler=", ".join(senaryo.KATEGORILER.get(k, {})))
    disari = senaryo.aralik_disi(d)
    if disari:
        k, alt, ust = disari[0]
        raise ProjeHatasi("hata.senaryo_aralik", 400, alan=cevir(f"senaryo.{k}", dil), min=alt, max=ust)
    try:
        sonuc = senaryo.hesapla(ayarlar.KUTUPHANE_DIZINI, ayarlar.VERI_DIZINI, d, carpan)
    except FileNotFoundError:
        raise ProjeHatasi("hata.kutuphane_yok", 404)
    adlar = alanlar(dil)
    for k, g in sonuc["girdiler"].items():
        g["ad"], g["birim"] = adlar[k]["ad"], adlar[k]["birim"]
        if "kategori" in g:
            g["kategori_ad"] = adlar[k]["kategoriler"][g["kategori"]]["ad"]
    return sonuc
