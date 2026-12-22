import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from src.model import gunluk as g
from src.model import sinyal_katmani, temel
from src.veri import varliklar

DONEMLER = {
    "2023_ekim": {"ad": "2023 Eylül sonundan Ekim 2023", "tarihler": ["2023-09-29"], "cok_ufuk": "2023-09-29"},
    "2024_subat_nisan": {"ad": "2024 Şubat, Mart, Nisan", "tarihler": ["2024-01-31", "2024-02-29", "2024-03-28"], "cok_ufuk": "2024-01-31"},
    "2026_ilk_yari": {"ad": "2026 ilk 6 ay", "tarihler": ["2025-12-31", "2026-01-30", "2026-02-27", "2026-03-31", "2026-04-30", "2026-05-29"], "cok_ufuk": "2025-12-31"},
}
I05, I25, I50, I75, I95 = (temel.KANTILLER.index(x) for x in (0.05, 0.25, 0.5, 0.75, 0.95))


def kesik_yardimci(yard, kesim):
    return {k: (v[0][v[0].index <= kesim], v[1]) for k, v in yard.items()}


def sampiyonlar(w, gun, kesim):
    maske = np.asarray(w["tarih"] + pd.Timedelta(days=gun) <= kesim)
    gel = g.puanla(w, maske)
    if not gel:
        return "taban", "iklim", int(maske.sum())
    return temel.sampiyon_sec(gel["yon"], "taban"), temel.sampiyon_sec(gel["fan"], "iklim"), int(maske.sum())


def gercek_getiri(s_tam, t0, gun):
    hedef = t0 + pd.Timedelta(days=gun)
    if hedef > s_tam.index[-1]:
        return None, hedef
    son = s_tam.loc[:hedef]
    if son.index[-1] < hedef - pd.Timedelta(days=5):
        return None, hedef
    return float(100 * (son.iloc[-1] / s_tam.loc[:t0].iloc[-1] - 1)), son.index[-1]


def benzer_kaydirma(veri, kutuphane, anahtar, u, w, gun, kesim, q_simdi):
    try:
        tablo = sinyal_katmani.analog_tablosu(veri, kutuphane, anahtar)
    except Exception:
        return None
    if tablo is None:
        return None
    tarih = pd.DatetimeIndex(w["tarih"])
    q = np.asarray(w[f"fan_{w['_fan']}"], dtype=float)
    y = np.asarray(w["y"], dtype=float)
    bilinen = np.asarray(tarih + pd.Timedelta(days=gun) <= kesim)
    q, y, tarih = q[bilinen], y[bilinen], tarih[bilinen]
    av = sinyal_katmani.analog_degeri(tablo, u, tarih)
    sd = sinyal_katmani.sigma(q)
    x = ((av - q[:, I50]) / sd)[:, None]
    secim = np.ones(len(y), dtype=bool)
    r = sinyal_katmani.degerlendir(q, y, tarih, x, gun, secim, np.zeros(len(y), dtype=bool))
    if not r:
        return None
    av_s = sinyal_katmani.analog_degeri(tablo, u, [kesim])[0]
    if not np.isfinite(av_s):
        return {"gecti": r["gecti"], "etki": 0.0}
    sd_s = sinyal_katmani.sigma(q_simdi[None, :])[0]
    x_s = (av_s - q_simdi[I50]) / sd_s
    etki = float(np.clip(x_s * r["beta"][0], -sinyal_katmani.TEK_TAVAN, sinyal_katmani.TEK_TAVAN)) * sd_s if r["gecti"] else 0.0
    return {"gecti": r["gecti"], "iyilesme": r["iyilesme_secim"], "analog_ortalama": round(float(av_s), 2), "etki": round(etki, 2)}


def tek_tahmin(veri, kutuphane, anahtar, s_tam, meta, yard, w, u, gun, kesim):
    s = s_tam[s_tam.index <= kesim]
    t0 = s.index[-1]
    yk = kesik_yardimci(yard, t0)
    tarihler = g.ornek_tarihleri(s, meta["frekans"])
    X = g.ozellikler(s, meta["frekans"], yk, tarihler)
    y = g.hedefler(s, tarihler, meta["frekans"])[u]
    gec = y.notna().to_numpy()
    adim = int(np.ceil(gun / (7 if meta["frekans"] == "gunluk" else 30)))
    yon_ad, fan_ad, n_secim = sampiyonlar(w, gun, t0)
    yon, fan, n = g.egit_tahmin(X.loc[gec], y.loc[gec], X.iloc[[-1]], adim, gun)
    q_model, sok = g.sok_duzelt(fan[fan_ad][0], s, u, gun)
    p = g.yon_sinirla(float(yon[yon_ad][0]), float(yon["taban"][0]))
    q_iklim = fan["iklim"][0]
    p_taban = float(yon["taban"][0])
    w["_fan"] = fan_ad
    benzer = benzer_kaydirma(veri, kutuphane, anahtar, u, w, gun, t0, q_model)
    q_son = q_model + (benzer["etki"] if benzer else 0.0)
    if benzer and benzer["etki"]:
        p = float(np.clip(p + (1 - temel.cdf(q_son, 0.0)) - (1 - temel.cdf(q_model, 0.0)), 0.01, 0.99))
    gercek, hedef = gercek_getiri(s_tam, t0, gun)
    kayit = {
        "varlik": anahtar, "ufuk_ay": int(u), "tahmin_tarihi": t0.strftime("%Y-%m-%d"), "hedef_tarih": pd.Timestamp(hedef).strftime("%Y-%m-%d"), "baz_fiyat": round(float(s.iloc[-1]), 2),
        "yon_modeli": yon_ad, "fan_modeli": fan_ad, "secim_ornegi": n_secim, "sok": sok, "benzer": benzer,
        "yukselis_olasiligi": round(p, 3), "taban_olasilik": round(p_taban, 3),
        "ortanca": round(float(q_son[I50]), 2), "aralik50": [round(float(q_son[I25]), 2), round(float(q_son[I75]), 2)], "aralik90": [round(float(q_son[I05]), 2), round(float(q_son[I95]), 2)],
        "iklim_ortanca": round(float(q_iklim[I50]), 2), "iklim_aralik90": [round(float(q_iklim[I05]), 2), round(float(q_iklim[I95]), 2)],
        "gercek": None if gercek is None else round(gercek, 2),
    }
    if gercek is not None:
        yy = np.array([gercek])
        kayit.update(
            yon_dogru=bool((p > 0.5) == (gercek > 0)), hep_yukselir_dogru=bool(gercek > 0),
            aralik50_icinde=bool(q_son[I25] <= gercek <= q_son[I75]), aralik90_icinde=bool(q_son[I05] <= gercek <= q_son[I95]),
            ortanca_hata=round(abs(float(q_son[I50]) - gercek), 2),
            pinball=round(temel.pinball(q_son[None, :], yy), 3), pinball_iklim=round(temel.pinball(q_iklim[None, :], yy), 3),
            iklim_aralik90_icinde=bool(q_iklim[I05] <= gercek <= q_iklim[I95]),
        )
    return kayit


def ozetle(kayitlar):
    k = [r for r in kayitlar if r.get("gercek") is not None]
    if not k:
        return {"n": 0}
    pb, pi = sum(r["pinball"] for r in k), sum(r["pinball_iklim"] for r in k)
    return {
        "n": len(k), "yon_dogru": sum(r["yon_dogru"] for r in k), "hep_yukselir_dogru": sum(r["hep_yukselir_dogru"] for r in k),
        "aralik50": sum(r["aralik50_icinde"] for r in k), "aralik90": sum(r["aralik90_icinde"] for r in k), "iklim_aralik90": sum(r["iklim_aralik90_icinde"] for r in k),
        "ortanca_hata_ort": round(float(np.mean([r["ortanca_hata"] for r in k])), 2), "beceri": round(1 - pb / pi, 3) if pi else None,
    }


def calistir(veri, kutuphane, varliklar_=g.VARLIKLAR, donemler=DONEMLER):
    veri, kutuphane = Path(veri), Path(kutuphane)
    yard = g.yardimci_seriler(veri, kutuphane)
    cikti = {"uretim": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "yontem": "as-of", "donemler": {}}
    seriler = {}
    for a in varliklar_:
        s, meta = varliklar.yukle(veri, a)
        if s is None:
            continue
        seriler[a] = (s[s.index >= g.EN_ERKEN.get(a, s.index[0])], meta)
    wler = {}
    for a, (s, meta) in seriler.items():
        tarihler = g.ornek_tarihleri(s, meta["frekans"])
        X = g.ozellikler(s, meta["frekans"], yard, tarihler)
        H = g.hedefler(s, tarihler, meta["frekans"])
        for u, gun in g.UFUKLAR.items():
            adim = int(np.ceil(gun / (7 if meta["frekans"] == "gunluk" else 30)))
            bas = max(tarihler[0] + pd.DateOffset(years=g.MIN_EGITIM_YIL), g.TEST_EN_ERKEN)
            with g.threadpool_limits(1):
                wler[(a, u)] = g.ileri_yuruyen(X, H[u], gun, adim, bas)
    for anahtar, d in donemler.items():
        kayitlar = []
        for a, (s, meta) in seriler.items():
            istekler = [("1", t) for t in d["tarihler"]] + [(u, d["cok_ufuk"]) for u in ("3", "6", "12")]
            for u, t in istekler:
                w = wler.get((a, u))
                if w is None:
                    continue
                with g.threadpool_limits(1):
                    kayitlar.append(tek_tahmin(veri, kutuphane, a, s, meta, dict(yard), w, u, g.UFUKLAR[u], pd.Timestamp(t)))
        aylik = [r for r in kayitlar if r["ufuk_ay"] == 1]
        cikti["donemler"][anahtar] = {"ad": d["ad"], "kayitlar": kayitlar, "ozet_aylik": ozetle(aylik), "ozet_tum": ozetle(kayitlar),
                                     "ozet_varlik": {a: ozetle([r for r in kayitlar if r["varlik"] == a]) for a in seriler}}
    tum = [r for d in cikti["donemler"].values() for r in d["kayitlar"]]
    cikti["genel"] = ozetle(tum)
    yol = kutuphane / "bulgular" / "donem_testi.json"
    yol.parent.mkdir(parents=True, exist_ok=True)
    yol.write_text(json.dumps(cikti, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    return cikti


if __name__ == "__main__":
    kok = Path(__file__).resolve().parents[2]
    c = calistir(Path(sys.argv[1]) if len(sys.argv) > 1 else kok / "data" / "ham", Path(sys.argv[2]) if len(sys.argv) > 2 else kok / "kutuphane")
    print(json.dumps(c["genel"]))
