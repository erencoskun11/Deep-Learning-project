import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from src.analiz import ortam_riski

M7 = ("AAPL", "MSFT", "GOOGL", "AMZN", "META", "TSLA", "NVDA")
M7_DOSYA = {"AAPL": "m7_aapl", "MSFT": "m7_msft", "GOOGL": "m7_googl", "AMZN": "m7_amzn", "META": "m7_meta", "TSLA": "m7_tsla", "NVDA": "m7_nvda"}
AYRISMA_ESIK = -5.0
M7_ESIK = 10.0
MIN_BAGIMSIZ = 20


def gunluk(veri, ad):
    return ortam_riski.gunluk_oku(veri, f"yf_{ad}.csv")


def wilson(k, n, z=1.96):
    if n == 0:
        return None
    p = k / n
    m = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    o = (p + z * z / (2 * n)) / (1 + z * z / n)
    return [round(float(max(0, o - m)), 3), round(float(min(1, o + m)), 3)]


def nasdaq_sp_ayrismasi(veri):
    n, s = gunluk(veri, "nasdaq100"), gunluk(veri, "sp500_gunluk")
    if n is None or s is None:
        return None
    idx = n.index.intersection(s.index)
    n, s = n[idx], s[idx]
    an, as_ = n.resample("ME").last(), s.resample("ME").last()
    rel = 100 * ((an / an.shift(1)) / (as_ / as_.shift(1)) - 1)
    ileri1 = 100 * (an.shift(-1) / an - 1)
    ileri3 = 100 * (an.shift(-3) / an - 1)
    min3 = pd.Series([np.nan if len(an[an.index > t]) < 3 else 100 * (an[an.index > t].iloc[:3].min() / float(v) - 1) for t, v in an.items()], index=an.index)
    df = pd.DataFrame({"rel": rel, "ileri1": ileri1, "ileri3": ileri3, "min3": min3})
    df = df[df.index >= "1986-01-01"]
    tam = df.dropna()
    sonuc = {"esik": AYRISMA_ESIK, "simdi": round(float(rel.dropna().iloc[-1]), 2), "simdi_ay": rel.dropna().index[-1].strftime("%Y-%m"), "taban": {"ileri1": round(float(tam["ileri1"].mean()), 2), "ileri3": round(float(tam["ileri3"].mean()), 2), "dusus10": round(float((tam["min3"] <= -10).mean()), 3)}, "kosullar": {}}
    yari = tam.index[len(tam) // 2]
    for ad, m in (("geride", tam["rel"] <= AYRISMA_ESIK), ("onde", tam["rel"] >= -AYRISMA_ESIK)):
        k = tam[m]
        parcalar = []
        for h in (tam.index < yari, tam.index >= yari):
            kk = tam[m & h]
            parcalar.append({"n": int(len(kk)), "ileri1": None if len(kk) < 3 else round(float(kk["ileri1"].mean()), 2), "dusus10": None if len(kk) < 3 else round(float((kk["min3"] <= -10).mean()), 3)})
        sonuc["kosullar"][ad] = {"n": int(len(k)), "bagimsiz": int(len(k) // 3), "ileri1": round(float(k["ileri1"].mean()), 2), "ileri3": round(float(k["ileri3"].mean()), 2), "pozitif1": round(float((k["ileri1"] > 0).mean()), 3),
                                 "dusus10": round(float((k["min3"] <= -10).mean()), 3), "guven_dusus10": wilson(int(round((k["min3"] <= -10).sum() / 3)), int(len(k) // 3)), "yarilar": parcalar,
                                 "durum": "tutarli" if min(p["n"] for p in parcalar) >= MIN_BAGIMSIZ else "aday"}
    seri = df[df.index >= "2018-01-01"]
    sonuc["seri"] = {"ay": [t.strftime("%Y-%m") for t in seri.index], "rel": [None if pd.isna(v) else round(float(v), 2) for v in seri["rel"]]}
    return sonuc


def m7_yillik(veri):
    yol = Path(veri) / "m7_yillik.csv"
    if not yol.exists():
        return None
    d = pd.read_csv(yol)
    return d.pivot(index="yil", columns="hisse", values="getiri").sort_index()


def m7_gunluk_endeks(veri):
    seriler = {}
    for h in M7:
        s = gunluk(veri, M7_DOSYA[h])
        if s is not None and len(s) > 250:
            seriler[h] = s
    if len(seriler) < 5:
        return None, list(seriler)
    df = pd.DataFrame(seriler)
    df = df[df.index >= "2012-06-01"].dropna(how="all")
    g = df.pct_change()
    port = g.mean(axis=1, skipna=True)
    endeks = (1 + port.fillna(0)).cumprod() * 100
    return endeks, list(seriler)


def m7_vs_nasdaq(veri):
    n = gunluk(veri, "nasdaq100")
    yil = m7_yillik(veri)
    cikti = {"kaynak_yillik": "slickcharts.com (fiyat getirisi, temettüsüz)", "hisseler": list(M7), "esik": M7_ESIK}
    if n is None or yil is None:
        return cikti
    n_yil = n.groupby(n.index.year).last()
    ndx = 100 * (n_yil / n_yil.shift(1) - 1)
    yil["m7_esit"] = yil[[h for h in M7 if h in yil]].mean(axis=1)
    yil["m7_medyan"] = yil[[h for h in M7 if h in yil]].median(axis=1)
    yil["hisse_sayisi"] = yil[[h for h in M7 if h in yil]].notna().sum(axis=1)
    yil["ndx"] = ndx.reindex(yil.index)
    yil["fark"] = yil["m7_esit"] - yil["ndx"]
    yil["sonraki_fark"] = yil["fark"].shift(-1)
    yil["sonraki_ndx"] = yil["ndx"].shift(-1)
    yil["sonraki_m7"] = yil["m7_esit"].shift(-1)
    tam = yil.dropna(subset=["fark", "sonraki_fark"])
    def ozet(m):
        k = tam[m]
        if len(k) == 0:
            return {"n": 0}
        return {"n": int(len(k)), "yillar": [int(y) for y in k.index], "sonraki_yil_onde": int((k["sonraki_fark"] > 0).sum()), "sonraki_fark_ort": round(float(k["sonraki_fark"].mean()), 1), "sonraki_fark_medyan": round(float(k["sonraki_fark"].median()), 1),
                "sonraki_m7_ort": round(float(k["sonraki_m7"].mean()), 1), "sonraki_ndx_ort": round(float(k["sonraki_ndx"].mean()), 1), "guven_onde": wilson(int((k["sonraki_fark"] > 0).sum()), int(len(k)))}
    cikti.update({
        "tablo": [{"yil": int(y), "hisse_sayisi": int(r["hisse_sayisi"]), "m7_esit": round(float(r["m7_esit"]), 1), "m7_medyan": round(float(r["m7_medyan"]), 1), "ndx": None if pd.isna(r["ndx"]) else round(float(r["ndx"]), 1), "fark": None if pd.isna(r["fark"]) else round(float(r["fark"]), 1)} for y, r in yil.iterrows()],
        "geride": ozet(tam["fark"] < 0), "cok_geride": ozet(tam["fark"] <= -M7_ESIK), "onde": ozet(tam["fark"] > 0), "cok_onde": ozet(tam["fark"] >= M7_ESIK), "tum": ozet(tam["fark"].notna()),
        "uyari": "secim_yanliligi", "son_yil": int(yil.index[-1]), "son_fark": None if pd.isna(yil["fark"].iloc[-1]) else round(float(yil["fark"].iloc[-1]), 1)})
    endeks, mevcut = m7_gunluk_endeks(veri)
    if endeks is not None:
        idx = endeks.index.intersection(n.index)
        e, nn = endeks[idx], n[idx]
        rel12 = 100 * ((e / e.shift(252)) / (nn / nn.shift(252)) - 1)
        rel12 = rel12.dropna()
        cikti["canli"] = {"hisseler": mevcut, "baslangic": e.index[0].strftime("%Y-%m-%d"), "son": e.index[-1].strftime("%Y-%m-%d"), "rel12_simdi": round(float(rel12.iloc[-1]), 2),
                          "m7_12ay": round(float(100 * (e.iloc[-1] / e[e.index <= e.index[-1] - pd.DateOffset(years=1)].iloc[-1] - 1)), 2), "ndx_12ay": round(float(100 * (nn.iloc[-1] / nn[nn.index <= nn.index[-1] - pd.DateOffset(years=1)].iloc[-1] - 1)), 2),
                          "seri": {"ay": [t.strftime("%Y-%m") for t in rel12.resample("ME").last().dropna().index], "rel12": [round(float(v), 2) for v in rel12.resample("ME").last().dropna()]}}
    else:
        cikti["canli"] = None
    return cikti


def pozisyon_kesintisi(veri):
    yol = Path(veri) / "cftc_tff.csv"
    if not yol.exists():
        return {"durum": "veri_yok", "kaynak": "CFTC Traders in Financial Futures (haftalık, ücretsiz)"}
    d = pd.read_csv(yol, parse_dates=["tarih"])
    cikti = {"durum": "ok", "kaynak": "CFTC Traders in Financial Futures (haftalık, ücretsiz)", "piyasalar": {}}
    for piyasa, g in d.groupby("piyasa"):
        g = g.sort_values("tarih").set_index("tarih")
        brut = g["kaldiracli_uzun"] + g["kaldiracli_kisa"]
        net = g["kaldiracli_uzun"] - g["kaldiracli_kisa"]
        oran = brut / g["acik_pozisyon"].replace(0, np.nan)
        tepe = brut.rolling(52, min_periods=26).max()
        kesinti = 100 * (brut / tepe - 1)
        fiyat = gunluk(veri, "nasdaq100" if piyasa == "nasdaq100" else "sp500_gunluk")
        kos = None
        if fiyat is not None:
            f = fiyat.reindex(g.index, method="ffill")
            ileri13 = 100 * (fiyat.reindex(g.index + pd.Timedelta(days=91), method="ffill").to_numpy() / f.to_numpy() - 1)
            df = pd.DataFrame({"kesinti": kesinti, "ileri13": ileri13}, index=g.index).dropna()
            df = df[df.index <= fiyat.index[-1] - pd.Timedelta(days=91)]
            if len(df) > 52:
                m = df["kesinti"] <= -20
                kos = {"n_hafta": int(m.sum()), "sonraki_13h": None if m.sum() < 5 else round(float(df.loc[m, "ileri13"].mean()), 2), "taban_13h": round(float(df["ileri13"].mean()), 2), "pozitif": None if m.sum() < 5 else round(float((df.loc[m, "ileri13"] > 0).mean()), 3)}
        cikti["piyasalar"][piyasa] = {"son_tarih": g.index[-1].strftime("%Y-%m-%d"), "brut": int(brut.iloc[-1]), "net": int(net.iloc[-1]), "brut_oran": round(float(oran.iloc[-1]), 3), "kesinti_52h": None if pd.isna(kesinti.iloc[-1]) else round(float(kesinti.iloc[-1]), 1),
                                      "net_z": None if net.std() == 0 else round(float((net.iloc[-1] - net.rolling(156, min_periods=52).mean().iloc[-1]) / net.rolling(156, min_periods=52).std().iloc[-1]), 2),
                                      "kosul": kos, "seri": {"hafta": [t.strftime("%Y-%m-%d") for t in g.index[-260:]], "brut": [int(v) for v in brut.iloc[-260:]], "net": [int(v) for v in net.iloc[-260:]], "kesinti": [None if pd.isna(v) else round(float(v), 1) for v in kesinti.iloc[-260:]]}}
    return cikti


def endeks_ozeti(veri):
    cikti = []
    for ad, dosya in (("sp500", "sp500_gunluk"), ("nasdaq100", "nasdaq100"), ("altin", "altin_vadeli"), ("btc", "btc")):
        s = gunluk(veri, dosya)
        if s is None or len(s) < 300:
            continue
        son = s.index[-1]
        hafta = s[s.index <= son - pd.Timedelta(days=7)]
        ay = s[s.index <= son - pd.Timedelta(days=30)]
        yilbasi = s[s.index < pd.Timestamp(year=son.year, month=1, day=1)]
        zirve_t = s[s.index >= son - pd.DateOffset(years=1)].idxmax()
        cikti.append({"varlik": ad, "tarih": son.strftime("%Y-%m-%d"), "hafta": round(100 * (float(s.iloc[-1]) / float(hafta.iloc[-1]) - 1), 2), "ay": round(100 * (float(s.iloc[-1]) / float(ay.iloc[-1]) - 1), 2),
                      "yilbasi": None if yilbasi.empty else round(100 * (float(s.iloc[-1]) / float(yilbasi.iloc[-1]) - 1), 2), "zirveden": round(100 * (float(s.iloc[-1]) / float(s.loc[zirve_t]) - 1), 2), "zirve_tarih": zirve_t.strftime("%Y-%m-%d")})
    return cikti


def calistir(veri, kutuphane):
    veri, kutuphane = Path(veri), Path(kutuphane)
    cikti = {"uretim": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "endeksler": None, "ayrisma": None, "m7": None, "pozisyon": None}
    for ad, f in (("endeksler", endeks_ozeti), ("ayrisma", nasdaq_sp_ayrismasi), ("m7", m7_vs_nasdaq), ("pozisyon", pozisyon_kesintisi)):
        try:
            cikti[ad] = f(veri)
        except Exception as e:
            cikti[ad] = {"durum": "hata", "hata": str(e)[:200]}
    yol = kutuphane / "bulgular" / "piyasa_yapisi.json"
    yol.parent.mkdir(parents=True, exist_ok=True)
    yol.write_text(json.dumps(cikti, ensure_ascii=False, indent=1), encoding="utf-8")
    return cikti
