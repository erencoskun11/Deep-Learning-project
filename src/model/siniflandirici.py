import base64
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from src.model import grafik_veri as gv

SURUM = "grafik-cnn-1"
TEST_BASLANGIC = pd.Timestamp("2020-01-01")
KAT = 5
ARALIK_GUN = 30
DOGRULAMA_ORANI = 0.15
DONEM = 30
SABIR = 5
TOHUM = 7
K_ADAYLARI = (1, 5, 15, 31, 51)
ORTUSME = gv.UFUK // gv.ADIM
TEMEL_AYAR = {"optimizer": "adam", "ogrenme": 1e-3, "baslatma": "he_normal", "dropout": 0.5, "bn": True, "yigin": 128}
DENEYLER = {
    "temel": {},
    "sgdm": {"optimizer": "sgdm", "ogrenme": 0.01},
    "yuksek_ogrenme": {"ogrenme": 1e-2},
    "xavier": {"baslatma": "glorot_uniform"},
    "dropout_yok": {"dropout": 0.0},
    "bn_yok": {"bn": False},
    "kucuk_yigin": {"yigin": 32},
}
SONUC_DOSYASI = "siniflandirma.json"
MODEL_DOSYASI = "siniflandirma_cnn.keras"
DURUM = {"calisiyor": False, "adim": None, "hata": None, "baslangic": None, "bitis": None}


def keras_yukle():
    os.environ.setdefault("KERAS_BACKEND", "torch")
    try:
        import keras
    except Exception:
        return None
    if keras.backend.backend() == "torch":
        try:
            import torch

            torch.set_num_threads(int(os.environ.get("DERIN_IS_PARCACIGI", "2")))
        except Exception:
            return None
    return keras


def ayar_yap(ad):
    a = dict(TEMEL_AYAR)
    a.update(DENEYLER.get(ad, {}))
    return a


def lenet(keras, ayar, sekil=(gv.YUKSEKLIK, gv.GENISLIK, 1)):
    L = keras.layers
    k = ayar["baslatma"]
    girdi = keras.Input(shape=sekil, name="grafik")
    x = girdi
    for i, f in enumerate((6, 16), start=1):
        x = L.Conv2D(f, 5, padding="valid", kernel_initializer=k, use_bias=not ayar["bn"], name=f"conv{i}")(x)
        if ayar["bn"]:
            x = L.BatchNormalization(name=f"bn{i}")(x)
        x = L.Activation("relu", name=f"relu{i}")(x)
        x = L.MaxPooling2D(2, name=f"pool{i}")(x)
    x = L.Flatten(name="duzlestir")(x)
    x = L.Dense(120, activation="relu", kernel_initializer=k, name="fc120")(x)
    if ayar["dropout"]:
        x = L.Dropout(ayar["dropout"], name="dropout1")(x)
    x = L.Dense(84, activation="relu", kernel_initializer=k, name="fc84")(x)
    if ayar["dropout"]:
        x = L.Dropout(ayar["dropout"], name="dropout2")(x)
    return keras.Model(girdi, L.Dense(3, activation="softmax", name="softmax")(x), name="lenet5_grafik")


def mlp(keras, ayar, sekil=(gv.YUKSEKLIK, gv.GENISLIK, 1)):
    L = keras.layers
    k = ayar["baslatma"]
    girdi = keras.Input(shape=sekil, name="grafik")
    x = L.Flatten(name="duzlestir")(girdi)
    x = L.Dense(128, activation="relu", kernel_initializer=k, name="gizli128")(x)
    if ayar["dropout"]:
        x = L.Dropout(ayar["dropout"], name="dropout1")(x)
    x = L.Dense(32, activation="relu", kernel_initializer=k, name="gizli32")(x)
    return keras.Model(girdi, L.Dense(3, activation="softmax", name="softmax")(x), name="mlp_grafik")


def lineer(keras, ayar, sekil=(gv.YUKSEKLIK, gv.GENISLIK, 1)):
    L = keras.layers
    girdi = keras.Input(shape=sekil, name="grafik")
    x = L.Flatten(name="duzlestir")(girdi)
    return keras.Model(girdi, L.Dense(3, activation="softmax", kernel_initializer="glorot_uniform", name="softmax")(x), name="lineer_softmax")


KURUCULAR = {"lineer": lineer, "mlp": mlp, "cnn": lenet}


def optimizer(keras, ayar):
    if ayar["optimizer"] == "sgdm":
        return keras.optimizers.SGD(learning_rate=ayar["ogrenme"], momentum=0.9)
    return keras.optimizers.Adam(learning_rate=ayar["ogrenme"])


def egit(keras, kurucu, ayar, Xe, ye, Xd, yd, donem=DONEM):
    keras.utils.set_random_seed(TOHUM)
    m = kurucu(keras, ayar)
    m.compile(optimizer=optimizer(keras, ayar), loss="sparse_categorical_crossentropy", metrics=["accuracy"])
    dur = keras.callbacks.EarlyStopping(monitor="val_loss", patience=SABIR, restore_best_weights=True)
    h = m.fit(Xe, ye, validation_data=(Xd, yd), epochs=donem, batch_size=ayar["yigin"], shuffle=True, verbose=0, callbacks=[dur])
    gecmis = {k: [round(float(v), 4) for v in h.history.get(k, [])] for k in ("loss", "val_loss", "accuracy", "val_accuracy")}
    return m, gecmis


def tahmin(m, X):
    P = np.asarray(m.predict(X, batch_size=512, verbose=0), dtype=np.float64)
    return np.clip(P, 1e-6, 1)


def bloklar(bilgi, gelistirme):
    idx = np.flatnonzero(gelistirme)
    parcalar = np.array_split(idx, KAT)
    aralik = pd.Timedelta(days=ARALIK_GUN)
    t, h = bilgi["tarih"], bilgi["hedef_tarih"]
    katlar = []
    for p in parcalar:
        bas, son = t.iloc[p[0]], t.iloc[p[-1]]
        egitim = gelistirme & ((h < bas - aralik) | (t > son + aralik))
        test = np.zeros(len(bilgi), dtype=bool)
        test[p] = True
        katlar.append((egitim.to_numpy() if hasattr(egitim, "to_numpy") else egitim, test))
    return katlar


def dogrulama_ayir(bilgi, egitim):
    idx = np.flatnonzero(egitim)
    kes = int(len(idx) * (1 - DOGRULAMA_ORANI))
    d_bas = bilgi["tarih"].iloc[idx[kes]]
    e = egitim & (bilgi["hedef_tarih"] < d_bas - pd.Timedelta(days=ARALIK_GUN)).to_numpy()
    e[idx[kes:]] = False
    d = np.zeros(len(bilgi), dtype=bool)
    d[idx[kes:]] = True
    return e, d


def wilson(k, n, z=1.96):
    if n <= 0:
        return [None, None]
    p = k / n
    m = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    o = (p + z * z / (2 * n)) / (1 + z * z / n)
    return [round(float(o - m), 4), round(float(o + m), 4)]


def roc_noktalari(y, s, nokta=60):
    sira = np.argsort(-s, kind="stable")
    y = y[sira]
    P, N = y.sum(), len(y) - y.sum()
    if P == 0 or N == 0:
        return {"fpr": [], "tpr": []}
    tp, fp = np.cumsum(y), np.cumsum(1 - y)
    tpr, fpr = np.r_[0, tp / P], np.r_[0, fp / N]
    sec = np.unique(np.linspace(0, len(tpr) - 1, nokta).astype(int))
    return {"fpr": [round(float(v), 4) for v in fpr[sec]], "tpr": [round(float(v), 4) for v in tpr[sec]]}


def auc(y, s):
    P, N = int(y.sum()), int(len(y) - y.sum())
    if P == 0 or N == 0:
        return None
    r = pd.Series(s).rank().to_numpy()
    return round(float((r[y == 1].sum() - P * (P + 1) / 2) / (P * N)), 4)


def ortalama_kesinlik(y, s):
    sira = np.argsort(-s, kind="stable")
    y = y[sira]
    if y.sum() == 0:
        return None
    tp = np.cumsum(y)
    kes = tp / np.arange(1, len(y) + 1)
    return round(float((kes * y).sum() / y.sum()), 4)


def olcutler(y, P, roc=True):
    y = np.asarray(y)
    n = len(y)
    t = P.argmax(axis=1)
    km = np.zeros((3, 3), dtype=int)
    for a, b in zip(t, y):
        km[a, b] += 1
    dogru = int((t == y).sum())
    sinif = {}
    for c, ad in enumerate(gv.SINIFLAR):
        tp = km[c, c]
        tah, ger = km[c, :].sum(), km[:, c].sum()
        pr = tp / tah if tah else 0.0
        rc = tp / ger if ger else 0.0
        f = 2 * pr * rc / (pr + rc) if pr + rc else 0.0
        tn = n - tah - ger + tp
        fp = tah - tp
        sinif[ad] = {"precision": round(float(pr), 4), "recall": round(float(rc), 4), "f1": round(float(f), 4), "specificity": round(float(tn / (tn + fp)) if tn + fp else 0.0, 4),
                     "auc": auc((y == c).astype(int), P[:, c]), "destek": int(ger)}
    tek = np.eye(3)[y]
    sonuc = {"n": n, "accuracy": round(dogru / n, 4) if n else None, "accuracy_guven": wilson(dogru / ORTUSME, n / ORTUSME),
             "macro_precision": round(float(np.mean([s["precision"] for s in sinif.values()])), 4), "macro_recall": round(float(np.mean([s["recall"] for s in sinif.values()])), 4),
             "macro_f1": round(float(np.mean([s["f1"] for s in sinif.values()])), 4), "log_loss": round(float(-np.mean(np.log(P[np.arange(n), y]))), 4),
             "brier": round(float(np.mean(((P - tek) ** 2).sum(axis=1))), 4), "karisiklik": km.tolist(), "sinif": sinif,
             "pr_auc_dusus": ortalama_kesinlik((y == 0).astype(int), P[:, 0]), "dusus_orani": round(float((y == 0).mean()), 4)}
    if roc:
        sonuc["roc_dusus"] = roc_noktalari((y == 0).astype(int), P[:, 0])
    return sonuc


def taban_olasilik(ye, n):
    f = np.bincount(ye, minlength=3).astype(float) + 1
    return np.tile(f / f.sum(), (n, 1))


def knn_olasilik(Ze, ye, Zt, k):
    from sklearn.neighbors import KNeighborsClassifier

    m = KNeighborsClassifier(n_neighbors=k, metric="euclidean").fit(Ze, ye)
    P = np.zeros((len(Zt), 3))
    P[:, m.classes_] = m.predict_proba(Zt)
    return (P * k + 1) / (k + 3)


def girdi(X):
    return (X.astype(np.float32) / 255.0)[..., None]


def b64(g):
    return base64.b64encode(np.ascontiguousarray(g, dtype=np.uint8).tobytes()).decode("ascii")


def mimari(keras):
    m = lenet(keras, TEMEL_AYAR)
    katmanlar = []
    for L in m.layers:
        s = tuple(L.output.shape)[1:]
        katmanlar.append({"ad": L.name, "tur": type(L).__name__, "cikis": [int(v) for v in s], "param": int(L.count_params())})
    hesap = []
    n_h, n_w = gv.YUKSEKLIK, gv.GENISLIK
    for i, f in enumerate((6, 16), start=1):
        o_h, o_w = (n_h + 0 - 5) // 1 + 1, (n_w + 0 - 5) // 1 + 1
        hesap.append({"katman": f"conv{i}", "formul": f"({n_h}+2*0-5)/1+1={o_h}, ({n_w}+2*0-5)/1+1={o_w}", "cikis": [o_h, o_w, f]})
        n_h, n_w = o_h // 2, o_w // 2
        hesap.append({"katman": f"pool{i}", "formul": f"{o_h}/2={n_h}, {o_w}/2={n_w}", "cikis": [n_h, n_w, f]})
    hesap.append({"katman": "duzlestir", "formul": f"{n_h}*{n_w}*16={n_h * n_w * 16}", "cikis": [n_h * n_w * 16]})
    return {"katmanlar": katmanlar, "toplam_param": int(m.count_params()), "boyut_hesabi": hesap,
            "mlp_param": int(mlp(keras, TEMEL_AYAR).count_params()), "lineer_param": int(lineer(keras, TEMEL_AYAR).count_params())}


def ornek_goruntuler(X, bilgi, y, adet=2):
    cikti = []
    rng = np.random.default_rng(TOHUM)
    for c, ad in enumerate(gv.SINIFLAR):
        idx = np.flatnonzero(y == c)
        for i in rng.choice(idx, size=min(adet, len(idx)), replace=False):
            r = bilgi.iloc[i]
            cikti.append({"sinif": ad, "varlik": r["varlik"], "tarih": r["tarih"].strftime("%Y-%m-%d"), "getiri": round(float(r["getiri"]) * 100, 2), "piksel": b64(X[i])})
    return cikti


def ortalama_goruntuler(X, y):
    cikti = {}
    for c, ad in enumerate(gv.SINIFLAR):
        k = X[y == c]
        if len(k):
            m = k.astype(np.float32).mean(axis=0)
            cikti[ad] = b64(np.round(255 * m / max(m.max(), 1e-9)))
    return cikti


def esik_yaz(e):
    return {v: {"dusus_ust": round(a * 100, 2), "yukselis_alt": round(u * 100, 2)} for v, (a, u) in e.items()}


def mlflow_kaydet(c):
    if not os.environ.get("MLFLOW_TRACKING_URI"):
        return False
    try:
        import mlflow

        mlflow.set_experiment("grafik_siniflandirma")
        with mlflow.start_run(run_name=f"{SURUM}_{c['uretim'][:10]}"):
            mlflow.log_param("surum", SURUM)
            mlflow.log_param("secilen_ayar", c["secilen_ayar"])
            for ad, d in c["deneyler"].items():
                mlflow.log_metric(f"cv_{ad}_log_loss", d["cv"]["log_loss"])
                mlflow.log_metric(f"cv_{ad}_accuracy", d["cv"]["accuracy"])
            for ad, d in c["test"].items():
                mlflow.log_metric(f"test_{ad}_accuracy", d["accuracy"])
                mlflow.log_metric(f"test_{ad}_log_loss", d["log_loss"])
        return True
    except Exception:
        return False


def kontrol_deneyi(keras, G, bilgi, gelistirme, test, donem=DONEM):
    esik = gv.esikler(bilgi, gelistirme, "gecmis")
    y = gv.etiketle(bilgi, esik, "gecmis")
    gm, tm = gelistirme & (y >= 0), test & (y >= 0)
    ee, dd = dogrulama_ayir(bilgi, gm)
    m, g = egit(keras, lenet, TEMEL_AYAR, G[ee], y[ee], G[dd], y[dd], donem)
    ti = np.flatnonzero(tm)
    o = olcutler(y[ti], tahmin(m, G[ti]), roc=False)
    return {"hedef": "gecmis_20g_getiri_tertil", "accuracy": o["accuracy"], "accuracy_guven": o["accuracy_guven"], "log_loss": o["log_loss"], "macro_f1": o["macro_f1"], "karisiklik": o["karisiklik"], "n": o["n"], "egri": g}


def canli_tahmin(keras, m, veri, esik):
    cikti = {}
    for v, s in gv.son_pencereler(veri).items():
        P = tahmin(m, girdi(s["goruntu"][None]))[0]
        e = esik.get(v)
        cikti[v] = {"tarih": s["tarih"].strftime("%Y-%m-%d"), "olasilik": {ad: round(float(p), 4) for ad, p in zip(gv.SINIFLAR, P)},
                    "sinif": gv.SINIFLAR[int(P.argmax())], "piksel": b64(s["goruntu"]), "esik": esik_yaz({v: e})[v] if e else None}
    return cikti


def calistir(veri, kutuphane, hizli=False, varliklar=None):
    saat = time.time()
    keras = keras_yukle()
    if keras is None:
        raise RuntimeError("keras yok")
    veri, kutuphane = Path(veri), Path(kutuphane)
    DURUM["adim"] = "veri"
    X, bilgi = gv.veri_seti(veri, varliklar)
    if hizli:
        X, bilgi = X[::3], bilgi.iloc[::3].reset_index(drop=True)
    donem = 2 if hizli else DONEM
    deneyler = ["temel", "sgdm"] if hizli else list(DENEYLER)
    etiketli = bilgi["getiri"].notna().to_numpy()
    gelistirme = etiketli & (bilgi["hedef_tarih"] < TEST_BASLANGIC - pd.Timedelta(days=ARALIK_GUN)).to_numpy()
    test = etiketli & (bilgi["tarih"] >= TEST_BASLANGIC).to_numpy()
    G = girdi(X)
    Z = {"knn_piksel": X.reshape(len(X), -1).astype(np.float32) / 255.0, "knn_gradyan": gv.gradyan_histogrami(X)}
    katlar = bloklar(bilgi, gelistirme)
    oof = {}
    knn_k = {ad: {k: [] for k in K_ADAYLARI} for ad in Z}
    deney_sonuc = {ad: {"katlar": [], "egri": None, "donem": []} for ad in deneyler}
    kat_ozet = []
    for ki, (e_m, t_m) in enumerate(katlar):
        DURUM["adim"] = f"kat {ki + 1}/{len(katlar)}"
        esik = gv.esikler(bilgi, e_m)
        y = gv.etiketle(bilgi, esik)
        e_m, t_m = e_m & (y >= 0), t_m & (y >= 0)
        ti = np.flatnonzero(t_m)
        yt = y[ti]
        kat_ozet.append({"kat": ki + 1, "test_bas": bilgi["tarih"].iloc[ti[0]].strftime("%Y-%m-%d"), "test_son": bilgi["tarih"].iloc[ti[-1]].strftime("%Y-%m-%d"),
                         "egitim_n": int(e_m.sum()), "test_n": int(len(ti))})
        oof.setdefault("y", []).append(yt)
        oof.setdefault("taban", []).append(taban_olasilik(y[e_m], len(ti)))
        for ad, Zm in Z.items():
            for k in K_ADAYLARI:
                knn_k[ad][k].append(knn_olasilik(Zm[e_m], y[e_m], Zm[ti], k))
        ee, dd = dogrulama_ayir(bilgi, e_m)
        for ad in ("lineer", "mlp"):
            m, _ = egit(keras, KURUCULAR[ad], TEMEL_AYAR, G[ee], y[ee], G[dd], y[dd], donem)
            oof.setdefault(ad, []).append(tahmin(m, G[ti]))
        for ad in deneyler:
            m, g = egit(keras, lenet, ayar_yap(ad), G[ee], y[ee], G[dd], y[dd], donem)
            P = tahmin(m, G[ti])
            deney_sonuc[ad]["katlar"].append(P)
            deney_sonuc[ad]["donem"].append(len(g["loss"]))
            if ki == 0:
                deney_sonuc[ad]["egri"] = g
    y_oof = np.concatenate(oof["y"])
    knn_ozet, secilen_k = {}, {}
    for ad in Z:
        tablo = {k: olcutler(y_oof, np.vstack(knn_k[ad][k]), roc=False) for k in K_ADAYLARI}
        secilen_k[ad] = min(K_ADAYLARI, key=lambda k: tablo[k]["log_loss"])
        knn_ozet[ad] = {"k": {str(k): {"accuracy": t["accuracy"], "log_loss": t["log_loss"]} for k, t in tablo.items()}, "secilen_k": secilen_k[ad]}
    cv = {"taban": olcutler(y_oof, np.vstack(oof["taban"]))}
    for ad in Z:
        cv[ad] = olcutler(y_oof, np.vstack(knn_k[ad][secilen_k[ad]]))
    for ad in ("lineer", "mlp"):
        cv[ad] = olcutler(y_oof, np.vstack(oof[ad]))
    deney_cikti = {}
    for ad in deneyler:
        P = np.vstack(deney_sonuc[ad]["katlar"])
        o = olcutler(y_oof, P)
        sinirlar = np.cumsum([0] + [len(v) for v in oof["y"]])
        kat_ll = [round(float(-np.mean(np.log(P[a:b][np.arange(b - a), y_oof[a:b]]))), 4) for a, b in zip(sinirlar[:-1], sinirlar[1:])]
        deney_cikti[ad] = {"ayar": ayar_yap(ad), "cv": o, "kat_log_loss": kat_ll, "ort_donem": round(float(np.mean(deney_sonuc[ad]["donem"])), 1), "egri": deney_sonuc[ad]["egri"]}
    secilen = min(deney_cikti, key=lambda a: deney_cikti[a]["cv"]["log_loss"])
    cv["cnn"] = deney_cikti[secilen]["cv"]
    DURUM["adim"] = "kilitli test"
    esik = gv.esikler(bilgi, gelistirme)
    y = gv.etiketle(bilgi, esik)
    gm, tm = gelistirme & (y >= 0), test & (y >= 0)
    ti = np.flatnonzero(tm)
    yt = y[ti]
    ee, dd = dogrulama_ayir(bilgi, gm)
    test_sonuc = {"taban": olcutler(yt, taban_olasilik(y[gm], len(ti)))}
    for ad, Zm in Z.items():
        test_sonuc[ad] = olcutler(yt, knn_olasilik(Zm[gm], y[gm], Zm[ti], secilen_k[ad]))
    for ad in ("lineer", "mlp"):
        m, _ = egit(keras, KURUCULAR[ad], TEMEL_AYAR, G[ee], y[ee], G[dd], y[dd], donem)
        test_sonuc[ad] = olcutler(yt, tahmin(m, G[ti]))
    son_model, son_egri = egit(keras, lenet, ayar_yap(secilen), G[ee], y[ee], G[dd], y[dd], donem)
    P = tahmin(son_model, G[ti])
    test_sonuc["cnn"] = olcutler(yt, P)
    DURUM["adim"] = "kontrol deneyi"
    kontrol = kontrol_deneyi(keras, G, bilgi, gelistirme, test, donem)
    tb = bilgi.iloc[ti]
    tah = P.argmax(axis=1)
    varlik_test = {}
    for v in sorted(tb["varlik"].unique()):
        k = (tb["varlik"] == v).to_numpy()
        varlik_test[v] = {"n": int(k.sum()), "accuracy": round(float((tah[k] == yt[k]).mean()), 4), "dusus_orani": round(float((yt[k] == 0).mean()), 4)}
    sinif_getiri = {ad: {"n": int((tah == c).sum()), "ort_getiri": round(float(tb["getiri"].to_numpy()[tah == c].mean() * 100), 2) if (tah == c).any() else None} for c, ad in enumerate(gv.SINIFLAR)}
    (kutuphane / "modeller").mkdir(parents=True, exist_ok=True)
    son_model.save(kutuphane / "modeller" / MODEL_DOSYASI)
    cikti = {
        "surum": SURUM, "uretim": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "hizli": bool(hizli), "keras": keras.__version__, "arka_uc": keras.backend.backend(),
        "veri": {"n": int(len(bilgi)), "varliklar": bilgi.groupby("varlik").size().astype(int).to_dict(), "baslangic": bilgi["tarih"].min().strftime("%Y-%m-%d"), "bitis": bilgi["tarih"].max().strftime("%Y-%m-%d"),
                 "gelistirme_n": int(gm.sum()), "test_n": int(len(ti)), "test_baslangic": TEST_BASLANGIC.strftime("%Y-%m-%d"), "goruntu": [gv.YUKSEKLIK, gv.GENISLIK], "pencere": gv.PENCERE, "ufuk": gv.UFUK, "adim": gv.ADIM,
                 "esikler": esik_yaz(esik), "sinif_dagilimi_gelistirme": np.bincount(y[gm], minlength=3).astype(int).tolist(), "sinif_dagilimi_test": np.bincount(yt, minlength=3).astype(int).tolist()},
        "katlar": kat_ozet, "mimari": mimari(keras), "ornekler": ornek_goruntuler(X, bilgi, np.where(gm, y, -1)), "ortalama_goruntu": ortalama_goruntuler(X[gm], y[gm]),
        "knn": knn_ozet, "cv": cv, "deneyler": deney_cikti, "secilen_ayar": secilen, "test": test_sonuc, "test_varlik": varlik_test, "test_sinif_getiri": sinif_getiri, "kontrol": kontrol, "en_sik_sinif_test": round(float(np.bincount(yt, minlength=3).max() / len(yt)), 4),
        "egri_son": son_egri, "canli": canli_tahmin(keras, son_model, veri, esik), "sure_sn": round(time.time() - saat, 1),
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
    keras = keras_yukle()
    if keras is None:
        return None
    c = json.loads(yol.read_text(encoding="utf-8"))
    esik = {v: (e["dusus_ust"] / 100, e["yukselis_alt"] / 100) for v, e in c["veri"]["esikler"].items()}
    c["canli"] = canli_tahmin(keras, keras.models.load_model(mod), veri, esik)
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
    print(json.dumps({"secilen": c["secilen_ayar"], "test": {k: v["accuracy"] for k, v in c["test"].items()}, "sure": c["sure_sn"]}))
