import json
import os
import sys
from pathlib import Path

import numpy as np

from src.model import grafik_veri as gv
from src.model import risk_modeli as rm
from src.model import siniflandirici as sn


def geriye_test(veri, kutuphane, gun=20):
    veri, kutuphane = Path(veri), Path(kutuphane)
    c = json.loads((kutuphane / "bulgular" / rm.SONUC_DOSYASI).read_text(encoding="utf-8"))
    keras = sn.keras_yukle()
    m = keras.models.load_model(kutuphane / "modeller" / rm.MODEL_DOSYASI)
    kalibre = c.get("kalibrasyon", {}).get("katsayi", {}).get("coklu")
    makro = rm.makro_tablo(veri)
    cikti = {}
    for v, e in c["hedef"]["esikler"].items():
        d = gv.ohlc_oku(veri, v)
        if d is None or len(d) < gv.ORT_GUN + gv.PENCERE + gv.UFUK:
            continue
        son = len(d) - 1
        dusus = rm.ileri_dusus(d).to_numpy()
        oz = rm.varlik_ozellik(d).to_numpy(dtype=np.float64)
        idx = [t for t in range(son - gun - gv.UFUK + 1, son + 1) if not d.iloc[t - gv.PENCERE + 1 : t + 1]["ort"].isna().any()]
        G = sn.girdi(np.stack([gv.ciz(d.iloc[t - gv.PENCERE + 1 : t + 1]) for t in idx]))
        T = rm.olcekle(np.c_[oz[idx], rm.makro_esle(makro, d.index[idx])], c["olcek"])
        p = rm.platt(rm.olasilik(m, "coklu", G, T, np.arange(len(idx))), kalibre)
        satirlar = [{"tarih": d.index[t].strftime("%Y-%m-%d"), "olasilik": round(float(pi), 4),
                     "dusus": None if np.isnan(dusus[t]) else round(float(dusus[t]) * 100, 2),
                     "gercek": None if np.isnan(dusus[t]) else int(dusus[t] * 100 <= e)} for t, pi in zip(idx, p)]
        bilinen = [s for s in satirlar if s["gercek"] is not None][-gun:]
        y = np.array([s["gercek"] for s in bilinen])
        q = np.array([s["olasilik"] for s in bilinen])
        taban = c["hedef"]["taban_oran"].get(v, rm.RISK_ORANI)
        cikti[v] = {"esik_dusus": e, "taban": taban, "son_veri": d.index[-1].strftime("%Y-%m-%d"), "gunluk": bilinen, "bugun": satirlar[-1],
                    "ozet": {"gun": len(bilinen), "riskli_gun": int(y.sum()), "ort_olasilik_riskli": round(float(q[y == 1].mean()), 4) if y.sum() else None,
                             "ort_olasilik_normal": round(float(q[y == 0].mean()), 4) if (y == 0).sum() else None,
                             "alarm_gun": int((q >= taban * 1.2).sum()), "isabet": int(((q >= taban * 1.2) == (y == 1)).sum())}}
    return cikti


if __name__ == "__main__":
    kok = Path(os.environ.get("PROJE_KOK", Path(__file__).resolve().parents[2]))
    gun = int(sys.argv[sys.argv.index("--gun") + 1]) if "--gun" in sys.argv else 20
    c = geriye_test(os.environ.get("VERI_DIZINI", kok / "data" / "ham"), os.environ.get("KUTUPHANE_DIZINI", kok / "kutuphane"), gun)
    for v, x in c.items():
        o, b = x["ozet"], x["gunluk"]
        print(f"{v}: {b[0]['tarih']} -> {b[-1]['tarih']} | esik {x['esik_dusus']}% | taban {x['taban']:.1%} | riskli gun {o['riskli_gun']}/{o['gun']} | alarm gun {o['alarm_gun']} | dogru gun {o['isabet']}/{o['gun']} | ort olasilik riskli {o['ort_olasilik_riskli']} normal {o['ort_olasilik_normal']} | bugun ({x['bugun']['tarih']}) {x['bugun']['olasilik']:.1%}")
