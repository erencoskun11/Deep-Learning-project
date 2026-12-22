import json
import logging
import threading
from datetime import datetime, timezone

import pandas as pd
from fastapi import APIRouter, Query, Request

from backend.app import ayarlar
from backend.app.hatalar import ProjeHatasi
from backend.app.i18n import cevir
from src.model import gunluk as gunluk_model
from src.model import temel
from src.veri import varliklar

rota = APIRouter(prefix="/api/tahmin", tags=["tahmin"])
gunluk = logging.getLogger("proje.tahmin")
DURUM = {"calisiyor": False, "baslangic": None, "bitis": None, "hata": None}
KILIT = threading.Lock()


def oku():
    yol = ayarlar.KUTUPHANE_DIZINI / "bulgular" / "tahmin_temel.json"
    if not yol.exists():
        raise ProjeHatasi("hata.tahmin_yok", 404)
    return json.loads(yol.read_text(encoding="utf-8"))


def model_adi(ad, dil):
    return cevir(f"model.{ad}", dil)


def fan_yolu(son_ay, son_fiyat, ufuklar):
    ay0 = pd.Period(son_ay, "M")
    satirlar = [{"ay": str(ay0), "ufuk": 0, **{k: son_fiyat for k in ("q05", "q25", "q50", "q75", "q95")}}]
    for u, t in sorted(ufuklar.items(), key=lambda x: int(x[0])):
        q = t["kantiller"]
        satirlar.append({"ay": str(ay0 + int(u)), "ufuk": int(u), **{f"q{int(float(k) * 100):02d}": round(son_fiyat * (1 + v / 100), 2) for k, v in q.items() if k in ("0.05", "0.25", "0.5", "0.75", "0.95")}})
    return satirlar


def yuzde(x):
    return int(x * 100 + 0.5)


def isaret(x, dil):
    m = f"{x:+.1f}"
    return m.replace(".", ",") if dil == "tr" else m


def yorum(dil, ad, u, t):
    b = t["bantlar"]["5"]
    return cevir("tahmin.yorum", dil, varlik=ad, ufuk=u, p=yuzde(t["yukselis_olasiligi"]), alt=isaret(t["kantiller"]["0.05"], dil), ust=isaret(t["kantiller"]["0.95"], dil), yuk5=yuzde(b["yukselis"]), dus5=yuzde(b["dusus"]))


@rota.get("")
def tahmin(request: Request, varlik: str = Query("nasdaq100")):
    dil = request.state.dil
    c = oku()
    if varlik not in c["tahminler"]:
        raise ProjeHatasi("hata.varlik_yok", 404, varlik=varlik)
    v = c["tahminler"][varlik]
    ad = cevir(f"varlik.{varlik}", dil)
    ufuklar = []
    for u, t in sorted(v["ufuklar"].items(), key=lambda x: int(x[0])):
        d = c["degerlendirme"][varlik][u]
        ufuklar.append({
            "ufuk": int(u), **t, "yon_modeli_ad": model_adi(t["yon_modeli"], dil), "fan_modeli_ad": model_adi(t["fan_modeli"], dil),
            "yon_beceri": d["yon"][t["yon_modeli"]]["beceri"], "fan_kapsama_90": d["fan"][t["fan_modeli"]]["kapsama_90"],
            "yorum": yorum(dil, ad, u, t),
        })
    return {
        "uretim": c["uretim"], "surum": c["surum"], "son_ay": c["son_ay"], "varlik": varlik, "ad": ad,
        "vekil": cevir(f"vekil.{v['vekil']}", dil) if v["vekil"] else None, "son_fiyat": v["son_fiyat"],
        "gecmis": v["gecmis"], "fan": fan_yolu(c["son_ay"], v["son_fiyat"], v["ufuklar"]), "ufuklar": ufuklar,
        "test_serisi": c["son_test_serisi"][varlik], "varliklar": list(c["tahminler"]),
    }


@rota.get("/karne")
def karne(request: Request):
    dil = request.state.dil
    c = oku()
    satirlar = []
    for varlik, v in c["degerlendirme"].items():
        for u, d in sorted(v.items(), key=lambda x: int(x[0])):
            satirlar.append({
                "varlik": varlik, "ad": cevir(f"varlik.{varlik}", dil), "ufuk": int(u), "ornek": d["ornek"], "bagimsiz_ornek": d["bagimsiz_ornek"],
                "gercek_yukselis_orani": d["gercek_yukselis_orani"],
                "yon": {a: {**s, "ad": model_adi(a, dil)} for a, s in d["yon"].items()},
                "fan": {a: {**s, "ad": model_adi(a, dil)} for a, s in d["fan"].items()},
                "sampiyon_yon": d["sampiyon_yon"], "sampiyon_fan": d["sampiyon_fan"],
            })
    return {"uretim": c["uretim"], "surum": c["surum"], "test": c["test"], "satirlar": satirlar, "not": cevir("tahmin.karne_notu", dil, bas=c["test"]["baslangic"], bit=c["test"]["bitis"], kilit=c["test"]["kilitli_baslangic"])}


def arka_plan():
    try:
        gunluk_model.calistir(ayarlar.VERI_DIZINI, ayarlar.KUTUPHANE_DIZINI)
        temel.calistir(ayarlar.VERI_DIZINI, ayarlar.KUTUPHANE_DIZINI)
        DURUM["hata"] = None
    except Exception as h:
        gunluk.exception("tahmin calistirma hatasi")
        DURUM["hata"] = str(h)
    finally:
        DURUM["calisiyor"] = False
        DURUM["bitis"] = datetime.now(timezone.utc).isoformat(timespec="seconds")


@rota.post("/calistir", status_code=202)
def calistir():
    with KILIT:
        if DURUM["calisiyor"]:
            raise ProjeHatasi("hata.tahmin_calisiyor", 409)
        DURUM.update(calisiyor=True, baslangic=datetime.now(timezone.utc).isoformat(timespec="seconds"), bitis=None, hata=None)
    threading.Thread(target=arka_plan, daemon=True).start()
    return {"durum": "basladi", **DURUM}


@rota.get("/durum")
def durum():
    return DURUM


@rota.get("/ozet")
def ozet():
    try:
        c = oku()
    except ProjeHatasi:
        return {"son_ay": None, "olasilik": {}}
    return {"son_ay": c["son_ay"], "olasilik": {v: {u: t["yukselis_olasiligi"] for u, t in d["ufuklar"].items()} for v, d in c["tahminler"].items()}}


BENZER_ESLEME = {"nasdaq100": "ndx", "sp500": "sp", "altin": "altin", "btc": "btc"}


def gunluk_oku():
    yol = ayarlar.KUTUPHANE_DIZINI / "bulgular" / "tahmin_gunluk.json"
    if not yol.exists():
        raise ProjeHatasi("hata.tahmin_yok", 404)
    return json.loads(yol.read_text(encoding="utf-8"))


def benzer_donemler():
    try:
        from backend.app.rotalar import donem
        from src.analiz import donem_benzerligi

        h, o = donem.veri_hazirla()
        c = donem_benzerligi.canli_analiz(h, o, o.index.max())
    except Exception:
        return {}
    if not c:
        return {}
    cikti = {}
    for varlik, kisa in BENZER_ESLEME.items():
        cikti[varlik] = {"ay": c["ay"], "analoglar": [a["ay"] for a in c["analoglar"]], **{u.replace("a", ""): c["tahmin"].get(f"{kisa}_{u}") for u in ("3a", "6a", "12a")}}
    return cikti


def model_bilgisi(t, d, dil):
    return {"yon_modeli_ad": model_adi(t["yon_modeli"], dil), "fan_modeli_ad": model_adi(t["fan_modeli"], dil), "isabet": (d or {}).get("isabet_tum"), "isabet_son_12_ay": (d or {}).get("isabet_son_12_ay"), "isabet_2025_sonrasi": (d or {}).get("isabet_2025_sonrasi")}


@rota.get("/gunluk")
def gunluk_ozet(request: Request):
    dil = request.state.dil
    c = gunluk_oku()
    bek = None
    try:
        from backend.app.rotalar import beklenti as bek_rota

        bek = bek_rota.ozet(bek_rota.oku())
    except Exception:
        bek = None
    benzer = benzer_donemler()
    cikti = []
    for a, v in c["tahminler"].items():
        ufuklar = []
        for u, t in sorted(v["ufuklar"].items(), key=lambda x: int(x[0])):
            d = c["degerlendirme"][a].get(u)
            ufuklar.append({**t, **model_bilgisi(t, d, dil), "benzer": (benzer.get(a) or {}).get(u)})
        cikti.append({"varlik": a, "ad": cevir(f"varlik.{a}", dil), "son_tarih": v["son_tarih"], "son_fiyat": v["son_fiyat"], "frekans": v["frekans"], "kaynak": v["kaynak"], "vekil": cevir(f"vekil.{v['vekil']}", dil) if v["vekil"] else None, "ufuklar": ufuklar})
    canli = c.get("canli_defter", [])
    sonuc = [r for r in canli if r.get("durum") == "sonuclandi"]
    return {
        "uretim": c["uretim"], "surum": c["surum"], "varliklar": cikti, "eksik": [cevir(f"varlik.{a}", dil) for a in c.get("eksik_varliklar", [])],
        "faiz_beklentisi": c.get("faiz_beklentisi"), "beklenti": bek, "benzer_ay": next((b["ay"] for b in benzer.values()), None),
        "canli": {"toplam": len(canli), "sonuclanan": len(sonuc), "yon_dogru": sum(1 for r in sonuc if r["yon_dogru"]), "aralikta": sum(1 for r in sonuc if r["aralikta"])},
    }


@rota.get("/gunluk/detay")
def gunluk_detay(request: Request, varlik: str = Query("nasdaq100")):
    dil = request.state.dil
    c = gunluk_oku()
    if varlik not in c["tahminler"]:
        raise ProjeHatasi("hata.varlik_yok", 404, varlik=varlik)
    v = c["tahminler"][varlik]
    s, meta = varliklar.yukle(ayarlar.VERI_DIZINI, varlik)
    gecmis = {"tarih": [], "deger": []}
    if s is not None:
        k = s[s.index >= s.index[-1] - pd.DateOffset(years=2)]
        if len(k) > 600:
            k = k.iloc[:: int(len(k) / 600) + 1]
        fmt = "%Y-%m-%d"
        gecmis = {"tarih": [t.strftime(fmt) for t in k.index], "deger": [round(float(x), 4) for x in k]}
    benzer = benzer_donemler().get(varlik) or {}
    ufuklar = []
    for u, t in sorted(v["ufuklar"].items(), key=lambda x: int(x[0])):
        d = c["degerlendirme"][varlik].get(u) or {}
        ufuklar.append({**t, **model_bilgisi(t, d, dil), "benzer": benzer.get(u), "son_tahminler": d.get("son_tahminler", []), "test_baslangic": d.get("test_baslangic"), "secim_donemi": d.get("secim_donemi"), "derin": d.get("derin"), "dusus_kalibrasyonu": d.get("dusus_riski"), "dusus_modeli": d.get("dusus_modeli")})
    canli = [r for r in c.get("canli_defter", []) if r["varlik"] == varlik]
    ortam = None
    try:
        from backend.app.rotalar import ortam as ortam_rota

        oyol = ayarlar.KUTUPHANE_DIZINI / "bulgular" / "ortam_riski.json"
        if oyol.exists():
            ortam = ortam_rota.kart_ozeti(json.loads(oyol.read_text(encoding="utf-8")), varlik)
    except Exception:
        ortam = None
    return {"varlik": varlik, "ad": cevir(f"varlik.{varlik}", dil), "son_tarih": v["son_tarih"], "son_fiyat": v["son_fiyat"], "frekans": v["frekans"], "kaynak": v["kaynak"], "vekil": cevir(f"vekil.{v['vekil']}", dil) if v["vekil"] else None, "gecmis": gecmis, "ufuklar": ufuklar, "canli_defter": canli, "ortam": ortam, "benzer_analoglar": benzer.get("analoglar"), "faiz_beklentisi": c.get("faiz_beklentisi"), "uretim": c["uretim"], "kilitli_baslangic": c["kilitli_baslangic"]}


@rota.get("/gunluk/geri-test")
def geri_test(request: Request, varlik: str = Query("nasdaq100"), tarih: str = Query(...)):
    try:
        kesim = pd.Timestamp(tarih)
    except (ValueError, TypeError):
        raise ProjeHatasi("hata.ay_bicimi", 400, ay=tarih)
    r = gunluk_model.geri_test(ayarlar.VERI_DIZINI, ayarlar.KUTUPHANE_DIZINI, varlik, kesim)
    if r is None:
        raise ProjeHatasi("hata.varlik_yok", 404, varlik=varlik)
    r["ad"] = cevir(f"varlik.{varlik}", request.state.dil)
    return r


@rota.get("/donem-testi")
def donem_testi():
    yol = ayarlar.KUTUPHANE_DIZINI / "bulgular" / "donem_testi.json"
    if not yol.exists():
        raise ProjeHatasi("hata.tahmin_yok", 404)
    return json.loads(yol.read_text(encoding="utf-8"))


@rota.get("/ay-ici")
def ay_ici_ozet(varlik: str = Query("nasdaq100")):
    from src.analiz import ay_ici

    yol = ayarlar.KUTUPHANE_DIZINI / "bulgular" / "ay_ici.json"
    c = json.loads(yol.read_text(encoding="utf-8")) if yol.exists() else None
    if c is None or varlik not in c["varliklar"]:
        c = ay_ici.calistir(ayarlar.VERI_DIZINI, ayarlar.KUTUPHANE_DIZINI)
    if varlik not in c["varliklar"]:
        raise ProjeHatasi("hata.varlik_yok", 404, varlik=varlik)
    return {"uretim": c["uretim"], "esikler": c["esikler"], "son_yil": c["son_yil"], "varlik": varlik, **c["varliklar"][varlik]}


@rota.get("/strateji")
def strateji_ozet(varlik: str = Query("nasdaq100")):
    from src.analiz import strateji

    yol = ayarlar.KUTUPHANE_DIZINI / "bulgular" / "strateji.json"
    c = json.loads(yol.read_text(encoding="utf-8")) if yol.exists() else None
    if c is None or varlik not in c["varliklar"]:
        c = strateji.calistir(ayarlar.VERI_DIZINI, ayarlar.KUTUPHANE_DIZINI)
    if varlik not in c["varliklar"]:
        raise ProjeHatasi("hata.varlik_yok", 404, varlik=varlik)
    return {"uretim": c["uretim"], "maliyet": c["maliyet"], "kurallar": c["kurallar"], "esikler": c["esikler"], "varliklar": list(c["varliklar"]), "varlik": varlik, **c["varliklar"][varlik]}


@rota.get("/mum")
def mum_ozet(request: Request, varlik: str = Query("nasdaq100"), aralik: str = Query("3y")):
    from src.analiz import mum

    if aralik not in mum.ARALIKLAR:
        raise ProjeHatasi("hata.aralik_gecersiz", 400, aralik=aralik)
    r = mum.hazirla(ayarlar.VERI_DIZINI, ayarlar.KUTUPHANE_DIZINI, varlik, aralik)
    if r is None:
        raise ProjeHatasi("hata.varlik_yok", 404, varlik=varlik)
    return {**r, "ad": cevir(f"varlik.{varlik}", request.state.dil), "araliklar": list(mum.ARALIKLAR)}


@rota.get("/geri-bakis")
def geri_bakis(request: Request, varlik: str = Query("nasdaq100")):
    from src.analiz import geri_bakis as gb

    yol = ayarlar.KUTUPHANE_DIZINI / "bulgular" / "geri_bakis.json"
    c = json.loads(yol.read_text(encoding="utf-8")) if yol.exists() else None
    if c is None or varlik not in c["varliklar"]:
        c = gb.calistir(ayarlar.VERI_DIZINI, ayarlar.HABER_DIZINI, ayarlar.KUTUPHANE_DIZINI)
    if varlik not in c["varliklar"]:
        raise ProjeHatasi("hata.varlik_yok", 404, varlik=varlik)
    return {"uretim": c["uretim"], "gun": c["gun"], "varlik": varlik, "ad": cevir(f"varlik.{varlik}", request.state.dil), "ayrisma": c.get("ayrisma") if varlik == "nasdaq100" else None, **c["varliklar"][varlik]}
