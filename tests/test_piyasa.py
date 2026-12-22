from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.app.main import uygulama
from src import veri_cek
from src.analiz import piyasa
from src.veri import varliklar

VERI = Path(__file__).resolve().parents[1] / "data" / "ham"


@pytest.fixture(scope="module")
def i():
    return TestClient(uygulama)


def test_yatirim_hesabi_elle_kontrol():
    s = pd.Series([100.0, 50.0, 200.0], index=pd.to_datetime(["2020-01-31", "2020-02-29", "2020-03-31"]))
    r = piyasa.yatirim(s, 100, "2020-01", 100)
    assert r["yatirilan"] == 300 and r["adet"] == pytest.approx(3.5)
    assert r["deger"] == pytest.approx(700) and r["getiri_yuzde"] == pytest.approx(133.33, abs=0.01)


def test_degisim_ve_oran():
    s = pd.Series(np.linspace(100, 120, 13), index=pd.date_range("2020-01-31", periods=13, freq="ME"))
    assert piyasa.degisim(s, "1y", "fiyat") == pytest.approx(20)
    assert piyasa.degisim(s, "1y", "oran") == pytest.approx(20)


def test_vekil_tekrarlanmaz():
    m = varliklar.mevcut(VERI)
    kaynaklar = [meta["kaynak"] for _, meta in m.values()]
    assert len(kaynaklar) == len(set(kaynaklar))


def test_yahoo_cozumle():
    veri = {"chart": {"result": [{"timestamp": [1700000000, 1700086400], "indicators": {"quote": [{"open": [1, 2], "high": [1, 2], "low": [1, 2], "close": [1, None], "volume": [1, 1]}], "adjclose": [{"adjclose": [1.5, None]}]}}]}}
    df = veri_cek.yahoo_json_cozumle(veri)
    assert len(df) == 1 and df["kapanis"].iloc[0] == 1.5
    assert df["yuksek"].iloc[0] == 1.5 and df["dusuk"].iloc[0] == 1.5


def test_ozet_ve_seri(i):
    d = i.get("/api/piyasa/ozet", headers={"Accept-Language": "en"}).json()
    assert d["varliklar"] and all("1y" in v["degisim"] for v in d["varliklar"])
    a = d["varliklar"][0]["anahtar"]
    r = i.get("/api/piyasa/seri", params={"varlik": a, "aralik": "5y"})
    assert r.status_code == 200 and len(r.json()["tarih"]) == len(r.json()["deger"])
    assert i.get("/api/piyasa/seri", params={"varlik": a, "aralik": "x"}).json()["hata"]["kod"] == "hata.aralik_gecersiz"


def test_karsilastir(i):
    r = i.get("/api/piyasa/karsilastir", params={"varliklar": "nasdaq100,altin", "aralik": "10y"})
    d = r.json()
    assert r.status_code == 200 and d["endeks"]["altin"][0] == 100 and d["korelasyon"]["altin"]["altin"] == 1
    r = i.get("/api/piyasa/karsilastir", params={"varliklar": "altin"})
    assert r.json()["hata"]["kod"] == "hata.karsilastir_sayi"


def test_hesapla_ve_hatalar(i):
    r = i.post("/api/piyasa/hesapla", json={"varlik": "altin", "tutar": 1000, "baslangic": "2010-01", "aylik_ek": 100})
    d = r.json()
    assert r.status_code == 200 and d["yatirilan"] > 1000 and d["karsilastirma"]
    r = i.post("/api/piyasa/hesapla", json={"varlik": "altin", "tutar": 1000, "baslangic": "1700-01"})
    assert r.json()["hata"]["kod"] == "hata.tarih_veri_disi"
    r = i.post("/api/piyasa/hesapla", json={"varlik": "vix", "tutar": 1000, "baslangic": "2010-01"})
    assert r.status_code == 404


def test_donem_canli_gecmis_ay_ve_gruplar(i):
    r = i.get("/api/donem-benzerligi/canli", params={"ay": "2008-06", "gruplar": "faiz,enflasyon", "k": 5})
    d = r.json()
    assert r.status_code == 200 and d["gercek"] is not None and len(d["analoglar"]) == 5
    assert all(a["ay"] <= "2007-06" for a in d["analoglar"])
    tum = i.get("/api/donem-benzerligi/canli", params={"ay": "2008-06"}).json()
    assert [a["ay"] for a in tum["analoglar"]] != [a["ay"] for a in d["analoglar"]]
    assert i.get("/api/donem-benzerligi/canli", params={"ay": "1950-01"}).json()["hata"]["kod"] == "hata.ay_aralik_disi"
    assert i.get("/api/donem-benzerligi/canli", params={"gruplar": "yok"}).json()["hata"]["kod"] == "hata.grup_yok"


def test_senaryo_sinirlari(i):
    g = i.get("/api/senaryo/girdiler").json()["alanlar"]
    assert "secime_kalan_ay" not in g and g["vix"]["max"] == 80
    r = i.post("/api/senaryo", json={"vix": 95}, headers={"Accept-Language": "tr"})
    assert r.status_code == 400 and r.json()["hata"]["kod"] == "hata.senaryo_aralik" and "80" in r.json()["hata"]["mesaj"]
    r = i.post("/api/senaryo", json={"vix": 20, "faiz_degisimi": -1}).json()
    assert set(r["tek_tek"]) == {"vix", "faiz_degisimi"}


def test_kosullu_detay_ve_gosterge_serisi(i):
    i.post("/api/kosullu-hareket/calistir")
    d = i.get("/api/kosullu-hareket/detay", params={"varlik": "altin", "esik": 5}).json()
    assert d["olaylar"] and len(d["seri"]["tarih"]) == len(d["seri"]["deger"]) and d["yorum"]
    assert i.get("/api/kosullu-hareket/detay", params={"varlik": "yok"}).json()["hata"]["kod"] == "hata.varlik_yok"
    s = i.get("/api/gostergeler/seri", params={"anahtar": "reel10"}).json()
    assert s["p10"] < s["medyan"] < s["p90"] and len(s["ay"]) > 300
    assert i.get("/api/gostergeler/seri", params={"anahtar": "yok"}).json()["hata"]["kod"] == "hata.gosterge_yok"


def test_otomatik_guncelleme_karari(tmp_path, monkeypatch):
    import json
    from datetime import datetime, timedelta, timezone

    from backend.app import ayarlar
    from backend.app.rotalar import veri

    monkeypatch.setattr(ayarlar, "VERI_DIZINI", tmp_path)
    assert veri.guncelleme_gerekli()
    simdi = datetime(2026, 10, 23, 12, tzinfo=timezone.utc)
    (tmp_path / "_guncelleme.json").write_text(json.dumps({"zaman": (simdi - timedelta(hours=3)).isoformat(), "basarili": 5}))
    assert not veri.guncelleme_gerekli(simdi)
    assert veri.guncelleme_gerekli(simdi + timedelta(hours=22))


def test_en_guncel_kaynak_secilir(tmp_path):
    pd.DataFrame({"Date": ["2026-08", "2026-09"], "Price": [1.0, 2.0]}).to_csv(tmp_path / "altin.csv", index=False)
    pd.DataFrame({"tarih": pd.date_range("2026-10-01", "2026-10-22").strftime("%Y-%m-%d"), "kapanis": range(22)}).assign(kapanis=lambda d: d.kapanis + 1).to_csv(tmp_path / "yf_altin_vadeli.csv", index=False)
    s, meta = varliklar.yukle(tmp_path, "altin")
    assert meta["kaynak"] == "yf_altin_vadeli.csv" and str(s.index[-1].date()) == "2026-10-22"
    assert piyasa.veri_yasi(s, meta, "2026-10-23") == 1


def test_haber_modulu(tmp_path, monkeypatch):
    from backend.app import ayarlar
    from src.haber import duygu, topla

    xml = b'<rss><channel><item><title>Nasdaq drops as chip selloff deepens</title><pubDate>Fri, 16 Oct 2026 20:05:00 GMT</pubDate><link>http://x/1</link></item><item><title>Fed cut lifts stocks to record high</title><pubDate>Thu, 15 Oct 2026 18:00:00 GMT</pubDate></item></channel></rss>'
    sonuc, eklenen, toplam = topla.topla(tmp_path, getir=lambda url: xml, kaynaklar={"t": "http://t"})
    assert eklenen == 2 and toplam == 2 and sonuc[0]["durum"] == "ok"
    assert topla.topla(tmp_path, getir=lambda url: xml, kaynaklar={"t": "http://t"})[1] == 0
    p, s = duygu.calistir(tmp_path, tmp_path / "k")
    assert p.loc[p["baslik"].str.contains("drops"), "net"].iloc[0] < 0 and "cip_ai" in p["konular"].iloc[-1] + p["konular"].iloc[0]
    assert duygu.skor("not falling")["net"] > 0
    monkeypatch.setattr(ayarlar, "HABER_DIZINI", tmp_path)
    r = TestClient(uygulama).get("/api/haber", headers={"Accept-Language": "en"}).json()
    assert r["toplam"] == 2 and any(k["konu"] == "cip_ai" for k in r["konular"]) and r["basliklar"][0]["net"] <= 1
    r = TestClient(uygulama).get("/api/haber", params={"konu": "yok"})
    assert r.json()["hata"]["kod"] == "hata.konu_yok"
