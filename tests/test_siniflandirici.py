import json

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.app.main import uygulama
from src.model import grafik_veri as gv
from src.model import siniflandirici as sn


def sentetik_ohlc(tmp_path, gun=400, varlik="sp500"):
    t = pd.bdate_range("2000-01-03", periods=gun)
    rng = np.random.default_rng(1)
    k = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, gun)))
    d = pd.DataFrame({"tarih": t, "acilis": k * 0.998, "yuksek": k * 1.01, "dusuk": k * 0.99, "kapanis": k, "hacim": rng.integers(1, 100, gun)})
    d.to_csv(tmp_path / gv.DOSYALAR[varlik], index=False)
    return d


def test_grafik_goruntu_boyut_ve_cizim():
    t = pd.bdate_range("2020-01-01", periods=gv.PENCERE)
    k = np.linspace(100, 120, gv.PENCERE)
    p = pd.DataFrame({"acilis": k - 0.5, "yuksek": k + 1, "dusuk": k - 1, "kapanis": k, "hacim": np.arange(1, gv.PENCERE + 1), "ort": k - 2}, index=t)
    g = gv.ciz(p)
    assert g.shape == (gv.YUKSEKLIK, gv.GENISLIK) and g.dtype == np.uint8
    assert g[gv.satir(k[-1], (k - 2).min(), (k + 1).max()), 3 * (gv.PENCERE - 1) + 2] == 255
    assert g[gv.satir(k[0], (k - 2).min(), (k + 1).max()), 2] == 255
    assert g[-gv.HACIM_ALANI:, 3 * (gv.PENCERE - 1) + 1].min() == 255
    assert (g == 128).any()


def test_gradyan_histogrami_dikey_kenar():
    a = np.zeros((1, gv.YUKSEKLIK, gv.GENISLIK), dtype=np.uint8)
    a[:, :, gv.GENISLIK // 2 :] = 255
    h = gv.gradyan_histogrami(a)
    assert h.shape == (1, gv.HUCRE * gv.HUCRE * gv.YON)
    assert np.isclose(np.linalg.norm(h[0]), 1.0)
    hucre = h.reshape(gv.HUCRE, gv.HUCRE, gv.YON)
    assert hucre[:, :, 0].sum() > 0.99 * hucre.sum()


def test_veri_seti_ve_sizintisiz_esik(tmp_path):
    sentetik_ohlc(tmp_path)
    X, b = gv.veri_seti(tmp_path)
    assert X.shape[1:] == (gv.YUKSEKLIK, gv.GENISLIK) and len(X) == len(b) > 30
    assert b["getiri"].isna().sum() == (b["hedef_tarih"].isna()).sum()
    egitim = np.asarray(b.index < len(b) // 2)
    e1 = gv.esikler(b, egitim)
    b2 = b.copy()
    b2.loc[~egitim, "getiri"] = 5.0
    assert gv.esikler(b2, egitim) == e1
    y = gv.etiketle(b, e1)
    assert set(np.unique(y[egitim & b["getiri"].notna().to_numpy()])) == {0, 1, 2}


def test_blok_katlarda_bosluk(tmp_path):
    sentetik_ohlc(tmp_path, gun=900)
    _, b = gv.veri_seti(tmp_path)
    gel = b["getiri"].notna().to_numpy()
    for e, t in sn.bloklar(b, gel):
        bas, son = b["tarih"][t].min(), b["tarih"][t].max()
        k = b[e]
        assert not ((k["hedef_tarih"] >= bas - pd.Timedelta(days=sn.ARALIK_GUN)) & (k["tarih"] <= son + pd.Timedelta(days=sn.ARALIK_GUN))).any()
        assert not (e & t).any()


def test_olcutler_karisiklik_satir_tahmin():
    y = np.array([0, 0, 1, 2, 2, 2])
    P = np.array([[0.8, 0.1, 0.1], [0.1, 0.8, 0.1], [0.1, 0.8, 0.1], [0.1, 0.1, 0.8], [0.1, 0.1, 0.8], [0.8, 0.1, 0.1]])
    o = sn.olcutler(y, P)
    assert o["karisiklik"] == [[1, 0, 1], [1, 1, 0], [0, 0, 2]]
    assert o["accuracy"] == round(4 / 6, 4)
    assert o["sinif"]["dusus"]["precision"] == 0.5 and o["sinif"]["dusus"]["recall"] == 0.5
    assert o["sinif"]["yukselis"]["precision"] == 1.0 and o["sinif"]["yukselis"]["recall"] == round(2 / 3, 4)
    assert sn.auc(np.array([1, 1, 0, 0]), np.array([0.9, 0.8, 0.2, 0.1])) == 1.0
    assert np.isclose(sn.olcutler(np.array([0, 1, 2]), np.full((3, 3), 1 / 3))["log_loss"], np.log(3), atol=1e-4)


def test_lenet_boyutlari_formulle_ayni():
    keras = sn.keras_yukle()
    if keras is None:
        pytest.skip("keras yok")
    m = sn.mimari(keras)
    gercek = {k["ad"]: k["cikis"] for k in m["katmanlar"]}
    for h in m["boyut_hesabi"]:
        assert gercek[h["katman"]] == h["cikis"]
    assert m["toplam_param"] == 312697 and m["lineer_param"] == 3 * gv.YUKSEKLIK * gv.GENISLIK + 3


def test_siniflandirma_api(tmp_path, monkeypatch):
    from backend.app import ayarlar as ay

    monkeypatch.setattr(ay, "KUTUPHANE_DIZINI", tmp_path / "kut")
    r = TestClient(uygulama).get("/api/siniflandirma")
    assert r.status_code == 200 and r.json()["veri_yok"] is True
    (tmp_path / "kut" / "bulgular").mkdir(parents=True)
    (tmp_path / "kut" / "bulgular" / sn.SONUC_DOSYASI).write_text(json.dumps({"surum": sn.SURUM, "secilen_ayar": "temel"}), encoding="utf-8")
    r = TestClient(uygulama).get("/api/siniflandirma")
    assert r.json()["secilen_ayar"] == "temel" and "egitim_durumu" in r.json()
    assert TestClient(uygulama).get("/sayfa/siniflandirma").status_code == 200
