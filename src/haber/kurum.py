import json
import re
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from src.haber.topla import KURUMLAR

GUVERCIN = ["rate cut", "rate cuts", "cut rates", "cutting rates", "lower rates", "easing", "dovish", "rate reduction", "cuts rates", "slash rates"]
SAHIN = ["rate hike", "rate hikes", "raise rates", "raising rates", "hawkish", "higher for longer", "tighten", "tightening", "hikes rates"]
VARLIK_KELIME = {"altin": ["gold"], "btc": ["bitcoin", "btc"], "nasdaq100": ["nasdaq"], "sp500": ["s&p 500", "s&p", "stocks", "equities", "wall street"]}
YUKARI = ["raises", "raised", "lifts", "lifted", "boosts", "bullish", "upgrade", "upgrades", "higher", "rally", "overweight", "record", "upside", "to rise", "to climb"]
ASAGI = ["cuts", "lowers", "lowered", "bearish", "downgrade", "downgrades", "correction", "warns", "underweight", "downside", "to fall", "to drop", "selloff", "slump"]
HEDEF_DESENI = re.compile(r"\b(gold|bitcoin|btc|s&p 500|s&p|nasdaq)\b([^$\d]{0,60}?)(\$?)\s?(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)\s?(million|mn|k\b|,000)?", re.IGNORECASE)
HEDEF_IPUCU = ["target", "forecast", "sees ", "see ", "predict", "expects", "expect ", "could hit", "could reach", "to reach", "to hit", "base case", "year-end", "by end", "outlook", "projects", "price prediction", "raises", "lifts", "cuts", "lowers"]
GUNCEL_IPUCU = ["near", "below", "above", "falls", "fell", "breaks", "drops", "slips", "trades", "trading", "hits record", "at $", "rises to", "climbs to", "price of"]
MERKEZ_BANKASI = {"Fed", "ECB", "IMF", "OECD", "World Bank"}
GORELI = {"altin": (0.6, 2.5), "btc": (0.3, 25), "sp500": (0.6, 2.0), "nasdaq100": (0.6, 2.0)}
YIL_DESENI = re.compile(r"\b(20[2-3]\d)\b")
MAKUL = {"altin": (800, 20000), "btc": (5000, 2000000), "sp500": (1500, 20000), "nasdaq100": (3000, 80000)}


def kurum_bul(metin):
    m = " " + metin.lower() + " "
    return [k for k, ad in KURUMLAR.items() if any(a in m for a in ad)]


def faiz_durusu(metin):
    m = metin.lower()
    g = sum(m.count(x) for x in GUVERCIN)
    s = sum(m.count(x) for x in SAHIN)
    return "guvercin" if g > s else ("sahin" if s > g else None)


def varlik_gorusu(metin):
    m = metin.lower()
    for x in GUVERCIN + SAHIN:
        m = m.replace(x, " ")
    sonuc = {}
    for v, kel in VARLIK_KELIME.items():
        if any(k in m for k in kel):
            y = sum(m.count(x) for x in YUKARI)
            a = sum(m.count(x) for x in ASAGI)
            if y or a:
                sonuc[v] = "yukselis" if y > a else ("dusus" if a > y else None)
    return {k: v for k, v in sonuc.items() if v}


def hedef_cikar(metin, tarih, guncel=None):
    sonuc = []
    kucuk = metin.lower()
    if not any(x in kucuk for x in HEDEF_IPUCU):
        return sonuc
    for m in HEDEF_DESENI.finditer(metin):
        ad = m.group(1).lower()
        arada = m.group(2).lower()
        if any(x.strip() in arada for x in GUNCEL_IPUCU):
            continue
        sayi_metni = m.group(4)
        if not m.group(3) and not m.group(5) and re.fullmatch(r"(19|20)\d\d", sayi_metni):
            continue
        sonrasi = metin[m.end():m.end() + 3]
        if sonrasi.startswith(("/", "-")) or "%" in sonrasi[:1]:
            continue
        varlik = "altin" if ad == "gold" else ("btc" if ad in ("bitcoin", "btc") else ("nasdaq100" if ad == "nasdaq" else "sp500"))
        try:
            deger = float(sayi_metni.replace(",", ""))
        except ValueError:
            continue
        birim = (m.group(5) or "").lower()
        if birim == "k":
            deger *= 1000
        elif birim in ("million", "mn"):
            deger *= 1_000_000
        alt, ust = MAKUL[varlik]
        if not alt <= deger <= ust:
            continue
        if guncel and guncel.get(varlik):
            a_, u_ = GORELI[varlik]
            if not a_ * guncel[varlik] <= deger <= u_ * guncel[varlik]:
                continue
        yil = YIL_DESENI.findall(metin)
        t = pd.Timestamp(tarih)
        hedef_tarih = pd.Timestamp(year=int(yil[0]), month=12, day=31) if yil and int(yil[0]) >= t.year else (pd.Timestamp(year=t.year, month=12, day=31) if "year-end" in metin.lower() or "end of the year" in metin.lower() else t + pd.Timedelta(days=365))
        n_yil = re.search(r"\bin (\d{1,2}) years?\b", kucuk)
        if n_yil:
            hedef_tarih = t + pd.DateOffset(years=int(n_yil.group(1)))
        if hedef_tarih <= t:
            hedef_tarih = t + pd.Timedelta(days=365)
        sonuc.append({"varlik": varlik, "hedef": deger, "hedef_tarih": hedef_tarih.strftime("%Y-%m-%d")})
    return sonuc


def analiz(puanli, guncel=None):
    satirlar = []
    hedefler = []
    for _, r in puanli.iterrows():
        metin = f"{r['baslik']}. {r.get('ozet', '') or ''}"
        kurumlar = kurum_bul(metin)
        if not kurumlar:
            continue
        durus = faiz_durusu(metin)
        gorus = varlik_gorusu(metin)
        for k in kurumlar:
            satirlar.append({"kurum": k, "tarih": r["tarih"], "baslik": r["baslik"], "net": float(r["net"]), "faiz": durus or "", "gorus": gorus, "baglanti": r.get("baglanti", ""), "yayinci": r.get("yayinci", "")})
            if k in MERKEZ_BANKASI:
                continue
            for h in hedef_cikar(metin, r["tarih"], guncel):
                hedefler.append({"kurum": k, "tarih": str(r["tarih"])[:10], "baslik": r["baslik"], **h})
    return satirlar, hedefler


def hala_gecerli(r, guncel):
    if r["kurum"] in MERKEZ_BANKASI:
        return False
    return any(h["varlik"] == r["varlik"] and abs(h["hedef"] - float(r["hedef"])) < 1e-6 for h in hedef_cikar(str(r["baslik"]), r["tarih"], guncel))


def hedef_defteri(kutuphane, yeni, guncel=None):
    yol = Path(kutuphane) / "tahminler" / "kurum_hedefleri.csv"
    yol.parent.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame(yeni, columns=["kurum", "tarih", "baslik", "varlik", "hedef", "hedef_tarih"])
    if yol.exists():
        eski = pd.read_csv(yol)
        if len(eski):
            eski = eski[eski.apply(lambda r: hala_gecerli(r, guncel), axis=1)]
        df = pd.concat([eski, df], ignore_index=True)
    df = df.sort_values("tarih").drop_duplicates(["kurum", "varlik", "hedef"], keep="first")
    df.to_csv(yol, index=False)
    return df


def hedef_puanla(defter, fiyatlar):
    sonuc = []
    for _, r in defter.iterrows():
        s = fiyatlar.get(r["varlik"])
        kayit = r.to_dict()
        if s is None:
            kayit["durum"] = "veri_yok"
        else:
            t0, t1 = pd.Timestamp(r["tarih"]), pd.Timestamp(r["hedef_tarih"])
            once = s.loc[:t0]
            kayit["o_gunku_fiyat"] = round(float(once.iloc[-1]), 2) if len(once) else None
            if t1 > s.index[-1]:
                kayit["durum"] = "bekliyor"
                kayit["simdiki_fiyat"] = round(float(s.iloc[-1]), 2)
                kayit["hedefe_uzaklik"] = round(100 * (r["hedef"] / s.iloc[-1] - 1), 2)
            else:
                g = float(s.loc[:t1].iloc[-1])
                kayit.update(durum="sonuclandi", gercek=round(g, 2), hata_yuzde=round(100 * (g / r["hedef"] - 1), 2))
                if kayit["o_gunku_fiyat"]:
                    kayit["yon_dogru"] = bool((r["hedef"] > kayit["o_gunku_fiyat"]) == (g > kayit["o_gunku_fiyat"]))
        sonuc.append(kayit)
    return sonuc


def fed_karnesi(veri):
    from src.model.gunluk import fred_oku

    proj = fred_oku(veri, "fred_fed_projeksiyon_medyan.csv")
    fed = fred_oku(veri, "fred_fed_faizi.csv")
    if proj is None or fed is None:
        return {"durum": "veri_yok"}
    satirlar = []
    for t, v in proj.items():
        yil_sonu = pd.Timestamp(year=t.year, month=12, day=1)
        gercek = fed.loc[:yil_sonu]
        if yil_sonu > fed.index[-1] or len(gercek) == 0:
            continue
        o_an = fed.loc[:t]
        satirlar.append({"tarih": t.strftime("%Y-%m"), "projeksiyon": round(float(v), 2), "gercek": round(float(gercek.iloc[-1]), 2), "o_anki": round(float(o_an.iloc[-1]), 2) if len(o_an) else None})
    if not satirlar:
        return {"durum": "veri_yok"}
    d = pd.DataFrame(satirlar)
    return {"durum": "ok", "ornek": len(d), "fed_ortalama_hata": round(float((d.projeksiyon - d.gercek).abs().mean()), 3), "sabit_kalir_hata": round(float((d.o_anki - d.gercek).abs().mean()), 3), "satirlar": satirlar[-12:]}


def nansiz(x):
    if isinstance(x, dict):
        return {k: nansiz(v) for k, v in x.items()}
    if isinstance(x, list):
        return [nansiz(v) for v in x]
    if isinstance(x, float) and not np.isfinite(x):
        return None
    if isinstance(x, (np.floating,)):
        return None if not np.isfinite(x) else float(x)
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (np.bool_,)):
        return bool(x)
    return x


def elle_hedefler(kutuphane):
    kolonlar = ["kurum", "tarih", "baslik", "varlik", "hedef", "hedef_tarih", "kaynak", "elle"]
    yol = Path(kutuphane) / "beklentiler" / "kurum_beklentileri.json"
    if not yol.exists():
        return pd.DataFrame(columns=kolonlar)
    try:
        d = json.loads(yol.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return pd.DataFrame(columns=kolonlar)
    satirlar = []
    for h in d.get("hedefler", []):
        try:
            satirlar.append({"kurum": h["kurum"], "tarih": h["tarih"], "baslik": h["baslik"], "varlik": h["varlik"], "hedef": float(h["hedef"]), "hedef_tarih": h["hedef_tarih"], "kaynak": h.get("kaynak", ""), "elle": True})
        except (KeyError, TypeError, ValueError):
            continue
    return pd.DataFrame(satirlar, columns=kolonlar)


def calistir(haber_dizini, veri, kutuphane):
    from src.veri import varliklar

    yol = Path(haber_dizini) / "basliklar_puanli.csv"
    puanli = pd.read_csv(yol).fillna("") if yol.exists() else pd.DataFrame(columns=["baslik", "tarih", "net"])
    if len(puanli) and "net" in puanli:
        puanli["net"] = pd.to_numeric(puanli["net"], errors="coerce").fillna(0)
    fiyatlar = {}
    for v in MAKUL:
        s, _ = varliklar.yukle(Path(veri), v)
        if s is not None:
            fiyatlar[v] = s
    guncel = {v: float(s.iloc[-1]) for v, s in fiyatlar.items()}
    satirlar, yeni_hedef = analiz(puanli, guncel)
    defter = hedef_defteri(kutuphane, yeni_hedef, guncel)
    elle = elle_hedefler(kutuphane)
    puanli_hedef = hedef_puanla(defter, fiyatlar) + hedef_puanla(elle, fiyatlar)
    df = pd.DataFrame(satirlar)
    kurumlar = []
    if len(df):
        for k, g in df.groupby("kurum"):
            g = g.sort_values("tarih", ascending=False)
            faiz = g["faiz"][g["faiz"] != ""]
            gorus = {}
            for x in g["gorus"]:
                for v, y in x.items():
                    gorus.setdefault(v, {"yukselis": 0, "dusus": 0})[y] += 1
            sonuclanan = [h for h in puanli_hedef if h["kurum"] == k and h.get("durum") == "sonuclandi"]
            kurumlar.append({
                "kurum": k, "haber": int(len(g)), "ton": round(float(g["net"].mean()), 3),
                "guvercin": int((faiz == "guvercin").sum()), "sahin": int((faiz == "sahin").sum()), "gorus": gorus,
                "hedef_sayisi": sum(1 for h in puanli_hedef if h["kurum"] == k),
                "isabet": {"sonuclanan": len(sonuclanan), "ort_hata": round(float(np.mean([abs(h["hata_yuzde"]) for h in sonuclanan])), 2) if sonuclanan else None, "yon_isabet": round(float(np.mean([h.get("yon_dogru", False) for h in sonuclanan])), 3) if sonuclanan else None},
                "son": [{"tarih": x["tarih"], "baslik": x["baslik"], "net": x["net"], "faiz": x["faiz"] or None, "gorus": x["gorus"], "baglanti": x["baglanti"], "yayinci": x["yayinci"]} for x in g.head(6).to_dict("records")],
            })
    kurumlar.sort(key=lambda x: -x["haber"])
    cikti = nansiz({"uretim": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "kurumlar": kurumlar, "hedefler": sorted(puanli_hedef, key=lambda h: str(h["tarih"]))[-200:], "fed_karnesi": fed_karnesi(veri)})
    hedef = Path(kutuphane) / "bulgular" / "kurum_gorusleri.json"
    hedef.parent.mkdir(parents=True, exist_ok=True)
    hedef.write_text(json.dumps(cikti, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    return cikti
