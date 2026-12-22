import json

import numpy as np
import pandas as pd
from fastapi import APIRouter, Query, Request

from backend.app import ayarlar
from backend.app.hatalar import ProjeHatasi
from backend.app.i18n import cevir
from src.haber import duygu, topla

rota = APIRouter(prefix="/api/haber", tags=["haber"])
DOLU_GUN_ESIGI = 20


def puanli_oku():
    yol = ayarlar.HABER_DIZINI / "basliklar_puanli.csv"
    if not yol.exists():
        df = topla.oku(ayarlar.HABER_DIZINI)
        if df.empty:
            raise ProjeHatasi("hata.haber_yok", 404)
        return duygu.puanla(df)
    return pd.read_csv(yol, dtype={"kimlik": str}).fillna({"konular": "", "ozet": "", "baglanti": "", "kaynak": "", "yayinci": ""})


def finbert_durumu():
    yol = ayarlar.HABER_DIZINI / "_finbert.json"
    try:
        return json.loads(yol.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


@rota.get("")
def ozet(request: Request, gun: int = Query(14, ge=1, le=90), konu: str | None = None):
    dil = request.state.dil
    p = puanli_oku()
    zaman = pd.to_datetime(p["tarih"], errors="coerce")
    p["gun"] = zaman.dt.strftime("%Y-%m-%d")
    tum_gunluk = p.groupby("gun").size()
    dolu_gunler = tum_gunluk[tum_gunluk >= DOLU_GUN_ESIGI]
    bitis = zaman.max().normalize() if zaman.notna().any() else pd.Timestamp.now().normalize()
    baslangic = bitis - pd.Timedelta(days=gun - 1)
    p = p[zaman >= baslangic]
    son = sorted(p["gun"].dropna().unique())
    pencere_dolu = int(sum(1 for g in son if g in dolu_gunler.index))
    kapsama = {"pencere_gun": gun, "baslangic": baslangic.strftime("%Y-%m-%d"), "bitis": bitis.strftime("%Y-%m-%d"), "dolu_gun": pencere_dolu, "arsiv_dolu_ilk": dolu_gunler.index.min() if len(dolu_gunler) else None, "yetersiz": pencere_dolu < 0.7 * min(gun, max(1, (bitis - baslangic).days + 1))}
    if konu:
        if konu not in duygu.KONULAR:
            raise ProjeHatasi("hata.konu_yok", 400, konu=konu, konular=", ".join(duygu.KONULAR))
        p = p[p["konular"].astype(str).str.contains(konu, na=False)]
    seri = duygu.gunluk_seri(p) if len(p) else pd.DataFrame()
    konu_ozet = []
    for k in duygu.KONULAR:
        m = p[p["konular"].astype(str).str.contains(k, na=False)]
        if len(m):
            konu_ozet.append({"konu": k, "ad": cevir(f"konu.{k}", dil), "sayi": int(len(m)), "net": round(float(m["net"].mean()), 3), "olumsuz_orani": round(float((m["net"] < 0).mean()), 3)})
    konu_ozet.sort(key=lambda x: -x["sayi"])
    son_toplama = None
    yol = ayarlar.HABER_DIZINI / "_son_toplama.json"
    if yol.exists():
        son_toplama = json.loads(yol.read_text(encoding="utf-8"))
    basliklar = p.sort_values("tarih", ascending=False).head(200).fillna({"baglanti": "", "kaynak": "", "ozet": "", "yayinci": ""})
    return {
        "gun_sayisi": len(son), "toplam": int(len(p)), "net": round(float(p["net"].mean()), 3) if len(p) else None, "olumsuz_orani": round(float((p["net"] < -0.2).mean()), 3) if len(p) else None, "olumlu_orani": round(float((p["net"] > 0.2).mean()), 3) if len(p) else None, "kaynak_sayisi": int(p["yayinci"].replace("", np.nan).fillna(p["kaynak"]).nunique()) if len(p) and "yayinci" in p else int(p["kaynak"].nunique()) if len(p) else 0,
        "seri": {"gun": list(seri.index), "net": [None if pd.isna(x) else float(x) for x in seri["net"]], "sayi": [int(x) for x in seri["haber_sayisi"]], "olumsuz_orani": [float(x) for x in seri["olumsuz_orani"]]} if len(seri) else None,
        "konular": konu_ozet, "konu_adlari": {k: cevir(f"konu.{k}", dil) for k in duygu.KONULAR},
        "basliklar": [{"tarih": r["tarih"], "kaynak": r["kaynak"], "baslik": r["baslik"], "net": float(r["net"]), "konular": [x for x in str(r["konular"]).split(";") if x], "baglanti": str(r.get("baglanti", "") or ""), "yayinci": str(r.get("yayinci", "") or "")} for _, r in basliklar.iterrows()],
        "son_toplama": son_toplama, "yontem": cevir("haber.yontem", dil), "kapsama": kapsama, "puanlayici": finbert_durumu(),
    }


@rota.get("/kurumlar")
def kurumlar(request: Request):
    yol = ayarlar.KUTUPHANE_DIZINI / "bulgular" / "kurum_gorusleri.json"
    if not yol.exists():
        raise ProjeHatasi("hata.haber_yok", 404)
    return json.loads(yol.read_text(encoding="utf-8"))


@rota.get("/ton")
def ton():
    from src.haber import ton_gecmisi

    return ton_gecmisi.ozet(ayarlar.HABER_DIZINI)


@rota.get("/iklim")
def iklim():
    from src.haber import haber_iklimi

    yol = ayarlar.KUTUPHANE_DIZINI / "bulgular" / "haber_iklimi.json"
    if yol.exists():
        return json.loads(yol.read_text(encoding="utf-8"))
    return haber_iklimi.ozet(ayarlar.VERI_DIZINI, ayarlar.HABER_DIZINI, ayarlar.KUTUPHANE_DIZINI)
