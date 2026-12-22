import logging
import os
import threading
import time
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter

from backend.app import ayarlar
from backend.app.hatalar import ProjeHatasi
from src import veri_cek
from src.analiz import (
    ay_ici,
    beklenti,
    donem_benzerligi,
    geri_bakis,
    iddialar,
    kosullu_hareket,
    makro_zincir,
    ortam_riski,
    petrol_soku,
    piyasa_yapisi,
    strateji,
)
from src.haber import duygu, haber_iklimi, kurum, ton_gecmisi, topla
from src.model import gunluk as gunluk_model
from src.model import izleme, makro, risk_modeli, siniflandirici, temel
from src.rapor import donem_raporu
from src.veri import likidite, varliklar

rota = APIRouter(prefix="/api/veri", tags=["veri"])
gunluk = logging.getLogger("proje.veri")
ADIMLAR = ("indir", "haber", "donem", "kosullu", "model")
DURUM = {"calisiyor": False, "adim": None, "baslangic": None, "bitis": None, "hata": None, "indirme": [], "tetikleyen": None}
KILIT = threading.Lock()
ARALIK_SAAT = float(os.environ.get("GUNCELLEME_ARALIGI_SAAT", "24"))
KONTROL_SN = 900


def simdi():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def donem_adimi():
    ozet, _ = donem_benzerligi.calistir(ayarlar.VERI_DIZINI, ayarlar.KUTUPHANE_DIZINI)
    ayarlar.RAPOR_DIZINI.mkdir(parents=True, exist_ok=True)
    (ayarlar.RAPOR_DIZINI / f"donem_benzerligi_{ozet['bugun']}.html").write_text(donem_raporu.sayfa(ozet, donem_raporu.CDN_ETIKETI), encoding="utf-8")


def akis(indir):
    try:
        if indir:
            DURUM["adim"] = "indir"
            DURUM["indirme"] = []
            veri_cek.GERI_BILDIRIM = DURUM["indirme"].append
            try:
                veri_cek.calistir(ayarlar.VERI_DIZINI)
            finally:
                veri_cek.GERI_BILDIRIM = None
        if indir:
            DURUM["adim"] = "haber"
            try:
                DURUM["indirme"] += ton_gecmisi.topla(ayarlar.HABER_DIZINI)
            except Exception:
                gunluk.exception("haber tonu gecmisi hatasi")
            try:
                sonuc, _, _ = topla.topla(ayarlar.HABER_DIZINI)
                DURUM["indirme"] += sonuc
            except Exception:
                gunluk.exception("haber toplama hatasi")
        duygu.calistir(ayarlar.HABER_DIZINI, ayarlar.KUTUPHANE_DIZINI)
        try:
            kurum.calistir(ayarlar.HABER_DIZINI, ayarlar.VERI_DIZINI, ayarlar.KUTUPHANE_DIZINI)
        except Exception:
            gunluk.exception("kurum analizi hatasi")
        try:
            haber_iklimi.ozet(ayarlar.VERI_DIZINI, ayarlar.HABER_DIZINI, ayarlar.KUTUPHANE_DIZINI)
        except Exception:
            gunluk.exception("haber iklimi hatasi")
        DURUM["adim"] = "donem"
        donem_adimi()
        DURUM["adim"] = "kosullu"
        kosullu_hareket.calistir(ayarlar.VERI_DIZINI, ayarlar.KUTUPHANE_DIZINI)
        try:
            ay_ici.calistir(ayarlar.VERI_DIZINI, ayarlar.KUTUPHANE_DIZINI)
        except Exception:
            gunluk.exception("ay ici analizi hatasi")
        try:
            strateji.calistir(ayarlar.VERI_DIZINI, ayarlar.KUTUPHANE_DIZINI)
        except Exception:
            gunluk.exception("strateji testi hatasi")
        try:
            petrol_soku.calistir(ayarlar.VERI_DIZINI, ayarlar.KUTUPHANE_DIZINI)
        except Exception:
            gunluk.exception("petrol soku hatasi")
        try:
            iddialar.calistir(ayarlar.VERI_DIZINI, ayarlar.KUTUPHANE_DIZINI)
        except Exception:
            gunluk.exception("iddia testi hatasi")
        try:
            beklenti.calistir(ayarlar.VERI_DIZINI, ayarlar.KUTUPHANE_DIZINI)
        except Exception:
            gunluk.exception("beklenti hesabi hatasi")
        try:
            ortam_riski.calistir(ayarlar.VERI_DIZINI, ayarlar.KUTUPHANE_DIZINI)
        except Exception:
            gunluk.exception("ortam riski hatasi")
        try:
            piyasa_yapisi.calistir(ayarlar.VERI_DIZINI, ayarlar.KUTUPHANE_DIZINI)
        except Exception:
            gunluk.exception("piyasa yapisi hatasi")
        try:
            siniflandirici.canli_guncelle(ayarlar.VERI_DIZINI, ayarlar.KUTUPHANE_DIZINI)
        except Exception:
            gunluk.exception("grafik siniflandirma hatasi")
        try:
            risk_modeli.canli_guncelle(ayarlar.VERI_DIZINI, ayarlar.KUTUPHANE_DIZINI)
        except Exception:
            gunluk.exception("risk modeli hatasi")
        DURUM["adim"] = "model"
        gunluk_model.calistir(ayarlar.VERI_DIZINI, ayarlar.KUTUPHANE_DIZINI)
        try:
            makro.calistir(ayarlar.VERI_DIZINI, ayarlar.KUTUPHANE_DIZINI)
        except Exception:
            gunluk.exception("makro model hatasi")
        try:
            likidite.calistir(ayarlar.VERI_DIZINI, ayarlar.HABER_DIZINI, ayarlar.KUTUPHANE_DIZINI)
        except Exception:
            gunluk.exception("likidite hatasi")
        try:
            makro_zincir.calistir(ayarlar.VERI_DIZINI, ayarlar.KUTUPHANE_DIZINI)
        except Exception:
            gunluk.exception("makro zincir hatasi")
        temel.calistir(ayarlar.VERI_DIZINI, ayarlar.KUTUPHANE_DIZINI)
        try:
            geri_bakis.calistir(ayarlar.VERI_DIZINI, ayarlar.HABER_DIZINI, ayarlar.KUTUPHANE_DIZINI)
        except Exception:
            gunluk.exception("geri bakis hatasi")
        try:
            izleme.yaz(ayarlar.VERITABANI_URL, ayarlar.KUTUPHANE_DIZINI, ayarlar.HABER_DIZINI)
        except Exception:
            gunluk.exception("izleme veritabani hatasi")
        DURUM["hata"] = None
    except Exception as h:
        gunluk.exception("guncelleme hatasi")
        DURUM["hata"] = f"{DURUM['adim']}: {h}"
    finally:
        DURUM.update(calisiyor=False, adim=None, bitis=simdi())


def baslat(indir=True, tetikleyen="kullanici"):
    with KILIT:
        if DURUM["calisiyor"]:
            return False
        DURUM.update(calisiyor=True, adim="indir" if indir else "donem", baslangic=simdi(), bitis=None, hata=None, indirme=[], tetikleyen=tetikleyen)
    threading.Thread(target=akis, args=(indir,), daemon=True).start()
    return True


def son_guncelleme_zamani():
    s = veri_cek.son_guncelleme(ayarlar.VERI_DIZINI)
    if not s or not s.get("basarili"):
        return None
    try:
        return datetime.fromisoformat(s["zaman"])
    except (KeyError, ValueError):
        return None


def guncelleme_gerekli(simdiki=None):
    son = son_guncelleme_zamani()
    simdiki = simdiki or datetime.now(timezone.utc)
    return son is None or simdiki - son >= timedelta(hours=ARALIK_SAAT)


def zamanlayici():
    time.sleep(5)
    while True:
        try:
            if guncelleme_gerekli() and baslat(True, "otomatik"):
                gunluk.info("otomatik guncelleme basladi")
        except Exception:
            gunluk.exception("zamanlayici hatasi")
        time.sleep(KONTROL_SN)


def zamanlayiciyi_baslat():
    if os.environ.get("OTOMATIK_GUNCELLEME", "1") != "1":
        return False
    threading.Thread(target=zamanlayici, daemon=True, name="otomatik_guncelleme").start()
    return True


@rota.post("/guncelle", status_code=202)
def guncelle(indir: bool = True):
    if not baslat(indir, "kullanici"):
        raise ProjeHatasi("hata.guncelleme_calisiyor", 409)
    return {"durum": "basladi", **DURUM}


@rota.get("/durum")
def durum():
    son = son_guncelleme_zamani()
    return {**DURUM, "adimlar": ADIMLAR, "son_basarili": son.isoformat(timespec="seconds") if son else None, "sonraki": (son + timedelta(hours=ARALIK_SAAT)).isoformat(timespec="seconds") if son else None, "aralik_saat": ARALIK_SAAT}


@rota.get("/kaynaklar")
def kaynaklar():
    m = varliklar.mevcut(ayarlar.VERI_DIZINI)
    return {"varliklar": [{"anahtar": a, "kaynak": meta["kaynak"], "frekans": meta["frekans"], "vekil": meta["vekil"], "ilk": s.index[0].strftime("%Y-%m-%d"), "son": s.index[-1].strftime("%Y-%m-%d"), "satir": int(len(s))} for a, (s, meta) in m.items()]}
