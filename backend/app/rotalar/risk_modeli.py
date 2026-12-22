import json

from fastapi import APIRouter

from backend.app import ayarlar
from src.model import risk_modeli, siniflandirici

rota = APIRouter(prefix="/api/risk-modeli", tags=["risk_modeli"])


def sonuc_yolu():
    return ayarlar.KUTUPHANE_DIZINI / "bulgular" / risk_modeli.SONUC_DOSYASI


@rota.get("")
def goster():
    yol = sonuc_yolu()
    if yol.exists():
        c = json.loads(yol.read_text(encoding="utf-8"))
        c["egitim_durumu"] = dict(risk_modeli.DURUM)
        return c
    return {"veri_yok": True, "egitim_durumu": dict(risk_modeli.DURUM)}


@rota.get("/durum")
def durum():
    return dict(risk_modeli.DURUM)


@rota.post("/egit")
def egit(hizli: bool = False):
    if siniflandirici.keras_yukle() is None:
        return {"basladi": False, "neden": "keras_yok"}
    return {"basladi": risk_modeli.arka_planda(ayarlar.VERI_DIZINI, ayarlar.KUTUPHANE_DIZINI, hizli=hizli)}
