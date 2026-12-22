import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

VARLIKLAR = {
    "nasdaq100": {"ad": "Nasdaq-100", "gunluk": "yf_nasdaq100.csv", "vekil": ("sp500.csv", "Date", "SP500", "S&P 500 aylık")},
    "sp500": {"ad": "S&P 500", "gunluk": "yf_sp500_gunluk.csv", "vekil": ("sp500.csv", "Date", "SP500", "S&P 500 aylık")},
    "altin": {"ad": "Altın", "gunluk": "yf_altin_vadeli.csv", "vekil": ("altin.csv", "Date", "Price", "altın aylık")},
    "btc": {"ad": "Bitcoin", "gunluk": "yf_btc.csv", "vekil": None},
}
ESIKLER = [3, 5, 10, 20]
GUNLUK = {"zirve_pencere": "30D", "ufuklar": {"1a": 21, "3a": 63, "6a": 126, "12a": 252}, "azami": 504, "yil_bar": 252}
AYLIK = {"zirve_pencere": 2, "ufuklar": {"1a": 1, "3a": 3, "6a": 6, "12a": 12}, "azami": 24, "yil_bar": 12}
MIN_OLAY = 5


def seri_oku(veri, anahtar):
    from src.veri import varliklar

    s, meta = varliklar.yukle(Path(veri), anahtar)
    if s is None:
        return None, None, None
    vekil = meta["vekil"] or ("aylik" if meta["frekans"] == "aylik" else None)
    return s, meta["frekans"], vekil


def olaylari_bul(s, esik, ayar):
    x = esik / 100
    zirve = s.rolling(ayar["zirve_pencere"], min_periods=1).max()
    dd = s / zirve - 1
    fiyat = s.values
    olaylar = []
    i = 1
    n = len(s)
    while i < n:
        if dd.iloc[i] <= -x and dd.iloc[i - 1] > -x:
            p0 = fiyat[i]
            kayit = {"tarih": s.index[i].strftime("%Y-%m-%d"), "ilk": "hicbiri", "ilk_bar": None}
            son = min(n - 1, i + ayar["azami"])
            kayit.update(donus_olcumu(fiyat, i, son, float(zirve.iloc[i]), p0 * (1 - x)))
            for j in range(i + 1, son + 1):
                if fiyat[j] <= p0 * (1 - x):
                    kayit["ilk"], kayit["ilk_bar"] = "dusus", j - i
                    break
                if fiyat[j] >= p0 * (1 + x):
                    kayit["ilk"], kayit["ilk_bar"] = "yukselis", j - i
                    break
            for ad, h in ayar["ufuklar"].items():
                if i + h < n:
                    pencere = fiyat[i + 1 : i + h + 1]
                    kayit[f"{ad}_dusus_var"] = bool(pencere.min() <= p0 * (1 - x))
                    kayit[f"{ad}_yukselis_var"] = bool(pencere.max() >= p0 * (1 + x))
                    kayit[f"{ad}_getiri"] = float(fiyat[i + h] / p0 - 1) * 100
            olaylar.append(kayit)
            i = i + (kayit["ilk_bar"] or ayar["ufuklar"]["3a"]) + 1
        else:
            i += 1
    return olaylar


SINYAL_FARKI = 0.15


def donus_olcumu(fiyat, i, son, zirve, alt):
    pencere = fiyat[i + 1 : son + 1]
    yukari = np.flatnonzero(pencere >= zirve)
    asagi = np.flatnonzero(pencere <= alt)
    donus = int(yukari[0]) + 1 if len(yukari) else None
    dusus = int(asagi[0]) + 1 if len(asagi) else None
    if donus is not None and (dusus is None or donus < dusus):
        ilk = "donus"
    elif dusus is not None:
        ilk = "ek_dusus"
    else:
        ilk = "hicbiri"
    return {"zirve": round(float(zirve), 4), "fiyat": round(float(fiyat[i]), 4), "donus_bar": donus, "ek_dusus_bar": dusus, "ilk2": ilk, "izlenen_bar": int(son - i)}


def pencereler(ayar):
    return {**ayar["ufuklar"], "24a": ayar["azami"]}


def wilson(k, n, z=1.96):
    if n == 0:
        return None
    p = k / n
    m = 1 + z * z / n
    orta = (p + z * z / (2 * n)) / m
    yari = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / m
    return [round(float(max(0, orta - yari)), 3), round(float(min(1, orta + yari)), 3)]


def sinyal(n, donus, dusus, ci):
    if n < MIN_OLAY:
        return "yetersiz"
    if ci and ci[0] > 0.5:
        return "toparlanma_guclu"
    if ci and ci[1] < 0.5:
        return "dusus_guclu"
    if donus - dusus >= SINYAL_FARKI:
        return "toparlanma"
    if dusus - donus >= SINYAL_FARKI:
        return "dusus"
    return "belirsiz"


def pencere_ozeti(olaylar, h):
    olan = [o for o in olaylar if o.get("izlenen_bar", 0) >= h or (o.get("ilk2") != "hicbiri" and min(b for b in (o.get("donus_bar"), o.get("ek_dusus_bar")) if b) <= h)]
    n = len(olan)
    if n == 0:
        return {"n": 0}
    d = sum(1 for o in olan if o["ilk2"] == "donus" and o["donus_bar"] <= h)
    e = sum(1 for o in olan if o["ilk2"] == "ek_dusus" and o["ek_dusus_bar"] <= h)
    ci = wilson(d, d + e) if d + e else None
    return {"n": n, "donus": round(d / n, 3), "ek_dusus": round(e / n, 3), "hicbiri": round((n - d - e) / n, 3), "cozulen_icinde_donus": round(d / (d + e), 3) if d + e else None, "guven_araligi": ci, "sinyal": sinyal(n, d / n, e / n, ci)}


def zirveye_donus_ozeti(olaylar, ayar):
    donusler = [o["donus_bar"] for o in olaylar if o.get("donus_bar")]
    return {
        "olay_sayisi": len(olaylar),
        "pencereler": {ad: pencere_ozeti(olaylar, h) for ad, h in pencereler(ayar).items()},
        "donus_suresi_medyan": float(np.median(donusler)) if donusler else None,
        "donus_suresi_ortalama": round(float(np.mean(donusler)), 1) if donusler else None,
        "donen_orani": round(len(donusler) / len(olaylar), 3) if olaylar else None,
        "bar_birimi": "gun" if ayar is GUNLUK else "ay",
    }


def taban_donus(s, esik, ayar):
    x = esik / 100
    r = x / (1 - x)
    fiyat = s.values
    n = len(s)
    adim = max(1, ayar["ufuklar"]["1a"] // 4)
    sayac = {ad: {"donus": 0, "ek_dusus": 0, "n": 0} for ad in pencereler(ayar)}
    for i in range(0, n - 1, adim):
        son = min(n - 1, i + ayar["azami"])
        o = donus_olcumu(fiyat, i, son, fiyat[i] * (1 + r), fiyat[i] * (1 - x))
        for ad, h in pencereler(ayar).items():
            if o["izlenen_bar"] < h:
                continue
            sayac[ad]["n"] += 1
            if o["ilk2"] == "donus" and o["donus_bar"] <= h:
                sayac[ad]["donus"] += 1
            elif o["ilk2"] == "ek_dusus" and o["ek_dusus_bar"] <= h:
                sayac[ad]["ek_dusus"] += 1
    return {ad: {"donus": round(v["donus"] / v["n"], 3), "ek_dusus": round(v["ek_dusus"] / v["n"], 3)} if v["n"] else None for ad, v in sayac.items()}


def taban(s, esik, ayar):
    x = esik / 100
    fiyat = s.values
    n = len(s)
    adim = max(1, ayar["ufuklar"]["1a"] // 4)
    sayac = {"dusus": 0, "yukselis": 0, "hicbiri": 0}
    for i in range(0, n - 1, adim):
        p0 = fiyat[i]
        sonuc = "hicbiri"
        for j in range(i + 1, min(n, i + ayar["azami"] + 1)):
            if fiyat[j] <= p0 * (1 - x):
                sonuc = "dusus"
                break
            if fiyat[j] >= p0 * (1 + x):
                sonuc = "yukselis"
                break
        sayac[sonuc] += 1
    toplam = sum(sayac.values())
    return {k: round(v / toplam, 3) for k, v in sayac.items()} if toplam else None


def ozetle(olaylar, ayar):
    n = len(olaylar)
    if n == 0:
        return {"olay_sayisi": 0}
    ilk = pd.Series([o["ilk"] for o in olaylar]).value_counts()
    cozulen = n - int(ilk.get("hicbiri", 0))
    oz = {
        "olay_sayisi": n,
        "ilk_hangisi": {k: round(float(ilk.get(k, 0)) / n, 3) for k in ("dusus", "yukselis", "hicbiri")},
        "cozulenler_icinde": {k: round(float(ilk.get(k, 0)) / cozulen, 3) for k in ("dusus", "yukselis")} if cozulen else None,
        "ilk_hareket_ortalama_bar": round(float(np.mean([o["ilk_bar"] for o in olaylar if o["ilk_bar"]])), 1) if cozulen else None,
        "ufuklar": {},
    }
    p = oz["ilk_hangisi"]["yukselis"]
    oz["guven_araligi_yukselis"] = [round(max(0, p - 1.96 * np.sqrt(p * (1 - p) / n)), 3), round(min(1, p + 1.96 * np.sqrt(p * (1 - p) / n)), 3)]
    for ad in ayar["ufuklar"]:
        olan = [o for o in olaylar if f"{ad}_getiri" in o]
        if not olan:
            continue
        g = np.array([o[f"{ad}_getiri"] for o in olan])
        oz["ufuklar"][ad] = {
            "n": len(olan),
            "dusus_gorulme": round(float(np.mean([o[f"{ad}_dusus_var"] for o in olan])), 3),
            "yukselis_gorulme": round(float(np.mean([o[f"{ad}_yukselis_var"] for o in olan])), 3),
            "getiri_ortalama": round(float(g.mean()), 2),
            "getiri_medyan": round(float(np.median(g)), 2),
            "pozitif_orani": round(float((g > 0).mean()), 3),
        }
    return oz


def guncel_durum(s, ayar):
    zirve = s.rolling(ayar["zirve_pencere"], min_periods=1).max()
    dd = float(s.iloc[-1] / zirve.iloc[-1] - 1) * 100
    return {"tarih": s.index[-1].strftime("%Y-%m-%d"), "fiyat": round(float(s.iloc[-1]), 2), "zirveden_uzaklik": round(dd, 2), "aktif_esikler": [e for e in ESIKLER if dd <= -e]}


def varlik_analizi(s, frekans, son_yil):
    ayar = GUNLUK if frekans == "gunluk" else AYLIK
    kesim = s.index.max() - pd.DateOffset(years=son_yil)
    sonuc = {"frekans": frekans, "veri_baslangic": s.index.min().strftime("%Y-%m-%d"), "veri_bitis": s.index.max().strftime("%Y-%m-%d"), "guncel": guncel_durum(s, ayar), "esikler": {}}
    for esik in ESIKLER:
        kayit = {}
        for etiket, seri in (("son_20_yil", s[s.index >= kesim]), ("tum_gecmis", s)):
            olaylar = olaylari_bul(seri, esik, ayar)
            kayit[etiket] = ozetle(olaylar, ayar)
            kayit[etiket]["taban"] = taban(seri, esik, ayar)
            kayit[etiket]["zirveye_donus"] = {**zirveye_donus_ozeti(olaylar, ayar), "taban": taban_donus(seri, esik, ayar)}
            kayit[etiket]["olaylar"] = olaylar[-30:]
        sonuc["esikler"][str(esik)] = kayit
    return sonuc


def yorum(ad, esik, oz):
    if oz.get("olay_sayisi", 0) < MIN_OLAY:
        return f"{ad}: %{esik} düşüş geçmişte {oz.get('olay_sayisi', 0)} kez görüldü; yorum için yetersiz."
    p = oz["ilk_hangisi"]
    t = oz.get("taban") or {}
    fark = (p["yukselis"] - t.get("yukselis", p["yukselis"])) * 100
    egilim = "toparlanma eğilimi (ortalamaya dönüş)" if fark > 5 else ("düşüşün sürme eğilimi (momentum)" if fark < -5 else "belirgin bir fark yok")
    return (f"{ad}: %{esik} düşüşten sonra {oz['olay_sayisi']} olayda önce %{esik} yükseliş %{round(p['yukselis'] * 100)}, "
            f"önce %{esik} daha düşüş %{round(p['dusus'] * 100)} (hiçbiri %{round(p['hicbiri'] * 100)}). "
            f"Rastgele bir günden başlansaydı yükseliş %{round(t.get('yukselis', 0) * 100)} olurdu → {egilim}.")


def calistir(veri, kutuphane, son_yil=20):
    veri, kutuphane = Path(veri), Path(kutuphane)
    cikti = {"uretim": date.today().isoformat(), "son_yil": son_yil, "esikler": ESIKLER, "varliklar": {}, "yorumlar": [], "notlar": []}
    for anahtar, v in VARLIKLAR.items():
        s, frekans, not_ = seri_oku(veri, anahtar)
        if s is None or len(s) < 50:
            cikti["notlar"].append(f"{v['ad']}: veri yok ({v['gunluk']} için src/veri_cek.py yahoo çalıştırın).")
            continue
        if not_:
            cikti["notlar"].append(f"{v['ad']}: günlük veri yok ({not_}); yüzdeler aylık veriyle hesaplandı.")
        sonuc = varlik_analizi(s, frekans, son_yil)
        sonuc["ad"] = v["ad"]
        sonuc["vekil"] = not_
        cikti["varliklar"][anahtar] = sonuc
    (kutuphane / "bulgular").mkdir(parents=True, exist_ok=True)
    yol = kutuphane / "bulgular" / "kosullu_hareket.json"
    yol.write_text(json.dumps(cikti, ensure_ascii=False, indent=1), encoding="utf-8")
    return cikti


def main():
    veri = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data/ham")
    kutuphane = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("kutuphane")
    c = calistir(veri, kutuphane)
    for y in c["yorumlar"]:
        print(y)
    for n in c["notlar"]:
        print("NOT:", n)


if __name__ == "__main__":
    main()
