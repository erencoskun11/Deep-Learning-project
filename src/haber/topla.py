import hashlib
import json
import os
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

import pandas as pd

KAYNAKLAR = {
    "yahoo": "https://finance.yahoo.com/news/rssindex",
    "cnbc_piyasa": "https://www.cnbc.com/id/100003114/device/rss/rss.html",
    "cnbc_ekonomi": "https://www.cnbc.com/id/20910258/device/rss/rss.html",
    "marketwatch": "https://feeds.content.dowjones.io/public/rss/mw_topstories",
    "investing": "https://www.investing.com/rss/news_25.rss",
    "coindesk": "https://www.coindesk.com/arc/outboundfeeds/rss/",
    "fed": "https://www.federalreserve.gov/feeds/press_all.xml",
}
GOOGLE_SORGULARI = {
    "piyasa": "stock market today", "nasdaq": "nasdaq 100", "sp500": "S&P 500 stocks", "fed": "federal reserve interest rates",
    "fed_indirim": "fed rate cut", "powell": "powell fed", "fomc": "FOMC minutes", "enflasyon": "inflation CPI report",
    "tahvil": "treasury yields", "istihdam": "jobs report payrolls", "resesyon": "recession risk economy", "petrol": "oil prices OPEC",
    "altin": "gold price", "bitcoin": "bitcoin price", "kripto": "crypto market regulation", "cip": "semiconductor stocks chips",
    "nvidia": "nvidia stock", "ai": "AI stocks bubble", "kazanc": "earnings season results", "ticaret": "tariffs trade china",
    "dolar": "dollar index", "jeopolitik": "middle east oil geopolitics", "ecb": "ECB interest rates", "boj": "bank of japan yen",
    "likidite": "global liquidity markets", "fed_bilanco": "fed balance sheet quantitative tightening", "qt_son": "end of quantitative tightening",
    "m2": "M2 money supply", "stablecoin": "stablecoin supply market cap", "pboc": "PBOC liquidity injection", "repo": "repo market liquidity reserves",
}
GERI_DOLDURMA_SORGULARI = ("piyasa", "nasdaq", "fed", "fed_indirim", "enflasyon", "tahvil", "altin", "bitcoin", "petrol", "cip", "kazanc", "resesyon", "likidite", "fed_bilanco", "kurum_altin_hedef", "kurum_btc_hedef", "kurum_sp_hedef", "kurum_fed_bank")
GERI_DOLDURMA_GUN = 91
GERI_DOLDURMA_ADIM = 7
GERI_DOLDURMA_AZAMI = 240
GERI_DOLDURMA_DOSYA = "_geri_doldurma.json"
KURUMLAR = {
    "Fed": ["federal reserve", "fed ", "fomc", "powell"], "ECB": ["ecb", "european central bank", "lagarde"], "IMF": ["imf", "international monetary fund"],
    "Goldman Sachs": ["goldman"], "JPMorgan": ["jpmorgan", "jp morgan", "dimon"], "Morgan Stanley": ["morgan stanley"], "Bank of America": ["bank of america", "bofa"],
    "Citi": ["citi ", "citigroup", "citi's"], "UBS": [" ubs ", " ubs'", "ubs group"], "BlackRock": ["blackrock"], "Wells Fargo": ["wells fargo"], "Barclays": ["barclays"],
    "Deutsche Bank": ["deutsche bank"], "HSBC": ["hsbc"], "OECD": ["oecd"], "World Bank": ["world bank"], "Bridgewater": ["bridgewater", "dalio"],
    "ARK Invest": ["ark invest", "cathie wood"], "Standard Chartered": ["standard chartered", "stanchart", "geoff kendrick"], "Commerzbank": ["commerzbank"],
    "RBC Capital Markets": ["rbc capital", "rbc ", "royal bank of canada"], "TD Securities": ["td securities", "td cowen"],
}
KURUM_SORGULARI = {
    "kurum_fed_projeksiyon": "fed dot plot projections", "kurum_fed_yetkili": "fed officials say rates", "kurum_imf": "IMF outlook forecast",
    "kurum_goldman": "Goldman Sachs forecast", "kurum_jpm": "JPMorgan outlook forecast", "kurum_ms": "Morgan Stanley forecast strategist",
    "kurum_bofa": "Bank of America strategist forecast", "kurum_citi": "Citi forecast strategist", "kurum_ubs": "UBS forecast",
    "kurum_blackrock": "BlackRock outlook", "kurum_altin_hedef": "gold price forecast bank target", "kurum_btc_hedef": "bitcoin price target analyst",
    "kurum_sp_hedef": "S&P 500 year-end target strategist", "kurum_fed_bank": "banks expect fed rate cuts", "kurum_ecb": "ECB forecast staff projections",
    "kurum_goldman_altin": "Goldman Sachs gold forecast", "kurum_goldman_fed": "Goldman Sachs fed rate cut forecast", "kurum_jpm_nasdaq": "JPMorgan nasdaq target",
    "kurum_jpm_btc": "JPMorgan bitcoin forecast", "kurum_ms_sp": "Morgan Stanley S&P 500 target", "kurum_ark": "ARK Invest bitcoin price target",
    "kurum_ark_teknoloji": "Cathie Wood ARK forecast", "kurum_stanchart_btc": "Standard Chartered bitcoin forecast", "kurum_stanchart_fed": "Standard Chartered fed forecast",
    "kurum_barclays": "Barclays fed forecast", "kurum_barclays_hisse": "Barclays S&P 500 target", "kurum_hsbc_altin": "HSBC gold forecast",
    "kurum_hsbc_fed": "HSBC fed forecast", "kurum_db_fed": "Deutsche Bank fed forecast", "kurum_db_hisse": "Deutsche Bank S&P 500 target",
    "kurum_commerzbank": "Commerzbank gold forecast", "kurum_rbc": "RBC Capital Markets forecast", "kurum_rbc_altin": "RBC gold forecast",
    "kurum_td": "TD Securities gold forecast", "kurum_td_fed": "TD Securities fed forecast",
}
GDELT_SORGULARI = {
    "gdelt_fed": '(fed OR "federal reserve" OR fomc OR powell) (rates OR inflation)', "gdelt_piyasa": '(nasdaq OR "s&p 500" OR "wall street") stocks',
    "gdelt_altin": '("gold price" OR "gold prices")', "gdelt_btc": '(bitcoin OR crypto)', "gdelt_petrol": '("oil prices" OR opec OR brent)',
    "gdelt_cip": '(semiconductor OR chip OR nvidia) stocks', "gdelt_enflasyon": 'inflation (cpi OR pce OR prices)', "gdelt_likidite": '("quantitative tightening" OR "quantitative easing" OR "fed balance sheet" OR "global liquidity")', "gdelt_kurum": '(goldman OR jpmorgan OR "morgan stanley" OR imf) forecast',
    "gdelt_kurum_avrupa": '("standard chartered" OR barclays OR hsbc OR "deutsche bank" OR commerzbank) forecast', "gdelt_kurum_diger": '("ark invest" OR "cathie wood" OR "rbc capital" OR "td securities") forecast',
}
GDELT_ARALIK_SN = 10
GDELT_DOLU_ESIK = 100
GDELT_DENEME = 2
GDELT_BEKLE_SN = 15
GDELT_PES_ET = 2
DOSYA = "basliklar.csv"
SUTUNLAR = ["kimlik", "tarih", "kaynak", "baslik", "ozet", "baglanti", "yayinci"]
ETIKET_TEMIZ = re.compile(r"<[^>]+>")


def temizle(metin):
    return re.sub(r"\s+", " ", ETIKET_TEMIZ.sub(" ", metin or "")).strip()


def tarih_cozumle(metin):
    if not metin:
        return None
    try:
        t = parsedate_to_datetime(metin)
    except (TypeError, ValueError):
        try:
            t = datetime.fromisoformat(metin.replace("Z", "+00:00"))
        except ValueError:
            return None
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    return t.astimezone(timezone.utc)


def rss_cozumle(xml_metin, kaynak):
    kok = ET.fromstring(xml_metin)
    satirlar = []
    ogeler = kok.iter("item")
    atom = "{http://www.w3.org/2005/Atom}"
    for o in list(ogeler) + list(kok.iter(f"{atom}entry")):
        def al(*adlar):
            for ad in adlar:
                e = o.find(ad)
                if e is not None and (e.text or e.get("href")):
                    return e.text or e.get("href")
            return ""
        baslik = temizle(al("title", f"{atom}title"))
        if not baslik:
            continue
        t = tarih_cozumle(al("pubDate", f"{atom}published", f"{atom}updated", "{http://purl.org/dc/elements/1.1/}date")) or datetime.now(timezone.utc)
        kimlik = hashlib.sha1(f"{kaynak}|{baslik.lower()}".encode()).hexdigest()[:16]
        satirlar.append({"kimlik": kimlik, "tarih": t.strftime("%Y-%m-%d %H:%M"), "kaynak": kaynak, "baslik": baslik, "ozet": temizle(al("description", f"{atom}summary"))[:400], "baglanti": al("link", f"{atom}link")})
    return satirlar


def oku(dizin):
    yol = Path(dizin) / DOSYA
    if not yol.exists():
        return pd.DataFrame(columns=SUTUNLAR)
    return pd.read_csv(yol, dtype=str).fillna("")


def birlestir(dizin, yeni):
    dizin = Path(dizin)
    dizin.mkdir(parents=True, exist_ok=True)
    eski = oku(dizin)
    eski = eski.reindex(columns=SUTUNLAR).fillna("")
    df = pd.concat([eski, pd.DataFrame(yeni).reindex(columns=SUTUNLAR).fillna("")], ignore_index=True)
    df = df.drop_duplicates("kimlik", keep="first").sort_values("tarih")
    gecici = dizin / (DOSYA + ".tmp")
    df.to_csv(gecici, index=False)
    os.replace(gecici, dizin / DOSYA)
    return len(df) - len(eski), len(df)


def google_url(sorgu, gun=7, aralik=None):
    import urllib.parse

    if aralik:
        bas, bit = aralik
        return f"https://news.google.com/rss/search?q={urllib.parse.quote(sorgu)}+after:{bas}+before:{bit}&hl=en-US&gl=US&ceid=US:en"
    return f"https://news.google.com/rss/search?q={urllib.parse.quote(sorgu)}+when:{gun}d&hl=en-US&gl=US&ceid=US:en"


def geri_doldurma_pencereleri(bugun, yapilan):
    pencereler = []
    bit = pd.Timestamp(bugun).normalize() - pd.Timedelta(days=GERI_DOLDURMA_ADIM)
    sinir = pd.Timestamp(bugun).normalize() - pd.Timedelta(days=GERI_DOLDURMA_GUN)
    while bit > sinir:
        bas = bit - pd.Timedelta(days=GERI_DOLDURMA_ADIM)
        anahtar = bas.strftime("%Y-%m-%d")
        if anahtar not in yapilan:
            pencereler.append((anahtar, bit.strftime("%Y-%m-%d")))
        bit = bas
    return pencereler


def geri_doldur(dizin, getir, sorgular, bugun=None, uyu=None):
    yol = Path(dizin) / GERI_DOLDURMA_DOSYA
    try:
        durum = json.loads(yol.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        durum = {}
    yeni, sonuc, istek = [], [], 0
    for ad in GERI_DOLDURMA_SORGULARI:
        if ad not in sorgular:
            continue
        yapilan = set(durum.get(ad, []))
        for bas, bit in geri_doldurma_pencereleri(bugun or pd.Timestamp.now(), yapilan):
            if istek >= GERI_DOLDURMA_AZAMI:
                break
            istek += 1
            try:
                satirlar = google_temizle(rss_cozumle(getir(google_url(sorgular[ad], aralik=(bas, bit)), deneme=1).decode("utf-8", errors="ignore"), ad))
                yeni += satirlar
                yapilan.add(bas)
            except Exception as e:
                sonuc.append({"kaynak": "haber", "ad": f"geri_{ad}_{bas}", "durum": "hata", "satir": 0, "ilk": None, "son": None, "hata": str(e)[:120]})
            if uyu:
                uyu(0.3)
        durum[ad] = sorted(yapilan)
    sonuc.append({"kaynak": "haber", "ad": "geri_doldurma", "durum": "ok", "satir": len(yeni), "ilk": None, "son": None, "hata": None})
    return yeni, sonuc, durum


def geri_doldurma_kaydet(dizin, durum):
    yol = Path(dizin) / GERI_DOLDURMA_DOSYA
    yol.parent.mkdir(parents=True, exist_ok=True)
    yol.write_text(json.dumps(durum, ensure_ascii=False), encoding="utf-8")


def google_temizle(satirlar):
    for r in satirlar:
        if " - " in r["baslik"]:
            baslik, yayinci = r["baslik"].rsplit(" - ", 1)
            if len(yayinci) < 40:
                r["baslik"], r["yayinci"] = baslik.strip(), yayinci.strip()
        r["kimlik"] = hashlib.sha1(r["baslik"].lower().encode()).hexdigest()[:16]
    return satirlar


def gdelt_url(sorgu, aralik="3months"):
    import urllib.parse

    return f"https://api.gdeltproject.org/api/v2/doc/doc?query={urllib.parse.quote(sorgu + ' sourcelang:english')}&mode=artlist&maxrecords=250&format=json&timespan={aralik}&sort=datedesc"


def gdelt_cozumle(metin, kaynak):
    import json as _json

    satirlar = []
    for a in _json.loads(metin or "{}").get("articles", []):
        baslik = temizle(a.get("title"))
        if not baslik:
            continue
        t = pd.to_datetime(a.get("seendate"), format="%Y%m%dT%H%M%SZ", errors="coerce")
        satirlar.append({"kimlik": hashlib.sha1(baslik.lower().encode()).hexdigest()[:16], "tarih": (t if pd.notna(t) else pd.Timestamp.now()).strftime("%Y-%m-%d %H:%M"), "kaynak": kaynak, "baslik": baslik, "ozet": "", "baglanti": a.get("url", ""), "yayinci": a.get("domain", "")})
    return satirlar


def gdelt_getir(getir, url, ad, uyu):
    son = None
    for i in range(GDELT_DENEME):
        try:
            metin = getir(url, deneme=1).decode("utf-8", errors="ignore")
            if metin.lstrip().startswith("{"):
                return gdelt_cozumle(metin, ad)
            son = ValueError(metin.strip()[:120] or "bos yanit")
        except Exception as e:
            son = e
        uyu(GDELT_BEKLE_SN * (i + 1))
    raise son


def topla(dizin, getir=None, kaynaklar=None, google=True, gdelt=True):
    if getir is None:
        from src.veri_cek import getir as _getir

        getir = _getir
    sonuc, yeni = [], []
    for ad, url in (kaynaklar or KAYNAKLAR).items():
        try:
            satirlar = rss_cozumle(getir(url).decode("utf-8", errors="ignore"), ad)
            yeni += satirlar
            sonuc.append({"kaynak": "haber", "ad": ad, "durum": "ok", "satir": len(satirlar), "ilk": None, "son": None, "hata": None})
        except Exception as e:
            sonuc.append({"kaynak": "haber", "ad": ad, "durum": "hata", "satir": 0, "ilk": None, "son": None, "hata": str(e)[:200]})
    if google and kaynaklar is None:
        for ad, sorgu in {**GOOGLE_SORGULARI, **KURUM_SORGULARI}.items():
            try:
                satirlar = google_temizle(rss_cozumle(getir(google_url(sorgu)).decode("utf-8", errors="ignore"), ad))
                yeni += satirlar
                sonuc.append({"kaynak": "haber", "ad": ad, "durum": "ok", "satir": len(satirlar), "ilk": None, "son": None, "hata": None})
            except Exception as e:
                sonuc.append({"kaynak": "haber", "ad": ad, "durum": "hata", "satir": 0, "ilk": None, "son": None, "hata": str(e)[:200]})
    if google and kaynaklar is None:
        import time as _t

        ek, ek_sonuc, geri_durum = geri_doldur(dizin, getir, {**GOOGLE_SORGULARI, **KURUM_SORGULARI}, uyu=_t.sleep)
        yeni += ek
        sonuc += ek_sonuc
    else:
        geri_durum = None
    if gdelt and kaynaklar is None:
        import time as _time

        mevcut = oku(dizin)
        sayac = mevcut["kaynak"].astype(str).value_counts() if len(mevcut) else pd.Series(dtype=int)
        ust_uste = 0
        for ad, sorgu in GDELT_SORGULARI.items():
            if ust_uste >= GDELT_PES_ET:
                sonuc.append({"kaynak": "haber", "ad": ad, "durum": "hata", "satir": 0, "ilk": None, "son": None, "hata": "atlandi: GDELT yanit vermiyor"})
                continue
            try:
                aralik = "3months" if int(sayac.get(ad, 0)) < GDELT_DOLU_ESIK else "3days"
                satirlar = gdelt_getir(getir, gdelt_url(sorgu, aralik), ad, _time.sleep)
                yeni += satirlar
                ust_uste = 0
                sonuc.append({"kaynak": "haber", "ad": ad, "durum": "ok", "satir": len(satirlar), "ilk": None, "son": None, "hata": None})
            except Exception as e:
                ust_uste += 1
                sonuc.append({"kaynak": "haber", "ad": ad, "durum": "hata", "satir": 0, "ilk": None, "son": None, "hata": str(e)[:200]})
            _time.sleep(GDELT_ARALIK_SN)
    eklenen, toplam = birlestir(dizin, yeni)
    if geri_durum is not None:
        geri_doldurma_kaydet(dizin, geri_durum)
    (Path(dizin) / "_son_toplama.json").write_text(json.dumps({"zaman": datetime.now(timezone.utc).isoformat(timespec="seconds"), "eklenen": eklenen, "toplam": toplam, "kaynaklar": sonuc}, ensure_ascii=False, indent=1), encoding="utf-8")
    return sonuc, eklenen, toplam
