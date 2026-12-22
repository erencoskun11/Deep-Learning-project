import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.app import ayarlar
from backend.app.main import uygulama
from src.analiz import sanal_portfoy as sp


def test_al_sat_komisyon_ve_kar():
    d = sp.bos_durum(1000.0)
    sp.islem_ekle(d, "nasdaq100", "al", 500.0, False, 100.0, "2026-01-02", "", None)
    assert d["nakit"] == pytest.approx(500.0)
    assert d["pozisyonlar"]["nasdaq100"]["adet"] == pytest.approx(500 * 0.999 / 100)
    sp.islem_ekle(d, "nasdaq100", "sat", None, True, 110.0, "2026-02-02", "", None)
    brut = 500 * 0.999 / 100 * 110
    assert d["nakit"] == pytest.approx(500 + brut * 0.999)
    assert d["gerceklesen"] == pytest.approx(brut * 0.999 - 500)
    assert d["pozisyonlar"] == {}


def test_nakit_ve_adet_asilamaz():
    d = sp.bos_durum(100.0)
    with pytest.raises(sp.PortfoyHatasi) as h:
        sp.islem_ekle(d, "btc", "al", 101.0, False, 10.0, "2026-01-02", "", None)
    assert h.value.kod == "hata.portfoy_nakit_yok"
    with pytest.raises(sp.PortfoyHatasi) as h:
        sp.islem_ekle(d, "btc", "sat", 10.0, False, 10.0, "2026-01-02", "", None)
    assert h.value.kod == "hata.portfoy_adet_yok"
    sp.islem_ekle(d, "btc", "al", 50.0, False, 10.0, "2026-01-02", "", None)
    with pytest.raises(sp.PortfoyHatasi):
        sp.islem_ekle(d, "btc", "sat", 500.0, False, 10.0, "2026-01-03", "", None)
    assert d["nakit"] == pytest.approx(50.0)


def test_degerle_ve_egri():
    gunler = pd.bdate_range("2026-01-01", periods=10)
    s = pd.Series(np.arange(10) + 100.0, index=gunler)
    d = sp.bos_durum(1000.0)
    sp.islem_ekle(d, "nasdaq100", "al", 1000.0, False, 102.0, "2026-01-05", "", None)
    f = sp.son_fiyatlar({"nasdaq100": s})
    v = sp.degerle(d, f)
    adet = 1000 * 0.999 / 102
    assert v["toplam"] == pytest.approx(adet * 109)
    e = sp.egri(d, {"nasdaq100": s})
    assert e["tarih"][0] == "2026-01-05" and e["deger"][-1] == pytest.approx(round(adet * 109, 2))
    assert len(e["tarih"]) == 8


@pytest.fixture()
def istemci(tmp_path, monkeypatch):
    veri = tmp_path / "ham"
    veri.mkdir()
    gunler = pd.bdate_range("2026-01-01", periods=30)
    pd.DataFrame({"tarih": gunler.strftime("%Y-%m-%d"), "acilis": 100.0, "yuksek": 101.0, "dusuk": 99.0, "kapanis": np.arange(30) + 100.0, "hacim": 1}).to_csv(veri / "yf_nasdaq100.csv", index=False)
    monkeypatch.setattr(ayarlar, "VERI_DIZINI", veri)
    monkeypatch.setattr(ayarlar, "KUTUPHANE_DIZINI", tmp_path / "kut")
    return TestClient(uygulama)


def test_api_islem_akisi(istemci):
    r = istemci.get("/api/portfoy")
    assert r.status_code == 200 and r.json()["deger"]["toplam"] == 100000.0
    r = istemci.post("/api/portfoy/islem", json={"varlik": "nasdaq100", "yon": "al", "tutar": 50000, "not": "deneme <b>"})
    assert r.status_code == 201
    d = r.json()
    assert d["deger"]["nakit"] == 50000 and d["islemler"][0]["not"] == "deneme <b>" and d["islemler"][0]["fiyat"] == 129.0
    r = istemci.post("/api/portfoy/islem", json={"varlik": "nasdaq100", "yon": "al", "tutar": 60000})
    assert r.status_code == 400 and r.json()["hata"]["kod"] == "hata.portfoy_nakit_yok"
    r = istemci.post("/api/portfoy/islem", json={"varlik": "yok", "yon": "al", "tutar": 10})
    assert r.status_code == 404
    r = istemci.post("/api/portfoy/islem", json={"varlik": "nasdaq100", "yon": "sat", "hepsi": True})
    assert r.status_code == 201 and r.json()["deger"]["pozisyonlar"] == []
    r = istemci.post("/api/portfoy/sifirla", json={"nakit": 5000})
    assert r.json()["deger"]["nakit"] == 5000 and r.json()["islemler"] == []


def test_beklenti_api_ve_dosya(tmp_path, monkeypatch):
    import json
    import shutil

    from backend.app import ayarlar as ay
    from src.analiz import beklenti

    kut = tmp_path / "kut"
    (kut / "beklentiler").mkdir(parents=True)
    shutil.copy(ay.KOK / "kutuphane" / "beklentiler" / "kurum_beklentileri.json", kut / "beklentiler" / "kurum_beklentileri.json")
    veri = tmp_path / "ham"
    veri.mkdir()
    gunler = pd.bdate_range("2026-01-01", periods=30)
    pd.DataFrame({"tarih": gunler.strftime("%Y-%m-%d"), "kapanis": np.arange(30) + 7000.0}).to_csv(veri / "yf_sp500_gunluk.csv", index=False)
    monkeypatch.setattr(ay, "VERI_DIZINI", veri)
    monkeypatch.setattr(ay, "KUTUPHANE_DIZINI", kut)
    c = beklenti.calistir(veri, kut, bugun="2026-10-31")
    assert c["fed"]["bizim"]["adim_2026"] == 1 and c["fed"]["bizim"]["adim_2027"] == -1
    assert json.loads((kut / "bulgular" / "beklenti.json").read_text(encoding="utf-8"))["z"]["faiz"]["3"] < 0
    r = TestClient(uygulama).get("/api/beklenti")
    assert r.status_code == 200 and r.json()["varliklar"]["sp500"]["yeterli"]


def test_ortam_api(tmp_path, monkeypatch):
    import json

    from backend.app import ayarlar as ay

    kut = tmp_path / "kut" / "bulgular"
    kut.mkdir(parents=True)
    ornek = {"uretim": "2026-11-07T00:00:00Z", "bayraklar": {"ma200": {"op": "<", "esik": 0.0}}, "hedefler": ["12ay_10"], "pencere_yil": 40, "cape_son": {"tarih": "2026-11", "deger": 38.9},
             "varliklar": {"sp500": {"veri_baslangic": "1927-12-30", "veri_bitis": "2026-10-23", "ozellikler": ["ma200"], "kullanilan_bayraklar": ["ma200"], "test_baslangic": "1950-01", "pencere_yil": 40, "havuz": None,
                                     "simdi": {"tarih": "2026-10-31", "degerler": {"ma200": 4.5}, "bayraklar": {"ma200": False}, "bayrak_sayisi": 0}, "ayi_piyasalari": [], "kosullu": {"taban": {"n": 10, "p10": 0.3, "p20": 0.1}, "kosullar": {}},
                                     "hedefler": {"12ay_10": {"ufuk_ay": 12, "esik": 10, "test": {"bayrak": {"hukum": "kismen"}, "lojistik_denemesi": None}, "secim": "bayrak", "bayrak_etkileri": {}, "simdi": {"taban": 0.31, "bayrak": 0.2, "kullanilan": 0.2}}}, "seri": {}}}}
    (kut / "ortam_riski.json").write_text(json.dumps(ornek), encoding="utf-8")
    monkeypatch.setattr(ay, "KUTUPHANE_DIZINI", tmp_path / "kut")
    r = TestClient(uygulama).get("/api/ortam", params={"varlik": "sp500"})
    assert r.status_code == 200 and r.json()["hedefler"]["12ay_10"]["simdi"]["kullanilan"] == 0.2 and r.json()["ad"]
    assert TestClient(uygulama).get("/api/ortam", params={"varlik": "btc"}).status_code == 404
    from backend.app.rotalar import ortam as ortam_rota

    k = ortam_rota.kart_ozeti(ornek, "sp500")
    assert k["12ay_10"]["kullanilan"] == 0.2 and k["12ay_10"]["taban"] == 0.31 and k["bayrak_sayisi"] == 0


def test_yapi_api(tmp_path, monkeypatch):
    import json

    from backend.app import ayarlar as ay

    kut = tmp_path / "kut" / "bulgular"
    kut.mkdir(parents=True)
    (kut / "piyasa_yapisi.json").write_text(json.dumps({"uretim": "x", "endeksler": [], "ayrisma": None, "m7": None, "pozisyon": {"durum": "veri_yok"}}), encoding="utf-8")
    monkeypatch.setattr(ay, "KUTUPHANE_DIZINI", tmp_path / "kut")
    r = TestClient(uygulama).get("/api/yapi")
    assert r.status_code == 200 and r.json()["pozisyon"]["durum"] == "veri_yok"
