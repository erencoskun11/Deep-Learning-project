import numpy as np
import pandas as pd

from src.analiz import kosullu_hareket as kh


def _seri(fiyatlar):
    return pd.Series(fiyatlar, index=pd.bdate_range("2020-01-01", periods=len(fiyatlar)))


def test_dusus_sonrasi_yukselis_bulunur():
    f = [100] * 70 + [94] + [100] * 10
    olaylar = kh.olaylari_bul(_seri(f), 5, kh.GUNLUK)
    assert len(olaylar) == 1
    assert olaylar[0]["ilk"] == "yukselis"


def test_dusus_sonrasi_dusus_bulunur():
    f = [100] * 70 + [94, 93, 88] + [90] * 10
    olaylar = kh.olaylari_bul(_seri(f), 5, kh.GUNLUK)
    assert len(olaylar) == 1
    assert olaylar[0]["ilk"] == "dusus"


def test_olaylar_cakismaz():
    rng = np.random.default_rng(0)
    f = 100 * np.exp(np.cumsum(rng.normal(0, 0.02, 2000)))
    olaylar = kh.olaylari_bul(_seri(f), 5, kh.GUNLUK)
    tarihler = pd.to_datetime([o["tarih"] for o in olaylar])
    assert len(olaylar) > 3
    assert (tarihler[1:] > tarihler[:-1]).all()


def test_ozet_olasiliklar_toplami():
    rng = np.random.default_rng(1)
    f = 100 * np.exp(np.cumsum(rng.normal(0, 0.015, 3000)))
    oz = kh.ozetle(kh.olaylari_bul(_seri(f), 5, kh.GUNLUK), kh.GUNLUK)
    assert abs(sum(oz["ilk_hangisi"].values()) - 1) < 1e-6
    assert "3a" in oz["ufuklar"]


def test_zirveye_donus_mi_ek_dusus_mu():
    import numpy as np

    from src.analiz import kosullu_hareket as kh

    fiyat = np.array([100, 95, 97, 101, 90], dtype=float)
    o = kh.donus_olcumu(fiyat, 1, 4, 100, 95 * 0.95)
    assert o["ilk2"] == "donus" and o["donus_bar"] == 2 and o["ek_dusus_bar"] == 3
    fiyat = np.array([100, 95, 89, 101], dtype=float)
    o = kh.donus_olcumu(fiyat, 1, 3, 100, 95 * 0.95)
    assert o["ilk2"] == "ek_dusus" and o["ek_dusus_bar"] == 1
    olaylar = [{"ilk2": "donus", "donus_bar": 2, "ek_dusus_bar": None, "izlenen_bar": 30}] * 6 + [{"ilk2": "ek_dusus", "donus_bar": None, "ek_dusus_bar": 1, "izlenen_bar": 30}] * 2
    p = kh.pencere_ozeti(olaylar, 3)
    assert p["donus"] == 0.75 and p["ek_dusus"] == 0.25 and p["sinyal"] in ("toparlanma", "toparlanma_guclu")
    assert kh.pencere_ozeti(olaylar, 1)["donus"] == 0
    assert kh.pencere_ozeti(olaylar[:3], 3)["sinyal"] == "yetersiz"
