from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.app import ayarlar
from backend.app.main import uygulama
from src.model import temel
from src.model import veri_seti as vs

VERI = Path(__file__).resolve().parents[1] / "data" / "ham"


@pytest.fixture(scope="module")
def tablo():
    return vs.tablo(VERI)


def test_hedef_gelecek_getiridir(tablo):
    ay = tablo.index[-30]
    beklenen = 100 * (tablo.loc[ay + 3, "fiyat_altin"] / tablo.loc[ay, "fiyat_altin"] - 1)
    assert tablo.loc[ay, vs.hedef_adi("altin", 3)] == pytest.approx(beklenen)


def test_egitim_gelecegi_gormez(tablo):
    kesim = pd.Period("2010-06", "M")
    X, y = vs.egitim_satirlari(tablo, "nasdaq100", 12, kesim)
    secim = tablo.loc[tablo.index <= kesim - 12]
    assert len(y) == secim[vs.hedef_adi("nasdaq100", 12)].notna().sum()
    assert len(y) < len(tablo.loc[tablo.index <= kesim])


def test_bant_olasiliklari_toplami_bir():
    q = np.array([-12, -8, -3, 1, 5, 9, 13], dtype=float)
    for b in temel.bant_olasiliklari(q).values():
        assert b["dusus"] + b["yatay"] + b["yukselis"] == pytest.approx(1, abs=1e-3)
        assert min(b.values()) >= 0


def test_beceri_yoksa_tabana_doner():
    skor = {"taban": {"beceri": 0.0}, "lojistik": {"beceri": -0.1}, "momentum": {"beceri": 0.005}}
    assert temel.sampiyon_sec(skor, "taban") == "taban"
    skor["momentum"]["beceri"] = 0.03
    assert temel.sampiyon_sec(skor, "taban") == "momentum"


def test_uyumlu_bant_kapsamasi():
    r = np.random.default_rng(1)
    X = r.normal(size=(900, 3))
    y = X[:, 0] * 2 + r.standard_t(3, size=900) * 3
    m = temel.GbmUyumlu(1).fit(X[:600], y[:600])
    q = m.kantiller(X[600:])
    assert 0.83 <= temel.kapsama(q, y[600:], 0.05, 0.95) <= 0.97


@pytest.fixture(scope="module")
def kucuk_calisma(tmp_path_factory):
    kutuphane = tmp_path_factory.mktemp("kutuphane")
    c = temel.calistir(VERI, kutuphane, baslangic=pd.Period("2012-01", "M"), adim=48)
    return kutuphane, c


def test_calistir_cikti_ve_defter(kucuk_calisma):
    kutuphane, c = kucuk_calisma
    assert set(c["tahminler"]) == set(vs.VARLIKLAR)
    for v in c["tahminler"].values():
        for t in v["ufuklar"].values():
            q = list(t["kantiller"].values())
            assert q == sorted(q) and 0 < t["yukselis_olasiligi"] < 1
    assert c["test"]["bitis"] < c["test"]["kilitli_baslangic"]
    defter = pd.read_csv(kutuphane / "tahminler" / "tahmin_defteri.csv")
    assert len(defter) == len(vs.VARLIKLAR) * len(vs.UFUKLAR)
    temel.defter_yaz(kutuphane, "tekrar", pd.Period(c["son_ay"], "M"), c["tahminler"])
    assert len(pd.read_csv(kutuphane / "tahminler" / "tahmin_defteri.csv")) == len(defter)


def test_tahmin_api(kucuk_calisma, monkeypatch):
    monkeypatch.setattr(ayarlar, "KUTUPHANE_DIZINI", kucuk_calisma[0])
    i = TestClient(uygulama)
    r = i.get("/api/tahmin", params={"varlik": "altin"}, headers={"Accept-Language": "en"})
    assert r.status_code == 200
    d = r.json()
    assert d["ad"] == "Gold" and len(d["fan"]) == len(vs.UFUKLAR) + 1 and "probability of a rise" in d["ufuklar"][0]["yorum"]
    assert i.get("/api/tahmin/karne").status_code == 200
    r = i.get("/api/tahmin", params={"varlik": "yok"})
    assert r.status_code == 404 and r.json()["hata"]["kod"] == "hata.varlik_yok"
    assert i.get("/sayfa/tahmin").status_code == 200


def test_tahmin_yoksa_anlamli_hata(tmp_path, monkeypatch):
    monkeypatch.setattr(ayarlar, "KUTUPHANE_DIZINI", tmp_path)
    r = TestClient(uygulama).get("/api/tahmin")
    assert r.status_code == 404 and r.json()["hata"]["kod"] == "hata.tahmin_yok"


def test_gunluk_model_gunluk_veriyle(tmp_path):
    from src.model import gunluk

    r = np.random.default_rng(3)
    tarih = pd.date_range("2012-01-01", "2026-10-22", freq="D")
    fiyat = 100 * np.exp(np.cumsum(r.normal(0.0008, 0.03, len(tarih))))
    pd.DataFrame({"tarih": tarih.strftime("%Y-%m-%d"), "kapanis": fiyat}).to_csv(tmp_path / "yf_btc.csv", index=False)
    pd.DataFrame({"tarih": pd.date_range("2000-01-01", "2026-10-01", freq="MS").strftime("%Y-%m-%d"), "deger": 4.0}).to_csv(tmp_path / "fred_fed_faizi.csv", index=False)
    pd.DataFrame({"tarih": tarih.strftime("%Y-%m-%d"), "deger": 3.5}).to_csv(tmp_path / "fred_faiz_1y.csv", index=False)
    kut = tmp_path / "kut"
    c = gunluk.calistir(tmp_path, kut)
    t = c["tahminler"]["btc"]
    assert t["son_tarih"] == "2026-10-22" and t["ufuklar"]["1"]["hedef_tarih"] == "2026-11-21"
    d = c["degerlendirme"]["btc"]["1"]
    assert d["son_tahminler"] and all(x["hedef_tarih"] <= "2026-10-22" for x in d["son_tahminler"])
    assert c["faiz_beklentisi"]["beklenti"] == "indirim" and c["faiz_beklentisi"]["tahmini_adim"] == 2
    assert all(r["durum"] == "bekliyor" for r in c["canli_defter"])
    puan = gunluk.defter_puanla(pd.DataFrame([{"veri_tarihi": "2026-09-01", "hedef_tarih": "2026-10-01", "varlik": "btc", "ufuk_ay": 1, "baz_fiyat": 100.0, "yukselis_olasiligi": 0.7, "q05": -10, "q50": 2, "q95": 15}]), {"btc": pd.Series([100.0, 108.0], index=pd.to_datetime(["2026-09-01", "2026-10-01"]))})
    assert puan[0]["durum"] == "sonuclandi" and puan[0]["gercek"] == 8.0 and puan[0]["yon_dogru"] and puan[0]["aralikta"]


def test_derin_dizi_ve_makro_hedef():
    from src.model import derin

    X = pd.DataFrame({"a": np.arange(40.0), "b": np.ones(40)}, index=pd.date_range("2020-01-03", periods=40, freq="W-FRI"))
    d = derin.diziler(X, ["a", "b"], np.zeros(2, dtype=np.float32), np.ones(2, dtype=np.float32), X.median())
    assert d.shape == (40, derin.DIZI, 2) and d[-1, -1, 0] == 39 and d[0, -1, 0] == 0 and d[0, 0, 0] == 0
