import numpy as np
import pandas as pd

from src.model import temel

TEST_YIL = 10
MIN_EGITIM = 104
YENILEME = 4
CEZA = 2.0
TEKRAR = 500
TOHUM = 23
MIN_BAGIMSIZ = 20


def sigmoid(z):
    return 1.0 / (1.0 + np.exp(-np.clip(z, -30, 30)))


def logit(p):
    p = np.clip(p, 0.005, 0.995)
    return np.log(p / (1 - p))


def egit(x, y, ceza=CEZA):
    n, k = x.shape
    ort, std = x.mean(axis=0), x.std(axis=0)
    std[std < 1e-9] = 1.0
    a = np.hstack([np.ones((n, 1)), (x - ort) / std])
    w = np.zeros(k + 1)
    m = (y.sum() + 0.5) / (n + 1)
    w[0] = np.log(m / (1 - m))
    reg = np.eye(k + 1) * ceza
    reg[0, 0] = 0.0
    for _ in range(40):
        p = sigmoid(a @ w)
        g = a.T @ (p - y) + reg @ w
        h = (a * (p * (1 - p))[:, None]).T @ a + reg + 1e-6 * np.eye(k + 1)
        adim = np.linalg.solve(h, g)
        w = w - adim
        if np.max(np.abs(adim)) < 1e-7:
            break
    return {"w": w, "ort": ort, "std": std}


def tahmin(m, x):
    z = (np.atleast_2d(x) - m["ort"]) / m["std"]
    return sigmoid(m["w"][0] + z @ m["w"][1:])


def fan_olasiligi(q, esik):
    return np.array([temel.cdf(q[i], esik) for i in range(len(q))])


def ek_ozellikler(X, tarihler):
    k = X.reindex(tarihler)
    sutunlar = {}
    if "oyn3" in k:
        sutunlar["log_oynaklik"] = np.log(k["oyn3"].clip(lower=1e-4)).to_numpy(dtype=float)
    if "zirve_uzaklik" in k:
        sutunlar["zirve_uzaklik"] = k["zirve_uzaklik"].to_numpy(dtype=float)
    if "r1" in k:
        sutunlar["getiri_1ay"] = k["r1"].to_numpy(dtype=float)
    if "vix" in k and k["vix"].notna().mean() > 0.8:
        sutunlar["log_vix"] = np.log(k["vix"].clip(lower=1e-3)).to_numpy(dtype=float)
    return sutunlar


def matris(p_fan, ek):
    adlar = ["fan_logit"] + list(ek)
    x = np.column_stack([logit(p_fan)] + [ek[a] for a in ek]) if ek else logit(p_fan)[:, None]
    return x, adlar


def brier(p, y):
    return float(np.mean((p - y) ** 2))


def oran(b_a, b_b):
    return None if b_b <= 0 else 1 - b_a / b_b


def auc(p, y):
    pos, neg = p[y == 1], p[y == 0]
    if len(pos) == 0 or len(neg) == 0:
        return None
    r = pd.Series(np.concatenate([pos, neg])).rank().to_numpy()
    return round(float((r[: len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg))), 3)


def blok_guven(pa, pb, y, blok):
    rng = np.random.default_rng(TOHUM)
    n = len(y)
    if n < 2 * blok:
        return None
    k = int(np.ceil(n / blok))
    sonuc = []
    for _ in range(TEKRAR):
        bas = rng.integers(0, n - blok + 1, size=k)
        idx = np.concatenate([np.arange(b, b + blok) for b in bas])[:n]
        r = oran(brier(pa[idx], y[idx]), brier(pb[idx], y[idx]))
        if r is not None:
            sonuc.append(r)
    if len(sonuc) < TEKRAR // 2:
        return None
    return [round(float(np.percentile(sonuc, 2.5)), 3), round(float(np.percentile(sonuc, 97.5)), 3)]


def yuru(tarih, x, o, gun, test_bas):
    n = len(o)
    p_yeni, p_taban = np.full(n, np.nan), np.full(n, np.nan)
    gecerli = ~np.isnan(x).any(axis=1)
    model, taban, son = None, None, -YENILEME
    for i in range(n):
        if tarih[i] < test_bas:
            continue
        if model is None or i - son >= YENILEME:
            egitim = np.where((tarih + pd.Timedelta(days=gun) <= tarih[i]) & gecerli)[0]
            if len(egitim) < MIN_EGITIM:
                continue
            ye = o[egitim]
            taban = float((ye.sum() + 0.5) / (len(ye) + 1))
            model = egit(x[egitim], ye) if min(ye.sum(), len(ye) - ye.sum()) >= 5 else None
            son = i
        p_taban[i] = taban
        p_yeni[i] = float(tahmin(model, x[i])[0]) if model is not None and gecerli[i] else np.nan
    return p_yeni, p_taban


def degerlendir(w, X, fan_ad, esik, gun):
    tarih = pd.DatetimeIndex(w["tarih"])
    y = np.asarray(w["y"], dtype=float)
    o = (y <= esik).astype(float)
    p_fan = fan_olasiligi(w[f"fan_{fan_ad}"], esik)
    ek = ek_ozellikler(X, tarih)
    x, adlar = matris(p_fan, ek)
    test_bas = tarih[-1] - pd.DateOffset(years=TEST_YIL)
    p_yeni, p_taban = yuru(tarih, x, o, gun, test_bas)
    m = ~np.isnan(p_yeni) & ~np.isnan(p_taban)
    if m.sum() < 52:
        return {"durum": "yetersiz", "esik": esik, "n": int(m.sum())}
    pn, pf, pt, oo = p_yeni[m], p_fan[m], p_taban[m], o[m]
    n = len(oo)
    hafta = max(1, int(round(gun / 7)))
    blok = max(26, 2 * hafta)
    yari = n // 2
    parca = [slice(0, yari), slice(yari, n)]
    bt, bf, bn = brier(pt, oo), brier(pf, oo), brier(pn, oo)
    cikti = {
        "durum": "ok", "esik": esik, "n": int(n), "bagimsiz": int(n // hafta), "baslangic": tarih[m][0].strftime("%Y-%m-%d"), "bitis": tarih[m][-1].strftime("%Y-%m-%d"),
        "gercek_oran": round(float(oo.mean()), 3), "ort_taban": round(float(pt.mean()), 3), "ort_mevcut": round(float(pf.mean()), 3), "ort_yeni": round(float(pn.mean()), 3),
        "brier": {"taban": round(bt, 4), "mevcut": round(bf, 4), "yeni": round(bn, 4)},
        "beceri_mevcut": None if oran(bf, bt) is None else round(oran(bf, bt), 3),
        "beceri_yeni": None if oran(bn, bt) is None else round(oran(bn, bt), 3),
        "iyilesme": None if oran(bn, bf) is None else round(oran(bn, bf), 3),
        "yarilar": {
            "beceri_mevcut": [None if oran(brier(pf[s], oo[s]), brier(pt[s], oo[s])) is None else round(oran(brier(pf[s], oo[s]), brier(pt[s], oo[s])), 3) for s in parca],
            "beceri_yeni": [None if oran(brier(pn[s], oo[s]), brier(pt[s], oo[s])) is None else round(oran(brier(pn[s], oo[s]), brier(pt[s], oo[s])), 3) for s in parca],
            "iyilesme": [None if oran(brier(pn[s], oo[s]), brier(pf[s], oo[s])) is None else round(oran(brier(pn[s], oo[s]), brier(pf[s], oo[s])), 3) for s in parca],
        },
        "guven_iyilesme": blok_guven(pn, pf, oo, blok), "guven_beceri_yeni": blok_guven(pn, pt, oo, blok),
        "auc": {"mevcut": auc(pf, oo), "yeni": auc(pn, oo)}, "ozellikler": adlar,
    }
    sira = np.argsort(pn)
    cikti["kovalar"] = [{"ad": ad, "tahmin": round(float(pn[i].mean()), 3), "mevcut": round(float(pf[i].mean()), 3), "gercek": round(float(oo[i].mean()), 3), "n": int(len(i))}
                        for ad, i in zip(("dusuk", "orta", "yuksek"), np.array_split(sira, 3)) if len(i)]
    cikti["hukum"] = hukum(cikti)
    return cikti


def hukum(c):
    if c.get("durum") != "ok":
        return "yetersiz"
    if c["bagimsiz"] < MIN_BAGIMSIZ:
        return "yetersiz"
    by, iy = c["yarilar"]["beceri_yeni"], c["yarilar"]["iyilesme"]
    if any(v is None for v in by + iy):
        return "yetersiz"
    g = c["guven_iyilesme"]
    if all(v > 0 for v in by) and all(v > 0 for v in iy):
        return "gecti" if g and g[0] > 0 else "kismen"
    return "gecmedi"


def canli_model(w, X, fan_ad, esik, gun, son_tarih):
    tarih = pd.DatetimeIndex(w["tarih"])
    o = (np.asarray(w["y"], dtype=float) <= esik).astype(float)
    p_fan = fan_olasiligi(w[f"fan_{fan_ad}"], esik)
    ek = ek_ozellikler(X, tarih)
    x, adlar = matris(p_fan, ek)
    egitim = np.where((tarih + pd.Timedelta(days=gun) <= son_tarih) & ~np.isnan(x).any(axis=1))[0]
    if len(egitim) < MIN_EGITIM or min(o[egitim].sum(), len(egitim) - o[egitim].sum()) < 5:
        return None
    m = egit(x[egitim], o[egitim])
    simdi = ek_ozellikler(X, pd.DatetimeIndex([X.index[-1]]))
    ek_simdi = [float(simdi[a][0]) for a in adlar[1:]]
    if any(np.isnan(v) for v in ek_simdi):
        return None
    return {"w": m["w"].tolist(), "ort": m["ort"].tolist(), "std": m["std"].tolist(), "ozellikler": adlar, "ek": ek_simdi}


def canli_olasilik(cm, p_fan):
    x = np.array([float(logit(np.array([p_fan]))[0])] + cm["ek"])
    m = {"w": np.array(cm["w"]), "ort": np.array(cm["ort"]), "std": np.array(cm["std"])}
    return float(tahmin(m, x)[0])
