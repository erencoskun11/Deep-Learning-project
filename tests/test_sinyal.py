import numpy as np
import pandas as pd

from src.analiz import petrol_soku
from src.haber import kurum, ton_gecmisi, topla
from src.model import sinyal_katmani
from src.veri import likidite


def test_gdelt_ton_cozumle():
    metin = "Date,Series,Value\n20240101T000000Z,Average Tone,-1.5\n20240102T000000Z,Average Tone,-0.5\n"
    s = ton_gecmisi.cozumle(metin)
    assert list(s.round(2)) == [-1.5, -0.5]
    assert s.index[0] == pd.Timestamp("2024-01-01")


def test_gdelt_hata_metni_reddedilir():
    try:
        ton_gecmisi.cozumle("Queries containing OR'd terms must be surrounded by ()")
    except ValueError:
        return
    raise AssertionError("hata metni kabul edildi")


def test_ton_z_gelecegi_gormez():
    g = pd.date_range("2020-01-01", periods=800, freq="D")
    t = pd.DataFrame({"btc": np.r_[np.zeros(700), np.full(100, 5.0)]}, index=g)
    z = ton_gecmisi.ozellikler(t)
    assert not np.isfinite(z["btc_ton7"].iloc[699]) or abs(z["btc_ton7"].iloc[699]) < 1e-6
    assert z["btc_ton7"].iloc[710] > 3


def test_likidite_birim_olcekleme():
    s = pd.Series([7_000_000.0, 7_100_000.0], index=pd.date_range("2024-01-03", periods=2, freq="7D"))
    assert likidite.milyara(s, "fed_varlik").iloc[0] == 7000
    d = pd.Series([2.0e11, 2.1e11], index=pd.date_range("2024-01-01", periods=2))
    assert round(likidite.milyara(d, "stablecoin").iloc[0]) == 200


def test_likidite_durusu():
    assert likidite.likidite_durusu("Fed signals end of quantitative tightening, injects liquidity") == "genisleme"
    assert likidite.likidite_durusu("Quantitative tightening drains liquidity from markets") == "daralma"
    assert likidite.likidite_durusu("Apple earnings beat estimates") is None


def test_petrol_olaylari_ust_uste_sayilmaz():
    g = pd.date_range("2020-01-01", periods=200, freq="D")
    fiyat = np.r_[np.full(50, 50.0), np.full(150, 60.0)]
    ol = petrol_soku.olaylar(pd.Series(fiyat, index=g), 7, 15, "artis")
    assert len(ol) == 1 and ol[0][1] >= 15


def test_sinyal_katmani_gelecegi_kullanmaz():
    n = 300
    tarih = pd.date_range("2005-01-07", periods=n, freq="7D")
    x = np.random.default_rng(1).normal(size=(n, 1))
    e = np.r_[np.zeros(n - 1), 100.0]
    kayma, _, _ = sinyal_katmani.ileri_kaydir(x, e, tarih, 30)
    e2 = np.zeros(n)
    kayma2, _, _ = sinyal_katmani.ileri_kaydir(x, e2, tarih, 30)
    assert np.allclose(kayma[: n - 5], kayma2[: n - 5])


def test_sinyal_rastgele_gurultu_gecmez():
    rng = np.random.default_rng(3)
    n = 900
    tarih = pd.date_range("2002-01-04", periods=n, freq="7D")
    orta = rng.normal(1, 2, n)
    q = np.column_stack([orta + k for k in (-6, -4, -2, 0, 2, 4, 6)])
    y = orta + rng.normal(0, 3.5, n)
    x = rng.normal(size=(n, 1))
    secim = np.asarray(tarih < pd.Timestamp("2016-01-01"))
    r = sinyal_katmani.degerlendir(q, y, tarih, x, 30, secim, ~secim)
    assert r is not None and r["gecti"] is False


def test_sinyal_gercek_bilgi_gecer():
    rng = np.random.default_rng(4)
    n = 900
    tarih = pd.date_range("2002-01-04", periods=n, freq="7D")
    orta = np.zeros(n)
    q = np.column_stack([orta + k for k in (-6, -4, -2, 0, 2, 4, 6)])
    x = rng.normal(size=(n, 1))
    y = 1.5 * x[:, 0] + rng.normal(0, 3, n)
    secim = np.asarray(tarih < pd.Timestamp("2016-01-01"))
    r = sinyal_katmani.degerlendir(q, y, tarih, x, 30, secim, ~secim)
    assert r["gecti"] is True and r["beta"][0] > 0


def test_geri_doldurma_pencereleri():
    p = topla.geri_doldurma_pencereleri(pd.Timestamp("2026-10-24"), set())
    assert len(p) == 12 and p[0] == ("2026-10-10", "2026-10-17")
    assert len(topla.geri_doldurma_pencereleri(pd.Timestamp("2026-10-24"), {p[0][0]})) == 11


def test_kurum_hedefi_yanlis_okunmaz():
    g = {"altin": 4050, "btc": 82000, "sp500": 6500}
    assert kurum.hedef_cikar("Goldman Sachs Significantly Upgrades 2024-2025 Global AI Server Market", "2026-10-24", g) == []
    assert kurum.hedef_cikar("Gold Falls Below $4,100 as Oil Surges", "2026-10-24", g) == []
    h = kurum.hedef_cikar("Goldman Sachs raises gold forecast to $4,900 by end of 2026", "2026-10-24", g)
    assert h and h[0]["varlik"] == "altin" and h[0]["hedef"] == 4900


def test_iddia_dogrulama():
    from src.analiz import iddialar

    assert iddialar.dogrula(iddialar.VARSAYILAN[0]) == []
    assert "varlik" in iddialar.dogrula({**iddialar.VARSAYILAN[0], "varlik": "FOO"})
    assert "iddia_olasiligi" in iddialar.dogrula({**iddialar.VARSAYILAN[0], "iddia_olasiligi": 1.5})


def test_iddia_yillik_test_ve_bitmemis_yil():
    from src.analiz import iddialar

    g = pd.date_range("2000-01-31", "2010-10-31", freq="ME")
    yillik = {2000: 1.2, 2001: 1.2, 2002: 0.9, 2003: 1.2, 2004: 1.2, 2005: 1.2, 2006: 0.8, 2007: 1.1, 2008: 1.0, 2009: 1.2, 2010: 1.5}
    fiyat, f = [], 100.0
    for t in g:
        f *= yillik[t.year] ** (1 / 12)
        fiyat.append(f)
    a = pd.Series(fiyat, index=g)
    satir, baz, yr = iddialar.test_yillik(iddialar.VARSAYILAN[0], a)
    assert 2010 not in yr.index
    yillar = [s["tarih"] for s in satir]
    assert "2005" in yillar and "2006" in yillar
    assert [s["tuttu"] for s in satir if s["tarih"] == "2006"] == [True]


def test_iddia_agirligi_sinirli():
    from src.analiz import iddialar

    t = {"durum": "ok", "sonuc": {"guven": 0.9}}
    assert iddialar.etkin_agirlik({**iddialar.VARSAYILAN[0], "kullanici_agirligi": 1.0}, t) == 0.5
    assert iddialar.etkin_agirlik({**iddialar.VARSAYILAN[0], "durum": "kapali"}, t) == 0.0


def test_zimni_oran_isine_yarayinca_gecer():
    from src.model import gunluk, temel

    rng = np.random.default_rng(9)
    n = 900
    tarih = pd.date_range("2004-01-02", periods=n, freq="7D")
    oran = pd.Series(np.exp(rng.normal(0, 0.35, n)).clip(0.5, 3.0), index=tarih)
    q = np.column_stack([np.zeros(n) + k for k in (-6, -4, -2, 0, 2, 4, 6)])
    y = rng.normal(0, 3.0, n) * oran.to_numpy()
    secim = np.asarray(tarih < pd.Timestamp("2018-01-01"))
    r = sinyal_katmani.zimni_uyarla(q, y, tarih, 30, oran, secim, ~secim)
    assert r["durum"] == "ok" and r["us"] > 0
    sabit = pd.Series(1.0, index=tarih)
    y2 = rng.normal(0, 3.0, n)
    r2 = sinyal_katmani.zimni_uyarla(q, y2, tarih, 30, sabit, secim, ~secim)
    assert r2["us"] == 0.0
    del gunluk, temel


def test_dusus_kalibrasyonu():
    from src.model import gunluk

    rng = np.random.default_rng(11)
    n = 400
    orta = rng.normal(0, 4, n)
    q = np.column_stack([orta + k for k in (-9, -6, -3, 0, 3, 6, 9)])
    y = orta + rng.normal(0, 2, n)
    w = {"fan_iklim": q, "y": y}
    k = gunluk.dusus_kalibrasyonu(w, "iklim", "1")
    assert k["esik"] == -5.0 and 0 <= k["taban_oran"] <= 1
    assert k["yuksek_tahmin_gercek"] >= k["dusuk_tahmin_gercek"]


def test_makro_zincir_bilesik_gelecegi_gormez(tmp_path):
    from src.analiz import makro_zincir as mz

    g = pd.period_range("1990-01", "2020-12", freq="M")
    rng = np.random.default_rng(2)
    petrol = pd.Series(np.r_[50 + np.cumsum(rng.normal(0, 0.3, 300)), np.full(len(g) - 300, 120.0)], index=g)
    enf = pd.Series(2 + np.cumsum(rng.normal(0, 0.05, len(g))), index=g)
    sabit = {"petrol": petrol, "enf": enf, "faiz_kisa": pd.Series(3.0, index=g), "y10": pd.Series(4.0, index=g), "vix": pd.Series(18.0, index=g), "dolar": pd.Series(100.0, index=g)}
    df = mz.bilesikler_gunluk(tmp_path, sabit)
    s = df["zincir_enf_baski"].dropna()
    sicrama = pd.Timestamp("2015-01-31")
    once = s[s.index < sicrama].iloc[-1]
    sonra = s[s.index > sicrama + pd.Timedelta(days=45)].iloc[0]
    assert sonra > once + 2
    kisa = {k: v[v.index <= pd.Period("2014-12", "M")] for k, v in sabit.items()}
    df2 = mz.bilesikler_gunluk(tmp_path, kisa)
    ortak = df2["zincir_enf_baski"].dropna().index
    assert np.allclose(df.loc[ortak, "zincir_enf_baski"], df2.loc[ortak, "zincir_enf_baski"])


def test_oncul_iliski_gecikmeyi_bulur():
    from src.analiz import makro_zincir as mz

    rng = np.random.default_rng(5)
    g = pd.period_range("1980-01", "2024-12", freq="M")
    x = pd.Series(np.cumsum(rng.normal(0, 1, len(g))) + 100, index=g)
    dx = mz.degisim(x, "petrol", 3)
    dxg = dx.reindex(g).fillna(0)
    y = pd.Series((dxg.shift(3).fillna(0) * 0.5 + rng.normal(0, 1.0, len(g))).cumsum().to_numpy() + 50, index=g)
    il = mz.oncul_iliski(x, y, "petrol", "enf")
    assert il["en_iyi"]["gecikme_ay"] in (3, 6) and il["en_iyi"]["korelasyon"] > 0.2


def test_ay_ici_oranlar_ve_strateji():
    from src.analiz import ay_ici

    g = pd.bdate_range("2000-01-03", "2009-12-31")
    fiyat = np.full(len(g), 100.0)
    ay = g.to_period("M")
    for i, p in enumerate(ay.unique()):
        m = np.flatnonzero(ay == p)
        if i % 2 == 1:
            fiyat[m[len(m) // 2]] = 94.0
    s = pd.Series(fiyat, index=g)
    d = ay_ici.aylik_pencereler(s, 1)
    o = ay_ici.oranlar(d, 1)
    assert abs(o["dusus_5"]["oran"] - 0.5) < 0.02 and o["dusus_10"]["kez"] == 0
    st = {r["esik"]: r for r in ay_ici.strateji(d)}
    assert st[5]["ortalama_iyilesme"] > 2.0 and st[10]["ortalama_iyilesme"] == 0.0


def test_strateji_gelecegi_gormez_ve_elde_tut_fiyat_oranidir():
    from src.analiz import strateji

    g = pd.bdate_range("1990-01-01", "2012-12-31")
    rng = np.random.default_rng(21)
    fiyat = pd.Series(100 * np.exp(np.cumsum(rng.normal(0.0003, 0.012, len(g)))), index=g)
    d = strateji.aylik_durum(fiyat)
    d = d[d["vol_yuzdelik"].notna() & d["gecmis_ay"].notna() & d["ort_var"]]
    poz = strateji.pozisyon_tablosu(d)
    getiri, _ = strateji.getiri_serisi(d, poz, None, maliyet=0.0)
    assert np.isclose((1 + getiri["elde_tut"]).prod(), d["fiyat"].iloc[-1] / d["fiyat"].iloc[0])
    kesik = fiyat[fiyat.index <= pd.Timestamp("2005-06-30")]
    dk = strateji.aylik_durum(kesik)
    dk = dk[dk["vol_yuzdelik"].notna() & dk["gecmis_ay"].notna() & dk["ort_var"]]
    pk = strateji.pozisyon_tablosu(dk)
    ortak = pk.index[:-1]
    assert (poz.loc[ortak] == pk.loc[ortak]).all().all()


def test_strateji_pozisyon_kurallari():
    from src.analiz import strateji

    assert strateji.pozisyon("dusus_sonrasi_cik", 0.5, -6.0, True) == 0.0
    assert strateji.pozisyon("dusus_sonrasi_al", 0.5, -6.0, True) == 1.0 and strateji.pozisyon("dusus_sonrasi_al", 0.5, 1.0, True) == 0.5
    assert strateji.pozisyon("kar_al", 0.5, 7.0, True) == 0.5 and strateji.pozisyon("karma_risk", 0.9, -6.0, True) == 0.0
    assert strateji.pozisyon("oynakta_yarisi", 0.9, 1.0, True) == 0.5 and strateji.pozisyon("trend", 0.1, 1.0, False) == 0.0


def test_mum_toplama_ve_yelpaze():
    from src.analiz import mum

    gunler = pd.bdate_range("2024-01-01", periods=60)
    d = pd.DataFrame({"o": np.arange(60) + 100.0, "h": np.arange(60) + 102.0, "l": np.arange(60) + 98.0, "c": np.arange(60) + 101.0}, index=gunler)
    ay = mum.topla(d, "ay")
    assert ay["o"].iloc[0] == 100.0 and ay["c"].iloc[0] == d.loc[:"2024-01-31", "c"].iloc[-1]
    assert ay["h"].iloc[0] == d.loc[:"2024-01-31", "h"].max() and ay["l"].iloc[0] == 98.0
    assert ay.index[0] == d.loc[:"2024-01-31"].index[-1]
    hafta = mum.topla(d, "hafta")
    assert (hafta["h"] >= hafta["l"]).all() and len(hafta) < len(d)
    tahmin = {"tahminler": {"x": {"son_tarih": "2024-03-01", "son_fiyat": 150.0, "ufuklar": {"3": {"hedef_tarih": "2024-06-01", "hedef_fiyat": {"0.05": 120, "0.25": 140, "0.5": 155, "0.75": 170, "0.95": 190}, "yukselis_olasiligi": 0.6}}}}}
    y = mum.yelpaze(tahmin, "x")
    assert y["son_fiyat"] == 150.0 and y["ufuklar"][0]["fiyat"]["0.95"] == 190
    assert mum.yelpaze(tahmin, "yok") is None


def test_beklenti_faiz_yolu_ve_ayar_yonu():
    from src.analiz import beklenti
    from src.model import haber_ayari

    k = {"fed": {"mevcut_aralik": [3.75, 4.0], "nokta_grafigi": {"tarih": "2026-09-16", "medyan": {"2026": 4.125, "2027": 4.125}},
                 "kurumlar": [{"kurum": "A", "tarih": "2026-09-14", "adim_2026_kalan": 1, "adim_2027": -2}, {"kurum": "B", "tarih": "2026-09-14", "adim_2026_kalan": 1, "adim_2027": -1},
                              {"kurum": "C", "tarih": "2026-09-14", "adim_2026_kalan": None, "adim_2027": None}]}}
    f = beklenti.fed_beklentisi(k, "2026-10-31")
    assert f["simdi"] == 3.875 and f["bizim"]["adim_2026"] == 1 and f["bizim"]["adim_2027"] == -1
    assert f["bizim"]["seviye_2026"] == 4.125 and f["bizim"]["seviye_2027"] == 3.875 and f["bizim"]["n_2027"] == 3
    assert beklenti.yol_adimi(f, 0) == 0 and beklenti.yol_adimi(f, 2) == 1
    assert beklenti.faiz_z(f, 3) < 0
    assert beklenti.likidite_z({"yillik_yuzde": 12.0, "uc_ay_yuzde": 3.0}) > 0 > beklenti.likidite_z({"yillik_yuzde": 1.0, "uc_ay_yuzde": 0.0})
    assert beklenti.likidite_z(None) is None
    q = np.array([-10.0, -6.0, -2.0, 3.0, 8.0, 12.0, 16.0])
    neg = haber_ayari.faiz_likidite({"z": {"faiz": {"3": -0.5}, "likidite": -0.2}}, q, "3")
    poz = haber_ayari.faiz_likidite({"z": {"faiz": {"3": 0.5}, "likidite": 0.2}}, q, "3")
    assert neg["etki"] < 0 < poz["etki"] and abs(neg["etki"]) <= 0.25 * haber_ayari.sigma(q) + 1e-6
    assert haber_ayari.faiz_likidite(None, q, "3") is None


def test_beklenti_hedef_ozeti_vekil_ve_yetersiz():
    from src.analiz import beklenti

    k = {"hedefler": [{"kurum": "A", "tarih": "2026-09-01", "varlik": "sp500", "hedef": 8000, "hedef_tarih": "2027-10-31", "baslik": "x"},
                      {"kurum": "B", "tarih": "2026-09-01", "varlik": "sp500", "hedef": 8800, "hedef_tarih": "2027-10-31", "baslik": "y"}]}
    o = beklenti.hedef_ozeti(k, "nasdaq100", {"sp500": 8000.0, "btc": 80000.0}, "2026-10-31")
    assert o["yeterli"] and o["vekil"] == "sp500" and o["medyan_uzaklik"] == 5.0 and len(o["hedefler"]) == 2
    assert not beklenti.hedef_ozeti(k, "btc", {"btc": 80000.0}, "2026-10-31")["yeterli"]
    assert not beklenti.hedef_ozeti({"hedefler": k["hedefler"][:1]}, "sp500", {"sp500": 8000.0}, "2026-10-31")["yeterli"]


def _dm_veri(n=900, seed=3):
    rng = np.random.default_rng(seed)
    tarih = pd.date_range("2008-01-04", periods=n, freq="W-FRI")
    vol = np.exp(rng.normal(-1.6, 0.4, n))
    y = rng.normal(0.5, 1, n) * vol * 30
    q = np.tile(np.array([-8.0, -6.0, -3.0, 0.5, 4.0, 7.0, 9.0]), (n, 1))
    X = pd.DataFrame({"oyn3": vol, "zirve_uzaklik": rng.normal(-0.05, 0.03, n), "r1": rng.normal(0, 0.04, n), "vix": np.exp(rng.normal(3, 0.2, n))}, index=tarih)
    return {"tarih": tarih, "y": y, "fan_iklim": q}, X


def test_dusus_modeli_oynaklik_bilgisini_kullanir_ve_gelecegi_gormez():
    from src.model import dusus_modeli as dm

    w, X = _dm_veri()
    r = dm.degerlendir(w, X, "iklim", -5.0, 30)
    assert r["durum"] == "ok" and r["iyilesme"] > 0.05 and r["beceri_yeni"] > 0
    w2 = {k: (v.copy() if hasattr(v, "copy") else v) for k, v in w.items()}
    w2["y"][-20:] = -50.0
    tarih = pd.DatetimeIndex(w["tarih"])
    o1 = (w["y"] <= -5).astype(float)
    o2 = (w2["y"] <= -5).astype(float)
    x, _ = dm.matris(dm.fan_olasiligi(w["fan_iklim"], -5.0), dm.ek_ozellikler(X, tarih))
    bas = tarih[-1] - pd.DateOffset(years=dm.TEST_YIL)
    p1, _ = dm.yuru(tarih, x, o1, 30, bas)
    p2, _ = dm.yuru(tarih, x, o2, 30, bas)
    sinir = len(tarih) - 20 - 5
    assert np.allclose(np.nan_to_num(p1[:sinir]), np.nan_to_num(p2[:sinir]))
    cm = dm.canli_model(w, X, "iklim", -5.0, 30, tarih[-1])
    assert cm is not None and 0 < dm.canli_olasilik(cm, 0.1) < 1


def test_ortam_riski_bayrak_ve_sizinti():
    from src.analiz import ortam_riski as o

    gunler = pd.bdate_range("1980-01-01", periods=252 * 40)
    rng = np.random.default_rng(5)
    s = pd.Series(100 * np.exp(np.cumsum(rng.normal(0.0003, 0.01, len(gunler)))), index=gunler)
    d = o.ozellik_tablosu(s, None, None, None, None)
    hedef = o.hedef_tablosu(s, d)
    assert hedef["12"].notna().sum() > 100 and (hedef["12"].dropna() > -100).all()
    b = o.bayrak_tablosu(d)
    assert set(b.columns) <= set(o.BAYRAKLAR) and b.dtypes.eq(bool).all()
    tarih = d.index
    y = (hedef["12"] <= -10).astype(float).where(hedef["12"].notna(), np.nan).to_numpy()
    x = d[["getiri_2y", "ma200", "vol_yuzdelik", "boga_yasi"]].to_numpy(dtype=float)
    bayrak = b.sum(axis=1).to_numpy(dtype=float)
    bas = tarih[-1] - pd.DateOffset(years=5)
    p1, pb1, pt1 = o.yurut(tarih, x, bayrak, y, 252, bas)
    s2 = s.copy()
    s2.iloc[-100:] = s2.iloc[-100:] * 0.5
    d2 = o.ozellik_tablosu(s2, None, None, None, None)
    h2 = o.hedef_tablosu(s2, d2)
    y2 = (h2["12"] <= -10).astype(float).where(h2["12"].notna(), np.nan).to_numpy()
    _, pb2, pt2 = o.yurut(tarih, x, bayrak, y2, 252, bas)
    sinir = len(tarih) - 24
    assert np.allclose(np.nan_to_num(pb1[:sinir]), np.nan_to_num(pb2[:sinir])) and np.allclose(np.nan_to_num(pt1[:sinir]), np.nan_to_num(pt2[:sinir]))
    m = ~np.isnan(pb1)
    assert m.sum() > 40 and np.all((pb1[m] > 0) & (pb1[m] < 1))
    assert o.grup(7) == 4 and o.grup(0) == 0


def test_geri_bakis_fiyat_ozeti_ve_dersler(tmp_path):
    from src.analiz import geri_bakis as gb

    gunler = pd.bdate_range("2025-01-01", periods=400)
    rng = np.random.default_rng(9)
    s = pd.Series(100 * np.exp(np.cumsum(rng.normal(0.0005, 0.01, len(gunler)))), index=gunler)
    s.iloc[-10:] = s.iloc[-10:] * np.linspace(1, 0.85, 10)
    f = gb.fiyat_ozeti(s, s.index[-1] - pd.Timedelta(days=30))
    assert f["getiri"] < 0 and len(f["kotu_gunler"]) == gb.KOTU_GUN and f["zirveden"] <= -10
    karne = {"1": {"n": 2, "yon_dogru": 1, "aralikta": 2}}
    ortam = {"bayraklar": {"ma200": False, "cape_yuzdelik": True}, "ma200": 5.0}
    d = gb.dersler("nasdaq100", f, karne, ortam, [{"ton": -0.2}])
    assert "aralik_dogru_yon_yanlis" in d and "sakin_ortamda_dusus" in d and "haber_tonu_olumsuz" in d
    p = pd.DataFrame({"tarih": ["2026-10-14", "2026-10-14"], "baslik": ["kotu haber", "iyi haber"], "net": [-1.0, 0.5], "konular": ["cip_ai", "altin"], "yayinci": ["a", "b"], "baglanti": ["", ""]})
    p["_t"] = pd.to_datetime(p["tarih"])
    h = gb.gunun_haberleri(p, pd.Timestamp("2026-10-14"), ("cip_ai",))
    assert len(h) == 1 and h[0]["baslik"] == "kotu haber"


def test_piyasa_yapisi_m7_ve_cftc(tmp_path):
    from src import veri_cek
    from src.analiz import piyasa_yapisi as py

    veri = tmp_path / "ham"
    veri.mkdir()
    gunler = pd.bdate_range("2004-01-01", periods=252 * 22)
    rng = np.random.default_rng(2)
    n = pd.Series(1000 * np.exp(np.cumsum(rng.normal(0.0004, 0.012, len(gunler)))), index=gunler)
    s = pd.Series(1000 * np.exp(np.cumsum(rng.normal(0.0003, 0.009, len(gunler)))), index=gunler)
    for ad, x in (("yf_nasdaq100.csv", n), ("yf_sp500_gunluk.csv", s)):
        pd.DataFrame({"tarih": x.index.strftime("%Y-%m-%d"), "kapanis": x.to_numpy()}).to_csv(veri / ad, index=False)
    yil = pd.DataFrame([{"yil": y, "hisse": h, "getiri": float(rng.normal(20, 30))} for y in range(2005, 2026) for h in py.M7])
    yil.to_csv(veri / "m7_yillik.csv", index=False)
    r = py.calistir(veri, tmp_path / "kut")
    assert r["ayrisma"]["kosullar"]["geride"]["n"] >= 0 and r["m7"]["tum"]["n"] > 10 and r["pozisyon"]["durum"] == "veri_yok"
    assert all(0 <= v <= 1 for v in r["ayrisma"]["kosullar"]["onde"]["guven_dusus10"])
    satirlar = []
    for i, t in enumerate(pd.date_range("2024-01-02", periods=80, freq="W-TUE")):
        satirlar.append({"tarih": t.strftime("%Y-%m-%d"), "piyasa": "nasdaq100", "acik_pozisyon": 300000, "dealer_uzun": 1, "dealer_kisa": 1, "varlik_yoneticisi_uzun": 1, "varlik_yoneticisi_kisa": 1, "kaldiracli_uzun": 60000 - (i > 60) * 20000, "kaldiracli_kisa": 90000 - (i > 60) * 20000, "kaldiracli_spread": 1})
    pd.DataFrame(satirlar).to_csv(veri / "cftc_tff.csv", index=False)
    p = py.pozisyon_kesintisi(veri)
    assert p["durum"] == "ok" and p["piyasalar"]["nasdaq100"]["kesinti_52h"] < -20
    m = '"NASDAQ-100 Consolidated - CME",261103,2026-11-03,20974+,CME ,00,209 ,  307936,   40121,  120000,  5000,  80000,  30000, 2000, 60000, 90000, 7000, 1,2,3\n'
    assert veri_cek.cftc_satirlari(m)[0]["kaldiracli_kisa"] == 90000
