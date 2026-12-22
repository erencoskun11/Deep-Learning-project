import logging
import uuid

from fastapi import FastAPI, Request
from fastapi.exceptions import HTTPException, RequestValidationError
from fastapi.responses import JSONResponse

from backend.app import i18n

gunluk = logging.getLogger("proje")


class ProjeHatasi(Exception):
    def __init__(self, kod: str, durum: int = 400, **parametreler):
        self.kod = kod
        self.durum = durum
        self.parametreler = parametreler
        super().__init__(kod)


def istek_dili(request: Request) -> str:
    return i18n.dil_sec(request.headers.get("accept-language"), request.query_params.get("dil"))


def hata_govdesi(kod: str, mesaj: str, durum: int, istek_id: str, ayrinti=None):
    return {"hata": {"kod": kod, "mesaj": mesaj, "durum": durum, "istek_id": istek_id, "ayrinti": ayrinti}}


def kaydet(app: FastAPI):
    @app.middleware("http")
    async def istek_kimligi(request: Request, call_next):
        request.state.istek_id = request.headers.get("x-istek-id") or uuid.uuid4().hex[:12]
        request.state.dil = istek_dili(request)
        yanit = await call_next(request)
        yanit.headers["X-Istek-Id"] = request.state.istek_id
        yanit.headers["Content-Language"] = request.state.dil
        return yanit

    @app.exception_handler(ProjeHatasi)
    async def proje_hatasi(request: Request, h: ProjeHatasi):
        dil = getattr(request.state, "dil", i18n.VARSAYILAN_DIL)
        istek_id = getattr(request.state, "istek_id", "-")
        mesaj = i18n.cevir(h.kod, dil, **h.parametreler)
        gunluk.warning("hata kod=%s durum=%s istek=%s yol=%s", h.kod, h.durum, istek_id, request.url.path)
        return JSONResponse(status_code=h.durum, content=hata_govdesi(h.kod, mesaj, h.durum, istek_id, h.parametreler or None))

    @app.exception_handler(HTTPException)
    async def http_hatasi(request: Request, h: HTTPException):
        dil = getattr(request.state, "dil", i18n.VARSAYILAN_DIL)
        istek_id = getattr(request.state, "istek_id", "-")
        kod = "hata.sayfa_yok" if h.status_code == 404 else "hata.http"
        mesaj = i18n.cevir(kod, dil, mesaj=str(h.detail))
        return JSONResponse(status_code=h.status_code, content=hata_govdesi(kod, mesaj, h.status_code, istek_id))

    @app.exception_handler(RequestValidationError)
    async def dogrulama_hatasi(request: Request, h: RequestValidationError):
        dil = getattr(request.state, "dil", i18n.VARSAYILAN_DIL)
        istek_id = getattr(request.state, "istek_id", "-")
        alanlar = ", ".join(".".join(str(p) for p in e["loc"] if p != "body") for e in h.errors())
        mesaj = i18n.cevir("hata.dogrulama", dil, alanlar=alanlar)
        return JSONResponse(status_code=422, content=hata_govdesi("hata.dogrulama", mesaj, 422, istek_id, h.errors()))

    @app.exception_handler(Exception)
    async def genel_hata(request: Request, h: Exception):
        dil = getattr(request.state, "dil", i18n.VARSAYILAN_DIL)
        istek_id = getattr(request.state, "istek_id", "-")
        gunluk.exception("ic hata istek=%s yol=%s", istek_id, request.url.path)
        mesaj = i18n.cevir("hata.ic", dil, istek_id=istek_id)
        return JSONResponse(status_code=500, content=hata_govdesi("hata.ic", mesaj, 500, istek_id))
