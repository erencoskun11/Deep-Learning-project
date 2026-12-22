import json
from pathlib import Path

import pandas as pd
import pytest

from src.analiz import donem_benzerligi as db

KOK = Path(__file__).resolve().parents[1]
VERI = KOK / "data" / "ham"


@pytest.fixture(scope="module")
def sonuc(tmp_path_factory):
    kutuphane = tmp_path_factory.mktemp("kutuphane")
    ozet, analog = db.calistir(VERI, kutuphane)
    return ozet, analog, kutuphane


def test_veri_var():
    for d in ["altin.csv", "sp500.csv", "cpi.csv", "y10.csv", "wti.csv", "vix.csv", "kur.csv"]:
        assert (VERI / d).exists(), d


def test_analoglar_gelecegi_gormez(sonuc):
    ozet, analog, _ = sonuc
    for ay, satir in analog.iterrows():
        t = pd.Period(ay, "M")
        for a in satir["analog_aylari"].split(";"):
            assert pd.Period(a, "M") <= t - db.UFUK_AY, f"{ay}: analog {a} ufuk kadar eski değil"


def test_analoglar_arasi_bosluk(sonuc):
    ozet, _, _ = sonuc
    aylar = [pd.Period(a["ay"], "M") for a in ozet["analoglar"]]
    for i, a in enumerate(aylar):
        for b in aylar[i + 1:]:
            assert abs((a - b).n) > db.ANALOG_ARALIK_AY


def test_senaryo_olasiliklari_toplami(sonuc):
    ozet, analog, _ = sonuc
    ham = sum(s["olasilik"] for s in ozet["senaryolar"].values())
    assert abs(ham - 1) < 0.005
    duz = sum(s["olasilik_duzeltilmis"] for s in ozet["senaryolar"].values())
    assert abs(duz - 1) < 0.005
    kolonlar = [c for c in analog.columns if c.startswith("senaryo_olasilik_")]
    assert len(kolonlar) == 4
    assert (abs(analog[kolonlar].sum(axis=1) - 1) < 1e-6).all()


def test_uzaklik_sifir_ve_pozitif(sonuc):
    ozet, _, _ = sonuc
    k = ozet["analog_karsilastirma"]["matris"]
    for a, satir in k.items():
        assert satir[a] == 0.0
        for b, d in satir.items():
            assert d >= 0
            assert abs(d - k[b][a]) < 1e-9


def test_dosyalar_yazildi(sonuc):
    ozet, _, kutuphane = sonuc
    assert (kutuphane / "ozellikler" / "durum_vektoru_aylik.csv").exists()
    assert (kutuphane / "ozellikler" / "analog_ozellikleri_aylik.csv").exists()
    yol = kutuphane / "bulgular" / f"donem_benzerligi_{ozet['bugun']}.json"
    assert yol.exists()
    j = json.loads(yol.read_text(encoding="utf-8"))
    assert j["bugun"] == ozet["bugun"]
    assert len(j["analoglar"]) == db.ANALOG_SAYISI
