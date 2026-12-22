import json
import re
import threading

import pandas as pd
from fastapi import APIRouter, Query, Request
from fastapi.responses import HTMLResponse

from backend.app import ayarlar
from backend.app.hatalar import ProjeHatasi
from backend.app.i18n import cevir
from src.analiz import donem_benzerligi
from src.rapor import donem_raporu

rota = APIRouter(prefix="/api/donem-benzerligi", tags=["dönem benzerliği"])
AY_DESENI = re.compile(r"^\d{4}-\d{2}$")


def bulgu_dizini():
    return ayarlar.KUTUPHANE_DIZINI / "bulgular"


def mevcut_aylar():
    return [d.stem.replace("donem_benzerligi_", "") for d in sorted(bulgu_dizini().glob("donem_benzerligi_*.json"))]


def bulgu_oku(ay):
    aylar = mevcut_aylar()
    if not aylar:
        raise ProjeHatasi("hata.bulgu_yok", 404)
    if ay is None:
        ay = aylar[-1]
    if not AY_DESENI.match(ay) or ay not in aylar:
        raise ProjeHatasi("hata.ay_yok", 404, ay=ay, aylar=", ".join(aylar))
    return json.loads((bulgu_dizini() / f"donem_benzerligi_{ay}.json").read_text(encoding="utf-8"))


ONBELLEK = {"anahtar": None, "veri": None}
ONBELLEK_KILIT = threading.Lock()
KAYNAK_DOSYALAR = ("altin.csv", "sp500.csv", "cpi.csv", "y10.csv", "wti.csv", "vix.csv", "kur.csv", "yf_nasdaq100.csv", "fred_nasdaq100.csv", "yf_btc.csv", "fred_btc.csv")


def veri_hazirla():
    anahtar = tuple((ayarlar.VERI_DIZINI / f).stat().st_mtime if (ayarlar.VERI_DIZINI / f).exists() else 0 for f in KAYNAK_DOSYALAR)
    with ONBELLEK_KILIT:
        if ONBELLEK["anahtar"] != anahtar:
            try:
                h = donem_benzerligi.veri_oku(ayarlar.VERI_DIZINI)
            except FileNotFoundError as e:
                raise ProjeHatasi("hata.veri_dosyasi_yok", 404, dosya=getattr(e, "filename", "data/ham"))
            ONBELLEK.update(anahtar=anahtar, veri=(h, donem_benzerligi.ozellik_uret(h)))
        return ONBELLEK["veri"]


@rota.get("/secenekler")
def secenekler(request: Request):
    dil = request.state.dil
    _, o = veri_hazirla()
    ilk = max(o.index.min() + donem_benzerligi.MIN_GECMIS_AY, donem_benzerligi.ILK_ANALOG_AYI)
    return {
        "ilk_ay": str(ilk), "son_ay": str(o.index.max()), "varsayilan_k": donem_benzerligi.ANALOG_SAYISI,
        "gruplar": [{"anahtar": g, "ad": cevir(f"grup.{g}", dil), "gostergeler": [{"anahtar": f, "ad": cevir(f"gosterge.{f}", dil)} for f in fl]} for g, fl in donem_benzerligi.GRUPLAR.items()],
        "senaryolar": {s: cevir(f"senaryo_adi.{s}", dil) for s in donem_benzerligi.SENARYOLAR},
        "gosterge_adlari": {f: cevir(f"gosterge.{f}", dil) for f in donem_benzerligi.OZELLIKLER + ["petrol_get12", "vix"]},
    }


@rota.get("/canli")
def canli(ay: str | None = Query(None, description="YYYY-MM; boşsa son ay"), gruplar: str | None = Query(None, description="virgülle: enflasyon,faiz,hisse_risk,altin,dolar"), k: int = Query(5, ge=3, le=10)):
    h, o = veri_hazirla()
    if ay is None:
        t = o.index.max()
    else:
        if not AY_DESENI.match(ay):
            raise ProjeHatasi("hata.ay_bicimi", 400, ay=ay)
        t = pd.Period(ay, "M")
    secim = [g for g in (gruplar or "").split(",") if g]
    bilinmeyen = [g for g in secim if g not in donem_benzerligi.GRUPLAR]
    if bilinmeyen:
        raise ProjeHatasi("hata.grup_yok", 400, grup=", ".join(bilinmeyen))
    ilk = max(o.index.min() + donem_benzerligi.MIN_GECMIS_AY, donem_benzerligi.ILK_ANALOG_AYI)
    if t < ilk or t > o.index.max():
        raise ProjeHatasi("hata.ay_aralik_disi", 400, ay=str(t), ilk=str(ilk), son=str(o.index.max()))
    sonuc = donem_benzerligi.canli_analiz(h, o, t, secim or None, k)
    if sonuc is None:
        raise ProjeHatasi("hata.ay_aralik_disi", 400, ay=str(t), ilk=str(ilk), son=str(o.index.max()))
    return sonuc


@rota.get("/aylar")
def aylar():
    return {"aylar": mevcut_aylar()}


@rota.get("")
def bulgu(ay: str | None = Query(None, description="YYYY-MM; boşsa son ay")):
    o = bulgu_oku(ay)
    o.pop("bugune_uzaklik_tum_gecmis", None)
    return o


@rota.get("/uzaklik-serisi")
def uzaklik_serisi(ay: str | None = None):
    o = bulgu_oku(ay)
    seri = o["bugune_uzaklik_tum_gecmis"]
    return {"bugun": o["bugun"], "aylar": list(seri.keys()), "uzaklik": list(seri.values()), "analoglar": [a["ay"] for a in o["analoglar"]]}


@rota.get("/rapor", response_class=HTMLResponse)
def rapor(ay: str | None = None):
    return donem_raporu.sayfa(bulgu_oku(ay), donem_raporu.CDN_ETIKETI)


@rota.post("/calistir")
def calistir():
    ozet, analog = donem_benzerligi.calistir(ayarlar.VERI_DIZINI, ayarlar.KUTUPHANE_DIZINI)
    ayarlar.RAPOR_DIZINI.mkdir(parents=True, exist_ok=True)
    html_yolu = ayarlar.RAPOR_DIZINI / f"donem_benzerligi_{ozet['bugun']}.html"
    html_yolu.write_text(donem_raporu.sayfa(ozet, donem_raporu.CDN_ETIKETI), encoding="utf-8")
    return {"bugun": ozet["bugun"], "analog_satir": int(len(analog)), "rapor": html_yolu.name}
