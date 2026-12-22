import re
from pathlib import Path

import pandas as pd

OLUMLU = {"gain", "gains", "gained", "gaining", "rising", "rallying", "surging", "soaring", "jumping", "climbing", "advancing", "recovering", "rebounding", "improving", "rally", "rallies", "rallied", "surge", "surges", "surged", "soar", "soars", "soared", "jump", "jumps", "jumped", "rise", "rises", "rose", "record", "high", "highs", "beat", "beats", "strong", "stronger", "growth", "boost", "boosts", "boosted", "upgrade", "upgrades", "upgraded", "optimism", "optimistic", "recovery", "recovers", "rebound", "rebounds", "bull", "bullish", "profit", "profits", "outperform", "expands", "expansion", "improve", "improves", "improved", "confidence", "resilient", "robust", "upbeat", "positive", "advance", "advances", "climb", "climbs", "climbed", "relief", "easing", "eases", "cut", "cuts"}
OLUMSUZ = {"fall", "falls", "fell", "falling", "dropping", "plunging", "sliding", "sinking", "tumbling", "slumping", "crashing", "declining", "weakening", "losing", "drop", "drops", "dropped", "plunge", "plunges", "plunged", "slump", "slumps", "slumped", "tumble", "tumbles", "tumbled", "sink", "sinks", "sank", "slide", "slides", "slid", "crash", "crashes", "crashed", "selloff", "sell-off", "rout", "loss", "losses", "lose", "loses", "lost", "weak", "weaker", "weakness", "miss", "misses", "missed", "downgrade", "downgrades", "downgraded", "fear", "fears", "panic", "recession", "slowdown", "contraction", "bear", "bearish", "warning", "warns", "warned", "risk", "risks", "risky", "volatile", "volatility", "turmoil", "crisis", "default", "bankruptcy", "layoffs", "cuts jobs", "inflation", "tariff", "tariffs", "sanctions", "war", "attack", "attacks", "strike", "strikes", "shutdown", "decline", "declines", "declined", "pressure", "concern", "concerns", "worries", "worried", "uncertainty", "hike", "hikes", "tightening", "bubble", "overvalued", "shock", "stagflation"}
DEGIL = {"not", "no", "never", "without", "hardly", "despite", "fail", "fails", "failed"}
KONULAR = {
    "cip_ai": ["chip", "chips", "semiconductor", "nvidia", "amd", "intel", "micron", "tsmc", "ai ", "artificial intelligence", "openai", "data center", "datacenter", "gpu", "broadcom"],
    "fed_faiz": ["fed", "fomc", "powell", "rate cut", "rate hike", "interest rate", "treasury yield", "yields", "federal reserve", "central bank", "ecb"],
    "enflasyon": ["inflation", "cpi", "pce", "prices", "consumer price", "wage", "wages"],
    "petrol_jeopolitik": ["oil", "crude", "opec", "brent", "wti", "middle east", "iran", "israel", "russia", "ukraine", "china", "taiwan", "tariff", "sanction", "war", "geopolit"],
    "kripto": ["bitcoin", "btc", "crypto", "ethereum", "coinbase", "stablecoin", "blockchain"],
    "altin": ["gold", "bullion", "precious metal", "silver"],
    "buyume_istihdam": ["jobs", "payroll", "unemployment", "gdp", "recession", "growth", "retail sales", "consumer", "manufacturing", "pmi"],
    "likidite": ["liquidity", "quantitative tightening", "quantitative easing", "balance sheet", " qt ", " qe ", "money supply", " m2", "stablecoin", "repo market", "bank reserves", "liquidity injection"],
    "teknoloji_kazanc": ["earnings", "revenue", "guidance", "apple", "microsoft", "amazon", "alphabet", "google", "meta", "tesla", "nasdaq", "tech"],
}
KELIME = re.compile(r"[a-z][a-z\-']+")


def skor(metin):
    m = (metin or "").lower()
    kelimeler = KELIME.findall(m)
    olumlu = olumsuz = 0
    for i, k in enumerate(kelimeler):
        degil = any(x in DEGIL for x in kelimeler[max(0, i - 3) : i])
        if k in OLUMLU:
            olumsuz, olumlu = (olumsuz + 1, olumlu) if degil else (olumsuz, olumlu + 1)
        elif k in OLUMSUZ:
            olumsuz, olumlu = (olumsuz, olumlu + 1) if degil else (olumsuz + 1, olumlu)
    toplam = olumlu + olumsuz
    return {"olumlu": olumlu, "olumsuz": olumsuz, "net": (olumlu - olumsuz) / toplam if toplam else 0.0}


def konular(metin):
    m = " " + (metin or "").lower() + " "
    return [k for k, anahtarlar in KONULAR.items() if any(a in m for a in anahtarlar)]


def puanla(df):
    if df.empty:
        return df.assign(olumlu=[], olumsuz=[], net=[], konular=[])
    metin = (df["baslik"].fillna("") + ". " + df["ozet"].fillna("")).tolist()
    s = pd.DataFrame([skor(x) for x in metin])
    out = df.copy()
    out["olumlu"], out["olumsuz"], out["net"] = s["olumlu"].to_numpy(), s["olumsuz"].to_numpy(), s["net"].to_numpy()
    out["konular"] = [";".join(konular(x)) for x in metin]
    out["gun"] = pd.to_datetime(out["tarih"], errors="coerce").dt.strftime("%Y-%m-%d")
    return out


def gunluk_seri(puanli):
    if puanli.empty:
        return pd.DataFrame()
    g = puanli.groupby("gun")
    seri = pd.DataFrame({"haber_sayisi": g.size(), "net": g["net"].mean(), "olumsuz_orani": g.apply(lambda x: (x["net"] < 0).mean())})
    for konu in KONULAR:
        m = puanli[puanli["konular"].str.contains(konu, na=False)]
        gk = m.groupby("gun")
        seri[f"{konu}_sayi"] = gk.size()
        seri[f"{konu}_net"] = gk["net"].mean()
    seri = seri.fillna({c: 0 for c in seri.columns if c.endswith("_sayi")})
    seri.index.name = "gun"
    return seri.round(3)


def calistir(haber_dizini, kutuphane):
    from src.haber import topla

    df = topla.oku(haber_dizini)
    puanli = puanla(df)
    from src.haber import finbert

    puanli, _ = finbert.uygula(puanli, haber_dizini)
    seri = gunluk_seri(puanli)
    hedef = Path(kutuphane) / "ozellikler"
    hedef.mkdir(parents=True, exist_ok=True)
    seri.to_csv(hedef / "haber_gunluk.csv")
    puanli.to_csv(Path(haber_dizini) / "basliklar_puanli.csv", index=False)
    return puanli, seri
