import json

from fastapi import APIRouter

from backend.app import ayarlar
from backend.app.hatalar import ProjeHatasi
from src.analiz import beklenti

rota = APIRouter(prefix="/api/beklenti", tags=["beklenti"])


def oku():
    yol = ayarlar.KUTUPHANE_DIZINI / "bulgular" / "beklenti.json"
    if yol.exists():
        return json.loads(yol.read_text(encoding="utf-8"))
    c = beklenti.calistir(ayarlar.VERI_DIZINI, ayarlar.KUTUPHANE_DIZINI)
    if c is None:
        raise ProjeHatasi("hata.beklenti_yok", 404)
    return c


def model_gorunumu():
    yol = ayarlar.KUTUPHANE_DIZINI / "bulgular" / "tahmin_gunluk.json"
    if not yol.exists():
        return {}
    c = json.loads(yol.read_text(encoding="utf-8"))
    cikti = {}
    for a, v in c.get("tahminler", {}).items():
        satir = {}
        for u, t in sorted(v["ufuklar"].items(), key=lambda x: int(x[0])):
            h = t.get("haber_ayari") or {}
            saf = h.get("saf") or {}
            fl = h.get("faiz_likidite") or {}
            def e(x):
                return (x or {}).get("etki") if (x or {}).get("durum", "ok") == "ok" else None
            satir[u] = {"saf_olasilik": saf.get("yukselis_olasiligi"), "saf_ortanca": saf.get("ortanca"), "olasilik": t.get("yukselis_olasiligi"), "ortanca": (t.get("kantiller") or {}).get("0.5"),
                        "toplam": h.get("toplam"), "kurum": e(h.get("kurum")), "haber": e(h.get("haber")), "fed": e(h.get("fed")), "faiz": fl.get("faiz_etki"), "likidite": fl.get("likidite_etki"), "kurum_sayisi": (h.get("kurum") or {}).get("kurum_sayisi")}
        cikti[a] = {"son_tarih": v["son_tarih"], "son_fiyat": v["son_fiyat"], "ufuklar": satir}
    return cikti


def ozet(c):
    f = c["fed"]
    b = f["bizim"]
    return {"aralik": f["mevcut_aralik"], "karar_tarihi": f.get("karar_tarihi"), "adim_2026": b["adim_2026"], "adim_2027": b["adim_2027"], "seviye_2026": b["seviye_2026"], "seviye_2027": b["seviye_2027"],
            "bono_3ay": (f.get("piyasa") or {}).get("bono_3ay"), "m2_yillik": (c.get("para_arzi") or {}).get("yillik_yuzde")}


@rota.get("")
def goster():
    c = oku()
    return {**c, "model": model_gorunumu()}
