import pytest
from fastapi.testclient import TestClient

from backend.app.main import uygulama


@pytest.fixture(scope="module")
def istemci():
    return TestClient(uygulama)


def test_saglik(istemci):
    r = istemci.get("/saglik")
    assert r.status_code == 200
    assert r.json()["durum"] == "ok"


def test_ana_sayfa(istemci):
    r = istemci.get("/")
    assert r.status_code == 200
    assert 'data-i18n="ana.baslik"' in r.text


def test_fiyat(istemci):
    r = istemci.get("/api/fiyat", params={"varlik": "altin", "aralik": "1y"})
    assert r.status_code == 200
    d = r.json()
    assert len(d["tarih"]) == len(d["deger"]) > 0


def test_fiyat_bilinmeyen_varlik(istemci):
    assert istemci.get("/api/fiyat", params={"varlik": "yok"}).status_code == 404


def test_donem_calistir_ve_oku(istemci):
    r = istemci.post("/api/donem-benzerligi/calistir")
    assert r.status_code == 200, r.text
    bugun = r.json()["bugun"]
    r = istemci.get("/api/donem-benzerligi")
    assert r.status_code == 200
    assert r.json()["bugun"] == bugun
    assert "bugune_uzaklik_tum_gecmis" not in r.json()
    r = istemci.get("/api/donem-benzerligi/uzaklik-serisi")
    assert len(r.json()["aylar"]) == len(r.json()["uzaklik"]) > 100
    r = istemci.get("/api/donem-benzerligi/rapor")
    assert r.status_code == 200
    assert "Senaryolar ve olasılıklar" in r.text


def test_donem_bilinmeyen_ay(istemci):
    assert istemci.get("/api/donem-benzerligi", params={"ay": "1900-01"}).status_code == 404


def test_kosullu_hareket(istemci):
    r = istemci.post("/api/kosullu-hareket/calistir")
    assert r.status_code == 200, r.text
    r = istemci.get("/api/kosullu-hareket", params={"esik": 5})
    assert r.status_code == 200
    d = r.json()
    assert d["esik"] == 5
    for v in d["varliklar"]:
        p = v["ilk_hangisi"]
        if p:
            assert abs(sum(p.values()) - 1) < 2e-3
    assert istemci.get("/api/kosullu-hareket", params={"esik": 7}).status_code == 400


def test_sayfalar(istemci):
    for ad in ("gostergeler", "senaryo", "donem", "kosullu", "fiyat"):
        r = istemci.get(f"/sayfa/{ad}")
        assert r.status_code == 200, ad
        assert "ortak.css" in r.text
    assert istemci.get("/sayfa/yok").status_code == 404


def test_gostergeler(istemci):
    r = istemci.get("/api/gostergeler")
    assert r.status_code == 200
    g = r.json()["gostergeler"]
    assert any(x["anahtar"] == "vix" for x in g)
    assert all(0 <= x["yuzdelik"] <= 100 for x in g)


def test_senaryo(istemci):
    r = istemci.get("/api/senaryo/girdiler")
    assert r.status_code == 200 and "faiz_degisimi" in r.json()["alanlar"]
    r = istemci.post("/api/senaryo", json={"faiz_degisimi": -1.0, "tolerans_carpani": 1})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["eslesen_ay"] > 0 and "sp_12a" in d["sonuclar"]
    assert istemci.post("/api/senaryo", json={}).status_code == 400
