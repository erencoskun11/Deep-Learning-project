import json
from datetime import date

from fastapi import APIRouter, Body

from backend.app import ayarlar
from backend.app.hatalar import ProjeHatasi
from src.analiz import iddialar

rota = APIRouter(prefix="/api/iddialar", tags=["iddialar"])


def oku():
    yol = ayarlar.KUTUPHANE_DIZINI / "bulgular" / "iddialar.json"
    if yol.exists():
        return json.loads(yol.read_text(encoding="utf-8"))
    return iddialar.calistir(ayarlar.VERI_DIZINI, ayarlar.KUTUPHANE_DIZINI)


@rota.get("")
def liste():
    c = oku()
    c["tipler"] = list(iddialar.KOSUL_TIPLERI)
    c["gostergeler"] = list(iddialar.GOSTERGELER)
    c["olaylar"] = list(iddialar.OLAYLAR)
    c["varliklar"] = list(iddialar.VARLIK_ADI)
    return c


@rota.post("")
def ekle(iddia: dict = Body(...)):
    iddia = {k: v for k, v in iddia.items() if k in ("id", "baslik", "varlik", "kosul", "sonuc", "iddia_olasiligi", "kullanici_agirligi", "kaynak", "durum", "uzman_gorusu")}
    iddia.setdefault("durum", "aktif")
    iddia.setdefault("kullanici_agirligi", 0.5)
    iddia.setdefault("kaynak", "kullanıcı")
    iddia["olusturma_tarihi"] = date.today().isoformat()
    hatalar = iddialar.dogrula(iddia)
    if hatalar:
        raise ProjeHatasi("hata.iddia_gecersiz", 400, alanlar=", ".join(hatalar))
    iddialar.kaydet(ayarlar.KUTUPHANE_DIZINI, iddia)
    return iddialar.calistir(ayarlar.VERI_DIZINI, ayarlar.KUTUPHANE_DIZINI)


@rota.post("/{kimlik}/durum")
def durum(kimlik: str, durum: str = Body(..., embed=True)):
    if durum not in ("aktif", "kapali"):
        raise ProjeHatasi("hata.iddia_gecersiz", 400, alanlar="durum")
    for i in iddialar.yukle(ayarlar.KUTUPHANE_DIZINI):
        if i["id"] == kimlik:
            i["durum"] = durum
            iddialar.kaydet(ayarlar.KUTUPHANE_DIZINI, i)
            return iddialar.calistir(ayarlar.VERI_DIZINI, ayarlar.KUTUPHANE_DIZINI)
    raise ProjeHatasi("hata.iddia_yok", 404, kimlik=kimlik)
