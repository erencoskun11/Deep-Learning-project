import json

from fastapi import APIRouter
from pydantic import BaseModel, Field

from backend.app import ayarlar
from backend.app.hatalar import ProjeHatasi
from src.analiz import sanal_portfoy as sp
from src.veri import varliklar

rota = APIRouter(prefix="/api/portfoy", tags=["portfoy"])


class IslemGirdisi(BaseModel):
    varlik: str
    yon: str
    tutar: float | None = Field(None, gt=0, le=1e12)
    hepsi: bool = False
    fiyat: float | None = Field(None, gt=0, le=1e12)
    not_metni: str = Field("", max_length=200, alias="not")


class SifirlaGirdisi(BaseModel):
    nakit: float = Field(sp.BASLANGIC_NAKIT, gt=0, le=1e12)


def seriler():
    cikti = {}
    for a in sp.VARLIKLAR:
        s, _ = varliklar.yukle(ayarlar.VERI_DIZINI, a)
        if s is not None:
            cikti[a] = s
    return cikti


def tahmin_oku():
    yol = ayarlar.KUTUPHANE_DIZINI / "bulgular" / "tahmin_gunluk.json"
    return json.loads(yol.read_text(encoding="utf-8")) if yol.exists() else None


def hata_cevir(h: sp.PortfoyHatasi):
    durum = 404 if h.kod == "hata.varlik_yok" else 400
    return ProjeHatasi(h.kod, durum, **h.parametreler)


def ozet(durum, s):
    f = sp.son_fiyatlar(s)
    return {"varliklar": list(sp.VARLIKLAR), "maliyet": sp.MALIYET, "fiyatlar": {a: {"fiyat": v[0], "tarih": v[1]} for a, v in f.items()}, "deger": sp.degerle(durum, f),
            "islemler": list(reversed(sp.islemleri_degerle(durum, f))), "egri": sp.egri(durum, s), "olusturma": durum["olusturma"]}


@rota.get("")
def goster():
    return ozet(sp.yukle(ayarlar.KUTUPHANE_DIZINI), seriler())


@rota.post("/islem", status_code=201)
def islem(g: IslemGirdisi):
    s = seriler()
    f = sp.son_fiyatlar(s)
    if g.varlik not in f:
        raise ProjeHatasi("hata.varlik_yok", 404, varlik=g.varlik)
    fiyat, tarih = f[g.varlik]
    if g.fiyat:
        fiyat = g.fiyat
    with sp.kilit:
        durum = sp.yukle(ayarlar.KUTUPHANE_DIZINI)
        try:
            sp.islem_ekle(durum, g.varlik, g.yon, g.tutar, g.hepsi, fiyat, tarih, g.not_metni, sp.sistem_ozeti(tahmin_oku(), g.varlik))
        except sp.PortfoyHatasi as h:
            raise hata_cevir(h)
        sp.kaydet(ayarlar.KUTUPHANE_DIZINI, durum)
    return ozet(durum, s)


@rota.post("/sifirla")
def sifirla(g: SifirlaGirdisi):
    with sp.kilit:
        durum = sp.bos_durum(g.nakit)
        sp.kaydet(ayarlar.KUTUPHANE_DIZINI, durum)
    return ozet(durum, seriler())
