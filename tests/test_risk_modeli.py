
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.app.main import uygulama
from src.model import grafik_veri as gv
from src.model import risk_modeli as rm


def sentetik(tmp_path, gun=1500, varlik="sp500", tohum=1):
    t = pd.bdate_range("1995-01-02", periods=gun)
    rng = np.random.default_rng(tohum)
    k = 100 * np.exp(np.cumsum(rng.normal(0, 0.012, gun)))
    d = pd.DataFrame({"tarih": t, "acilis": k * 0.998, "yuksek": k * 1.01, "dusuk": k * 0.99, "kapanis": k, "hacim": rng.integers(1, 100, gun)})
    d.to_csv(tmp_path / gv.DOSYALAR[varlik], index=False)
    v = pd.DataFrame({"tarih": t, "acilis": 20.0, "yuksek": 21.0, "dusuk": 19.0, "kapanis": 20 + rng.normal(0, 2, gun).cumsum() * 0.1, "hacim": 0})
    v.to_csv(tmp_path / "yf_vix.csv", index=False)
    return d


def test_ileri_dusus_dogru():
    t = pd.bdate_range("2020-01-01", periods=40)
    d = pd.DataFrame({"kapanis": np.full(40, 100.0), "dusuk": np.full(40, 99.0)}, index=t)
    d.iloc[10, 1] = 80.0
    r = rm.ileri_dusus(d)
    assert r.iloc[0] == pytest.approx(-0.20)
    assert r.iloc[10] == pytest.approx(-0.01)
    assert r.iloc[-gv.UFUK:].isna().all() and r.iloc[: 40 - gv.UFUK].notna().all()


def test_ozellikler_gelecegi_gormez():
    t =pd.bdate_range("2000-01-03", periods=400)
    rng = np.random.default_rng(3)
    k = pd.Series(100 * np.exp(np.cumsum(rng.normal(0, 0.01, 400))), index=t)
    d = pd.DataFrame({"acilis": k, "yuksek": k * 1.01, "dusuk": k * 0.99, "kapanis": k, "hacim": 10.0}, index=t)
    o1 = rm.varlik_ozellik(d)
    d2 = d.copy()
    d2.iloc[300:, :4] *= 3
    o2 = rm.varlik_ozellik(d2)
    pd.testing.assert_frame_equal(o1.iloc[:300], o2.iloc[:300])


def test_esik_ve_etiket_sizintisiz(tmp_path):
    sentetik(tmp_path)
    X, b = rm.veri_hazirla(tmp_path)
    assert len(X) == len(b) > 100 and set(rm.OZELLIKLER) <= set(b.columns)
    egitim = np.asarray(b.index < len(b) // 2) & b["dusus"].notna().to_numpy()
    e1 = rm.risk_esikleri(b, egitim)
    b2 = b.copy()
    b2.loc[~egitim, "dusus"] = -0.9
    assert rm.risk_esikleri(b2, egitim) == e1
    y = rm.risk_etiketle(b, e1)
    assert abs(y[egitim].mean() - rm.RISK_ORANI) < 0.03
    assert (y[b["dusus"].isna().to_numpy()] == -1).all()


def test_olcek_egitimden(tmp_path):
    sentetik(tmp_path)
    _, b = rm.veri_hazirla(tmp_path)
    m = np.asarray(b.index < len(b) // 2)
    o = rm.olcek_hesapla(b, m)
    T = rm.olcekle(b[list(rm.OZELLIKLER)].to_numpy(), o)
    assert T.shape == (len(b), len(rm.OZELLIKLER)) and not np.isnan(T).any() and np.abs(T).max() <= 5


def test_risk_olcut():
    y = np.array([1, 1, 0, 0, 0, 0, 0, 0])
    p = np.array([0.9, 0.8, 0.3, 0.2, 0.2, 0.1, 0.1, 0.1])
    o = rm.risk_olcut(y, p)
    assert o["auc"] == 1.0 and o["kesinlik_ust25"] == 1.0 and o["kaldirac"] == 4.0
    assert rm.risk_olcut(y, np.full(8, 0.25))["brier_beceri"] == pytest.approx(0.0, abs=1e-3)


def test_coklu_model_ve_grad_cam():
    keras = rm.sn.keras_yukle()
    if keras is None:
        pytest.skip("keras yok")
    m = rm.model_kur(keras, "coklu")
    rng = np.random.default_rng(0)
    G = rng.random((3, gv.YUKSEKLIK, gv.GENISLIK, 1)).astype(np.float32)
    T = rng.normal(size=(3, len(rm.OZELLIKLER))).astype(np.float32)
    p = rm.olasilik(m, "coklu", G, T, np.arange(3))
    assert p.shape == (3,) and ((p > 0) & (p < 1)).all()
    C = rm.cam_haritasi(keras, m, G, T, np.arange(3))
    assert C.shape == (3, gv.YUKSEKLIK, gv.GENISLIK) and (C >= 0).all()
    assert rm.model_kur(keras, "cnn").output.shape[-1] == 1


def test_hizli_calistir_ve_api(tmp_path, monkeypatch):
    keras = rm.sn.keras_yukle()
    if keras is None:
        pytest.skip("keras yok")
    veri = tmp_path / "veri"
    veri.mkdir()
    sentetik(veri, gun=7400)
    monkeypatch.setattr(rm, "CAM_ORNEK", 20)
    c = rm.calistir(veri, tmp_path / "kut", hizli=True)
    assert set(c["test"]) == set(rm.MODELLER) and c["test"]["coklu"]["n"] > 0
    assert "sp500" in c["canli"] and 0 < c["canli"]["sp500"]["olasilik"] < 1
    assert c["grad_cam"]["ornekler"] and len(c["ozellik_onemi"]) == len(rm.OZELLIKLER)
    assert rm.canli_guncelle(veri, tmp_path / "kut")["sp500"]["tarih"] == c["canli"]["sp500"]["tarih"]
    from src.model.risk_geriye import geriye_test

    g = geriye_test(veri, tmp_path / "kut", 10)["sp500"]
    assert g["ozet"]["gun"] == 10 and all(x["gercek"] in (0, 1) for x in g["gunluk"]) and g["bugun"]["dusus"] is None
    from backend.app import ayarlar as ay

    monkeypatch.setattr(ay, "KUTUPHANE_DIZINI", tmp_path / "kut")
    r = TestClient(uygulama).get("/api/risk-modeli")
    assert r.status_code == 200 and r.json()["surum"] == rm.SURUM and "egitim_durumu" in r.json()
    monkeypatch.setattr(ay, "KUTUPHANE_DIZINI", tmp_path / "bos")
    assert TestClient(uygulama).get("/api/risk-modeli").json()["veri_yok"] is True
    assert TestClient(uygulama).get("/sayfa/risk_modeli").status_code == 200
