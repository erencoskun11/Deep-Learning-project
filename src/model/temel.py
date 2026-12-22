import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from joblib import Parallel, delayed
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from src.model import veri_seti as vs

SURUM = "temel-1"
KANTILLER = (0.05, 0.1, 0.25, 0.5, 0.75, 0.9, 0.95)
BANTLAR = (5, 10)
TEST_BASLANGIC = pd.Period("1995-01", "M")
KILITLI_TEST_BASLANGIC = pd.Period("2025-01", "M")
YENIDEN_EGITIM_AY = 12
MIN_EGITIM = 180
YON_MODELLERI = ("taban", "momentum", "lojistik")
FAN_MODELLERI = ("iklim", "gbm", "gbm_uyumlu")
KALIBRASYON_PAYI = 0.25
MIN_BECERI = 0.01
KAPSAMA_TOLERANSI = 0.05
IS_SAYISI = int(os.environ.get("MODEL_IS_SAYISI", "4"))
PARALEL_TURU = os.environ.get("MODEL_PARALEL", "processes")
MOMENTUM_OZELLIGI = {"nasdaq100": "sp_get12", "sp500": "sp_get12", "altin": "altin_get12"}


class Taban:
    def fit(self, X, y, **_):
        self.p = float(np.clip((y > 0).mean(), 0.01, 0.99))
        return self

    def olasilik(self, X, **_):
        return np.full(len(X), self.p)


class Momentum:
    def __init__(self, sutun):
        self.sutun = sutun

    def fit(self, X, y, **_):
        m = X[:, self.sutun] > 0
        yukari = y > 0
        self.p_art = float((yukari[m].sum() + 1) / (m.sum() + 2))
        self.p_eks = float((yukari[~m].sum() + 1) / ((~m).sum() + 2))
        return self

    def olasilik(self, X, **_):
        return np.where(X[:, self.sutun] > 0, self.p_art, self.p_eks)


class Lojistik:
    def fit(self, X, y, **_):
        yukari = (y > 0).astype(int)
        if yukari.min() == yukari.max():
            self.sabit = float(yukari[0])
            return self
        self.sabit = None
        self.m = make_pipeline(StandardScaler(), LogisticRegression(C=0.05, max_iter=2000)).fit(X, yukari)
        return self

    def olasilik(self, X, **_):
        if self.sabit is not None:
            return np.full(len(X), self.sabit)
        return self.m.predict_proba(X)[:, 1]


class Iklim:
    def fit(self, X, y, **_):
        self.q = np.quantile(y, KANTILLER)
        return self

    def kantiller(self, X):
        return np.tile(self.q, (len(X), 1))


def kantil_agaci(q):
    return HistGradientBoostingRegressor(loss="quantile", quantile=q, max_iter=80, max_depth=2, learning_rate=0.05, min_samples_leaf=20, early_stopping=False, random_state=7)


class Gbm:
    def fit(self, X, y, **_):
        self.m = [kantil_agaci(q).fit(X, y) for q in KANTILLER]
        return self

    def kantiller(self, X):
        return np.sort(np.column_stack([m.predict(X) for m in self.m]), axis=1)


class GbmUyumlu:
    def __init__(self, ufuk):
        self.ufuk = ufuk

    def fit(self, X, y, **_):
        n_kal = max(int(len(y) * KALIBRASYON_PAYI), 36)
        kes = len(y) - n_kal
        self.ic = Gbm().fit(X[: kes - self.ufuk], y[: kes - self.ufuk])
        q = self.ic.kantiller(X[kes:])
        yk = y[kes:]
        self.duzeltme = {}
        for i in range(len(KANTILLER) // 2):
            j = len(KANTILLER) - 1 - i
            hedef = KANTILLER[j] - KANTILLER[i]
            skor = np.maximum(q[:, i] - yk, yk - q[:, j])
            seviye = min(1.0, np.ceil((len(yk) + 1) * hedef) / len(yk))
            self.duzeltme[i] = float(np.quantile(skor, seviye))
        return self

    def kantiller(self, X):
        q = self.ic.kantiller(X)
        for i, d in self.duzeltme.items():
            j = len(KANTILLER) - 1 - i
            q[:, i] -= d
            q[:, j] += d
        return np.sort(q, axis=1)


def yon_modeli(ad, varlik):
    if ad == "taban":
        return Taban()
    if ad == "momentum":
        return Momentum(vs.OZELLIKLER.index(MOMENTUM_OZELLIGI[varlik]))
    return Lojistik()


def fan_modeli(ad, ufuk):
    if ad == "iklim":
        return Iklim()
    return Gbm() if ad == "gbm" else GbmUyumlu(ufuk)


def brier(p, y):
    return float(np.mean((p - (y > 0)) ** 2))


def log_kayip(p, y):
    p = np.clip(p, 1e-4, 1 - 1e-4)
    k = (y > 0).astype(float)
    return float(-np.mean(k * np.log(p) + (1 - k) * np.log(1 - p)))


def pinball(q, y):
    fark = y[:, None] - q
    a = np.array(KANTILLER)[None, :]
    return float(np.mean(np.maximum(a * fark, (a - 1) * fark)))


def kapsama(q, y, alt, ust):
    i, j = KANTILLER.index(alt), KANTILLER.index(ust)
    return float(np.mean((y >= q[:, i]) & (y <= q[:, j])))


def cdf(q_satir, x):
    return float(np.interp(x, q_satir, KANTILLER, left=KANTILLER[0] / 2, right=1 - (1 - KANTILLER[-1]) / 2))


def bant_olasiliklari(q_satir):
    sonuc = {}
    for b in BANTLAR:
        alt, ust = cdf(q_satir, -b), cdf(q_satir, b)
        sonuc[str(b)] = {"dusus": round(alt, 3), "yatay": round(ust - alt, 3), "yukselis": round(1 - ust, 3)}
    return sonuc


def ileri_yuruyen(o, varlik, ufuk, bitis, baslangic=TEST_BASLANGIC, adim=YENIDEN_EGITIM_AY):
    hedef = vs.hedef_adi(varlik, ufuk)
    test = o.loc[(o.index >= baslangic) & (o.index < bitis - ufuk) & o[hedef].notna()]
    kayit = {m: [] for m in YON_MODELLERI + FAN_MODELLERI}
    gercek, aylar = [], []
    egitim_noktalari = test.index[::adim]
    for i, r in enumerate(egitim_noktalari):
        son = egitim_noktalari[i + 1] if i + 1 < len(egitim_noktalari) else bitis
        parca = test.loc[(test.index >= r) & (test.index < son)]
        X, y = vs.egitim_satirlari(o, varlik, ufuk, r)
        if len(y) < MIN_EGITIM or parca.empty:
            continue
        Xt = parca[vs.OZELLIKLER].to_numpy()
        for ad in YON_MODELLERI:
            kayit[ad].append(yon_modeli(ad, varlik).fit(X, y).olasilik(Xt))
        for ad in FAN_MODELLERI:
            kayit[ad].append(fan_modeli(ad, ufuk).fit(X, y).kantiller(Xt))
        gercek.append(parca[hedef].to_numpy())
        aylar += [str(a) for a in parca.index]
    y = np.concatenate(gercek)
    yon = {ad: np.concatenate(kayit[ad]) for ad in YON_MODELLERI}
    fan = {ad: np.vstack(kayit[ad]) for ad in FAN_MODELLERI}
    return aylar, y, yon, fan


def degerlendir(aylar, y, yon, fan, ufuk):
    b_taban = brier(yon["taban"], y)
    yon_skor = {}
    for ad, p in yon.items():
        b = brier(p, y)
        yon_skor[ad] = {"brier": round(b, 4), "beceri": round(1 - b / b_taban, 4), "log_kayip": round(log_kayip(p, y), 4), "isabet": round(float(np.mean((p > 0.5) == (y > 0))), 4)}
    p_iklim = pinball(fan["iklim"], y)
    fan_skor = {}
    for ad, q in fan.items():
        pb = pinball(q, y)
        fan_skor[ad] = {"pinball": round(pb, 4), "beceri": round(1 - pb / p_iklim, 4), "kapsama_90": round(kapsama(q, y, 0.05, 0.95), 3), "kapsama_50": round(kapsama(q, y, 0.25, 0.75), 3)}
    return {
        "test_donemi": [aylar[0], aylar[-1]], "ornek": len(y), "bagimsiz_ornek": int(len(y) // ufuk),
        "gercek_yukselis_orani": round(float(np.mean(y > 0)), 3), "yon": yon_skor, "fan": fan_skor,
    }


def sampiyon_sec(skorlar, taban_ad):
    uygun = {a: v for a, v in skorlar.items() if a != taban_ad and v["beceri"] > MIN_BECERI and abs(v.get("kapsama_90", 0.9) - 0.9) <= KAPSAMA_TOLERANSI}
    return max(uygun, key=lambda a: uygun[a]["beceri"]) if uygun else taban_ad


def bugun_tahmini(o, varlik, ufuk, yon_ad, fan_ad):
    son_ay = o.index[-1]
    X, y = vs.egitim_satirlari(o, varlik, ufuk, son_ay)
    x = o.loc[[son_ay], vs.OZELLIKLER].to_numpy()
    p = float(yon_modeli(yon_ad, varlik).fit(X, y).olasilik(x)[0])
    q = fan_modeli(fan_ad, ufuk).fit(X, y).kantiller(x)[0]
    return {
        "yukselis_olasiligi": round(p, 3), "yon_modeli": yon_ad, "fan_modeli": fan_ad,
        "kantiller": {str(k): round(float(v), 2) for k, v in zip(KANTILLER, q)},
        "bantlar": bant_olasiliklari(q), "egitim_ornegi": len(y),
    }


def hedef_isle(o, varlik, ufuk, bitis, baslangic, adim):
    with threadpool_limits(1):
        aylar, y, yon, fan = ileri_yuruyen(o, varlik, ufuk, bitis, baslangic, adim)
        d = degerlendir(aylar, y, yon, fan, ufuk)
        d["sampiyon_yon"] = sampiyon_sec(d["yon"], "taban")
        d["sampiyon_fan"] = sampiyon_sec(d["fan"], "iklim")
        t = bugun_tahmini(o, varlik, ufuk, d["sampiyon_yon"], d["sampiyon_fan"])
    son = slice(-36, None)
    q = fan[d["sampiyon_fan"]]
    seri = {"ay": aylar[son], "gercek": yuvarla(y[son]), "q05": yuvarla(q[son, 0]), "q50": yuvarla(q[son, KANTILLER.index(0.5)]), "q95": yuvarla(q[son, -1])}
    return d, t, seri


def yuvarla(dizi):
    return [round(float(v), 2) for v in dizi]


def defter_yaz(KUTUPHANE, uretim, son_ay, tahminler):
    yol = KUTUPHANE / "tahminler" / "tahmin_defteri.csv"
    yol.parent.mkdir(parents=True, exist_ok=True)
    satirlar = []
    for varlik, v in tahminler.items():
        for ufuk, t in v["ufuklar"].items():
            satir = {"uretim": uretim, "veri_ayi": str(son_ay), "hedef_ayi": str(son_ay + int(ufuk)), "varlik": varlik, "ufuk_ay": int(ufuk), "surum": SURUM, "yon_modeli": t["yon_modeli"], "fan_modeli": t["fan_modeli"], "yukselis_olasiligi": t["yukselis_olasiligi"], "baz_fiyat": v["son_fiyat"]}
            for k, q in t["kantiller"].items():
                satir[f"q{int(float(k) * 100):02d}"] = q
            satirlar.append(satir)
    yeni = pd.DataFrame(satirlar)
    if yol.exists():
        eski = pd.read_csv(yol, dtype={"veri_ayi": str, "hedef_ayi": str})
        anahtar = ["veri_ayi", "varlik", "ufuk_ay", "surum"]
        eski = eski.merge(yeni[anahtar], on=anahtar, how="left", indicator=True)
        eski = eski[eski["_merge"] == "left_only"].drop(columns="_merge")
        yeni = pd.concat([eski, yeni], ignore_index=True)
    yeni.to_csv(yol, index=False)
    return yol


def mlflow_kaydet(cikti):
    try:
        import mlflow
    except ImportError:
        return False
    if not os.environ.get("MLFLOW_TRACKING_URI"):
        return False
    try:
        mlflow.set_experiment("temel_modeller")
        with mlflow.start_run(run_name=f"{SURUM}_{cikti['son_ay']}"):
            mlflow.log_param("surum", SURUM)
            mlflow.log_param("veri_ayi", cikti["son_ay"])
            for varlik, v in cikti["degerlendirme"].items():
                for ufuk, d in v.items():
                    for ad, s in d["yon"].items():
                        mlflow.log_metric(f"{varlik}_{ufuk}a_{ad}_brier_beceri", s["beceri"])
                    for ad, s in d["fan"].items():
                        mlflow.log_metric(f"{varlik}_{ufuk}a_{ad}_pinball_beceri", s["beceri"])
                        mlflow.log_metric(f"{varlik}_{ufuk}a_{ad}_kapsama90", s["kapsama_90"])
        return True
    except Exception:
        return False


def calistir(VERI, KUTUPHANE, kilitli_testi_ac=False, baslangic=TEST_BASLANGIC, adim=YENIDEN_EGITIM_AY):
    saat = time.time()
    o = vs.tablo(Path(VERI))
    son_ay = o.index[-1]
    bitis = son_ay + 1 if kilitli_testi_ac else KILITLI_TEST_BASLANGIC
    uretim = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    degerlendirme, tahminler, ornek_seri = {}, {}, {}
    isler = [(varlik, ufuk) for varlik in vs.VARLIKLAR for ufuk in vs.UFUKLAR]
    sonuclar = Parallel(n_jobs=IS_SAYISI, prefer=PARALEL_TURU)(delayed(hedef_isle)(o, varlik, ufuk, bitis, baslangic, adim) for varlik, ufuk in isler)
    for varlik, tanim in vs.VARLIKLAR.items():
        degerlendirme[varlik], ornek_seri[varlik] = {}, {}
        fiyat = o[f"fiyat_{varlik}"].iloc[-36:]
        tahminler[varlik] = {"vekil": tanim["vekil"], "son_fiyat": round(float(fiyat.iloc[-1]), 2), "gecmis": {"ay": [str(a) for a in fiyat.index], "fiyat": yuvarla(fiyat)}, "ufuklar": {}}
    for (varlik, ufuk), (d, t, seri) in zip(isler, sonuclar):
        degerlendirme[varlik][str(ufuk)] = d
        tahminler[varlik]["ufuklar"][str(ufuk)] = t
        ornek_seri[varlik][str(ufuk)] = seri
    cikti = {
        "uretim": uretim, "surum": SURUM, "son_ay": str(son_ay), "ufuklar": list(vs.UFUKLAR), "kantiller": list(KANTILLER),
        "test": {"baslangic": str(baslangic), "bitis": str(bitis - 1), "kilitli_baslangic": str(KILITLI_TEST_BASLANGIC), "kilitli_acik": kilitli_testi_ac, "yeniden_egitim_ay": adim},
        "tahminler": tahminler, "degerlendirme": degerlendirme, "son_test_serisi": ornek_seri,
        "sure_sn": round(time.time() - saat, 1),
    }
    hedef = Path(KUTUPHANE) / "bulgular" / "tahmin_temel.json"
    hedef.parent.mkdir(parents=True, exist_ok=True)
    hedef.write_text(json.dumps(cikti, ensure_ascii=False, indent=1), encoding="utf-8")
    defter_yaz(Path(KUTUPHANE), uretim, son_ay, tahminler)
    cikti["mlflow"] = mlflow_kaydet(cikti)
    return cikti


def main():
    kok = Path(__file__).resolve().parents[2]
    c = calistir(kok / "data" / "ham", kok / "kutuphane", "--kilitli-test" in sys.argv)
    print(f"son_ay={c['son_ay']} sure={c['sure_sn']}sn")
    for varlik, v in c["degerlendirme"].items():
        for ufuk, d in v.items():
            t = c["tahminler"][varlik]["ufuklar"][ufuk]
            yb = " ".join(f"{a}:{s['beceri']:+.3f}" for a, s in d["yon"].items())
            fb = " ".join(f"{a}:{s['beceri']:+.3f}/k90={s['kapsama_90']:.2f}" for a, s in d["fan"].items())
            print(f"{varlik:9s} {ufuk:>2}a  yön[{yb}]  fan[{fb}]  -> p={t['yukselis_olasiligi']:.2f} ({t['yon_modeli']}/{t['fan_modeli']}) q50={t['kantiller']['0.5']:+.1f}%")


if __name__ == "__main__":
    main()
