import json

from fastapi import APIRouter

from backend.app import ayarlar
from src.model import siniflandirici

rota = APIRouter(prefix="/api/siniflandirma", tags=["siniflandirma"])


def sonuc_yolu():
    return ayarlar.KUTUPHANE_DIZINI / "bulgular" / siniflandirici.SONUC_DOSYASI


@rota.get("")
def goster():
    yol = sonuc_yolu()
    if yol.exists():
        c = json.loads(yol.read_text(encoding="utf-8"))
        c["egitim_durumu"] = dict(siniflandirici.DURUM)
        return c
    return {"veri_yok": True, "egitim_durumu": dict(siniflandirici.DURUM)}


@rota.get("/durum")
def durum():
    return dict(siniflandirici.DURUM)


@rota.post("/egit")
def egit(hizli: bool = False):
    if siniflandirici.keras_yukle() is None:
        return {"basladi": False, "neden": "keras_yok"}
    return {"basladi": siniflandirici.arka_planda(ayarlar.VERI_DIZINI, ayarlar.KUTUPHANE_DIZINI, hizli=hizli)}
