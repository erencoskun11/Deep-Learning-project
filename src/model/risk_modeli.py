import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from src.model import grafik_veri as gv
from src.model import siniflandirici as sn

SURUM = "risk-coklu-1"
BASLANGIC = pd.Timestamp("1990-01-01")
RISK_ORANI = 0.25
DONEM = 25
YIGIN = 128
VARLIK_OZELLIKLERI = ("oyn20", "oyn60", "dd252", "get20", "get60", "aralik20", "hacim_oran")
MAKRO_OZELLIKLERI = ("vix", "vix_deg20", "petrol_get60", "dolar_get60", "faiz10y", "faiz_deg60", "piyasa_dd252")
OZELLIKLER = VARLIK_OZELLIKLERI + MAKRO_OZELLIKLERI
MODELLER = ("taban", "lojistik", "cnn", "mlp_tablo", "coklu")
KERAS_MODELLERI = ("cnn", "mlp_tablo", "coklu")
SON_KONV = "relu2"
CAM_ORNEK = 300
KALIBRASYON = True
SONUC_DOSYASI = "risk_modeli.json"
MODEL_DOSYASI = "risk_coklu.keras"
DURUM = {"calisiyor": False, "adim": None, "hata": None, "baslangic": None, "bitis": None}


def ileri_dusus(d):
    tab = d["dusuk"].rolling(gv.UFUK).min().shift(-gv.UFUK)
    return tab / d["kapanis"] - 1


def varlik_ozellik(d):
    k, h = d["kapanis"], d["hacim"]
    lr = np.log(k).diff()
    return pd.DataFrame({
        "oyn20": lr.rolling(20).std() * np.sqrt(252),
        "oyn60": lr.rolling(60).std() * np.sqrt(252),
        "dd252": k / k.rolling(252, min_periods=60).max() - 1,
        "get20": k / k.shift(20) - 1,
        "get60": k / k.shift(60) - 1,
        "aralik20": ((d["yuksek"] - d["dusuk"]) / k).rolling(20).mean(),
        "hacim_oran": np.log((h.rolling(20).mean() + 1) / (h.rolling(120).mean() + 1)),
    }, index=d.index)


def seri_oku(yol, sutun="kapanis"):
    if not yol.exists():
        return None
    d = pd.read_csv(yol)
    tarih = "tarih" if "tarih" in d.columns else d.columns[0]
    deger = sutun if sutun in d.columns else d.columns[-1]
    s = pd.Series(pd.to_numeric(d[deger], errors="coerce").to_numpy(), index=pd.to_datetime(d[tarih], errors="coerce"))
    s = s[s.index.notna()].dropna().sort_index()
    return s[~s.index.duplicated(keep="last")]


def faiz_serisi(veri):
    for ad in ("yf_faiz_10y.csv", "fred_faiz_10y_gunluk.csv"):
        s = seri_oku(veri / ad)
        if s is not None and len(s) > 100:
            return s
    s = seri_oku(veri / "y10.csv", "Rate")
    if s is None:
        return None
    s.index = s.index + pd.offsets.MonthBegin(1)
    return s


def makro_tablo(veri):
    veri = Path(veri)
    vix = seri_oku(veri / "yf_vix.csv")
    petrol = seri_oku(veri / "yf_petrol_vadeli.csv")
    dolar = seri_oku(veri / "yf_dolar_endeksi.csv")
    sp = seri_oku(veri / gv.DOSYALAR["sp500"])
    faiz = faiz_serisi(veri)
    parca = {}
    if vix is not None:
        parca["vix"] = vix
        parca["vix_deg20"] = np.log(vix / vix.shift(20))
    if petrol is not None:
        parca["petrol_get60"] = (petrol / petrol.shift(60) - 1).clip(-1, 3)
    if dolar is not None:
        parca["dolar_get60"] = dolar / dolar.shift(60) - 1
    if faiz is not None:
        parca["faiz10y"] = faiz
        gunluk = faiz.resample("D").last().ffill()
        parca["faiz_deg60"] = (gunluk - gunluk.shift(87)).reindex(faiz.index)
    if sp is not None:
        parca["piyasa_dd252"] = sp / sp.rolling(252, min_periods=60).max() - 1
    if not parca:
        return pd.DataFrame(columns=list(MAKRO_OZELLIKLERI))
    t = pd.concat(parca, axis=1).sort_index().ffill()
    return t.reindex(columns=list(MAKRO_OZELLIKLERI))


def makro_esle(makro, tarihler):
    sol = pd.DataFrame({"tarih": pd.to_datetime(tarihler)}).reset_index()
    sag = makro.reset_index().rename(columns={makro.index.name or "index": "tarih"})
    sag["tarih"] = pd.to_datetime(sag["tarih"])
    m = pd.merge_asof(sol.sort_values("tarih"), sag.sort_values("tarih"), on="tarih", direction="backward")
    return m.sort_values("index")[list(MAKRO_OZELLIKLERI)].to_numpy(dtype=np.float64)


def veri_hazirla(veri, varliklar=None, baslangic=BASLANGIC):
    veri = Path(veri)
    X, bilgi = gv.veri_seti(veri, varliklar)
    if not len(bilgi):
        return X, bilgi.assign(dusus=pd.Series(dtype=float))
    dusus = np.full(len(bilgi), np.nan)
    oz = np.full((len(bilgi), len(OZELLIKLER)), np.nan)
    for v in bilgi["varlik"].unique():
        d = gv.ohlc_oku(veri, v)
        k = (bilgi["varlik"] == v).to_numpy()
        t = bilgi.loc[k, "tarih"]
        dusus[k] = ileri_dusus(d).reindex(t).to_numpy()
        oz[k, : len(VARLIK_OZELLIKLERI)] = varlik_ozellik(d).reindex(t).to_numpy()
    oz[:, len(VARLIK_OZELLIKLERI):] = makro_esle(makro_tablo(veri), bilgi["tarih"])
    bilgi = bilgi.assign(dusus=dusus)
    bilgi = pd.concat([bilgi, pd.DataFrame(oz, columns=list(OZELLIKLER))], axis=1)
    bilgi.loc[bilgi["getiri"].isna(), "dusus"] = np.nan
    tut = (bilgi["tarih"] >= baslangic).to_numpy()
    return X[tut], bilgi[tut].reset_index(drop=True)


def risk_esikleri(bilgi, maske):
    k = bilgi[maske & bilgi["dusus"].notna()]
    return {v: float(g["dusus"].quantile(RISK_ORANI)) for v, g in k.groupby("varlik")}


def risk_etiketle(bilgi, esik):
    y = np.full(len(bilgi), -1, dtype=int)
    for i, (v, r) in enumerate(zip(bilgi["varlik"], bilgi["dusus"])):
        if v in esik and not pd.isna(r):
            y[i] = int(r <= esik[v])
    return y


def olcek_hesapla(bilgi, maske):
    A = bilgi.loc[maske, list(OZELLIKLER)].to_numpy(dtype=np.float64)
    medyan = np.nanmedian(A, axis=0)
    medyan = np.where(np.isnan(medyan), 0.0, medyan)
    B = np.where(np.isnan(A), medyan, A)
    ort, std = B.mean(axis=0), B.std(axis=0)
    return {"medyan": medyan.tolist(), "ort": ort.tolist(), "std": np.where(std > 1e-12, std, 1.0).tolist()}


def olcekle(A, olcek):
    A = np.asarray(A, dtype=np.float64)
    A = np.where(np.isnan(A), np.asarray(olcek["medyan"]), A)
    return np.clip((A - np.asarray(olcek["ort"])) / np.asarray(olcek["std"]), -5, 5).astype(np.float32)


def goruntu_kolu(L, girdi):
    x = girdi
    for i, f in enumerate((6, 16), start=1):
        x = L.Conv2D(f, 5, padding="valid", kernel_initializer="he_normal", use_bias=False, name=f"conv{i}")(x)
        x = L.BatchNormalization(name=f"bn{i}")(x)
        x = L.Activation("relu", name=f"relu{i}")(x)
        x = L.MaxPooling2D(2, name=f"pool{i}")(x)
    x = L.Flatten(name="duzlestir")(x)
    x = L.Dense(64, activation="relu", kernel_initializer="he_normal", name="g_fc64")(x)
    return L.Dropout(0.5, name="g_dropout")(x)


def tablo_kolu(L, girdi):
    x = L.Dense(32, activation="relu", kernel_initializer="he_normal", name="t_fc32")(girdi)
    x = L.Dropout(0.2, name="t_dropout")(x)
    return L.Dense(16, activation="relu", kernel_initializer="he_normal", name="t_fc16")(x)


def model_kur(keras, tur, n_oz=len(OZELLIKLER)):
    L = keras.layers
    girdiler, kollar = {}, []
    if tur in ("cnn", "coklu"):
        girdiler["grafik"] = keras.Input(shape=(gv.YUKSEKLIK, gv.GENISLIK, 1), name="grafik")
        kollar.append(goruntu_kolu(L, girdiler["grafik"]))
    if tur in ("mlp_tablo", "coklu"):
        girdiler["tablo"] = keras.Input(shape=(n_oz,), name="tablo")
        kollar.append(tablo_kolu(L, girdiler["tablo"]))
    x = L.Concatenate(name="birlestir")(kollar) if len(kollar) > 1 else kollar[0]
    if tur == "coklu":
        x = L.Dense(32, activation="relu", kernel_initializer="he_normal", name="ortak_fc32")(x)
        x = L.Dropout(0.3, name="ortak_dropout")(x)
    cikis = L.Dense(1, activation="sigmoid", name="risk")(x)
    return keras.Model(girdiler, cikis, name=f"risk_{tur}")


def girdi_sec(tur, G, T, idx):
    g = {}
    if tur in ("cnn", "coklu"):
        g["grafik"] = G[idx]
    if tur in ("mlp_tablo", "coklu"):
        g["tablo"] = T[idx]
    return g


def egit(keras, tur, G, T, y, ee, dd, donem=DONEM):
    keras.utils.set_random_seed(sn.TOHUM)
    m = model_kur(keras, tur, T.shape[1])
    m.compile(optimizer=keras.optimizers.Adam(learning_rate=1e-3), loss="binary_crossentropy")
    dur = keras.callbacks.EarlyStopping(monitor="val_loss", patience=sn.SABIR, restore_best_weights=True)
    ei, di = np.flatnonzero(ee), np.flatnonzero(dd)
    h = m.fit(girdi_sec(tur, G, T, ei), y[ei].astype(np.float32), validation_data=(girdi_sec(tur, G, T, di), y[di].astype(np.float32)),
              epochs=donem, batch_size=YIGIN, shuffle=True, verbose=0, callbacks=[dur])
    return m, {k: [round(float(v), 4) for v in h.history.get(k, [])] for k in ("loss", "val_loss")}


def olasilik(m, tur, G, T, idx):
    p = np.asarray(m.predict(girdi_sec(tur, G, T, idx), batch_size=512, verbose=0), dtype=np.float64).ravel()
    return np.clip(p, 1e-6, 1 - 1e-6)


def lojistik(T, y, ee, idx):
    from sklearn.linear_model import LogisticRegression

    m = LogisticRegression(C=1.0, max_iter=2000).fit(T[ee], y[ee])
    return np.clip(m.predict_proba(T[idx])[:, 1], 1e-6, 1 - 1e-6), m


def taban(y, ee, n):
    return np.full(n, (y[ee].sum() + 1) / (ee.sum() + 2))


def kalibrasyon(y, p, kutu=5):
    sira = np.argsort(p, kind="stable")
    cikti = []
    for parca in np.array_split(sira, kutu):
        if len(parca):
            cikti.append({"tahmin": round(float(p[parca].mean()), 4), "gercek": round(float(y[parca].mean()), 4), "n": int(len(parca))})
    return cikti


def risk_olcut(y, p, roc=False):
    y = np.asarray(y, dtype=int)
    n = len(y)
    ust = np.argsort(-p, kind="stable")[: max(1, int(round(n * RISK_ORANI)))]
    isabet = int(y[ust].sum())
    oran = float(y.mean()) if n else 0.0
    o = {"n": n, "pozitif_orani": round(oran, 4), "log_loss": round(float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p))), 4),
         "brier": round(float(np.mean((p - y) ** 2)), 4), "auc": sn.auc(y, p), "pr_auc": sn.ortalama_kesinlik(y, p),
         "kesinlik_ust25": round(isabet / len(ust), 4), "duyarlilik_ust25": round(isabet / max(int(y.sum()), 1), 4),
         "kaldirac": round(isabet / len(ust) / oran, 3) if oran else None, "kesinlik_guven": sn.wilson(isabet / sn.ORTUSME, len(ust) / sn.ORTUSME)}
    o["brier_beceri"] = round(1 - o["brier"] / max(oran * (1 - oran), 1e-9), 4)
    if roc:
        o["roc"] = sn.roc_noktalari(y, p)
        o["kalibrasyon"] = kalibrasyon(y, p)
    return o


def cam_haritasi(keras, m, G, T, idx):
    import torch

    alt = keras.Model(m.input, [m.get_layer(SON_KONV).output, m.output])
    girdi = {"grafik": torch.as_tensor(G[idx])}
    if "tablo" in m.input:
        girdi["tablo"] = torch.as_tensor(T[idx])
    A, p = alt(girdi, training=False)
    A.retain_grad()
    p.sum().backward()
    w = A.grad.mean(dim=(1, 2), keepdim=True)
    cam = torch.relu((w * A).sum(dim=-1)).detach().cpu().numpy()
    return np.stack([buyut(c) for c in cam])


def buyut(c):
    h, w = c.shape
    satir = np.clip((np.arange(gv.YUKSEKLIK) - 6.5) / 2, 0, h - 1)
    sutun = np.clip((np.arange(gv.GENISLIK) - 6.5) / 2, 0, w - 1)
    r0, c0 = np.floor(satir).astype(int), np.floor(sutun).astype(int)
    r1, c1 = np.minimum(r0 + 1, h - 1), np.minimum(c0 + 1, w - 1)
    fr, fc = (satir - r0)[:, None], (sutun - c0)[None, :]
    ust = c[r0][:, c0] * (1 - fc) + c[r0][:, c1] * fc
    alt = c[r1][:, c0] * (1 - fc) + c[r1][:, c1] * fc
    return ust * (1 - fr) + alt * fr


def cam_b64(c):
    return sn.b64(np.round(255 * c / max(float(c.max()), 1e-9)))


def cam_payi(C):
    C = np.asarray(C, dtype=np.float64)
    top = max(float(C.sum()), 1e-12)
    return {"son_5_gun": round(float(C[..., :, -15:].sum() / top), 4), "ilk_5_gun": round(float(C[..., :, :15].sum() / top), 4),
            "hacim_alani": round(float(C[..., -gv.HACIM_ALANI:, :].sum() / top), 4), "fiyat_alani": round(float(C[..., : gv.FIYAT_ALANI, :].sum() / top), 4),
            "esit_dagilim_son_5_gun": round(15 / gv.GENISLIK, 4), "esit_dagilim_hacim": round(gv.HACIM_ALANI / gv.YUKSEKLIK, 4)}


def cam_ozeti(keras, m, X, G, T, bilgi, y, p, ti):
    rng = np.random.default_rng(sn.TOHUM)
    sinif = {}
    for c, ad in ((1, "riskli"), (0, "normal")):
        k = ti[y[ti] == c]
        sec = rng.choice(k, size=min(CAM_ORNEK, len(k)), replace=False) if len(k) else k
        if len(sec):
            C = np.concatenate([cam_haritasi(keras, m, G, T, sec[i : i + 64]) for i in range(0, len(sec), 64)])
            C = C / np.maximum(C.reshape(len(C), -1).max(axis=1), 1e-9)[:, None, None]
            sinif[ad] = {"ortalama": cam_b64(C.mean(axis=0)), "pay": cam_payi(C), "n": int(len(sec))}
    sira = ti[np.argsort(-p, kind="stable")]
    secilen = list(sira[y[sira] == 1][:3]) + list(sira[y[sira] == 0][:1]) + list(sira[::-1][y[sira[::-1]] == 1][:1]) + list(sira[::-1][y[sira[::-1]] == 0][:1])
    konum = {int(i): j for j, i in enumerate(ti)}
    ornekler = []
    if secilen:
        C = cam_haritasi(keras, m, G, T, np.array(secilen))
        for i, c in zip(secilen, C):
            r = bilgi.iloc[i]
            ornekler.append({"varlik": r["varlik"], "tarih": r["tarih"].strftime("%Y-%m-%d"), "olasilik": round(float(p[konum[int(i)]]), 4), "gercek": int(y[i]),
                             "dusus": round(float(r["dusus"]) * 100, 2), "piksel": sn.b64(X[i]), "cam": cam_b64(c), "pay": cam_payi(c)})
    return {"sinif": sinif, "ornekler": ornekler}


def ozellik_onemi(m, G, T, y, ti, temel, kalibre=None):
    rng = np.random.default_rng(sn.TOHUM)
    cikti = {}
    for j, ad in enumerate(OZELLIKLER):
        T2 = T.copy()
        T2[ti, j] = T[rng.permutation(ti), j]
        p = platt(olasilik(m, "coklu", G, T2, ti), kalibre)
        o = risk_olcut(y[ti], p)
        cikti[ad] = {"auc_kaybi": round(float(temel["auc"] - o["auc"]), 4) if temel["auc"] is not None and o["auc"] is not None else None,
                     "log_loss_artisi": round(float(o["log_loss"] - temel["log_loss"]), 4)}
    return dict(sorted(cikti.items(), key=lambda kv: -(kv[1]["auc_kaybi"] or 0)))


def test_serisi(bilgi, y, p, ti):
    tb = bilgi.iloc[ti]
    cikti = {}
    for v in sorted(tb["varlik"].unique()):
        if v not in gv.TEMEL_DOSYALAR:
            continue
        k = (tb["varlik"] == v).to_numpy()
        cikti[v] = {"tarih": tb["tarih"][k].dt.strftime("%Y-%m-%d").tolist(), "olasilik": [round(float(a), 4) for a in p[k]], "gercek": [int(a) for a in y[ti][k]],
                    "dusus": [round(float(a) * 100, 2) for a in tb["dusus"].to_numpy()[k]]}
    return cikti


def varlik_sonuc(bilgi, y, p, ti):
    tb = bilgi.iloc[ti]
    cikti = {}
    for v in sorted(tb["varlik"].unique()):
        k = (tb["varlik"] == v).to_numpy()
        if k.sum() >= 20:
            o = risk_olcut(y[ti][k], p[k])
            cikti[v] = {a: o[a] for a in ("n", "pozitif_orani", "auc", "log_loss", "kaldirac")}
    return cikti


def canli_tahmin(keras, m, veri, esik, olcek, taban_oran, kalibre=None):
    veri = Path(veri)
    makro = makro_tablo(veri)
    cikti = {}
    for v, s in gv.son_pencereler(veri).items():
        if v not in esik:
            continue
        d = gv.ohlc_oku(veri, v)
        a = varlik_ozellik(d).iloc[-1].to_numpy(dtype=np.float64)
        b = makro_esle(makro, [s["tarih"]])[0]
        T = olcekle(np.r_[a, b][None], olcek)
        G = sn.girdi(s["goruntu"][None])
        p = platt(olasilik(m, "coklu", G, T, np.array([0])), kalibre)[0]
        c = cam_haritasi(keras, m, G, T, np.array([0]))[0]
        cikti[v] = {"tarih": s["tarih"].strftime("%Y-%m-%d"), "olasilik": round(float(p), 4), "taban": round(float(taban_oran.get(v, RISK_ORANI)), 4),
                    "esik_dusus": round(esik[v] * 100, 2), "piksel": sn.b64(s["goruntu"]), "cam": cam_b64(c), "pay": cam_payi(c),
                    "ozellik": {ad: (None if np.isnan(x) else round(float(x), 4)) for ad, x in zip(OZELLIKLER, np.r_[a, b])}}
    return cikti


def mimari(keras):
    m = model_kur(keras, "coklu")
    return {"katmanlar": [{"ad": L.name, "tur": type(L).__name__, "cikis": [None if v is None else int(v) for v in tuple(L.output.shape)[1:]] if hasattr(L, "output") else [], "param": int(L.count_params())} for L in m.layers],
            "toplam_param": int(m.count_params()), "cnn_param": int(model_kur(keras, "cnn").count_params()), "mlp_tablo_param": int(model_kur(keras, "mlp_tablo").count_params())}


def mlflow_kaydet(c):
    if not os.environ.get("MLFLOW_TRACKING_URI"):
        return False
    try:
        import mlflow

        mlflow.set_experiment("risk_modeli")
        with mlflow.start_run(run_name=f"{SURUM}_{c['uretim'][:10]}"):
            mlflow.log_param("surum", SURUM)
            for ad in MODELLER:
                for k in ("log_loss", "auc", "brier"):
                    if c["cv"][ad].get(k) is not None:
                        mlflow.log_metric(f"cv_{ad}_{k}", c["cv"][ad][k])
                    if c["test"][ad].get(k) is not None:
                        mlflow.log_metric(f"test_{ad}_{k}", c["test"][ad][k])
        return True
    except Exception:
        return False


def platt_kur(p, y):
    from sklearn.linear_model import LogisticRegression

    if len(np.unique(y)) < 2:
        return None
    z = np.log(p / (1 - p))[:, None]
    m = LogisticRegression(C=1.0, max_iter=1000).fit(z, y)
    if m.coef_[0, 0] <= 0:
        return None
    return [float(m.coef_[0, 0]), float(m.intercept_[0])]


def platt(p, k):
    if not k:
        return p
    z = np.log(p / (1 - p))
    return np.clip(1 / (1 + np.exp(-(k[0] * z + k[1]))), 1e-6, 1 - 1e-6)


def tahminler(keras, G, T, y, ee, dd, ti, donem, egriler=None, kalibre=None):
    P, modeller = {"taban": taban(y, ee | dd, len(ti))}, {}
    P["lojistik"], _ = lojistik(T, y, ee | dd, ti)
    di = np.flatnonzero(dd)
    for tur in KERAS_MODELLERI:
        m, g = egit(keras, tur, G, T, y, ee, dd, donem)
        k = platt_kur(olasilik(m, tur, G, T, di), y[di]) if KALIBRASYON else None
        P[tur] = platt(olasilik(m, tur, G, T, ti), k)
        modeller[tur] = m
        if kalibre is not None:
            kalibre[tur] = k
        if egriler is not None:
            egriler[tur] = g
    return P, modeller


def calistir(veri, kutuphane, hizli=False, varliklar=None):
    saat = time.time()
    keras = sn.keras_yukle()
    if keras is None:
        raise RuntimeError("keras yok")
    veri, kutuphane = Path(veri), Path(kutuphane)
    DURUM["adim"] = "veri"
    X, bilgi = veri_hazirla(veri, varliklar)
    if hizli:
        X, bilgi = X[::3], bilgi.iloc[::3].reset_index(drop=True)
    donem = 2 if hizli else DONEM
    etiketli = bilgi["dusus"].notna().to_numpy()
    gelistirme = etiketli & (bilgi["hedef_tarih"] < sn.TEST_BASLANGIC - pd.Timedelta(days=sn.ARALIK_GUN)).to_numpy()
    test = etiketli & (bilgi["tarih"] >= sn.TEST_BASLANGIC).to_numpy()
    G = sn.girdi(X)
    oof = {ad: [] for ad in MODELLER}
    oof_y, kat_ozet, egriler = [], [], {}
    for ki, (e_m, t_m) in enumerate(sn.bloklar(bilgi, gelistirme)):
        DURUM["adim"] = f"kat {ki + 1}/{sn.KAT}"
        esik = risk_esikleri(bilgi, e_m)
        y = risk_etiketle(bilgi, esik)
        e_m, t_m = e_m & (y >= 0), t_m & (y >= 0)
        ti = np.flatnonzero(t_m)
        T = olcekle(bilgi[list(OZELLIKLER)].to_numpy(), olcek_hesapla(bilgi, e_m))
        ee, dd = sn.dogrulama_ayir(bilgi, e_m)
        P, _ = tahminler(keras, G, T, y, ee, dd, ti, donem, egriler if ki == 0 else None)
        for ad in MODELLER:
            oof[ad].append(P[ad])
        oof_y.append(y[ti])
        kat_ozet.append({"kat": ki + 1, "test_bas": bilgi["tarih"].iloc[ti[0]].strftime("%Y-%m-%d"), "test_son": bilgi["tarih"].iloc[ti[-1]].strftime("%Y-%m-%d"),
                         "egitim_n": int(e_m.sum()), "test_n": int(len(ti)), "log_loss": {ad: risk_olcut(y[ti], P[ad])["log_loss"] for ad in MODELLER}})
    y_oof = np.concatenate(oof_y)
    cv = {ad: risk_olcut(y_oof, np.concatenate(oof[ad]), roc=True) for ad in MODELLER}
    DURUM["adim"] = "kilitli test"
    esik = risk_esikleri(bilgi, gelistirme)
    y = risk_etiketle(bilgi, esik)
    gm, tm = gelistirme & (y >= 0), test & (y >= 0)
    ti = np.flatnonzero(tm)
    olcek = olcek_hesapla(bilgi, gm)
    T = olcekle(bilgi[list(OZELLIKLER)].to_numpy(), olcek)
    ee, dd = sn.dogrulama_ayir(bilgi, gm)
    son_egriler, kalibre = {}, {}
    P, modeller = tahminler(keras, G, T, y, ee, dd, ti, donem, son_egriler, kalibre)
    test_sonuc = {ad: risk_olcut(y[ti], P[ad], roc=True) for ad in MODELLER}
    m = modeller["coklu"]
    DURUM["adim"] = "grad-cam"
    cam = cam_ozeti(keras, m, X, G, T, bilgi, y, P["coklu"], ti)
    DURUM["adim"] = "ozellik onemi"
    onem = ozellik_onemi(m, G, T, y, ti, test_sonuc["coklu"], kalibre.get("coklu"))
    gb = bilgi[gm]
    taban_oran = {v: float((y[gm][(gb["varlik"] == v).to_numpy()]).mean()) for v in gb["varlik"].unique()}
    (kutuphane / "modeller").mkdir(parents=True, exist_ok=True)
    m.save(kutuphane / "modeller" / MODEL_DOSYASI)
    cikti = {
        "surum": SURUM, "uretim": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "hizli": bool(hizli), "keras": keras.__version__, "arka_uc": keras.backend.backend(),
        "hedef": {"tanim": "ileri_20g_en_derin_dusus", "risk_orani": RISK_ORANI, "ufuk": gv.UFUK, "esikler": {v: round(e * 100, 2) for v, e in esik.items()}, "taban_oran": {v: round(o, 4) for v, o in taban_oran.items()}},
        "veri": {"n": int(len(bilgi)), "varliklar": bilgi.groupby("varlik").size().astype(int).to_dict(), "baslangic": bilgi["tarih"].min().strftime("%Y-%m-%d"), "bitis": bilgi["tarih"].max().strftime("%Y-%m-%d"),
                 "gelistirme_n": int(gm.sum()), "test_n": int(len(ti)), "test_baslangic": sn.TEST_BASLANGIC.strftime("%Y-%m-%d"), "ozellikler": list(OZELLIKLER),
                 "eksik_oran": {ad: round(float(bilgi[ad].isna().mean()), 4) for ad in OZELLIKLER}, "pozitif_gelistirme": int(y[gm].sum()), "pozitif_test": int(y[ti].sum())},
        "olcek": olcek, "kalibrasyon": {"yontem": "platt_dogrulama" if KALIBRASYON else None, "katsayi": kalibre}, "mimari": mimari(keras), "katlar": kat_ozet, "cv": cv, "test": test_sonuc, "test_varlik": varlik_sonuc(bilgi, y, P["coklu"], ti),
        "test_serisi": test_serisi(bilgi, y, P["coklu"], ti), "egri": son_egriler, "egri_kat1": egriler, "grad_cam": cam, "ozellik_onemi": onem,
        "canli": canli_tahmin(keras, m, veri, esik, olcek, taban_oran, kalibre.get("coklu")), "sure_sn": round(time.time() - saat, 1),
    }
    cikti["mlflow"] = mlflow_kaydet(cikti)
    hedef = kutuphane / "bulgular" / SONUC_DOSYASI
    hedef.parent.mkdir(parents=True, exist_ok=True)
    hedef.write_text(json.dumps(cikti, ensure_ascii=False), encoding="utf-8")
    return cikti


def canli_guncelle(veri, kutuphane):
    yol = Path(kutuphane) / "bulgular" / SONUC_DOSYASI
    mod = Path(kutuphane) / "modeller" / MODEL_DOSYASI
    if not yol.exists() or not mod.exists():
        return None
    keras = sn.keras_yukle()
    if keras is None:
        return None
    c = json.loads(yol.read_text(encoding="utf-8"))
    esik = {v: e / 100 for v, e in c["hedef"]["esikler"].items()}
    c["canli"] = canli_tahmin(keras, keras.models.load_model(mod), veri, esik, c["olcek"], c["hedef"]["taban_oran"], c.get("kalibrasyon", {}).get("katsayi", {}).get("coklu"))
    yol.write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
    return c["canli"]


def arka_planda(veri, kutuphane, hizli=False):
    import threading

    if DURUM["calisiyor"]:
        return False

    def is_():
        DURUM.update(calisiyor=True, hata=None, baslangic=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), bitis=None)
        try:
            calistir(veri, kutuphane, hizli=hizli)
        except Exception as h:
            DURUM["hata"] = str(h)
        finally:
            DURUM.update(calisiyor=False, adim=None, bitis=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))

    threading.Thread(target=is_, daemon=True).start()
    return True


if __name__ == "__main__":
    import sys

    kok = Path(os.environ.get("PROJE_KOK", Path(__file__).resolve().parents[2]))
    c = calistir(os.environ.get("VERI_DIZINI", kok / "data" / "ham"), os.environ.get("KUTUPHANE_DIZINI", kok / "kutuphane"), hizli="--hizli" in sys.argv)
    print(json.dumps({"test": {k: {"auc": v["auc"], "log_loss": v["log_loss"], "brier_beceri": v["brier_beceri"]} for k, v in c["test"].items()}, "sure": c["sure_sn"]}))
