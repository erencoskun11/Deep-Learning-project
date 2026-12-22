import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

BASLANGIC = pd.Period("1973-01", "M")
ILK_ANALOG_AYI = pd.Period("1988-01", "M")
MIN_GECMIS_AY = 120
ANALOG_SAYISI = 5
OLASILIK_ANALOG_SAYISI = 10
ANALOG_ARALIK_AY = 12
UFUK_AY = 12
YUMUSATMA = 0.2

SENARYOLAR = {
    "risk_istahi_devam": {"ad": "Risk iştahı devam", "sp": 1, "altin": -1},
    "likidite_her_sey_yukselir": {"ad": "Her şey yükselir (likidite)", "sp": 1, "altin": 1},
    "riskten_kacis": {"ad": "Riskten kaçış", "sp": -1, "altin": 1},
    "sikilasma_her_sey_duser": {"ad": "Her şey düşer (sıkılaşma)", "sp": -1, "altin": -1},
}

GRUPLAR = {
    "faiz": ["y10", "y10_deg", "reel10", "y10_d3", "reel10_d3"],
    "enflasyon": ["enf", "enf_ivme", "enf_d3"],
    "risk_istahi": ["vix_vekil", "sp_vol", "sp_dd", "vix_vekil_d3", "sp_dd_d3"],
    "hisse_trend": ["sp_get12", "sp_get3"],
}
OZELLIKLER = [f for g in GRUPLAR.values() for f in g]
EK_SUTUNLAR = ["altin_get12", "altin_reel_sapma", "dolar_get12", "petrol_get12", "vix"]
GECMIS_PENCERE_AY = 3
VARLIKLAR = ("sp", "ndx", "altin", "btc")
MIN_VARLIK_ANALOG = 3
AGIRLIK = pd.Series({f: 1.0 / len(g) for g in GRUPLAR.values() for f in g})


def aylik(df, tarih, deger):
    s = df[[tarih, deger]].dropna()
    s.index = pd.PeriodIndex(pd.to_datetime(s[tarih]), freq="M")
    return s[deger].astype(float).groupby(level=0).mean()


def veri_oku(VERI):
    altin = aylik(pd.read_csv(VERI / "altin.csv"), "Date", "Price")
    sp = aylik(pd.read_csv(VERI / "sp500.csv"), "Date", "SP500")
    cpi = aylik(pd.read_csv(VERI / "cpi.csv"), "Date", "Index")
    y10 = aylik(pd.read_csv(VERI / "y10.csv"), "Date", "Rate")
    wti = aylik(pd.read_csv(VERI / "wti.csv"), "Date", "Price")
    vix = aylik(pd.read_csv(VERI / "vix.csv"), "DATE", "CLOSE")
    kur = pd.read_csv(VERI / "kur.csv")
    kur["Date"] = pd.PeriodIndex(pd.to_datetime(kur["Date"]), freq="M")
    kur = kur.pivot_table(index="Date", columns="Country", values="Exchange rate")
    eur = kur["Germany"].where(kur.index < pd.Period("1999-01", "M"), kur["Euro"] * 1.95583)
    sepet = pd.concat([kur["Japan"], kur["Canada"], kur["Switzerland"], kur["United Kingdom"], eur], axis=1)
    dolar = np.exp(np.log(sepet).mean(axis=1, skipna=False))
    df = pd.DataFrame({"altin": altin, "sp": sp, "cpi": cpi, "y10": y10, "wti": wti, "vix": vix, "dolar": dolar})
    for ad, anahtar in (("ndx", "nasdaq100"), ("btc", "btc")):
        df[ad] = gunlukten_aylik(VERI, anahtar).reindex(df.index)
    return df


def gunlukten_aylik(VERI, anahtar):
    from src.veri import varliklar

    try:
        s, meta = varliklar.yukle(Path(VERI), anahtar)
    except Exception:
        s, meta = None, None
    if s is None or meta.get("vekil") or meta.get("frekans") != "gunluk":
        return pd.Series(dtype=float)
    s = s.copy()
    s.index = pd.PeriodIndex(s.index, freq="M")
    return s.groupby(level=0).mean()


def ozellik_uret(h):
    o = pd.DataFrame(index=h.index)
    o["enf"] = 100 * (h["cpi"] / h["cpi"].shift(12) - 1)
    o["enf_ivme"] = o["enf"] - o["enf"].shift(12)
    o["y10"] = h["y10"]
    o["y10_deg"] = h["y10"] - h["y10"].shift(12)
    o["reel10"] = o["y10"] - o["enf"]
    getiri = np.log(h["sp"]).diff()
    o["sp_get12"] = 100 * (h["sp"] / h["sp"].shift(12) - 1)
    o["sp_dd"] = 100 * (h["sp"] / h["sp"].cummax() - 1)
    o["sp_vol"] = getiri.rolling(12).std() * np.sqrt(12) * 100
    o["altin_get12"] = 100 * (h["altin"] / h["altin"].shift(12) - 1)
    reel_altin = np.log(h["altin"] / h["cpi"])
    o["altin_reel_sapma"] = 100 * (reel_altin - reel_altin.rolling(120, min_periods=60).mean())
    o["dolar_get12"] = 100 * (h["dolar"] / h["dolar"].shift(12) - 1)
    o["petrol_get12"] = 100 * (h["wti"] / h["wti"].shift(12) - 1)
    o["vix"] = h["vix"]
    o["sp_get3"] = 100 * (h["sp"] / h["sp"].shift(3) - 1)
    ortak = o[["vix", "sp_vol"]].dropna()
    egim, kesme = np.polyfit(ortak["sp_vol"], ortak["vix"], 1) if len(ortak) > 24 else (1.0, 0.0)
    o["vix_vekil"] = o["vix"].fillna(kesme + egim * o["sp_vol"])
    for f in ("y10", "reel10", "enf", "vix_vekil", "sp_dd"):
        o[f"{f}_d3"] = o[f] - o[f].shift(GECMIS_PENCERE_AY)
    for ad in VARLIKLAR:
        seri = h[ad] if ad in h else pd.Series(np.nan, index=h.index)
        for u in (3, 6, 12):
            o[f"ileri_{ad}_{u}a"] = 100 * (seri.shift(-u) / seri - 1)
    o["ileri_y10_12a"] = h["y10"].shift(-12) - h["y10"]
    o["ileri_enf_12a"] = o["enf"].shift(-12) - o["enf"]
    tam = o[OZELLIKLER].notna().all(axis=1)
    son_tam = o.index[tam].max()
    return o.loc[(o.index >= BASLANGIC) & (o.index <= son_tam)]


def mesafeler(z, hedef):
    fark = (z[OZELLIKLER] - hedef[OZELLIKLER]) ** 2
    return np.sqrt((fark * AGIRLIK).sum(axis=1) / AGIRLIK.sum())


def grup_farklari(z_hedef, z_aday):
    return {g: float(np.mean([abs(z_aday[f] - z_hedef[f]) for f in fl])) for g, fl in GRUPLAR.items()}


def analog_sec(m, k=ANALOG_SAYISI):
    secilen = []
    for ay in m.sort_values().index:
        if all(abs((ay - s).n) > ANALOG_ARALIK_AY for s in secilen):
            secilen.append(ay)
        if len(secilen) == k:
            break
    return secilen


def ay_icin_analog(o, t, k=ANALOG_SAYISI):
    gecmis = o.loc[o.index <= t, OZELLIKLER]
    if len(gecmis) < MIN_GECMIS_AY:
        return None
    ort, std = gecmis.mean(), gecmis.std()
    z = (gecmis - ort) / std
    adaylar = z.loc[z.index <= t - UFUK_AY]
    m = mesafeler(adaylar, z.loc[t])
    analoglar = analog_sec(m, k)
    return z, m, analoglar


def senaryo_ata(o, ay):
    sp, al = o.loc[ay, "ileri_sp_12a"], o.loc[ay, "ileri_altin_12a"]
    for anahtar, s in SENARYOLAR.items():
        if np.sign(sp) == s["sp"] and np.sign(al) == s["altin"]:
            return anahtar
    return "sikilasma_her_sey_duser" if sp <= 0 and al <= 0 else ("riskten_kacis" if sp <= 0 else "likidite_her_sey_yukselir")


def senaryo_olasiliklari(o, m, analoglar):
    w = pd.Series({a: 1.0 / (m[a] + 1e-6) for a in analoglar})
    w = w / w.sum()
    atama = {a: senaryo_ata(o, a) for a in analoglar}
    return {s: float(sum(w[a] for a in analoglar if atama[a] == s)) for s in SENARYOLAR}, atama, w


def senaryo_aciklamasi(o, z, t, analoglar, atama, w):
    sonuc = {}
    for s, tanim in SENARYOLAR.items():
        uye = [a for a in analoglar if atama[a] == s]
        diger = [a for a in analoglar if atama[a] != s]
        p = float(sum(w[a] for a in uye))
        kayit = {"ad": tanim["ad"], "olasilik": round(p, 3), "olasilik_duzeltilmis": round((p + YUMUSATMA / len(SENARYOLAR)) / (1 + YUMUSATMA), 3), "donemler": [str(a) for a in uye], "destekleyen": [], "zayiflatan": [], "tipik_sonuc": {}}
        if uye:
            wu = w[uye] / w[uye].sum()
            for kol in ["ileri_sp_3a", "ileri_sp_12a", "ileri_altin_3a", "ileri_altin_12a", "ileri_y10_12a", "ileri_enf_12a"]:
                kayit["tipik_sonuc"][kol] = round(float((o.loc[uye, kol] * wu).sum()), 2)
        if uye and diger:
            zu = (z.loc[uye, OZELLIKLER].T * (w[uye] / w[uye].sum())).T.sum()
            zd = (z.loc[diger, OZELLIKLER].T * (w[diger] / w[diger].sum())).T.sum()
            skor = (z.loc[t, OZELLIKLER] - zd).abs() - (z.loc[t, OZELLIKLER] - zu).abs()
            for f in skor.sort_values(ascending=False).index[:2]:
                if skor[f] > 0.15:
                    kayit["destekleyen"].append({"gosterge": f, "bugun_z": round(float(z.loc[t, f]), 2), "senaryo_z": round(float(zu[f]), 2), "diger_z": round(float(zd[f]), 2)})
            for f in skor.sort_values().index[:2]:
                if skor[f] < -0.15:
                    kayit["zayiflatan"].append({"gosterge": f, "bugun_z": round(float(z.loc[t, f]), 2), "senaryo_z": round(float(zu[f]), 2), "diger_z": round(float(zd[f]), 2)})
        sonuc[s] = kayit
    return sonuc


def analog_karsilastirma(z, t, analoglar):
    aylar = [t] + list(analoglar)
    matris = {}
    for a in aylar:
        matris[str(a)] = {str(b): round(float(np.sqrt((((z.loc[a, OZELLIKLER] - z.loc[b, OZELLIKLER]) ** 2) * AGIRLIK).sum() / AGIRLIK.sum())), 3) for b in aylar}
    ciftler = [(str(a), str(b), matris[str(a)][str(b)]) for i, a in enumerate(analoglar) for b in analoglar[i + 1:]]
    en_farkli = max(ciftler, key=lambda c: c[2])
    en_yakin = min(ciftler, key=lambda c: c[2])
    ayristirici = {}
    for f in OZELLIKLER:
        ayristirici[f] = round(float(z.loc[list(analoglar), f].std()), 3)
    return {"matris": matris, "en_farkli_cift": list(en_farkli), "en_yakin_cift": list(en_yakin), "analoglar_arasi_yayilim": dict(sorted(ayristirici.items(), key=lambda x: -x[1]))}


def ileri_ozet(o, analoglar, m):
    w = pd.Series({a: 1.0 / (m[a] + 1e-6) for a in analoglar})
    w = w / w.sum()
    ozet = {}
    for kol in [c for c in o.columns if c.startswith("ileri_") and not c.startswith(("ileri_ndx", "ileri_btc"))]:
        v = o.loc[analoglar, kol]
        ozet[f"analog_{kol[6:]}_ort"] = float((v * w).sum())
        if kol.startswith(("ileri_sp", "ileri_altin")):
            ozet[f"analog_{kol[6:]}_yukselis_orani"] = float((v > 0).mean())
    return ozet


def zaman_serisi_ozellikleri(o):
    satirlar = []
    for t in o.index[o.index >= ILK_ANALOG_AYI]:
        sonuc = ay_icin_analog(o, t)
        if sonuc is None:
            continue
        z, m, analoglar = sonuc
        satir = {"ay": str(t), "analog_mesafe_min": float(m[analoglar[0]]), "analog_mesafe_ort5": float(m[analoglar].mean())}
        for g, d in grup_farklari(z.loc[t], z.loc[analoglar[0]]).items():
            satir[f"analog1_grup_fark_{g}"] = d
        satir.update(ileri_ozet(o, analoglar, m))
        satir["analog_aylari"] = ";".join(str(a) for a in analoglar)
        genis = analog_sec(m, OLASILIK_ANALOG_SAYISI)
        olas, _, _ = senaryo_olasiliklari(o, m, genis)
        for s, p in olas.items():
            satir[f"senaryo_olasilik_{s}"] = p
        satirlar.append(satir)
    df = pd.DataFrame(satirlar).set_index("ay")
    gecmis_min = df["analog_mesafe_min"].expanding().apply(lambda s: (s.iloc[:-1] < s.iloc[-1]).mean() if len(s) > 1 else np.nan)
    df["benzersizlik_yuzdelik"] = gecmis_min
    return df


def etiket(d):
    return "çok benzer" if d < 0.5 else ("benzer" if d < 1.0 else "farklı")


def bugun_ozeti(o):
    t = o.index.max()
    z, m, analoglar = ay_icin_analog(o, t)
    tum = OZELLIKLER + EK_SUTUNLAR
    gecmis = o.loc[o.index <= t, tum]
    ozet = {
        "bugun": str(t),
        "ozellikler_bugun": {f: round(float(o.loc[t, f]), 2) for f in tum if pd.notna(o.loc[t, f])},
        "yuzdelik_bugun": {f: round(float((gecmis[f].dropna() < o.loc[t, f]).mean() * 100), 0) for f in tum if pd.notna(o.loc[t, f])},
        "z_bugun": {f: round(float((o.loc[t, f] - gecmis[f].mean()) / gecmis[f].std()), 2) for f in tum if pd.notna(o.loc[t, f])},
        "gruplar": GRUPLAR,
        "analoglar": [],
    }
    for a in analoglar:
        gf = grup_farklari(z.loc[t], z.loc[a])
        ozet["analoglar"].append({
            "ay": str(a),
            "mesafe": round(float(m[a]), 3),
            "grup_farki": {g: round(v, 2) for g, v in gf.items()},
            "grup_etiketi": {g: etiket(v) for g, v in gf.items()},
            "ozellikler_o_ay": {f: round(float(o.loc[a, f]), 2) for f in OZELLIKLER + EK_SUTUNLAR if pd.notna(o.loc[a, f])},
            "sonrasi": {k: round(float(o.loc[a, k]), 2) for k in o.columns if k.startswith("ileri_") and pd.notna(o.loc[a, k])},
        })
    ozet["analog_ozeti"] = {k: round(v, 3) for k, v in ileri_ozet(o, analoglar, m).items()}
    ozet["analog_karsilastirma"] = analog_karsilastirma(z, t, analoglar)
    genis = analog_sec(m, OLASILIK_ANALOG_SAYISI)
    _, atama, w = senaryo_olasiliklari(o, m, genis)
    ozet["olasilik_analoglari"] = [{"ay": str(a), "mesafe": round(float(m[a]), 3), "agirlik": round(float(w[a]), 3), "senaryo": atama[a], "sp_12a": round(float(o.loc[a, "ileri_sp_12a"]), 2), "altin_12a": round(float(o.loc[a, "ileri_altin_12a"]), 2)} for a in genis]
    ozet["senaryolar"] = senaryo_aciklamasi(o, z, t, genis, atama, w)
    ozet["yukselis_olasiligi_12a"] = {
        "sp": round(float(sum(w[a] for a in genis if o.loc[a, "ileri_sp_12a"] > 0)), 3),
        "altin": round(float(sum(w[a] for a in genis if o.loc[a, "ileri_altin_12a"] > 0)), 3),
    }
    ozet["yukselis_olasiligi_3a"] = {
        "sp": round(float(sum(w[a] for a in genis if o.loc[a, "ileri_sp_3a"] > 0)), 3),
        "altin": round(float(sum(w[a] for a in genis if o.loc[a, "ileri_altin_3a"] > 0)), 3),
    }
    ozet["bugune_uzaklik_tum_gecmis"] = {str(k): round(float(v), 3) for k, v in m.items()}
    return ozet


def calistir(VERI, KUTUPHANE):
    VERI, KUTUPHANE = Path(VERI), Path(KUTUPHANE)
    h = veri_oku(VERI)
    o = ozellik_uret(h)
    (KUTUPHANE / "ozellikler").mkdir(parents=True, exist_ok=True)
    (KUTUPHANE / "bulgular").mkdir(parents=True, exist_ok=True)
    durum = o[OZELLIKLER + EK_SUTUNLAR].copy()
    durum.index = durum.index.astype(str)
    durum.round(4).to_csv(KUTUPHANE / "ozellikler" / "durum_vektoru_aylik.csv", index_label="ay")
    analog = zaman_serisi_ozellikleri(o)
    analog.round(4).to_csv(KUTUPHANE / "ozellikler" / "analog_ozellikleri_aylik.csv", index_label="ay")
    ozet = bugun_ozeti(o)
    yol = KUTUPHANE / "bulgular" / f"donem_benzerligi_{ozet['bugun']}.json"
    yol.write_text(json.dumps(ozet, ensure_ascii=False, indent=2), encoding="utf-8")
    return ozet, analog


YOL_AY = 12


def grup_agirligi(gruplar):
    ozl = [f for g in gruplar for f in GRUPLAR[g]]
    return ozl, pd.Series({f: 1.0 / len(GRUPLAR[g]) for g in gruplar for f in GRUPLAR[g]})


def fiyat_yolu(seri, t, ay=YOL_AY):
    if t not in seri.index or pd.isna(seri.loc[t]):
        return None
    taban = seri.loc[t]
    yol = []
    for i in range(ay + 1):
        u = t + i
        yol.append(round(float(100 * (seri.loc[u] / taban - 1)), 2) if u in seri.index and pd.notna(seri.loc[u]) else None)
    return yol


def canli_analiz(h, o, t, gruplar=None, k=ANALOG_SAYISI):
    gruplar = [g for g in (gruplar or list(GRUPLAR)) if g in GRUPLAR] or list(GRUPLAR)
    gecmis = o.loc[o.index <= t, OZELLIKLER]
    if len(gecmis) < MIN_GECMIS_AY or t not in o.index:
        return None
    z = (gecmis - gecmis.mean()) / gecmis.std()
    ozl, agr = grup_agirligi(gruplar)
    adaylar = z.loc[z.index <= t - UFUK_AY, ozl]
    m = np.sqrt((((adaylar - z.loc[t, ozl]) ** 2) * agr).sum(axis=1) / agr.sum())
    analoglar = analog_sec(m, k)
    genis = analog_sec(m, max(OLASILIK_ANALOG_SAYISI, k))
    w = pd.Series({a: 1.0 / (m[a] + 1e-6) for a in genis})
    w = w / w.sum()
    olas, atama, _ = senaryo_olasiliklari(o, m, genis)
    tum = OZELLIKLER + EK_SUTUNLAR
    gecmis_tum = o.loc[o.index <= t, tum]

    def agirlikli(kol, yon=False):
        v = o.loc[genis, kol]
        gecerli = v.notna()
        if not gecerli.any():
            return None
        ww = w[gecerli] / w[gecerli].sum()
        return round(float(((v[gecerli] > 0).astype(float) * ww).sum() if yon else (v[gecerli] * ww).sum()), 3)

    def varlik_analoglari(varlik):
        kol = f"ileri_{varlik}_12a"
        if kol not in o:
            return [], [], None
        gecerli = m[o.loc[m.index, kol].notna().to_numpy()]
        if len(gecerli) < MIN_VARLIK_ANALOG:
            return [], [], None
        gv = analog_sec(gecerli, max(OLASILIK_ANALOG_SAYISI, k))
        ww = pd.Series({a: 1.0 / (gecerli[a] + 1e-6) for a in gv})
        return analog_sec(gecerli, k), gv, ww / ww.sum()

    tahmin, varlik_bilgi, varlik_analog = {}, {}, {}
    for varlik in VARLIKLAR:
        if varlik in ("sp", "altin"):
            ka, gv, wv = analoglar, genis, w
        else:
            ka, gv, wv = varlik_analoglari(varlik)
        varlik_analog[varlik] = ka
        if not gv:
            varlik_bilgi[varlik] = {"analog_sayisi": 0, "ilk_veri": None}
            continue
        ilk = h[varlik].first_valid_index() if varlik in h and h[varlik].notna().any() else None
        varlik_bilgi[varlik] = {"analog_sayisi": len(gv), "ilk_veri": str(ilk) if ilk is not None else None, "analoglar": [str(a) for a in ka]}
        for u in (3, 6, 12):
            kol = f"ileri_{varlik}_{u}a"
            v = o.loc[gv, kol]
            g_ = v.notna()
            if not g_.any():
                continue
            ww = wv[g_] / wv[g_].sum()
            tahmin[f"{varlik}_{u}a"] = {"yukselis": round(float(((v[g_] > 0).astype(float) * ww).sum()), 3), "ortalama": round(float((v[g_] * ww).sum()), 3), "en_kotu": round(float(v[g_].min()), 2), "en_iyi": round(float(v[g_].max()), 2), "n": int(g_.sum())}
    gercek = None
    if pd.notna(o.loc[t, "ileri_sp_12a"]):
        gercek = {k_: round(float(o.loc[t, k_]), 2) for k_ in o.columns if k_.startswith("ileri_") and pd.notna(o.loc[t, k_])}
        gercek["senaryo"] = senaryo_ata(o, t)
    yollar = {}
    for varlik in VARLIKLAR:
        if varlik not in h or not varlik_analog.get(varlik):
            continue
        yollar[varlik] = {"analoglar": [str(a) for a in varlik_analog[varlik]]}
        for a in varlik_analog[varlik]:
            yollar[varlik][str(a)] = fiyat_yolu(h[varlik], a)
        dizi = [y for a, y in yollar[varlik].items() if a != "analoglar" and y]
        yollar[varlik]["ortalama"] = [round(float(np.mean(x)), 2) if (x := [y[i] for y in dizi if y[i] is not None]) else None for i in range(YOL_AY + 1)]
        yollar[varlik]["gercek"] = fiyat_yolu(h[varlik], t)
    return {
        "ay": str(t), "gruplar": gruplar, "k": k,
        "bugun": {f: {"deger": round(float(o.loc[t, f]), 2), "z": round(float(z.loc[t, f]), 2) if f in z else None, "yuzdelik": round(float((gecmis_tum[f].dropna() < o.loc[t, f]).mean() * 100))} for f in tum if pd.notna(o.loc[t, f])},
        "analoglar": [{
            "ay": str(a), "mesafe": round(float(m[a]), 3),
            "grup_farki": {g: round(v, 2) for g, v in grup_farklari(z.loc[t], z.loc[a]).items()},
            "gostergeler": {f: round(float(o.loc[a, f]), 2) for f in OZELLIKLER if pd.notna(o.loc[a, f])},
            "sonrasi": {k_: round(float(o.loc[a, k_]), 2) for k_ in [f"ileri_{v}_{u}a" for v in VARLIKLAR for u in (3, 12)] + ["ileri_y10_12a", "ileri_enf_12a"] if k_ in o and pd.notna(o.loc[a, k_])},
            "senaryo": senaryo_ata(o, a),
        } for a in analoglar],
        "tahmin": tahmin, "varliklar": varlik_bilgi,
        "senaryolar": {s_: round(p_, 3) for s_, p_ in olas.items()},
        "gercek": gercek,
        "yollar": yollar,
        "uzaklik": {"aylar": [str(a) for a in m.index], "deger": [round(float(v), 3) for v in m]},
    }


def main():
    veri = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data/ham")
    kutuphane = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("kutuphane")
    ozet, analog = calistir(veri, kutuphane)
    print("bugun", ozet["bugun"], "analog_satir", len(analog), "ilk", analog.index.min(), "son", analog.index.max())


if __name__ == "__main__":
    main()
