import json

from fastapi import APIRouter, Query, Request

from backend.app import ayarlar
from backend.app.hatalar import ProjeHatasi
from backend.app.i18n import cevir
from src.analiz import ortam_riski

rota = APIRouter(prefix="/api/ortam", tags=["ortam"])


def oku():
    yol = ayarlar.KUTUPHANE_DIZINI / "bulgular" / "ortam_riski.json"
    if yol.exists():
        return json.loads(yol.read_text(encoding="utf-8"))
    return ortam_riski.calistir(ayarlar.VERI_DIZINI, ayarlar.KUTUPHANE_DIZINI)


def kart_ozeti(c, varlik):
    v = (c.get("varliklar") or {}).get(varlik)
    if not v:
        return None
    h = v["hedefler"]
    return {"tarih": v["simdi"]["tarih"], "bayrak_sayisi": v["simdi"]["bayrak_sayisi"], "bayraklar": v["simdi"]["bayraklar"],
            **{k: {"kullanilan": h[k]["simdi"]["kullanilan"], "taban": h[k]["simdi"]["taban"], "secim": h[k]["secim"], "hukum": ((h[k]["test"].get("bayrak") or {}).get("hukum"))} for k in h}}


@rota.get("")
def goster(request: Request, varlik: str = Query("sp500")):
    c = oku()
    if varlik not in c["varliklar"]:
        raise ProjeHatasi("hata.varlik_yok", 404, varlik=varlik)
    return {"uretim": c["uretim"], "bayraklar": c["bayraklar"], "pencere_yil": c["pencere_yil"], "cape_son": c.get("cape_son"), "varliklar": list(c["varliklar"]), "varlik": varlik,
            "ad": cevir(f"varlik.{varlik}", request.state.dil), **c["varliklar"][varlik]}
