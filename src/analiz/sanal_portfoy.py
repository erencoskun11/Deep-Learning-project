import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

VARLIKLAR = ("nasdaq100", "sp500", "altin", "btc")
MALIYET = 0.001
BASLANGIC_NAKIT = 100000.0
UFUKLAR = ("1", "3")
kilit = threading.Lock()


class PortfoyHatasi(Exception):
    def __init__(self, kod, **parametreler):
        self.kod = kod
        self.parametreler = parametreler
        super().__init__(kod)


def bos_durum(nakit=BASLANGIC_NAKIT):
    return {"baslangic_nakit": float(nakit), "nakit": float(nakit), "pozisyonlar": {}, "islemler": [], "gerceklesen": 0.0, "olusturma": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}


def yol_bul(kutuphane):
    return Path(kutuphane) / "portfoy" / "sanal_portfoy.json"


def yukle(kutuphane):
    yol = yol_bul(kutuphane)
    if yol.exists():
        try:
            return json.loads(yol.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
    return bos_durum()


def kaydet(kutuphane, durum):
    yol = yol_bul(kutuphane)
    yol.parent.mkdir(parents=True, exist_ok=True)
    gecici = yol.with_suffix(".tmp")
    gecici.write_text(json.dumps(durum, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(gecici, yol)


def sistem_ozeti(tahmin, varlik):
    v = ((tahmin or {}).get("tahminler") or {}).get(varlik)
    if not v:
        return None
    cikti = {"tarih": v["son_tarih"], "ufuklar": {}}
    for u in UFUKLAR:
        t = v["ufuklar"].get(u)
        if t:
            cikti["ufuklar"][u] = {"yukselis": t.get("yukselis_olasiligi"), "ortanca": (t.get("kantiller") or {}).get("0.5")}
    return cikti if cikti["ufuklar"] else None


def islem_ekle(durum, varlik, yon, tutar, hepsi, fiyat, tarih, not_metni, sistem):
    if varlik not in VARLIKLAR:
        raise PortfoyHatasi("hata.varlik_yok", varlik=varlik)
    if yon not in ("al", "sat"):
        raise PortfoyHatasi("hata.portfoy_yon")
    if not fiyat or fiyat <= 0:
        raise PortfoyHatasi("hata.portfoy_fiyat")
    eldeki = durum["pozisyonlar"].get(varlik, {"adet": 0.0, "maliyet": 0.0})
    if yon == "al":
        if tutar is None or tutar <= 0:
            raise PortfoyHatasi("hata.portfoy_tutar")
        if tutar > durum["nakit"] + 1e-9:
            raise PortfoyHatasi("hata.portfoy_nakit_yok", nakit=round(durum["nakit"], 2))
        komisyon = tutar * MALIYET
        adet = (tutar - komisyon) / fiyat
        durum["nakit"] -= tutar
        yeni_adet = eldeki["adet"] + adet
        eldeki = {"adet": yeni_adet, "maliyet": eldeki["maliyet"] + tutar}
        durum["pozisyonlar"][varlik] = eldeki
        gerceklesen = 0.0
    else:
        if eldeki["adet"] <= 0:
            raise PortfoyHatasi("hata.portfoy_adet_yok")
        adet = eldeki["adet"] if hepsi else (tutar / fiyat if tutar and tutar > 0 else None)
        if adet is None:
            raise PortfoyHatasi("hata.portfoy_tutar")
        if adet > eldeki["adet"] + 1e-12:
            raise PortfoyHatasi("hata.portfoy_adet_yok")
        adet = min(adet, eldeki["adet"])
        brut = adet * fiyat
        komisyon = brut * MALIYET
        tutar = brut
        pay = adet / eldeki["adet"]
        cikan_maliyet = eldeki["maliyet"] * pay
        gerceklesen = brut - komisyon - cikan_maliyet
        durum["nakit"] += brut - komisyon
        durum["gerceklesen"] += gerceklesen
        kalan = eldeki["adet"] - adet
        if kalan <= 1e-12:
            durum["pozisyonlar"].pop(varlik, None)
        else:
            durum["pozisyonlar"][varlik] = {"adet": kalan, "maliyet": eldeki["maliyet"] - cikan_maliyet}
    kayit = {"no": len(durum["islemler"]) + 1, "tarih": tarih, "varlik": varlik, "yon": yon, "adet": adet, "fiyat": float(fiyat), "tutar": float(tutar), "komisyon": float(komisyon),
             "gerceklesen": float(gerceklesen), "not": (not_metni or "")[:200], "sistem": sistem}
    durum["islemler"].append(kayit)
    return kayit


def son_fiyatlar(seriler):
    return {a: (float(s.iloc[-1]), s.index[-1].strftime("%Y-%m-%d")) for a, s in seriler.items() if s is not None and len(s)}


def degerle(durum, fiyatlar):
    satirlar = []
    toplam = durum["nakit"]
    for a, p in durum["pozisyonlar"].items():
        f = fiyatlar.get(a, (None, None))[0]
        deger = p["adet"] * f if f else None
        if deger is not None:
            toplam += deger
        satirlar.append({"varlik": a, "adet": p["adet"], "ortalama": p["maliyet"] / p["adet"] if p["adet"] else None, "maliyet": p["maliyet"], "fiyat": f, "deger": deger,
                         "kar": None if deger is None else deger - p["maliyet"], "kar_yuzde": None if deger is None or not p["maliyet"] else 100 * (deger / p["maliyet"] - 1)})
    return {"nakit": durum["nakit"], "toplam": toplam, "baslangic": durum["baslangic_nakit"], "getiri_yuzde": 100 * (toplam / durum["baslangic_nakit"] - 1), "gerceklesen": durum["gerceklesen"], "pozisyonlar": satirlar}


def islemleri_degerle(durum, fiyatlar):
    cikti = []
    for i in durum["islemler"]:
        f = fiyatlar.get(i["varlik"], (None, None))[0]
        degisim = None if not f else 100 * (f / i["fiyat"] - 1)
        cikti.append({**i, "simdiki_fiyat": f, "degisim": degisim})
    return cikti


def egri(durum, seriler):
    if not durum["islemler"]:
        return None
    islemler = sorted(durum["islemler"], key=lambda x: (x["tarih"], x["no"]))
    bas = pd.Timestamp(islemler[0]["tarih"])
    gunler = sorted({t for s in seriler.values() if s is not None for t in s.index if t >= bas})
    if not gunler:
        return None
    gunler = pd.DatetimeIndex(gunler)
    fiyat = {a: s.reindex(gunler, method="ffill") for a, s in seriler.items() if s is not None}
    nakit = durum["baslangic_nakit"]
    adetler = {}
    j = 0
    tarih, deger = [], []
    for g in gunler:
        while j < len(islemler) and pd.Timestamp(islemler[j]["tarih"]) <= g:
            i = islemler[j]
            if i["yon"] == "al":
                nakit -= i["tutar"]
                adetler[i["varlik"]] = adetler.get(i["varlik"], 0.0) + i["adet"]
            else:
                nakit += i["tutar"] - i["komisyon"]
                adetler[i["varlik"]] = adetler.get(i["varlik"], 0.0) - i["adet"]
            j += 1
        toplam = nakit
        for a, n in adetler.items():
            f = fiyat.get(a)
            if f is not None and n > 1e-12 and pd.notna(f.loc[g]):
                toplam += n * float(f.loc[g])
        tarih.append(g.strftime("%Y-%m-%d"))
        deger.append(round(float(toplam), 2))
    if len(tarih) > 400:
        adim = len(tarih) // 400 + 1
        son = (tarih[-1], deger[-1])
        tarih, deger = tarih[::adim], deger[::adim]
        if tarih[-1] != son[0]:
            tarih.append(son[0])
            deger.append(son[1])
    return {"tarih": tarih, "deger": deger}
