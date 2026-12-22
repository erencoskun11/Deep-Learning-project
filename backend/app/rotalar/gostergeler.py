import pandas as pd
from fastapi import APIRouter, Query, Request

from backend.app import ayarlar
from backend.app.hatalar import ProjeHatasi
from backend.app.i18n import cevir

rota = APIRouter(prefix="/api/gostergeler", tags=["göstergeler"])

GOSTERGELER = [("vix", "puan"), ("petrol_get12", "%"), ("y10", "%"), ("reel10", "%"), ("enf", "%"), ("enf_ivme", "puan"), ("dolar_get12", "%"), ("sp_get12", "%"), ("sp_dd", "%"), ("altin_get12", "%"), ("altin_reel_sapma", "%")]


def tablo():
    yol = ayarlar.KUTUPHANE_DIZINI / "ozellikler" / "durum_vektoru_aylik.csv"
    if not yol.exists():
        raise ProjeHatasi("hata.kutuphane_yok", 404)
    return pd.read_csv(yol, index_col=0)


@rota.get("/seri")
def seri(request: Request, anahtar: str = Query("vix")):
    birimler = dict(GOSTERGELER)
    if anahtar not in birimler:
        raise ProjeHatasi("hata.gosterge_yok", 404, gosterge=anahtar)
    s = tablo()[anahtar].dropna()
    return {"anahtar": anahtar, "ad": cevir(f"gosterge.{anahtar}", request.state.dil), "ay": [str(i) for i in s.index], "deger": [round(float(v), 3) for v in s], "p10": round(float(s.quantile(0.1)), 3), "medyan": round(float(s.median()), 3), "p90": round(float(s.quantile(0.9)), 3)}


@rota.get("")
def gostergeler(request: Request):
    dil = request.state.dil
    d = tablo()
    cikti = []
    for kol, birim in GOSTERGELER:
        s = d[kol].dropna()
        if s.empty:
            continue
        son = float(s.iloc[-1])
        yuzdelik = float((s < son).mean() * 100)
        degisim = float(son - s.iloc[-13]) if len(s) > 13 else None
        cikti.append({
            "anahtar": kol, "ad": cevir(f"gosterge.{kol}", dil), "birim": cevir("birim.puan", dil) if birim == "puan" else "%",
            "aciklama": cevir(f"gosterge.{kol}.aciklama", dil),
            "deger": round(son, 2), "yuzdelik": round(yuzdelik), "degisim_12a": round(degisim, 2) if degisim is not None else None,
            "son_24": [round(float(v), 2) for v in s.iloc[-24:]], "son_24_ay": [str(i) for i in s.index[-24:]],
            "aykiri": yuzdelik >= 85 or yuzdelik <= 15, "sistem_tahmini": None,
            "p10": round(float(s.quantile(0.1)), 2), "medyan": round(float(s.median()), 2), "p90": round(float(s.quantile(0.9)), 2),
            "en_dusuk": round(float(s.min()), 2), "en_yuksek": round(float(s.max()), 2), "ilk_ay": str(s.index[0]),
        })
    makro_yol = ayarlar.KUTUPHANE_DIZINI / "bulgular" / "makro_tahmin.json"
    if makro_yol.exists():
        import json

        m = json.loads(makro_yol.read_text(encoding="utf-8"))
        for g in cikti:
            h = m["hedefler"].get(g["anahtar"])
            if h:
                g["sistem_tahmini"] = {u: {"seviye": t["seviye"], "model": t["model"], "hedef_ay": t["hedef_ay"], "beceri": ((t.get("degerlendirme") or {}).get("skor", {}).get(t["model"], {}) or {}).get("beceri")} for u, t in h["ufuklar"].items()}
    return {"ay": str(d.index[-1]), "gostergeler": cikti, "tahmin_notu": cevir("gosterge.tahmin_notu", dil)}


@rota.get("/likidite")
def likidite_ozeti():
    import json as _json

    from src.veri import likidite

    yol = ayarlar.KUTUPHANE_DIZINI / "bulgular" / "likidite.json"
    if yol.exists():
        veri = _json.loads(yol.read_text(encoding="utf-8"))
        if "onculuk" in veri:
            return veri
    return likidite.calistir(ayarlar.VERI_DIZINI, ayarlar.HABER_DIZINI, ayarlar.KUTUPHANE_DIZINI)


@rota.get("/makro-zincir")
def makro_zincir_ozeti():
    import json as _json

    from src.analiz import makro_zincir

    yol = ayarlar.KUTUPHANE_DIZINI / "bulgular" / "makro_zincir.json"
    if yol.exists():
        return _json.loads(yol.read_text(encoding="utf-8"))
    return makro_zincir.calistir(ayarlar.VERI_DIZINI, ayarlar.KUTUPHANE_DIZINI)
