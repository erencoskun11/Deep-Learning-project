import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app import i18n
from backend.app.main import uygulama

STATIK = Path(__file__).resolve().parents[1] / "backend" / "app" / "statik"


@pytest.fixture(scope="module")
def istemci():
    return TestClient(uygulama)


def test_katalog_iki_dilde_tam():
    for anahtar, kayit in i18n.MESAJLAR.items():
        assert set(kayit) == set(i18n.DILLER), anahtar


def test_arayuz_sozlukleri_ayni_anahtarlar():
    tr = json.loads((STATIK / "dil" / "tr.json").read_text(encoding="utf-8"))
    en = json.loads((STATIK / "dil" / "en.json").read_text(encoding="utf-8"))
    assert set(tr) == set(en)


def test_sayfalardaki_anahtarlar_sozlukte_var():
    tr = json.loads((STATIK / "dil" / "tr.json").read_text(encoding="utf-8"))
    import re
    kullanilan = set()
    for yol in list(STATIK.glob("*.html")) + list((STATIK / "sayfa").glob("*.html")) + [STATIK / "ortak.js"]:
        metin = yol.read_text(encoding="utf-8")
        kullanilan |= set(re.findall(r'data-i18n(?:-ph|-title)?="([^"]+)"', metin))
        kullanilan |= set(re.findall(r"\bt\('([a-z0-9_.]+)'", metin))
        kullanilan |= set(re.findall(r'\bt\("([a-z0-9_.]+)"', metin))
    eksik = {k for k in kullanilan if k not in tr and not k.startswith("varlik.") and "$" not in k and not k.endswith(".")}
    assert not eksik, eksik


def test_dil_secimi():
    assert i18n.dil_sec("en-US,en;q=0.9") == "en"
    assert i18n.dil_sec("fr") == "tr"
    assert i18n.dil_sec("en", "tr") == "tr"


def test_hata_bicimi_ve_dil(istemci):
    r = istemci.get("/api/fiyat", params={"varlik": "yok"}, headers={"Accept-Language": "en"})
    assert r.status_code == 404
    h = r.json()["hata"]
    assert h["kod"] == "hata.varlik_yok" and "Unknown asset" in h["mesaj"] and h["istek_id"]
    assert r.headers["Content-Language"] == "en"
    r = istemci.get("/api/fiyat", params={"varlik": "yok", "dil": "tr"})
    assert "Bilinmeyen varlık" in r.json()["hata"]["mesaj"]


def test_dogrulama_hatasi_bicimi(istemci):
    r = istemci.post("/api/senaryo", json={"tolerans_carpani": 99})
    assert r.status_code == 422
    assert r.json()["hata"]["kod"] == "hata.dogrulama"


def test_sayfa_yok_hatasi(istemci):
    r = istemci.get("/sayfa/yok", headers={"Accept-Language": "en"})
    assert r.status_code == 404 and r.json()["hata"]["kod"] == "hata.sayfa_yok"


def test_kosullu_ingilizce(istemci):
    istemci.post("/api/kosullu-hareket/calistir")
    r = istemci.get("/api/kosullu-hareket", params={"esik": 5}, headers={"Accept-Language": "en"})
    assert r.status_code == 200
    assert r.json()["varliklar"][0]["ad"] in ("Nasdaq-100", "Gold", "Bitcoin")
