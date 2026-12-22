import json
import re
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from src.analiz.kosullu_hareket import wilson

KOSUL_TIPLERI = ("ust_uste_yillik_getiri", "son_n_ay_getiri", "gosterge_esik", "olay_sonrasi", "periyodik_dusus")
VARLIK_ADI = {"NASDAQ100": "nasdaq100", "SP500": "sp500", "ALTIN": "altin", "BTC": "btc"}
OLAYLAR = {"btc_halving": ["2012-11-28", "2016-07-09", "2020-05-11", "2024-04-20"], "abd_secimi": ["1988-11-08", "1992-11-03", "1996-11-05", "2000-11-07", "2004-11-02", "2008-11-04", "2012-11-06", "2016-11-08", "2020-11-03", "2024-11-05"]}
GOSTERGELER = ("reel10", "enf", "y10", "vix_vekil", "sp_dd", "dolar_get12", "petrol_get12")
FARK_UYARI = 0.15
AGIRLIK_TAVAN = 0.5
GUVEN_SABITI = 5
KAYMA_TAVAN = 0.5
UFUKLAR = {1: "1", 3: "3", 6: "6", 12: "12"}

VARSAYILAN = [
    {"id": "IDD-001", "baslik": "Nasdaq iki güçlü yıldan sonra düşer", "varlik": "NASDAQ100", "kosul": {"tip": "ust_uste_yillik_getiri", "yil_sayisi": 2, "esik_yuzde": 10, "yon": "uzeri"},
     "sonuc": {"tip": "sonraki_yil_kapanis", "yon": "dusus"}, "iddia_olasiligi": 0.70, "kullanici_agirligi": 0.5, "kaynak": "ekip görüşü", "durum": "aktif"},
    {"id": "IDD-002", "baslik": "ABD borsası her 10 yılda bir zirveden %30'dan fazla düşer", "varlik": "SP500", "kosul": {"tip": "periyodik_dusus", "pencere_yil": 10, "esik_yuzde": 30},
     "sonuc": {"tip": "pencere_icinde"}, "iddia_olasiligi": 0.90, "kullanici_agirligi": 0.0, "kaynak": "ekip görüşü", "durum": "aktif"},
    {"id": "IDD-003", "baslik": "Reel faiz negatifken altın 12 ayda yükselir", "varlik": "ALTIN", "kosul": {"tip": "gosterge_esik", "gosterge": "reel10", "esik": 0, "yon": "alti"},
     "sonuc": {"tip": "sonraki_n_ay", "ay": 12, "yon": "yukselis"}, "iddia_olasiligi": 0.70, "kullanici_agirligi": 0.5, "kaynak": "ekip görüşü", "durum": "aktif"},
    {"id": "IDD-004", "baslik": "Bitcoin halving'den sonraki 12 ayda yükselir", "varlik": "BTC", "kosul": {"tip": "olay_sonrasi", "olay": "btc_halving", "pencere_ay": 12},
     "sonuc": {"tip": "sonraki_n_ay", "ay": 12, "yon": "yukselis"}, "iddia_olasiligi": 0.80, "kullanici_agirligi": 0.5, "kaynak": "ekip görüşü", "durum": "aktif"},
    {"id": "IDD-005", "baslik": "Nasdaq 3 ayda %15'ten fazla düştüyse sonraki 6 ay yükselir", "varlik": "NASDAQ100", "kosul": {"tip": "son_n_ay_getiri", "ay": 3, "esik_yuzde": 15, "yon": "alti"},
     "sonuc": {"tip": "sonraki_n_ay", "ay": 6, "yon": "yukselis"}, "iddia_olasiligi": 0.65, "kullanici_agirligi": 0.5, "kaynak": "ekip görüşü", "durum": "aktif"},
    {"id": "IDD-006", "baslik": "VIX 30'un üstündeyken S&P 500 sonraki 12 ayda yükselir", "varlik": "SP500", "kosul": {"tip": "gosterge_esik", "gosterge": "vix_vekil", "esik": 30, "yon": "uzeri"},
     "sonuc": {"tip": "sonraki_n_ay", "ay": 12, "yon": "yukselis"}, "iddia_olasiligi": 0.75, "kullanici_agirligi": 0.5, "kaynak": "ekip görüşü", "durum": "aktif"},
    {"id": "IDD-007", "baslik": "ABD seçim yılından sonraki 12 ayda Nasdaq yükselir", "varlik": "NASDAQ100", "kosul": {"tip": "olay_sonrasi", "olay": "abd_secimi", "pencere_ay": 1},
     "sonuc": {"tip": "sonraki_n_ay", "ay": 12, "yon": "yukselis"}, "iddia_olasiligi": 0.70, "kullanici_agirligi": 0.3, "kaynak": "ekip görüşü", "durum": "aktif"},
]


def dizin(kutuphane):
    return Path(kutuphane) / "iddialar"


def yaml_mod():
    try:
        import yaml

        return yaml
    except ImportError:
        return None


def kaydet(kutuphane, iddia):
    d = dizin(kutuphane)
    d.mkdir(parents=True, exist_ok=True)
    yaml = yaml_mod()
    ad = re.sub(r"[^A-Za-z0-9_-]", "_", iddia["id"])
    if yaml:
        (d / f"{ad}.yaml").write_text(yaml.safe_dump(iddia, allow_unicode=True, sort_keys=False), encoding="utf-8")
    else:
        (d / f"{ad}.json").write_text(json.dumps(iddia, ensure_ascii=False, indent=1), encoding="utf-8")


def yukle(kutuphane):
    d = dizin(kutuphane)
    if not d.exists() or not any(d.glob("*.y*ml")) and not any(d.glob("*.json")):
        for i in VARSAYILAN:
            kaydet(kutuphane, {**i, "olusturma_tarihi": date.today().isoformat()})
    yaml = yaml_mod()
    sonuc = []
    for yol in sorted(list(d.glob("*.yaml")) + list(d.glob("*.yml")) + list(d.glob("*.json"))):
        try:
            veri = yaml.safe_load(yol.read_text(encoding="utf-8")) if yol.suffix in (".yaml", ".yml") and yaml else json.loads(yol.read_text(encoding="utf-8"))
        except Exception:
            continue
        if isinstance(veri, dict) and veri.get("id"):
            sonuc.append(veri)
    return sonuc


def dogrula(iddia):
    hatalar = []
    if not re.fullmatch(r"[A-Za-z0-9_-]{3,20}", str(iddia.get("id", ""))):
        hatalar.append("id")
    if iddia.get("varlik") not in VARLIK_ADI:
        hatalar.append("varlik")
    k = iddia.get("kosul") or {}
    if k.get("tip") not in KOSUL_TIPLERI:
        hatalar.append("kosul.tip")
    if k.get("tip") == "gosterge_esik" and k.get("gosterge") not in GOSTERGELER:
        hatalar.append("kosul.gosterge")
    if k.get("tip") == "olay_sonrasi" and k.get("olay") not in OLAYLAR:
        hatalar.append("kosul.olay")
    p = iddia.get("iddia_olasiligi")
    if not isinstance(p, (int, float)) or not 0 < p < 1:
        hatalar.append("iddia_olasiligi")
    w = iddia.get("kullanici_agirligi", 0.5)
    if not isinstance(w, (int, float)) or not 0 <= w <= 1:
        hatalar.append("kullanici_agirligi")
    s = iddia.get("sonuc") or {}
    if k.get("tip") != "periyodik_dusus":
        if s.get("yon") not in ("yukselis", "dusus"):
            hatalar.append("sonuc.yon")
        if s.get("tip") == "sonraki_n_ay" and s.get("ay") not in (1, 3, 6, 12):
            hatalar.append("sonuc.ay")
    return hatalar


def aylik_fiyat(veri, varlik):
    from src.veri import varliklar

    s, meta = varliklar.yukle(Path(veri), varlik)
    if s is None:
        return None
    a = s.resample("ME").last().dropna()
    if varlik == "altin":
        yol = Path(veri) / "altin.csv"
        if yol.exists():
            d = pd.read_csv(yol)
            e = pd.Series(pd.to_numeric(d["Price"], errors="coerce").to_numpy(), index=pd.to_datetime(d["Date"], errors="coerce")).dropna()
            e.index = e.index + pd.offsets.MonthEnd(0)
            e = e[(e.index >= "1975-01-31") & (e.index < a.index[0])]
            if len(e) and a.index[0] - pd.offsets.MonthEnd(1) in e.index:
                oran = a.iloc[0] / e.iloc[-1]
                a = pd.concat([e * oran, a])
            elif len(e):
                a = pd.concat([e, a])
    return a[~a.index.duplicated(keep="last")].sort_index()


def gosterge(kutuphane, ad):
    yol = Path(kutuphane) / "ozellikler" / "durum_vektoru_aylik.csv"
    if not yol.exists():
        return None
    d = pd.read_csv(yol, index_col=0)
    if ad not in d:
        return None
    s = d[ad].dropna()
    s.index = pd.PeriodIndex(s.index, freq="M").to_timestamp(how="end").normalize()
    return s


def ileri_getiri(a, t, ay):
    i = a.index.get_indexer([t])[0]
    if i < 0 or i + ay >= len(a):
        return None
    return float(100 * (a.iloc[i + ay] / a.iloc[i] - 1))


def olaylari_sec(adaylar, bosluk):
    secilen = []
    for t in adaylar:
        if not secilen or (t.year * 12 + t.month) - (secilen[-1].year * 12 + secilen[-1].month) >= bosluk:
            secilen.append(t)
    return secilen


def kosul_aylari(iddia, a, veri, kutuphane):
    k = iddia["kosul"]
    tip = k["tip"]
    if tip == "son_n_ay_getiri":
        r = 100 * (a / a.shift(k["ay"]) - 1)
        m = r <= -k["esik_yuzde"] if k.get("yon") == "alti" else r >= k["esik_yuzde"]
        return m.fillna(False), r
    if tip == "gosterge_esik":
        g = gosterge(kutuphane, k["gosterge"])
        if g is None:
            return None, None
        g = g.reindex(a.index, method="ffill")
        m = g < k["esik"] if k.get("yon") == "alti" else g > k["esik"]
        return m.fillna(False), g
    if tip == "olay_sonrasi":
        m = pd.Series(False, index=a.index)
        for t in OLAYLAR[k["olay"]]:
            t = pd.Timestamp(t)
            bas = t + pd.offsets.MonthEnd(0)
            m.loc[(m.index >= bas) & (m.index < bas + pd.DateOffset(months=k.get("pencere_ay", 1)))] = True
        return m, None
    return None, None


def test_aylik(iddia, a, veri, kutuphane, esik_carpani=1.0):
    k = dict(iddia["kosul"])
    if "esik_yuzde" in k:
        k["esik_yuzde"] = k["esik_yuzde"] * esik_carpani
    if "esik" in k and esik_carpani != 1.0 and k["esik"] != 0:
        k["esik"] = k["esik"] * esik_carpani
    kopya = {**iddia, "kosul": k}
    m, deger = kosul_aylari(kopya, a, veri, kutuphane)
    if m is None:
        return None
    ay = iddia["sonuc"]["ay"]
    yukari = iddia["sonuc"]["yon"] == "yukselis"
    gecis = m & ~m.shift(1, fill_value=False) if k["tip"] != "olay_sonrasi" else m & ~m.shift(1, fill_value=False)
    adaylar = list(m.index[gecis.to_numpy()]) if k["tip"] == "olay_sonrasi" else list(m.index[m.to_numpy()])
    olaylar = olaylari_sec(adaylar, ay)
    satirlar = []
    for t in olaylar:
        r = ileri_getiri(a, t, ay)
        if r is None:
            continue
        satirlar.append({"tarih": t.strftime("%Y-%m"), "getiri": round(r, 2), "tuttu": bool(r > 0) if yukari else bool(r < 0), "deger": None if deger is None or pd.isna(deger.get(t)) else round(float(deger.get(t)), 2)})
    tum = (100 * (a.shift(-ay) / a - 1)).dropna()
    baz = float((tum > 0).mean()) if yukari else float((tum < 0).mean())
    return satirlar, baz, m


def test_yillik(iddia, a, esik_carpani=1.0):
    k = iddia["kosul"]
    y = a.resample("YE").last()
    yr = (100 * (y / y.shift(1) - 1)).dropna()
    yr.index = yr.index.year
    if a.index[-1].month != 12:
        yr = yr[yr.index < a.index[-1].year]
    n, esik = k["yil_sayisi"], k["esik_yuzde"] * esik_carpani
    yukari = iddia["sonuc"]["yon"] == "yukselis"
    satirlar = []
    yillar = list(yr.index)
    for i in range(n, len(yillar)):
        onceki = yr.iloc[i - n:i]
        if not all(yillar[i - n + j] == yillar[i] - n + j for j in range(n)):
            continue
        ok = (onceki > esik).all() if k.get("yon", "uzeri") == "uzeri" else (onceki < -esik).all()
        if not ok:
            continue
        r = float(yr.iloc[i])
        satirlar.append({"tarih": str(yillar[i]), "getiri": round(r, 2), "tuttu": bool(r > 0) if yukari else bool(r < 0), "deger": [round(float(x), 1) for x in onceki]})
    baz = float((yr > 0).mean()) if yukari else float((yr < 0).mean())
    return satirlar, baz, yr


def test_periyodik(iddia, a):
    k = iddia["kosul"]
    dd = 100 * (a / a.cummax() - 1)
    yil, esik = k["pencere_yil"], k["esik_yuzde"]
    sonuc = []
    bas = a.index[0]
    while bas + pd.DateOffset(years=yil) <= a.index[-1]:
        p = a[(a.index >= bas) & (a.index < bas + pd.DateOffset(years=yil))]
        en_kotu = float((100 * (p / p.cummax() - 1)).min())
        sonuc.append({"tarih": f"{bas.year}-{bas.year + yil - 1}", "getiri": round(en_kotu, 1), "tuttu": bool(en_kotu <= -esik)})
        bas = bas + pd.DateOffset(years=1)
    bolumler = []
    altinda = False
    for t, v in dd.items():
        if v <= -esik and not altinda:
            bolumler.append(t.strftime("%Y-%m"))
            altinda = True
        elif v > -esik / 3:
            altinda = False
    son = bolumler[-1] if bolumler else None
    return sonuc, bolumler, son, float(dd.iloc[-1])


def ozet_sonuc(satirlar, iddia, baz, bagimsiz=None):
    n = len(satirlar)
    k = sum(1 for s in satirlar if s["tuttu"])
    oran = k / n if n else None
    nb = bagimsiz if bagimsiz is not None else n
    return {"olay_sayisi": n, "bagimsiz_olay": nb, "tutan": k, "tarihsel_oran": None if oran is None else round(oran, 3), "guven_araligi": wilson(k, n) if n else None,
            "baz_oran": round(baz, 3) if baz is not None else None, "fark_iddia": None if oran is None else round(iddia["iddia_olasiligi"] - oran, 3),
            "uyari": bool(oran is not None and abs(iddia["iddia_olasiligi"] - oran) > FARK_UYARI), "guven": round(nb / (nb + GUVEN_SABITI), 3) if nb else 0.0}


def simdi_aktif(iddia, a, m, yr):
    k = iddia["kosul"]
    if k["tip"] == "ust_uste_yillik_getiri":
        bugun = a.index[-1]
        hedef_yil = (bugun + pd.Timedelta(days=182)).year
        y = a.resample("YE").last()
        getiriler = []
        gecici = False
        for yl in range(hedef_yil - k["yil_sayisi"], hedef_yil):
            son = y[y.index.year == yl]
            onceki = y[y.index.year == yl - 1]
            if son.empty or onceki.empty:
                return {"aktif": False, "neden": "veri_yok"}
            if yl == bugun.year:
                gecici = True
            getiriler.append(round(float(100 * (son.iloc[-1] / onceki.iloc[-1] - 1)), 1))
        esik = k["esik_yuzde"]
        ok = all(g > esik for g in getiriler) if k.get("yon", "uzeri") == "uzeri" else all(g < -esik for g in getiriler)
        return {"aktif": bool(ok), "hedef_yil": hedef_yil, "son_yillar": getiriler, "gecici": gecici}
    if m is None:
        return {"aktif": False}
    return {"aktif": bool(m.iloc[-1]), "son_ay": m.index[-1].strftime("%Y-%m")}


def test_et(iddia, veri, kutuphane):
    varlik = VARLIK_ADI[iddia["varlik"]]
    a = aylik_fiyat(veri, varlik)
    if a is None or len(a) < 36:
        return {"durum": "veri_yok"}
    k = iddia["kosul"]
    if k["tip"] == "periyodik_dusus":
        from src.veri import varliklar

        g, _ = varliklar.yukle(Path(veri), varlik)
        pencereler, bolumler, son, dd_simdi = test_periyodik(iddia, g if g is not None else a)
        oz = ozet_sonuc(pencereler, iddia, None, bagimsiz=max(1, len(pencereler) // k["pencere_yil"]))
        oz["bagimsiz_olay"] = len(bolumler)
        return {"durum": "ok", "veri_baslangic": a.index[0].strftime("%Y-%m"), "sonuc": oz, "olaylar": pencereler[-25:], "dusus_donemleri": bolumler, "son_dusus": son,
                "simdi": {"aktif": False, "zirveden": round(dd_simdi, 1), "son_dusustan_yil": round((a.index[-1] - pd.Timestamp(son + "-01")).days / 365.25, 1) if son else None}, "duyarlilik": []}
    if k["tip"] == "ust_uste_yillik_getiri":
        satirlar, baz, yr = test_yillik(iddia, a)
        duy = []
        for c in (0.5, 1.0, 1.5, 2.0):
            s2, _, _ = test_yillik(iddia, a, c)
            o2 = ozet_sonuc(s2, iddia, baz)
            duy.append({"esik": round(k["esik_yuzde"] * c, 1), "olay": o2["olay_sayisi"], "oran": o2["tarihsel_oran"]})
        return {"durum": "ok", "veri_baslangic": a.index[0].strftime("%Y-%m"), "sonuc": ozet_sonuc(satirlar, iddia, baz), "olaylar": satirlar, "simdi": simdi_aktif(iddia, a, None, yr), "duyarlilik": duy, "ufuk": "12"}
    r = test_aylik(iddia, a, veri, kutuphane)
    if r is None:
        return {"durum": "veri_yok"}
    satirlar, baz, m = r
    duy = []
    if "esik_yuzde" in k or ("esik" in k and k["esik"] != 0):
        for c in (0.5, 1.0, 1.5, 2.0):
            r2 = test_aylik(iddia, a, veri, kutuphane, c)
            if r2:
                o2 = ozet_sonuc(r2[0], iddia, baz)
                duy.append({"esik": round((k.get("esik_yuzde") or k.get("esik")) * c, 1), "olay": o2["olay_sayisi"], "oran": o2["tarihsel_oran"]})
    return {"durum": "ok", "veri_baslangic": a.index[0].strftime("%Y-%m"), "sonuc": ozet_sonuc(satirlar, iddia, baz), "olaylar": satirlar[-30:], "simdi": simdi_aktif(iddia, a, m, None), "duyarlilik": duy, "ufuk": UFUKLAR.get(iddia["sonuc"]["ay"])}


def etkin_agirlik(iddia, t):
    if iddia.get("durum") != "aktif" or not t or t.get("durum") != "ok" or iddia["kosul"]["tip"] == "periyodik_dusus":
        return 0.0
    return float(min(AGIRLIK_TAVAN, iddia.get("kullanici_agirligi", 0.5) * t["sonuc"]["guven"]))


def kullanilan_oran(iddia, t):
    oz = t["sonuc"]
    if oz["tarihsel_oran"] is None:
        return None, "veri_yok"
    if oz["uyari"] and iddia.get("uzman_gorusu") is not True:
        baz = oz["baz_oran"] if oz["baz_oran"] is not None else 0.5
        return round((oz["tutan"] + 2 * baz) / (oz["olay_sayisi"] + 2), 3), "tarihsel"
    return iddia["iddia_olasiligi"], "iddia"


def calistir(veri, kutuphane):
    iddialar = yukle(kutuphane)
    sonuc = []
    for i in iddialar:
        h = dogrula(i)
        if h:
            sonuc.append({"iddia": i, "durum": "gecersiz", "hatalar": h})
            continue
        try:
            t = test_et(i, veri, kutuphane)
        except Exception as e:
            t = {"durum": "hata", "hata": str(e)[:200]}
        w = etkin_agirlik(i, t)
        p, kaynak = kullanilan_oran(i, t) if t.get("durum") == "ok" and i["kosul"]["tip"] != "periyodik_dusus" else (None, None)
        sonuc.append({"iddia": i, "test": t, "etkin_agirlik": round(w, 3), "kullanilan_oran": p, "oran_kaynagi": kaynak, "durum": "ok"})
    cikti = {"uretim": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "iddialar": sonuc}
    yol = Path(kutuphane) / "bulgular" / "iddialar.json"
    yol.parent.mkdir(parents=True, exist_ok=True)
    yol.write_text(json.dumps(cikti, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    return cikti


def tahmine_uygula(tahminler, kutuphane, bant_dagilimi):
    from src.model import temel

    yol = Path(kutuphane) / "bulgular" / "iddialar.json"
    if not yol.exists():
        return {"durum": "yok"}
    veri = json.loads(yol.read_text(encoding="utf-8"))
    ozet = {"uygulanan": []}
    gruplar = {}
    for r in veri.get("iddialar", []):
        if r.get("durum") != "ok" or not r.get("etkin_agirlik") or r.get("kullanilan_oran") is None:
            continue
        t = r["test"]
        if not (t.get("simdi") or {}).get("aktif"):
            continue
        varlik = VARLIK_ADI[r["iddia"]["varlik"]]
        u = t.get("ufuk")
        if varlik not in tahminler or u not in tahminler[varlik]["ufuklar"]:
            continue
        p_yukari = r["kullanilan_oran"] if r["iddia"]["sonuc"]["yon"] == "yukselis" else 1 - r["kullanilan_oran"]
        gruplar.setdefault((varlik, u), []).append((r["iddia"]["id"], r["etkin_agirlik"], p_yukari))
    for (varlik, u), liste in gruplar.items():
        toplam = sum(w for _, w, _ in liste)
        olcek = min(1.0, AGIRLIK_TAVAN / toplam) if toplam else 0.0
        t = tahminler[varlik]["ufuklar"][u]
        q = np.array([t["kantiller"][str(k)] for k in temel.KANTILLER])
        p_model = float(t["yukselis_olasiligi"])
        p_yeni = p_model
        for _, w, p in liste:
            p_yeni = w * olcek * p + (1 - w * olcek) * p_yeni
        sd = max((q[-1] - q[0]) / 3.29, 1e-6)
        hedef = 1 - p_yeni
        mevcut = temel.cdf(q, 0.0)
        alt, ust = -KAYMA_TAVAN * sd, KAYMA_TAVAN * sd
        kayma = 0.0
        for _ in range(40):
            orta = (alt + ust) / 2
            if temel.cdf(q + orta, 0.0) > hedef:
                alt = orta
            else:
                ust = orta
        kayma = (alt + ust) / 2 if abs(mevcut - hedef) > 1e-4 else 0.0
        yeni = q + kayma
        fiyat = float(tahminler[varlik]["son_fiyat"])
        t["iddialar"] = {"liste": [{"id": i, "agirlik": round(w * olcek, 3), "p_yukselis": round(p, 3)} for i, w, p in liste], "p_once": round(p_model, 3), "p_sonra": round(p_yeni, 3), "kayma": round(kayma, 2)}
        t["yukselis_olasiligi"] = round(float(np.clip(p_yeni, 0.01, 0.99)), 3)
        if abs(kayma) > 1e-9:
            t["kantiller"] = {str(k): round(float(x), 2) for k, x in zip(temel.KANTILLER, yeni)}
            t["bantlar"] = temel.bant_olasiliklari(yeni)
            t["dagilim"] = bant_dagilimi(yeni, u)
            t["hedef_fiyat"] = {str(k): round(fiyat * (1 + x / 100), 2) for k, x in zip(temel.KANTILLER, yeni)}
        ozet["uygulanan"].append({"varlik": varlik, "ufuk": u, **t["iddialar"]})
    return ozet
