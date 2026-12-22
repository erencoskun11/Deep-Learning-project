import json
import re
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

KAYNAKLAR = {
    "fed_varlik": [("fred_fed_bilanco.csv", "FRED WALCL"), ("nyfed_soma.csv", "NY Fed SOMA (vekil)")],
    "tga": [("fred_tga.csv", "FRED WTREGEN"), ("hazine_tga.csv", "ABD Hazinesi DTS")],
    "ters_repo": [("fred_ters_repo.csv", "FRED RRPONTSYD"), ("nyfed_ters_repo.csv", "NY Fed")],
    "abd_m2": [("fred_m2.csv", "FRED M2SL")],
    "euro_m2": [("ecb_m2.csv", "ECB BSI")],
    "ecb_varlik": [("ecb_bilanco.csv", "ECB ILM")],
    "stablecoin": [("defillama_stablecoin.csv", "DefiLlama")],
}
ARALIK = {"fed_varlik": (300, 20000), "tga": (0.5, 3000), "ters_repo": (0.0, 4000), "abd_m2": (500, 60000), "euro_m2": (500, 40000), "ecb_varlik": (300, 15000), "stablecoin": (0.5, 3000)}
YAYIN_GECIKMESI = {"fed_varlik": 1, "tga": 1, "ters_repo": 1, "abd_m2": 56, "euro_m2": 58, "ecb_varlik": 3, "stablecoin": 1}
VARLIKLAR = ("nasdaq100", "sp500", "altin", "btc")
UFUK_GUN = {"3": 91, "6": 182, "12": 365}
GENISLEME = ["liquidity injection", "inject liquidity", "injects liquidity", "quantitative easing", "end qt", "ending qt", "end of qt", "end quantitative tightening", "end of quantitative tightening",
             "ending quantitative tightening", "halt qt", "stop qt", "slow qt", "taper qt", "balance sheet expansion", "expand balance sheet", "money printing", "stimulus", "easing", "rate cut", "rate cuts",
             "stablecoin inflows", "money supply grows", "money supply rises", "liquidity surge", "liquidity boost", "rrr cut", "reserve requirement cut"]
DARALMA = ["quantitative tightening", "balance sheet runoff", "runoff", "liquidity drain", "drain liquidity", "drains liquidity", "tightening", "liquidity crunch", "liquidity squeeze", "shrink balance sheet",
           "rate hike", "rate hikes", "tga rebuild", "money supply falls", "money supply shrinks", "stablecoin outflows", "liquidity crisis", "funding stress", "repo stress"]
LIKIDITE_ANAHTAR = re.compile(r"liquidit|quantitative (easing|tightening)|balance sheet|\bqt\b|\bqe\b|money supply|\bm2\b|stablecoin|repo market|reverse repo|bank reserves|money printing", re.IGNORECASE)


def _oku(yol):
    df = pd.read_csv(yol)
    t = pd.to_datetime(df.iloc[:, 0], errors="coerce")
    v = pd.to_numeric(df.iloc[:, -1], errors="coerce")
    s = pd.Series(v.to_numpy(), index=t).dropna()
    s = s[s.index.notna()]
    return s[~s.index.duplicated(keep="last")].sort_index()


def milyara(s, ad):
    alt, ust = ARALIK[ad]
    med = float(s[s > 0].median()) if (s > 0).any() else 0.0
    olcek = 1.0
    while med * olcek > ust and olcek > 1e-12:
        olcek /= 1000
    return s * olcek


def seri(veri, ad):
    for dosya, etiket in KAYNAKLAR[ad]:
        yol = Path(veri) / dosya
        if not yol.exists():
            continue
        try:
            s = _oku(yol)
        except (ValueError, KeyError, IndexError):
            continue
        if len(s) < 12:
            continue
        return milyara(s, ad), etiket
    return None, None


def gunluk(s):
    if s is None:
        return None
    return s.resample("D").last().ffill()


def tablo(veri):
    ham, kaynak = {}, {}
    for ad in KAYNAKLAR:
        s, k = seri(veri, ad)
        if s is not None:
            ham[ad], kaynak[ad] = s, k
    g = {}
    if "fed_varlik" in ham:
        fed = gunluk(ham["fed_varlik"])
        tga = gunluk(ham["tga"]).reindex(fed.index).ffill().bfill() if "tga" in ham else None
        rrp = gunluk(ham["ters_repo"]).reindex(fed.index).ffill().fillna(0.0) if "ters_repo" in ham else pd.Series(0.0, index=fed.index)
        if tga is not None:
            g["net_likidite"] = (fed - tga - rrp).dropna()
            kaynak["net_likidite"] = "Fed varlıkları − TGA − ters repo"
        else:
            g["net_likidite"] = (fed - rrp).dropna()
            kaynak["net_likidite"] = "Fed varlıkları − ters repo (TGA yok)"
        g["fed_varlik"] = fed
    if "abd_m2" in ham:
        g["abd_m2"] = ham["abd_m2"]
    if "euro_m2" in ham:
        eur = _eurusd(veri)
        if eur is not None:
            aylik_kur = eur.resample("MS").mean()
            e = ham["euro_m2"]
            e.index = e.index.to_period("M").to_timestamp()
            g["euro_m2_usd"] = (e * aylik_kur.reindex(e.index)).dropna()
            kaynak["euro_m2_usd"] = "ECB M2 × EURUSD"
    if "abd_m2" in g and "euro_m2_usd" in g:
        a = g["abd_m2"].copy()
        a.index = a.index.to_period("M").to_timestamp()
        g["kuresel_m2"] = (a + g["euro_m2_usd"]).dropna()
        kaynak["kuresel_m2"] = "ABD M2 + Euro Bölgesi M2 (USD)"
    if "ecb_varlik" in ham and "fed_varlik" in ham:
        eur = _eurusd(veri)
        if eur is not None:
            e = gunluk(ham["ecb_varlik"])
            kur = gunluk(eur).reindex(e.index).ffill().bfill()
            ecb_usd = (e * kur).dropna()
            fed = g["fed_varlik"].reindex(ecb_usd.index).ffill()
            g["kuresel_mb"] = (fed + ecb_usd).dropna()
            kaynak["kuresel_mb"] = "Fed + ECB bilançosu (USD)"
    if "stablecoin" in ham:
        st = ham["stablecoin"]
        g["stablecoin"] = st[st >= ARALIK["stablecoin"][0]]
    return g, kaynak


def _eurusd(veri):
    yol = Path(veri) / "yf_eurusd.csv"
    if not yol.exists():
        return None
    df = pd.read_csv(yol, usecols=["tarih", "kapanis"])
    return pd.Series(pd.to_numeric(df["kapanis"], errors="coerce").to_numpy(), index=pd.to_datetime(df["tarih"])).dropna()


def bilinen(s, ad, tarihler):
    if s is None:
        return pd.Series(np.nan, index=tarihler)
    gecikme = YAYIN_GECIKMESI.get(ad, 1)
    if ad in ("abd_m2", "euro_m2", "euro_m2_usd", "kuresel_m2"):
        gecikme = YAYIN_GECIKMESI.get("euro_m2" if ad.startswith("euro") else "abd_m2", 56)
        kayik = s.copy()
        kayik.index = kayik.index + pd.offsets.MonthEnd(0) + pd.Timedelta(days=gecikme - 28)
    else:
        kayik = s.copy()
        kayik.index = kayik.index + pd.Timedelta(days=gecikme)
    kayik = kayik[~kayik.index.duplicated(keep="last")].sort_index()
    return kayik.reindex(kayik.index.union(tarihler)).ffill().reindex(tarihler)


def degisim(s, gun):
    g = s.resample("D").last().ffill()
    return 100 * (g / g.shift(gun) - 1)


def sinyaller(veri, tarihler):
    g, _ = tablo(veri)
    tarihler = pd.DatetimeIndex(tarihler)
    cikti = pd.DataFrame(index=tarihler)
    if "net_likidite" in g:
        cikti["likidite_net13h"] = bilinen(degisim(g["net_likidite"], 91), "net_likidite", tarihler)
    if "abd_m2" in g:
        m = g["abd_m2"].copy()
        m.index = m.index.to_period("M").to_timestamp()
        cikti["likidite_m2_yillik"] = bilinen(100 * (m / m.shift(12) - 1), "abd_m2", tarihler)
    if "kuresel_m2" in g:
        k = g["kuresel_m2"]
        cikti["likidite_kuresel_6a"] = bilinen(100 * (k / k.shift(6) - 1), "kuresel_m2", tarihler)
    if "euro_m2_usd" in g:
        e = g["euro_m2_usd"]
        cikti["likidite_euro_m2_yillik"] = bilinen(100 * (e / e.shift(12) - 1), "euro_m2_usd", tarihler)
    if "kuresel_mb" in g:
        cikti["likidite_kuresel_mb13h"] = bilinen(degisim(g["kuresel_mb"], 91), "ecb_varlik", tarihler)
    if "stablecoin" in g:
        cikti["likidite_stable30"] = bilinen(degisim(g["stablecoin"], 30), "stablecoin", tarihler)
        cikti["likidite_stable90"] = bilinen(degisim(g["stablecoin"], 90), "stablecoin", tarihler)
    return cikti


def _desen(x):
    return re.compile(r"\b" + re.escape(x) + r"\b")


GENISLEME_DESEN = [_desen(x) for x in sorted(GENISLEME, key=len, reverse=True)]
DARALMA_DESEN = [_desen(x) for x in DARALMA]


def likidite_durusu(metin):
    m = " " + metin.lower() + " "
    if not LIKIDITE_ANAHTAR.search(m):
        return None
    g = 0
    for d_ in GENISLEME_DESEN:
        m, n = d_.subn(" ", m)
        g += n
    d = sum(len(d_.findall(m)) for d_ in DARALMA_DESEN)
    return "genisleme" if g > d else ("daralma" if d > g else None)


def haber_durusu(haber_dizini, gun=30):
    yol = Path(haber_dizini) / "basliklar_puanli.csv"
    if not yol.exists():
        return {"durum": "veri_yok"}
    p = pd.read_csv(yol, usecols=lambda c: c in {"tarih", "baslik", "ozet", "baglanti"}).fillna("")
    p["_t"] = pd.to_datetime(p["tarih"], errors="coerce")
    son = p[p["_t"] > p["_t"].max() - pd.Timedelta(days=gun)]
    sayac = {"genisleme": 0, "daralma": 0}
    ornek = {"genisleme": [], "daralma": []}
    for _, r in son.sort_values("_t", ascending=False).iterrows():
        d = likidite_durusu(f"{r['baslik']}. {r['ozet']}")
        if d:
            sayac[d] += 1
            if len(ornek[d]) < 5:
                ornek[d].append({"tarih": str(r["tarih"])[:10], "baslik": r["baslik"], "baglanti": r.get("baglanti", "")})
    n = sayac["genisleme"] + sayac["daralma"]
    return {"durum": "ok" if n else "yetersiz", "gun": gun, **sayac, "ton": round((sayac["genisleme"] - sayac["daralma"]) / n, 3) if n else None, "ornekler": ornek}


def rejim_analizi(veri, g):
    from src.veri import varliklar

    if "net_likidite" not in g and "abd_m2" not in g:
        return {}
    sonuc = {}
    olcu = {}
    if "net_likidite" in g:
        olcu["net_likidite"] = degisim(g["net_likidite"], 91)
    if "abd_m2" in g:
        m = g["abd_m2"].copy()
        m.index = m.index.to_period("M").to_timestamp()
        olcu["abd_m2"] = (100 * (m / m.shift(12) - 1)).resample("D").ffill()
    if "stablecoin" in g:
        olcu["stablecoin"] = degisim(g["stablecoin"], 90)
    for a in VARLIKLAR:
        s, meta = varliklar.yukle(Path(veri), a)
        if s is None or meta.get("frekans") != "gunluk":
            continue
        k = s.resample("D").last().ffill()
        sonuc[a] = {}
        for ad, o in olcu.items():
            ortak = o.reindex(k.index).dropna()
            if len(ortak) < 365:
                continue
            ornek = ortak.iloc[::7]
            satir = {}
            for u, gun in UFUK_GUN.items():
                ileri = (100 * (k.shift(-gun) / k - 1)).reindex(ornek.index)
                d = pd.DataFrame({"o": ornek, "r": ileri}).dropna()
                if len(d) < 50:
                    continue
                art, azal = d[d["o"] > 0]["r"], d[d["o"] <= 0]["r"]
                satir[u] = {"artarken": {"n": int(len(art)), "ortalama": round(float(art.mean()), 2) if len(art) else None, "pozitif": round(float((art > 0).mean()), 3) if len(art) else None},
                            "azalirken": {"n": int(len(azal)), "ortalama": round(float(azal.mean()), 2) if len(azal) else None, "pozitif": round(float((azal > 0).mean()), 3) if len(azal) else None}}
            if satir:
                sonuc[a][ad] = satir
    return sonuc


ONCULUK_GECIKMELERI = (0, 4, 8, 13, 17, 26)
ONCULUK_UFUK_HAFTA = 13
KILITLI = pd.Timestamp("2025-01-01")
HABER_ESIK = 1.0


def olcu_serileri(g):
    olcu = {}
    if "net_likidite" in g:
        olcu["net_likidite"] = degisim(g["net_likidite"], 91)
    if "kuresel_mb" in g:
        olcu["kuresel_mb"] = degisim(g["kuresel_mb"], 91)
    if "abd_m2" in g:
        m = g["abd_m2"].copy()
        m.index = m.index.to_period("M").to_timestamp()
        olcu["abd_m2"] = (100 * (m / m.shift(12) - 1)).resample("D").ffill()
    if "euro_m2_usd" in g:
        e = g["euro_m2_usd"]
        olcu["euro_m2_usd"] = (100 * (e / e.shift(12) - 1)).resample("D").ffill()
    if "stablecoin" in g:
        olcu["stablecoin"] = degisim(g["stablecoin"], 90)
    return olcu


def sira_korelasyonu(x, y):
    if len(x) < 30:
        return None
    return float(pd.Series(x).rank().corr(pd.Series(y).rank()))


def onculuk_analizi(veri, g):
    from src.veri import varliklar

    olcu = olcu_serileri(g)
    sonuc = {}
    for a in VARLIKLAR:
        s, meta = varliklar.yukle(Path(veri), a)
        if s is None or meta.get("frekans") != "gunluk":
            continue
        k = s.resample("W-FRI").last().dropna()
        ileri = 100 * (k.shift(-ONCULUK_UFUK_HAFTA) / k - 1)
        sonuc[a] = {}
        for ad, o in olcu.items():
            ow = o.resample("W-FRI").last()
            satirlar = []
            for L in ONCULUK_GECIKMELERI:
                x = ow.shift(L).reindex(k.index)
                d = pd.DataFrame({"x": x, "y": ileri}).dropna()
                if len(d) < 104:
                    continue
                sec, kil = d[d.index < KILITLI - pd.Timedelta(weeks=ONCULUK_UFUK_HAFTA)], d[d.index >= KILITLI]
                satirlar.append({"gecikme_hafta": L, "korelasyon": None if sira_korelasyonu(sec["x"], sec["y"]) is None else round(sira_korelasyonu(sec["x"], sec["y"]), 3),
                                 "korelasyon_kilitli": None if sira_korelasyonu(kil["x"], kil["y"]) is None else round(sira_korelasyonu(kil["x"], kil["y"]), 3),
                                 "n": int(len(sec)), "n_bagimsiz": int(len(sec) // ONCULUK_UFUK_HAFTA),
                                 "artarken": round(float(sec[sec["x"] > 0]["y"].mean()), 2) if (sec["x"] > 0).any() else None,
                                 "azalirken": round(float(sec[sec["x"] <= 0]["y"].mean()), 2) if (sec["x"] <= 0).any() else None,
                                 "ilk": sec.index[0].strftime("%Y-%m") if len(sec) else None})
            satirlar = [r for r in satirlar if r["korelasyon"] is not None]
            if not satirlar:
                continue
            en = max(satirlar, key=lambda r: abs(r["korelasyon"]))
            esik = 2 / np.sqrt(max(en["n_bagimsiz"], 1))
            ayni_yon = en["korelasyon_kilitli"] is not None and np.sign(en["korelasyon_kilitli"]) == np.sign(en["korelasyon"])
            sonuc[a][ad] = {"gecikmeler": satirlar, "en_iyi": en, "anlamli": bool(abs(en["korelasyon"]) > esik), "esik": round(float(esik), 3), "kilitli_ayni_yon": bool(ayni_yon),
                            "simdi": None if o.dropna().empty else round(float(o.dropna().iloc[-1]), 2), "simdi_gecikmeli": None if ow.dropna().shape[0] <= en["gecikme_hafta"] else round(float(ow.dropna().iloc[-1 - en["gecikme_hafta"]]), 2)}
    return sonuc


def haber_olay_analizi(veri, haber_dizini):
    from src.haber import ton_gecmisi
    from src.veri import varliklar

    if not haber_dizini:
        return {"durum": "veri_yok"}
    ozl = ton_gecmisi.ozellikler(ton_gecmisi.gunluk_tablo(haber_dizini))
    if ozl.empty or "likidite_ton30" not in ozl:
        return {"durum": "veri_yok"}
    z = ozl["likidite_ton30"].dropna()
    sonuc = {"durum": "ok", "ilk": z.index[0].strftime("%Y-%m"), "simdi": round(float(z.iloc[-1]), 2), "varliklar": {}}
    for yon, kosul in (("olumlu", z > HABER_ESIK), ("olumsuz", z < -HABER_ESIK)):
        tarihler, son = [], None
        for t in z.index[kosul.to_numpy()]:
            if son is None or (t - son).days >= 30:
                tarihler.append(t)
                son = t
        sonuc[f"{yon}_olay"] = len(tarihler)
        for a in VARLIKLAR:
            s, _ = varliklar.yukle(Path(veri), a)
            if s is None:
                continue
            k = s.resample("D").last().ffill()
            for u, gun in (("1", 30), ("3", 91)):
                r = []
                for t in tarihler:
                    if t + pd.Timedelta(days=gun) <= k.index[-1] and t in k.index:
                        r.append(float(100 * (k.loc[t + pd.Timedelta(days=gun)] / k.loc[t] - 1)))
                taban = (100 * (k.shift(-gun) / k - 1)).loc[z.index[0]:].dropna()
                sonuc["varliklar"].setdefault(a, {})[f"{yon}_{u}a"] = {"n": len(r), "ortalama": round(float(np.mean(r)), 2) if r else None, "pozitif": round(float(np.mean(np.array(r) > 0)), 3) if r else None,
                                                                      "normal": round(float(taban.mean()), 2) if len(taban) else None}
    return sonuc


def ozet(veri, haber_dizini=None, kutuphane=None):
    g, kaynak = tablo(veri)
    gostergeler = {}
    for ad, s in g.items():
        if ad == "fed_varlik":
            continue
        s = s.dropna()
        if s.empty:
            continue
        aylik = s.resample("MS").last().dropna()
        son = float(s.iloc[-1])
        yil_once = s[s.index <= s.index[-1] - pd.Timedelta(days=365)]
        ceyrek_once = s[s.index <= s.index[-1] - pd.Timedelta(days=91)]
        gostergeler[ad] = {
            "kaynak": kaynak.get(ad), "son_tarih": s.index[-1].strftime("%Y-%m-%d"), "son": round(son, 1),
            "yillik": round(100 * (son / float(yil_once.iloc[-1]) - 1), 2) if len(yil_once) else None,
            "ceyreklik": round(100 * (son / float(ceyrek_once.iloc[-1]) - 1), 2) if len(ceyrek_once) else None,
            "seri": {"tarih": [x.strftime("%Y-%m") for x in aylik.index], "deger": [round(float(x), 1) for x in aylik.to_numpy()],
                     "yillik": [None if pd.isna(x) else round(float(x), 2) for x in (100 * (aylik / aylik.shift(12) - 1)).to_numpy()]},
        }
    cikti = {"uretim": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "gostergeler": gostergeler, "eksik": [a for a in ("net_likidite", "kuresel_mb", "abd_m2", "euro_m2_usd", "stablecoin") if a not in g],
             "rejim": rejim_analizi(veri, g), "haber": haber_durusu(haber_dizini) if haber_dizini else None,
             "onculuk": onculuk_analizi(veri, g), "haber_olaylari": haber_olay_analizi(veri, haber_dizini)}
    if kutuphane:
        yol = Path(kutuphane) / "bulgular" / "makro_tahmin.json"
        if yol.exists():
            m = json.loads(yol.read_text(encoding="utf-8")).get("hedefler", {})
            cikti["tahmin"] = {k: v for k, v in m.items() if k.startswith("likidite_")}
    return cikti


def calistir(veri, haber_dizini, kutuphane):
    c = ozet(veri, haber_dizini, kutuphane)
    yol = Path(kutuphane) / "bulgular" / "likidite.json"
    yol.parent.mkdir(parents=True, exist_ok=True)
    yol.write_text(json.dumps(c, ensure_ascii=False, indent=1), encoding="utf-8")
    return c
