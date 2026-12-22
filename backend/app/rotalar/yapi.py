import json

from fastapi import APIRouter

from backend.app import ayarlar
from src.analiz import piyasa_yapisi

rota = APIRouter(prefix="/api/yapi", tags=["yapi"])


@rota.get("")
def goster():
    yol = ayarlar.KUTUPHANE_DIZINI / "bulgular" / "piyasa_yapisi.json"
    if yol.exists():
        return json.loads(yol.read_text(encoding="utf-8"))
    return piyasa_yapisi.calistir(ayarlar.VERI_DIZINI, ayarlar.KUTUPHANE_DIZINI)
