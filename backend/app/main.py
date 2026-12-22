import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.app import ayarlar, hatalar
from backend.app.hatalar import ProjeHatasi
from backend.app.rotalar import (
    beklenti,
    donem,
    fiyat,
    gostergeler,
    haber,
    iddia,
    kosullu,
    ortam,
    piyasa,
    portfoy,
    risk_modeli,
    senaryo,
    siniflandirma,
    tahmin,
    veri,
    yapi,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

@asynccontextmanager
async def omur(_):
    veri.zamanlayiciyi_baslat()
    yield


uygulama = FastAPI(
    lifespan=omur,
    title="Makro Tahmin + Varlık Tahmini",
    description="BTC, altın ve Nasdaq-100 için makro etkenlere dayalı tahmin sistemi. Dil: Accept-Language veya ?dil=tr|en. Hatalar tek biçimde döner: {hata: {kod, mesaj, durum, istek_id, ayrinti}}.",
    version=ayarlar.SURUM,
    docs_url="/docs",
)
hatalar.kaydet(uygulama)

for r in (piyasa, veri, donem, fiyat, kosullu, senaryo, gostergeler, tahmin, haber, iddia, portfoy, beklenti, ortam, yapi, siniflandirma, risk_modeli):
    uygulama.include_router(r.rota)
uygulama.mount("/statik", StaticFiles(directory=str(ayarlar.STATIK_DIZINI)), name="statik")

SAYFALAR = {"gostergeler", "senaryo", "donem", "kosullu", "piyasa", "karsilastir", "tahmin", "haber", "iddialar", "strateji", "portfoy", "beklentiler", "ortam", "yapi", "siniflandirma", "risk_modeli"}
ESKI_SAYFALAR = {"fiyat": "piyasa"}


@uygulama.get("/saglik", tags=["sistem"])
def saglik():
    return {"durum": "ok", "surum": ayarlar.SURUM}


@uygulama.get("/", include_in_schema=False)
def ana_sayfa():
    return FileResponse(ayarlar.STATIK_DIZINI / "index.html")


@uygulama.get("/sayfa/{ad}", include_in_schema=False)
def sayfa(ad: str):
    ad = ESKI_SAYFALAR.get(ad, ad)
    if ad not in SAYFALAR:
        raise ProjeHatasi("hata.sayfa_yok", 404)
    return FileResponse(ayarlar.STATIK_DIZINI / "sayfa" / f"{ad}.html")
