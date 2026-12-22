import io
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

import pandas as pd

KOK = Path(__file__).resolve().parents[1]
HAM = Path(os.environ.get("VERI_DIZINI", KOK / "data" / "ham"))

FRED_SERILERI = {
    "FEDFUNDS": "fed_faizi",
    "CPIAUCSL": "cpi",
    "DGS10": "faiz_10y_gunluk",
    "DFII10": "reel_faiz_10y",
    "DGS2": "faiz_2y",
    "DGS1": "faiz_1y",
    "T10Y2Y": "getiri_egrisi",
    "M2SL": "m2",
    "WALCL": "fed_bilanco",
    "WTREGEN": "tga",
    "RRPONTSYD": "ters_repo",
    "UNRATE": "issizlik",
    "BAMLH0A0HYM2": "kredi_spread",
    "MICH": "enflasyon_beklentisi_michigan",
    "T5YIE": "enflasyon_beklentisi_piyasa",
    "VIXCLS": "vix_gunluk",
    "DCOILWTICO": "petrol_gunluk",
    "DTWEXBGS": "dolar_endeksi",
    "NASDAQ100": "nasdaq100",
    "CBBTCUSD": "btc",
    "SP500": "sp500",
    "FEDTARMD": "fed_projeksiyon_medyan",
    "FEDTARMDLR": "fed_projeksiyon_uzun",
}
FRED_ZAMAN_ASIMI = int(os.environ.get("FRED_ZAMAN_ASIMI", "90"))
FRED_PES_ET = 2

YAHOO_SEMBOLLERI = {
    "BTC-USD": ("btc", "2014-01-01"),
    "^NDX": ("nasdaq100", "1985-10-01"),
    "GC=F": ("altin_vadeli", "2000-08-30"),
    "^GSPC": ("sp500_gunluk", "1927-12-30"),
    "^VIX": ("vix", "1990-01-01"),
    "CL=F": ("petrol_vadeli", "2000-08-23"),
    "DX-Y.NYB": ("dolar_endeksi", "1971-01-01"),
    "^TNX": ("faiz_10y", "1962-01-01"),
    "^FVX": ("faiz_5y", "1962-01-01"),
    "^IRX": ("faiz_3ay", "1960-01-01"),
    "^VIX3M": ("vix_3ay", "2007-01-01"),
    "^SKEW": ("skew", "1990-01-01"),
    "XLK": ("sektor_xlk", "1998-12-01"),
    "XLF": ("sektor_xlf", "1998-12-01"),
    "XLE": ("sektor_xle", "1998-12-01"),
    "XLV": ("sektor_xlv", "1998-12-01"),
    "XLI": ("sektor_xli", "1998-12-01"),
    "XLP": ("sektor_xlp", "1998-12-01"),
    "XLY": ("sektor_xly", "1998-12-01"),
    "XLU": ("sektor_xlu", "1998-12-01"),
    "XLB": ("sektor_xlb", "1998-12-01"),
    "RSP": ("sp500_esit", "2003-05-01"),
    "AAPL": ("m7_aapl", "2000-01-01"),
    "MSFT": ("m7_msft", "2000-01-01"),
    "GOOGL": ("m7_googl", "2004-08-01"),
    "AMZN": ("m7_amzn", "2000-01-01"),
    "META": ("m7_meta", "2012-05-01"),
    "TSLA": ("m7_tsla", "2010-06-01"),
    "NVDA": ("m7_nvda", "2000-01-01"),
    "ZQ=F": ("fed_vadeli", "2000-01-01"),
    "EURUSD=X": ("eurusd", "2003-12-01"),
    "^VXN": ("vxn", "2001-02-01"),
    "^GVZ": ("gvz", "2008-06-03"),
    "HYG": ("hyg", "2007-04-11"),
    "LQD": ("lqd", "2002-07-30"),
}

GITHUB_SETLERI = {
    "gold-prices/main/data/monthly.csv": "altin.csv",
    "s-and-p-500/main/data/data.csv": "sp500.csv",
    "finance-vix/main/data/vix-daily.csv": "vix.csv",
    "oil-prices/main/data/wti-monthly.csv": "wti.csv",
    "cpi-us/main/data/cpiai.csv": "cpi.csv",
    "bond-yields-us-10y/main/data/monthly.csv": "y10.csv",
    "exchange-rates/main/data/monthly.csv": "kur.csv",
    "oil-prices/main/data/wti-daily.csv": "wti_gunluk.csv",
    "oil-prices/main/data/brent-daily.csv": "brent_gunluk.csv",
}

SECIM_TARIHLERI = ["2004-11-02", "2008-11-04", "2012-11-06", "2016-11-08", "2020-11-03", "2024-11-05"]
HALVING_TARIHLERI = ["2012-11-28", "2016-07-09", "2020-05-11", "2024-04-20"]


TARAYICI = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36", "Accept": "text/csv,application/json,text/html,application/xhtml+xml,*/*;q=0.8", "Accept-Language": "en-US,en;q=0.9"}


ZAMAN_ASIMI = int(os.environ.get("INDIRME_ZAMAN_ASIMI", "30"))
DENEME = 2
GERI_BILDIRIM = None


def kayit(kaynak, ad, durum, satir=0, ilk=None, son=None, hata=None):
    r = {"kaynak": kaynak, "ad": ad, "durum": durum, "satir": satir, "ilk": ilk, "son": son, "hata": hata}
    print(f"{'ok  ' if durum == 'ok' else 'HATA'} {kaynak:6s} {ad:30s} {satir:6d} satir {ilk or ''} -> {son or ''} {hata or ''}", flush=True)
    if GERI_BILDIRIM:
        GERI_BILDIRIM(r)
    return r


def getir(url, zaman_asimi=None, deneme=DENEME):
    son_hata = None
    for i in range(deneme):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=TARAYICI), timeout=zaman_asimi or ZAMAN_ASIMI) as yanit:
                return yanit.read()
        except Exception as e:
            son_hata = e
            time.sleep(1 + i)
    raise son_hata


def csv_getir(url, **kw):
    return pd.read_csv(io.BytesIO(getir(url)), **kw)


def guvenli_yaz(df, hedef, **kw):
    gecici = hedef.with_suffix(".tmp")
    df.to_csv(gecici, **kw)
    os.replace(gecici, hedef)


def github_cek(ham=None):
    ham = ham or HAM
    sonuc = []
    for kaynak, hedef in GITHUB_SETLERI.items():
        try:
            df = csv_getir(f"https://raw.githubusercontent.com/datasets/{kaynak}")
            guvenli_yaz(df, ham / hedef, index=False)
            sonuc.append(kayit("github", hedef, "ok", len(df), str(df.iloc[0, 0]), str(df.iloc[-1, 0])))
        except Exception as e:
            sonuc.append(kayit("github", hedef, "hata", hata=str(e)[:200]))
    return sonuc


def fred_cek(ham=None):
    ham = ham or HAM
    sonuc = []
    ust_uste = 0
    for seri, ad in FRED_SERILERI.items():
        if ust_uste >= FRED_PES_ET:
            sonuc.append(kayit("fred", ad, "hata", hata="atlandi: FRED yanit vermiyor"))
            continue
        try:
            df = pd.read_csv(io.BytesIO(getir(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={seri}&cosd=1980-01-01", zaman_asimi=FRED_ZAMAN_ASIMI, deneme=1)), na_values=".")
            ust_uste = 0
            df.columns = ["tarih", "deger"]
            df = df.dropna()
            guvenli_yaz(df, ham / f"fred_{ad}.csv", index=False)
            sonuc.append(kayit("fred", ad, "ok", len(df), str(df["tarih"].iloc[0]), str(df["tarih"].iloc[-1])))
        except Exception as e:
            ust_uste += 1
            sonuc.append(kayit("fred", ad, "hata", hata=str(e)[:200]))
    return sonuc


def yahoo_json_cozumle(veri):
    r = veri["chart"]["result"][0]
    q = r["indicators"]["quote"][0]
    n = len(r["timestamp"])
    def sayi(x):
        return pd.to_numeric(pd.Series(x if x is not None else [None] * n), errors="coerce")
    ham_kapanis = sayi(q.get("close"))
    kapanis = sayi(r["indicators"].get("adjclose", [{}])[0].get("adjclose") or q["close"])
    oran = (kapanis / ham_kapanis).where(ham_kapanis > 0).fillna(1.0)
    df = pd.DataFrame({
        "tarih": pd.to_datetime(r["timestamp"], unit="s").normalize(),
        "acilis": sayi(q.get("open")) * oran, "yuksek": sayi(q.get("high")) * oran, "dusuk": sayi(q.get("low")) * oran,
        "kapanis": kapanis, "hacim": sayi(q.get("volume")),
    })
    return df.dropna(subset=["kapanis"]).drop_duplicates("tarih", keep="last").set_index("tarih")


def yahoo_dogrudan(sembol, baslangic):
    p1 = int(pd.Timestamp(baslangic).timestamp())
    p2 = int(time.time()) + 86400
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sembol)}?period1={p1}&period2={p2}&interval=1d&events=history&includeAdjustedClose=true"
    return yahoo_json_cozumle(json.loads(getir(url).decode("utf-8")))


def yahoo_cek(ham=None):
    ham = ham or HAM
    sonuc = []
    for sembol, (ad, baslangic) in YAHOO_SEMBOLLERI.items():
        try:
            df = yahoo_dogrudan(sembol, baslangic)
            if len(df) < 10:
                raise ValueError("bos yanit")
            df.index.name = "tarih"
            guvenli_yaz(df, ham / f"yf_{ad}.csv")
            sonuc.append(kayit("yahoo", ad, "ok", len(df), str(df.index.min().date()), str(df.index.max().date())))
        except Exception as e:
            sonuc.append(kayit("yahoo", ad, "hata", hata=str(e)[:200]))
    return sonuc


def json_kayitlari(veri, anahtarlar):
    bulunan = []

    def gez(x):
        if isinstance(x, dict):
            if all(k in x for k in anahtarlar):
                bulunan.append(x)
            for v in x.values():
                gez(v)
        elif isinstance(x, list):
            for v in x:
                gez(v)

    gez(veri)
    return bulunan


def sayiya(x):
    try:
        return float(str(x).replace(",", ""))
    except (TypeError, ValueError):
        return None


def seri_yaz(ham, ad, kaynak, satirlar):
    df = pd.DataFrame(satirlar, columns=["tarih", "deger"]).dropna()
    df["tarih"] = pd.to_datetime(df["tarih"], errors="coerce").dt.strftime("%Y-%m-%d")
    df = df.dropna().drop_duplicates("tarih", keep="last").sort_values("tarih")
    if len(df) < 10:
        raise ValueError("bos yanit")
    guvenli_yaz(df, ham / f"{ad}.csv", index=False)
    return kayit(kaynak, ad, "ok", len(df), df["tarih"].iloc[0], df["tarih"].iloc[-1])


def nyfed_soma(ham):
    v = json.loads(getir("https://markets.newyorkfed.org/api/soma/summary.json").decode("utf-8"))
    return seri_yaz(ham, "nyfed_soma", "nyfed", [(r["asOfDate"], sayiya(r["total"])) for r in json_kayitlari(v, ("asOfDate", "total"))])


def nyfed_ters_repo(ham):
    bit = pd.Timestamp.now().strftime("%Y-%m-%d")
    satirlar = []
    for yil in range(2013, pd.Timestamp.now().year + 1):
        bas, son = f"{yil}-01-01", min(f"{yil}-12-31", bit)
        try:
            v = json.loads(getir(f"https://markets.newyorkfed.org/api/rp/reverserepo/propositions/search.json?startDate={bas}&endDate={son}").decode("utf-8"))
        except Exception:
            v = json.loads(getir(f"https://markets.newyorkfed.org/api/rp/all/all/results/search.json?startDate={bas}&endDate={son}").decode("utf-8"))
        for r in json_kayitlari(v, ("operationDate", "totalAmtAccepted")):
            if "operationType" in r and "reverse" not in str(r["operationType"]).lower():
                continue
            satirlar.append((r["operationDate"], sayiya(r["totalAmtAccepted"])))
    df = pd.DataFrame(satirlar, columns=["tarih", "deger"]).dropna().groupby("tarih", as_index=False)["deger"].sum()
    return seri_yaz(ham, "nyfed_ters_repo", "nyfed", df.values.tolist())


def hazine_tga(ham):
    satirlar, sayfa = [], 1
    while sayfa <= 20:
        v = json.loads(getir(f"https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/dts/operating_cash_balance?filter=record_date:gte:2005-01-01&sort=record_date&page[size]=5000&page[number]={sayfa}").decode("utf-8"))
        veri = v.get("data", [])
        for r in veri:
            tur = str(r.get("account_type", "")).lower()
            if "closing balance" in tur and ("tga" in tur or "general account" in tur):
                deger = sayiya(r.get("open_today_bal")) if sayiya(r.get("open_today_bal")) is not None else sayiya(r.get("close_today_bal"))
            elif tur.startswith("federal reserve account"):
                deger = sayiya(r.get("close_today_bal"))
            else:
                continue
            satirlar.append((r.get("record_date"), deger))
        toplam_sayfa = (v.get("meta") or {}).get("total-pages") or 1
        if sayfa >= toplam_sayfa or not veri:
            break
        sayfa += 1
    return seri_yaz(ham, "hazine_tga", "hazine", satirlar)


def ecb_m2(ham):
    df = pd.read_csv(io.BytesIO(getir("https://data-api.ecb.europa.eu/service/data/BSI/M.U2.Y.V.M20.X.1.U2.2300.Z01.E?format=csvdata")))
    return seri_yaz(ham, "ecb_m2", "ecb", list(zip(df["TIME_PERIOD"].astype(str) + "-01", pd.to_numeric(df["OBS_VALUE"], errors="coerce"))))


def ecb_bilanco(ham):
    son = None
    for anahtar in ("ILM/W.U2.C.T000000.Z5.Z01", "ILM/M.U2.C.T000000.Z5.Z01"):
        try:
            df = pd.read_csv(io.BytesIO(getir(f"https://data-api.ecb.europa.eu/service/data/{anahtar}?format=csvdata")))
            donem = df["TIME_PERIOD"].astype(str)
            tarih = pd.to_datetime(donem.str.replace(r"-W(\d+)$", "", regex=True), errors="coerce")
            haftalik = donem.str.contains("-W")
            if haftalik.any():
                tarih = pd.to_datetime(donem + "-5", format="%G-W%V-%u", errors="coerce")
            return seri_yaz(ham, "ecb_bilanco", "ecb", list(zip(tarih, pd.to_numeric(df["OBS_VALUE"], errors="coerce"))))
        except Exception as e:
            son = e
    raise son


def defillama_stablecoin(ham):
    v = json.loads(getir("https://stablecoins.llama.fi/stablecoincharts/all").decode("utf-8"))
    satirlar = []
    for r in v:
        toplam = r.get("totalCirculatingUSD") or {}
        satirlar.append((pd.to_datetime(int(r["date"]), unit="s"), float(sum(x for x in toplam.values() if isinstance(x, (int, float))))))
    return seri_yaz(ham, "defillama_stablecoin", "defillama", satirlar)


LIKIDITE_KAYNAKLARI = {"nyfed_soma": nyfed_soma, "nyfed_ters_repo": nyfed_ters_repo, "hazine_tga": hazine_tga, "ecb_m2": ecb_m2, "ecb_bilanco": ecb_bilanco, "defillama_stablecoin": defillama_stablecoin}


def likidite_cek(ham=None):
    ham = ham or HAM
    sonuc = []
    for ad, f in LIKIDITE_KAYNAKLARI.items():
        try:
            sonuc.append(f(ham))
        except Exception as e:
            sonuc.append(kayit("likidite", ad, "hata", hata=str(e)[:200]))
    return sonuc


DVOL_BASLANGIC = "2021-03-24"


def deribit_dvol(ham=None):
    ham = ham or HAM
    hedef = ham / "deribit_dvol.csv"
    bas = pd.Timestamp(DVOL_BASLANGIC)
    eski = None
    if hedef.exists():
        try:
            eski = pd.read_csv(hedef)
            bas = max(bas, pd.Timestamp(eski["tarih"].iloc[-1]) - pd.Timedelta(days=10))
        except (ValueError, KeyError, IndexError):
            eski = None
    satirlar = []
    simdi = pd.Timestamp.now()
    hata = None
    while bas < simdi:
        bit = min(bas + pd.DateOffset(years=1), simdi)
        try:
            v = json.loads(getir(f"https://www.deribit.com/api/v2/public/get_volatility_index_data?currency=BTC&start_timestamp={int(bas.timestamp() * 1000)}&end_timestamp={int(bit.timestamp() * 1000)}&resolution=43200", deneme=1).decode("utf-8"))
            for kayit_ in (v.get("result") or {}).get("data") or []:
                satirlar.append((pd.to_datetime(int(kayit_[0]), unit="ms").normalize(), float(kayit_[4])))
        except Exception as e:
            hata = e
            break
        bas = bit
        time.sleep(1)
    if not satirlar:
        return [kayit("zimni", "deribit_dvol", "hata", hata=str(hata)[:200] if hata else "bos yanit")]
    df = pd.DataFrame(satirlar, columns=["tarih", "deger"]).groupby("tarih", as_index=False)["deger"].mean()
    if eski is not None:
        eski["tarih"] = pd.to_datetime(eski["tarih"])
        df = pd.concat([eski, df], ignore_index=True)
    df["tarih"] = pd.to_datetime(df["tarih"]).dt.strftime("%Y-%m-%d")
    df = df.drop_duplicates("tarih", keep="last").sort_values("tarih")
    guvenli_yaz(df, hedef, index=False)
    return [kayit("zimni", "deribit_dvol", "ok", len(df), df["tarih"].iloc[0], df["tarih"].iloc[-1])]


def zimni_cek(ham=None):
    return deribit_dvol(ham or HAM)


def olay_takvimi(ham=None):
    ham = ham or HAM
    satirlar = [{"tarih": t, "olay": "abd_secimi"} for t in SECIM_TARIHLERI] + [{"tarih": t, "olay": "btc_halving"} for t in HALVING_TARIHLERI]
    guvenli_yaz(pd.DataFrame(satirlar).sort_values("tarih"), ham / "olaylar.csv", index=False)
    return [kayit("olay", "olaylar.csv", "ok", len(satirlar))]


CAPE_ADRESI = "https://www.multpl.com/shiller-pe/table/by-month"
AYLAR = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12}


def cape_cozumle(metin):
    import re

    satirlar = []
    for ay, gun, yil, deger in re.findall(r"([A-Z][a-z]{2})\s+(\d{1,2}),\s*(\d{4})\s*</td>\s*<td[^>]*>\s*([\d.]+)", metin):
        m = AYLAR.get(ay.lower())
        if m is None:
            continue
        satirlar.append({"tarih": f"{int(yil):04d}-{m:02d}-01", "cape": float(deger)})
    if not satirlar:
        raise ValueError("cape tablosu bulunamadi")
    d = pd.DataFrame(satirlar).drop_duplicates("tarih", keep="first").sort_values("tarih")
    return d[(d["cape"] > 3) & (d["cape"] < 100)]


def cape_cek(ham=None):
    ham = ham or HAM
    try:
        d = cape_cozumle(getir(CAPE_ADRESI).decode("utf-8", "ignore"))
        d = d[d["tarih"] >= "2000-01-01"]
        guvenli_yaz(d, ham / "cape_aylik.csv", index=False)
        return [kayit("multpl", "cape_aylik.csv", "ok", len(d), str(d.iloc[0, 0]), str(d.iloc[-1, 0]))]
    except Exception as e:
        return [kayit("multpl", "cape_aylik.csv", "hata", hata=str(e)[:200])]


CFTC_ADRES = "https://www.cftc.gov/files/dea/history/fut_fin_txt_{yil}.zip"
CFTC_GUNCEL = "https://www.cftc.gov/dea/newcot/FinFutWk.txt"
CFTC_PIYASALAR = {"NASDAQ-100 Consolidated": "nasdaq100", "S&P 500 Consolidated": "sp500"}


def cftc_satirlari(metin):
    import csv

    cikti = []
    for satir in csv.reader(io.StringIO(metin)):
        if len(satir) < 17:
            continue
        ad = satir[0].strip()
        piyasa = next((v for k, v in CFTC_PIYASALAR.items() if ad.startswith(k)), None)
        if piyasa is None:
            continue
        try:
            cikti.append({"tarih": satir[2].strip(), "piyasa": piyasa, "acik_pozisyon": int(satir[7]), "dealer_uzun": int(satir[8]), "dealer_kisa": int(satir[9]), "varlik_yoneticisi_uzun": int(satir[11]), "varlik_yoneticisi_kisa": int(satir[12]),
                          "kaldiracli_uzun": int(satir[14]), "kaldiracli_kisa": int(satir[15]), "kaldiracli_spread": int(satir[16])})
        except ValueError:
            continue
    return cikti


def cftc_cek(ham=None):
    import zipfile

    ham = ham or HAM
    hedef = ham / "cftc_tff.csv"
    satirlar = []
    hatalar = []
    eski = pd.read_csv(hedef) if hedef.exists() else None
    ilk_yil = 2010 if eski is None or eski.empty else int(str(eski["tarih"].max())[:4])
    for yil in range(ilk_yil, pd.Timestamp.now().year + 1):
        try:
            z = zipfile.ZipFile(io.BytesIO(getir(CFTC_ADRES.format(yil=yil), zaman_asimi=120)))
            for ad in z.namelist():
                satirlar += cftc_satirlari(z.read(ad).decode("utf-8", "ignore"))
        except Exception as e:
            hatalar.append(f"{yil}: {str(e)[:80]}")
    try:
        satirlar += cftc_satirlari(getir(CFTC_GUNCEL).decode("utf-8", "ignore"))
    except Exception as e:
        hatalar.append(f"guncel: {str(e)[:80]}")
    if not satirlar:
        return [kayit("cftc", "cftc_tff.csv", "hata", hata="; ".join(hatalar)[:200])]
    df = pd.DataFrame(satirlar)
    if eski is not None and not eski.empty:
        df = pd.concat([eski, df], ignore_index=True)
    df["tarih"] = pd.to_datetime(df["tarih"], errors="coerce")
    df = df.dropna(subset=["tarih"]).drop_duplicates(["tarih", "piyasa"], keep="last").sort_values(["piyasa", "tarih"])
    df["tarih"] = df["tarih"].dt.strftime("%Y-%m-%d")
    guvenli_yaz(df, hedef, index=False)
    return [kayit("cftc", "cftc_tff.csv", "ok", len(df), str(df["tarih"].min()), str(df["tarih"].max()), "; ".join(hatalar)[:120] or None)]


ADIMLAR = {"yahoo": yahoo_cek, "fred": fred_cek, "github": github_cek, "likidite": likidite_cek, "zimni": zimni_cek, "olaylar": olay_takvimi, "cape": cape_cek, "cftc": cftc_cek}


DURUM_DOSYASI = "_guncelleme.json"


def son_guncelleme(ham=None):
    yol = Path(ham or HAM) / DURUM_DOSYASI
    try:
        return json.loads(yol.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def calistir(ham=None, secim=None):
    ham = Path(ham or HAM)
    ham.mkdir(parents=True, exist_ok=True)
    sonuc = []
    for ad in secim or list(ADIMLAR):
        sonuc += ADIMLAR[ad](ham)
    ozet = {"zaman": pd.Timestamp.now(tz="UTC").isoformat(timespec="seconds"), "basarili": sum(r["durum"] == "ok" for r in sonuc), "toplam": len(sonuc), "sonuclar": sonuc}
    (ham / DURUM_DOSYASI).write_text(json.dumps(ozet, ensure_ascii=False, indent=1), encoding="utf-8")
    return sonuc


def main():
    calistir(HAM, sys.argv[1:] or None)


if __name__ == "__main__":
    main()
