import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

VARLIKLAR = ("nasdaq100", "sp500", "altin", "btc")
GECIKMELER = (0, 3, 6, 12)
PENCERE_AY = 3
MIN_AY = 120
MIN_OLAY = 8
UFUKLAR = {"3": 3, "6": 6, "12": 12}
ENF_GECIKME_AY = 1
YAYIN_GECIKMESI_GUN = {"enf": 45}
ZINCIRLER = [
    {"anahtar": "petrol_enf", "x": "petrol", "y": "enf", "aciklama": "Petrol pahalanınca enflasyon gecikmeyle yükselir mi?"},
    {"anahtar": "enf_faiz", "x": "enf", "y": "faiz_kisa", "aciklama": "Enflasyon yükselince Fed (kısa faiz) gecikmeyle sıkılaştırır mı?"},
    {"anahtar": "faiz_likidite", "x": "faiz_kisa", "y": "likidite", "aciklama": "Faiz artınca likidite gecikmeyle daralır mı?"},
    {"anahtar": "faiz_dolar", "x": "faiz_kisa", "y": "dolar", "aciklama": "Faiz artınca dolar güçlenir mi?"},
    {"anahtar": "dolar_petrol", "x": "dolar", "y": "petrol", "aciklama": "Dolar güçlenince petrol (dolarla fiyatlanan emtia) baskılanır mı?"},
    {"anahtar": "faiz_vix", "x": "faiz_kisa", "y": "vix", "aciklama": "Sıkılaşma dönemlerinde korku endeksi yükselir mi?"},
]
BILESIKLER = {
    "zincir_enf_baski": {"aciklama": "petrol 6 aylık değişim + enflasyon ivmesi", "parcalar": [("petrol", "pct6", 0.5), ("enf", "ivme", 0.5)]},
    "zincir_sikilasma": {"aciklama": "kısa faiz + 10Y faiz 6 aylık değişim", "parcalar": [("faiz_kisa", "d6", 0.5), ("y10", "d6", 0.5)]},
    "zincir_stres": {"aciklama": "VIX seviyesi + dolar 3 aylık değişim", "parcalar": [("vix", "seviye", 0.5), ("dolar", "pct3", 0.5)]},
}
Z_MIN_AY = 60


def _gunluk(veri, dosya, kolon):
    yol = Path(veri) / dosya
    if not yol.exists():
        return None
    df = pd.read_csv(yol, usecols=lambda c: c in {"tarih", "Date", "DATE", kolon})
    tarih_kol = next(c for c in ("tarih", "Date", "DATE") if c in df.columns)
    s = pd.Series(pd.to_numeric(df[kolon], errors="coerce").to_numpy(), index=pd.to_datetime(df[tarih_kol], errors="coerce")).dropna()
    s = s[s.index.notna()]
    return s[~s.index.duplicated(keep="last")].sort_index()


def aylik(s):
    if s is None:
        return None
    a = s.resample("ME").last().dropna()
    a.index = a.index.to_period("M")
    return a


def suruculer(veri):
    from src.veri import likidite as lk

    c = {}
    petrol = _gunluk(veri, "wti_gunluk.csv", "Price")
    vadeli = _gunluk(veri, "yf_petrol_vadeli.csv", "kapanis")
    if petrol is not None and vadeli is not None:
        petrol = pd.concat([petrol, vadeli[vadeli.index > petrol.index[-1]]])
    c["petrol"] = aylik(petrol if petrol is not None else vadeli)
    cpi = _gunluk(veri, "cpi.csv", "Index")
    if cpi is not None:
        enf = (100 * (cpi / cpi.shift(12) - 1)).dropna()
        enf.index = enf.index.to_period("M") + ENF_GECIKME_AY
        c["enf"] = enf.groupby(level=0).last()
    c["faiz_kisa"] = aylik(_gunluk(veri, "yf_faiz_3ay.csv", "kapanis"))
    c["y10"] = aylik(_gunluk(veri, "yf_faiz_10y.csv", "kapanis"))
    if c.get("y10") is None:
        c["y10"] = aylik(_gunluk(veri, "y10.csv", "Rate"))
    c["dolar"] = aylik(_gunluk(veri, "yf_dolar_endeksi.csv", "kapanis"))
    c["vix"] = aylik(_gunluk(veri, "yf_vix.csv", "kapanis"))
    if c.get("vix") is None:
        c["vix"] = aylik(_gunluk(veri, "vix.csv", "CLOSE"))
    try:
        g, _ = lk.tablo(veri)
        lik = g.get("net_likidite")
        if lik is None:
            lik = g.get("kuresel_mb")
        c["likidite"] = aylik(lik)
    except Exception:
        c["likidite"] = None
    return {k: v for k, v in c.items() if v is not None and len(v) >= 36}


def degisim(s, ad, ay=PENCERE_AY):
    if ad in ("petrol", "dolar", "likidite"):
        return (100 * (s / s.shift(ay) - 1)).dropna()
    return (s - s.shift(ay)).dropna()


def sira_korelasyonu(x, y):
    d = pd.concat([x, y], axis=1).dropna()
    if len(d) < 30:
        return None, 0
    return float(d.iloc[:, 0].rank().corr(d.iloc[:, 1].rank())), len(d)


def oncul_iliski(sx, sy, ax, ay_):
    dx, dy = degisim(sx, ax), degisim(sy, ay_)
    satirlar = []
    for L in GECIKMELER:
        r, n = sira_korelasyonu(dx, dy.shift(-L))
        if r is None:
            continue
        nb = max(1, n // max(PENCERE_AY, L if L else PENCERE_AY))
        orta = len(dx) // 2
        ilk, son = dx.index[:orta], dx.index[orta:]
        ra, _ = sira_korelasyonu(dx.loc[ilk], dy.shift(-L).reindex(ilk))
        rb, _ = sira_korelasyonu(dx.loc[son], dy.shift(-L).reindex(son))
        satirlar.append({"gecikme_ay": L, "korelasyon": round(r, 3), "n": n, "n_bagimsiz": nb, "esik": round(2 / np.sqrt(nb), 3),
                         "anlamli": bool(abs(r) > 2 / np.sqrt(nb)), "yari1": None if ra is None else round(ra, 3), "yari2": None if rb is None else round(rb, 3),
                         "tutarli": bool(ra is not None and rb is not None and np.sign(ra) == np.sign(rb) and np.sign(ra) == np.sign(r))})
    if not satirlar:
        return None
    en = max(satirlar, key=lambda r_: abs(r_["korelasyon"]))
    return {"gecikmeler": satirlar, "en_iyi": en, "gucu": "guclu" if en["anlamli"] and en["tutarli"] else ("zayif" if en["tutarli"] else "yok")}


def olay_calismasi(dx, hedef_seriler, esik_ust, esik_alt):
    sonuc = {}
    for yon, kosul in (("yukari", dx >= esik_ust), ("asagi", dx <= esik_alt)):
        aylar, son = [], None
        for t in dx.index[kosul.to_numpy()]:
            if son is None or (t - son).n >= PENCERE_AY:
                aylar.append(t)
                son = t
        kayit = {"olay": len(aylar), "esik": round(float(esik_ust if yon == "yukari" else esik_alt), 2)}
        for v, s in hedef_seriler.items():
            for u, uay in UFUKLAR.items():
                ileri = 100 * (s.shift(-uay) / s - 1)
                r = [float(ileri[t]) for t in aylar if t in ileri.index and pd.notna(ileri[t])]
                taban = ileri.dropna()
                if len(r) >= MIN_OLAY:
                    kayit[f"{v}_{u}a"] = {"n": len(r), "ortalama": round(float(np.mean(r)), 2), "pozitif": round(float(np.mean(np.array(r) > 0)), 3),
                                         "normal": round(float(taban.mean()), 2), "normal_pozitif": round(float((taban > 0).mean()), 3)}
        sonuc[yon] = kayit
    return sonuc


def bilesikler_gunluk(veri, c):
    parcali = {}
    for ad, tanim in BILESIKLER.items():
        toplam, agirlik = None, 0.0
        for kaynak, tur, w in tanim["parcalar"]:
            s = c.get(kaynak)
            if s is None:
                continue
            if tur == "seviye":
                x = s
            elif tur == "ivme":
                x = s - s.shift(12)
            elif tur.startswith("pct"):
                x = 100 * (s / s.shift(int(tur[3:])) - 1)
            else:
                x = s - s.shift(int(tur[1:]))
            x = x.dropna()
            ort = x.expanding(Z_MIN_AY).mean().shift(1)
            sd = x.expanding(Z_MIN_AY).std().shift(1)
            z = ((x - ort) / sd).dropna()
            toplam = z * w if toplam is None else toplam.add(z * w, fill_value=np.nan)
            agirlik += w
        if toplam is None or agirlik == 0:
            continue
        parcali[ad] = (toplam / agirlik).dropna()
    if not parcali:
        return pd.DataFrame()
    df = pd.DataFrame(parcali)
    gunluk = df.copy()
    gunluk.index = gunluk.index.to_timestamp(how="end").normalize() + pd.Timedelta(days=1)
    gunluk = gunluk.resample("D").ffill(limit=62)
    return gunluk


def calistir(veri, kutuphane):
    veri, kutuphane = Path(veri), Path(kutuphane)
    from src.veri import varliklar as vr

    c = suruculer(veri)
    hedefler = {}
    for a in VARLIKLAR:
        s, _ = vr.yukle(veri, a)
        if s is not None:
            hedefler[a] = aylik(s)
    cikti = {"uretim": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "suruculer": sorted(c), "zincirler": [], "bilesikler": {}, "matris": []}
    for z in ZINCIRLER:
        sx, sy = c.get(z["x"]), c.get(z["y"])
        if sx is None or sy is None:
            cikti["zincirler"].append({**z, "durum": "veri_yok"})
            continue
        iliski = oncul_iliski(sx, sy, z["x"], z["y"])
        dx = degisim(sx, z["x"], 6)
        p75, p25 = float(dx.quantile(0.75)), float(dx.quantile(0.25))
        kayit = {**z, "durum": "ok", "iliski": iliski, "varlik_etkisi": olay_calismasi(dx, hedefler, p75, p25),
                 "simdi": {"deger": round(float(dx.iloc[-1]), 2), "yuzdelik": round(float((dx < dx.iloc[-1]).mean() * 100)), "ay": str(dx.index[-1])}}
        cikti["zincirler"].append(kayit)
    adlar = [k for k in ("petrol", "enf", "faiz_kisa", "y10", "dolar", "vix", "likidite") if k in c]
    for x in adlar:
        for y in adlar:
            if x == y:
                continue
            il = oncul_iliski(c[x], c[y], x, y)
            if il and il["en_iyi"]["gecikme_ay"] > 0 and il["gucu"] == "guclu":
                cikti["matris"].append({"x": x, "y": y, **il["en_iyi"]})
    cikti["matris"].sort(key=lambda r: -abs(r["korelasyon"]))
    gunluk = bilesikler_gunluk(veri, c)
    if not gunluk.empty:
        (kutuphane / "ozellikler").mkdir(parents=True, exist_ok=True)
        gecici = kutuphane / "ozellikler" / "zincir_gunluk.csv.tmp"
        gunluk.round(4).to_csv(gecici, index_label="tarih")
        gecici.replace(kutuphane / "ozellikler" / "zincir_gunluk.csv")
        aylik_b = gunluk.resample("ME").last()
        for ad, tanim in BILESIKLER.items():
            if ad not in gunluk:
                continue
            s = aylik_b[ad].dropna()
            cikti["bilesikler"][ad] = {"aciklama": tanim["aciklama"], "simdi": round(float(gunluk[ad].dropna().iloc[-1]), 2),
                                      "olaylar": olay_calismasi(pd.Series(s.to_numpy(), index=s.index.to_period("M")), hedefler, 1.0, -1.0)}
    yol = kutuphane / "bulgular" / "makro_zincir.json"
    yol.parent.mkdir(parents=True, exist_ok=True)
    yol.write_text(json.dumps(cikti, ensure_ascii=False, indent=1), encoding="utf-8")
    return cikti
