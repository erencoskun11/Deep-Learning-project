from pathlib import Path

import numpy as np
import pandas as pd

from src.model import temel

SURUM = "sinyal-1"
RIDGE = 20.0
MIN_EGITIM = 52
MIN_SECIM = 100
MIN_IYILESME = 0.01
MIN_YARI_IYILESME = 0.005
MIN_BAGIMSIZ = 20
TEK_TAVAN = 0.5
TOPLAM_TAVAN = 0.5
Z_MIN_GUN = 365
ANALOG_GECIKME_AY = 2
ANALOG_MIN = 3
ANALOG_VARLIK = {"nasdaq100": ("ndx", "sp"), "sp500": ("sp",), "altin": ("altin",), "btc": ("btc",)}
TON_SINYALLERI = ("haber_ton7", "haber_ton30", "haber_ton30_olumlu", "haber_ton30_olumsuz", "fed_ton30", "likidite_ton30", "petrol_ton30")
LIKIDITE_SINYALLERI = ("likidite_endeksi", "likidite_endeksi_13h", "likidite_net13h", "likidite_kuresel_mb13h", "likidite_m2_yillik", "likidite_euro_m2_yillik", "likidite_kuresel_6a", "likidite_stable90")
ENDEKS_BILESENLERI = ("likidite_net13h", "likidite_kuresel_mb13h", "likidite_m2_yillik", "likidite_euro_m2_yillik", "likidite_kuresel_6a")
ENDEKS_GECIKME_GUN = 91
KREDI_SINYALLERI = ("kredi_63g",)
ZINCIR_SINYALLERI = ("zincir_enf_baski", "zincir_sikilasma", "zincir_stres")
AILE = {**{s: "haber" for s in TON_SINYALLERI}, **{s: "likidite" for s in LIKIDITE_SINYALLERI}, **{s: "kredi" for s in KREDI_SINYALLERI}, **{s: "zincir" for s in ZINCIR_SINYALLERI}, "benzer": "benzer", "haber_iklimi": "haber"}
ZIMNI_DOSYALAR = {"nasdaq100": ("yf_vxn.csv", "kapanis", "VXN"), "sp500": ("yf_vix.csv", "kapanis", "VIX"), "altin": ("yf_gvz.csv", "kapanis", "GVZ"), "btc": ("deribit_dvol.csv", "deger", "Deribit DVOL")}
ZIMNI_USLER = (0.0, 0.5, 1.0)
ZIMNI_SINIR = (0.6, 2.5)
ZIMNI_MIN_SATIR = 150
ZIMNI_MIN_IYILESME = 0.005
IKLIM_GECIKME_AY = 1


def sigma(q):
    return np.maximum((q[:, -1] - q[:, 0]) / 3.29, 1e-6)


def genis_z(s):
    g = s.resample("D").last().ffill()
    ort = g.expanding(Z_MIN_GUN).mean().shift(1)
    sd = g.expanding(Z_MIN_GUN).std().shift(1)
    return (g - ort) / sd


def analog_tablosu(veri, kutuphane, varlik):
    yol = Path(kutuphane) / "ozellikler" / "analog_ozellikleri_aylik.csv"
    if not yol.exists():
        return None
    from src.analiz import donem_benzerligi

    a = pd.read_csv(yol, usecols=["ay", "analog_aylari"]).dropna()
    a.index = pd.PeriodIndex(a["ay"], freq="M")
    h = donem_benzerligi.veri_oku(Path(veri))
    sutun = next((c for c in ANALOG_VARLIK[varlik] if c in h and h[c].notna().sum() > 24), None)
    if sutun is None:
        return None
    fiyat = h[sutun]
    sonuc = {}
    for u in (1, 3, 6, 12):
        ileri = 100 * (fiyat.shift(-u) / fiyat - 1)
        degerler = {}
        for ay, aylar in a["analog_aylari"].items():
            ler = [pd.Period(x, "M") for x in str(aylar).split(";") if x]
            v = [ileri.get(m) for m in ler if m in ileri.index and pd.notna(ileri.get(m)) and m + u <= ay]
            degerler[ay] = float(np.mean(v)) if len(v) >= ANALOG_MIN else np.nan
        sonuc[str(u)] = pd.Series(degerler)
    return sonuc


def analog_degeri(tablo, u, tarihler, gecikme=ANALOG_GECIKME_AY):
    if tablo is None or str(u) not in tablo:
        return np.full(len(tarihler), np.nan)
    s = tablo[str(u)].dropna()
    if s.empty:
        return np.full(len(tarihler), np.nan)
    hedef = pd.PeriodIndex(pd.DatetimeIndex(tarihler), freq="M") - gecikme
    idx = np.searchsorted(s.index.asi8, hedef.asi8, side="right") - 1
    v = np.where(idx >= 0, s.to_numpy()[np.clip(idx, 0, None)], np.nan)
    return v


def gunluk_sinyaller(veri, kutuphane, haber_dizini, varlik, bitis):
    from src.haber import ton_gecmisi
    from src.veri import likidite

    parcalar = []
    try:
        ton = ton_gecmisi.varlik_sinyalleri(ton_gecmisi.ozellikler(ton_gecmisi.gunluk_tablo(haber_dizini)), varlik)
        if not ton.empty:
            parcalar.append(ton)
    except Exception:
        pass
    try:
        gun = pd.date_range("1990-01-01", bitis, freq="D")
        lik = likidite.sinyaller(veri, gun).dropna(how="all", axis=1)
        if not lik.empty:
            z = pd.DataFrame({c: genis_z(lik[c].dropna()) for c in lik.columns if lik[c].notna().sum() > Z_MIN_GUN})
            bilesen = [c for c in ENDEKS_BILESENLERI if c in z] + (["likidite_stable90"] if varlik == "btc" and "likidite_stable90" in z else [])
            if bilesen:
                endeks = z[bilesen].mean(axis=1, skipna=True)
                z["likidite_endeksi"] = endeks
                kayik = endeks.copy()
                kayik.index = kayik.index + pd.Timedelta(days=ENDEKS_GECIKME_GUN)
                z["likidite_endeksi_13h"] = kayik.reindex(z.index)
            parcalar.append(z)
    except Exception:
        pass
    try:
        yol = Path(kutuphane) / "ozellikler" / "zincir_gunluk.csv"
        if yol.exists():
            zdf = pd.read_csv(yol, index_col="tarih")
            zdf.index = pd.to_datetime(zdf.index)
            parcalar.append(zdf)
    except Exception:
        pass
    try:
        hyg, lqd = fiyat_oku(veri, "yf_hyg.csv", "kapanis"), fiyat_oku(veri, "yf_lqd.csv", "kapanis")
        if hyg is not None and lqd is not None:
            oran = (np.log(hyg) - np.log(lqd.reindex(hyg.index).ffill())).dropna()
            degisim = (oran - oran.shift(63)).dropna()
            if len(degisim) > Z_MIN_GUN:
                parcalar.append(pd.DataFrame({"kredi_63g": genis_z(degisim)}))
    except Exception:
        pass
    if not parcalar:
        return pd.DataFrame()
    df = pd.concat(parcalar, axis=1).sort_index()
    return df[~df.index.duplicated(keep="last")]


def fiyat_oku(veri, dosya, kolon):
    yol = Path(veri) / dosya
    if not yol.exists():
        return None
    df = pd.read_csv(yol, usecols=["tarih", kolon])
    s = pd.Series(pd.to_numeric(df[kolon], errors="coerce").to_numpy(), index=pd.to_datetime(df["tarih"], errors="coerce")).dropna()
    s = s[(s > 0) & s.index.notna()]
    return s[~s.index.duplicated(keep="last")].sort_index()


def zimni_orani(veri, varlik):
    dosya, kolon, kaynak = ZIMNI_DOSYALAR[varlik]
    z = fiyat_oku(veri, dosya, kolon)
    if z is None or len(z) < 252 + ZIMNI_MIN_SATIR:
        return None, kaynak
    tipik = z.expanding(252).median().shift(1)
    return (z / tipik).dropna(), kaynak


def zimni_degeri(oran, tarihler):
    if oran is None:
        return np.full(len(tarihler), np.nan)
    idx = np.searchsorted(oran.index.asi8, pd.DatetimeIndex(tarihler).asi8, side="right") - 1
    v = np.where(idx >= 0, oran.to_numpy()[np.clip(idx, 0, None)], np.nan)
    yas = (pd.DatetimeIndex(tarihler).asi8 - oran.index.asi8[np.clip(idx, 0, None)]) / 8.64e13
    return np.where(yas <= 10, v, np.nan)


def zimni_uyarla(q, y, tarih, gun, oran, secim, kilitli):
    v = zimni_degeri(oran, tarih)
    kapsanan = np.isfinite(v)
    if kapsanan.sum() < ZIMNI_MIN_SATIR:
        return {"durum": "veri_az", "n": int(kapsanan.sum())}
    q2, y2, v2 = q[kapsanan], y[kapsanan], v[kapsanan]
    sec, kil = secim[kapsanan], kilitli[kapsanan]
    idx = np.flatnonzero(sec)
    sonuc = {}
    for us in ZIMNI_USLER:
        carpan = np.clip(v2 ** us, *ZIMNI_SINIR)
        q3 = olcekle(q2, carpan)
        kayit = {"pinball_secim": temel.pinball(q3[sec], y2[sec]) if sec.sum() >= 20 else None,
                 "pinball_kilitli": temel.pinball(q3[kil], y2[kil]) if kil.sum() >= 20 else None,
                 "kapsama90_secim": temel.kapsama(q3[sec], y2[sec], 0.05, 0.95) if sec.sum() >= 20 else None,
                 "kapsama90_kilitli": temel.kapsama(q3[kil], y2[kil], 0.05, 0.95) if kil.sum() >= 20 else None, "yarilar": []}
        if len(idx) >= 40:
            orta = len(idx) // 2
            for parca in (idx[:orta], idx[orta:]):
                kayit["yarilar"].append(temel.pinball(q3[parca], y2[parca]))
        sonuc[us] = kayit
    taban = sonuc[0.0]
    en_iyi, kazanc = 0.0, 0.0
    for us, kayit in sonuc.items():
        if us == 0.0 or kayit["pinball_secim"] is None or taban["pinball_secim"] is None:
            continue
        i = 1 - kayit["pinball_secim"] / taban["pinball_secim"]
        yari_ok = len(kayit["yarilar"]) == 2 and all(a <= b for a, b in zip(kayit["yarilar"], taban["yarilar"]))
        if i > max(kazanc, ZIMNI_MIN_IYILESME) and yari_ok:
            en_iyi, kazanc = us, i
    secili = sonuc[en_iyi]
    return {"durum": "ok", "us": en_iyi, "n": int(kapsanan.sum()), "iyilesme_secim": round(kazanc, 4),
            "iyilesme_kilitli": round(1 - secili["pinball_kilitli"] / taban["pinball_kilitli"], 4) if secili["pinball_kilitli"] and taban["pinball_kilitli"] else None,
            "kapsama90_once": None if taban["kapsama90_secim"] is None else round(taban["kapsama90_secim"], 3),
            "kapsama90_sonra": None if secili["kapsama90_secim"] is None else round(secili["kapsama90_secim"], 3),
            "kapsama90_kilitli_once": None if taban["kapsama90_kilitli"] is None else round(taban["kapsama90_kilitli"], 3),
            "kapsama90_kilitli_sonra": None if secili["kapsama90_kilitli"] is None else round(secili["kapsama90_kilitli"], 3)}


def degerde(df, kol, tarihler):
    if df is None or df.empty or kol not in df:
        return np.full(len(tarihler), np.nan)
    s = df[kol].dropna()
    if s.empty:
        return np.full(len(tarihler), np.nan)
    idx = np.searchsorted(s.index.asi8, pd.DatetimeIndex(tarihler).asi8, side="right") - 1
    v = np.where(idx >= 0, s.to_numpy()[np.clip(idx, 0, None)], np.nan)
    yas = (pd.DatetimeIndex(tarihler).asi8 - s.index.asi8[np.clip(idx, 0, None)]) / 8.64e13
    return np.where(yas <= 45, v, np.nan)


def ileri_kaydir(X, e, tarih, gun):
    n, k = X.shape
    musait = tarih + pd.Timedelta(days=gun)
    kaydir = np.zeros(n)
    beta_son = np.zeros(k)
    A = np.zeros((k, k))
    b = np.zeros(k)
    j = 0
    sayac = 0
    for i in range(n):
        while j < n and musait[j] <= tarih[i]:
            A += np.outer(X[j], X[j])
            b += X[j] * e[j]
            sayac += 1
            j += 1
        if sayac >= MIN_EGITIM:
            beta = np.linalg.solve(A + RIDGE * np.eye(k), b)
            kaydir[i] = float(np.clip(X[i] @ beta, -TEK_TAVAN if k == 1 else -TOPLAM_TAVAN, TEK_TAVAN if k == 1 else TOPLAM_TAVAN))
    beta_son = np.linalg.solve(A + RIDGE * np.eye(k), b) if sayac else beta_son
    return kaydir, beta_son, sayac


def pinball_kayma(q, y, kayma, sd):
    return temel.pinball(q + (kayma * sd)[:, None], y)


def degerlendir(q, y, tarih, X, gun, secim, kilitli):
    gecerli = ~np.isnan(X).any(axis=1)
    if gecerli.sum() < MIN_EGITIM + 20:
        return None
    q, y, tarih, X = q[gecerli], y[gecerli], tarih[gecerli], X[gecerli]
    secim, kilitli = secim[gecerli], kilitli[gecerli]
    sd = sigma(q)
    e = (y - q[:, temel.KANTILLER.index(0.5)]) / sd
    kayma, beta, n_egitim = ileri_kaydir(X, e, tarih, gun)
    uygulanan = kayma != 0
    def iyilesme(m):
        m = m & uygulanan
        if m.sum() < 20:
            return None, int(m.sum())
        p0 = temel.pinball(q[m], y[m])
        p1 = pinball_kayma(q[m], y[m], kayma[m], sd[m])
        return round(float(1 - p1 / p0), 4), int(m.sum())
    sec_idx = np.flatnonzero(secim & uygulanan)
    yarilar = [None, None]
    if len(sec_idx) >= 40:
        orta = sec_idx[len(sec_idx) // 2]
        ilk = np.zeros(len(y), dtype=bool)
        ilk[sec_idx[sec_idx < orta]] = True
        ikinci = np.zeros(len(y), dtype=bool)
        ikinci[sec_idx[sec_idx >= orta]] = True
        yarilar = [iyilesme(ilk)[0], iyilesme(ikinci)[0]]
    i_sec, n_sec = iyilesme(secim)
    i_kil, n_kil = iyilesme(kilitli)
    yari_beta = []
    if len(sec_idx) >= 40:
        for parca in (sec_idx[: len(sec_idx) // 2], sec_idx[len(sec_idx) // 2:]):
            Xp, ep = X[parca], e[parca]
            yari_beta.append(np.linalg.solve(Xp.T @ Xp + RIDGE * np.eye(X.shape[1]), Xp.T @ ep))
    isaret_ayni = len(yari_beta) == 2 and bool(np.all(np.sign(yari_beta[0]) == np.sign(yari_beta[1])))
    n_bagimsiz = int(n_sec / max(1.0, gun / 7.0))
    gecti = bool(i_sec is not None and n_sec >= MIN_SECIM and n_bagimsiz >= MIN_BAGIMSIZ and i_sec >= MIN_IYILESME
                 and all(x is not None and x >= MIN_YARI_IYILESME for x in yarilar) and isaret_ayni)
    return {"iyilesme_secim": i_sec, "n_secim": n_sec, "n_bagimsiz": n_bagimsiz, "iyilesme_yarilar": yarilar, "iyilesme_kilitli": i_kil, "n_kilitli": n_kil, "beta": [round(float(x), 4) for x in beta],
            "isaret_ayni": isaret_ayni, "n_egitim": n_egitim, "gecti": gecti}


def uygula(veri, kutuphane, haber_dizini, tahminler, karsilastirma, kilitli_baslangic, bant_dagilimi):
    ozet = {"surum": SURUM, "varliklar": {}}
    for a, v in tahminler.items():
        if a not in ANALOG_VARLIK:
            continue
        son_tarih = pd.Timestamp(v["son_tarih"])
        try:
            zimni, zimni_kaynak = zimni_orani(veri, a)
        except Exception:
            zimni, zimni_kaynak = None, None
        try:
            sin = gunluk_sinyaller(veri, kutuphane, haber_dizini, a, son_tarih)
        except Exception:
            sin = pd.DataFrame()
        try:
            analog = analog_tablosu(veri, kutuphane, a)
        except Exception:
            analog = None
        try:
            from src.haber import haber_iklimi

            iklim = haber_iklimi.sinyal_tablosu(veri, haber_dizini, a)
        except Exception:
            iklim = None
        ozet["varliklar"][a] = {}
        for u, t in v["ufuklar"].items():
            k = karsilastirma.get((a, u))
            q_simdi = np.array([t["kantiller"][str(x)] for x in temel.KANTILLER])
            t["saf_model"] = {"kantiller": dict(t["kantiller"]), "ortanca": float(q_simdi[temel.KANTILLER.index(0.5)]), "yukselis_olasiligi": t["yukselis_olasiligi"]}
            if k is None:
                continue
            tarih = pd.DatetimeIndex(k["tarih"])
            q, y = np.asarray(k["q_sampiyon"], dtype=float), np.asarray(k["y"], dtype=float)
            gun = int(t["gun"])
            secim = np.asarray(tarih < kilitli_baslangic - pd.Timedelta(days=gun))
            kilitli = np.asarray(tarih >= kilitli_baslangic)
            sd = sigma(q)
            orta = q[:, temel.KANTILLER.index(0.5)]
            kolonlar = {}
            av = analog_degeri(analog, u, tarih)
            if np.isfinite(av).sum() > MIN_EGITIM:
                kolonlar["benzer"] = (av - orta) / sd
            iv = analog_degeri(iklim, u, tarih, IKLIM_GECIKME_AY)
            if np.isfinite(iv).sum() > MIN_EGITIM:
                kolonlar["haber_iklimi"] = (iv - orta) / sd
            for c in TON_SINYALLERI + LIKIDITE_SINYALLERI + KREDI_SINYALLERI + ZINCIR_SINYALLERI:
                d = degerde(sin, c, tarih)
                if np.isfinite(d).sum() > MIN_EGITIM:
                    kolonlar[c] = d
            sonuc = {}
            for c, x in kolonlar.items():
                r = degerlendir(q, y, tarih, x[:, None], gun, secim, kilitli)
                if r:
                    r["aile"] = AILE[c]
                    sonuc[c] = r
            gecenler = sorted([c for c, r in sonuc.items() if r["gecti"]], key=lambda c: -sonuc[c]["iyilesme_secim"])[:4]
            secilen, ortak = [], None
            if len(gecenler) > 1:
                X = np.column_stack([kolonlar[c] for c in gecenler])
                ortak = degerlendir(q, y, tarih, X, gun, secim, kilitli)
                if ortak and ortak["gecti"] and ortak["iyilesme_secim"] >= 0.8 * sonuc[gecenler[0]]["iyilesme_secim"]:
                    secilen = gecenler
                else:
                    secilen = gecenler[:1]
            elif gecenler:
                secilen = gecenler
            x_simdi = {}
            for c in kolonlar:
                if c in ("benzer", "haber_iklimi"):
                    av_s = analog_degeri(analog, u, [son_tarih])[0] if c == "benzer" else analog_degeri(iklim, u, [son_tarih], IKLIM_GECIKME_AY)[0]
                    x_simdi[c] = float((av_s - q_simdi[temel.KANTILLER.index(0.5)]) / sigma(q_simdi[None, :])[0]) if np.isfinite(av_s) else np.nan
                else:
                    x_simdi[c] = float(degerde(sin, c, [son_tarih])[0])
            for c, r in sonuc.items():
                r["simdi"] = None if not np.isfinite(x_simdi.get(c, np.nan)) else round(x_simdi[c], 3)
            etki = 0.0
            if secilen:
                beta = np.array((ortak["beta"] if len(secilen) > 1 else sonuc[secilen[0]]["beta"]))
                xs = np.array([x_simdi.get(c, np.nan) for c in secilen])
                if np.isfinite(xs).all():
                    sd_simdi = sigma(q_simdi[None, :])[0]
                    tavan = TOPLAM_TAVAN if len(secilen) > 1 else TEK_TAVAN
                    katki = xs * beta
                    etki = float(np.clip(katki.sum(), -tavan, tavan)) * sd_simdi
                    olcek = etki / (katki.sum() * sd_simdi) if katki.sum() != 0 else 0.0
                    for c, kk in zip(secilen, katki):
                        sonuc[c]["etki"] = round(float(kk * sd_simdi * olcek), 2)
            try:
                ar = aralik_uyarla(q, y, tarih, gun, secim, kilitli)
                carpan, son_disari = aralik_simdi(q, y, tarih, gun, ar["lambda"], son_tarih)
                ar.update(carpan=round(carpan, 3), son_disari=None if son_disari is None else round(son_disari, 3))
            except Exception:
                ar, carpan = None, 1.0
            t["aralik_ayari"] = ar
            zimni_carpan = 1.0
            try:
                zm = zimni_uyarla(q, y, tarih, gun, zimni, secim, kilitli) if zimni is not None else {"durum": "veri_yok"}
                zm["kaynak"] = zimni_kaynak
                if zm.get("durum") == "ok" and zm["us"] > 0:
                    o_s = zimni_degeri(zimni, [son_tarih])[0]
                    if np.isfinite(o_s):
                        zimni_carpan = float(np.clip(o_s ** zm["us"], *ZIMNI_SINIR))
                        zm["oran_simdi"] = round(float(o_s), 3)
                zm["carpan"] = round(zimni_carpan, 3)
            except Exception as e:
                zm = {"durum": "hata", "hata": str(e)[:120]}
            t["zimni_ayari"] = zm
            t["sinyaller"] = {"secilen": secilen, "ortak": ortak, "toplam": round(etki, 2), "sinyaller": sonuc}
            carpan_toplam = carpan * zimni_carpan
            if abs(etki) > 1e-9 or abs(carpan_toplam - 1.0) > 1e-9:
                yeni = olcekle((q_simdi + etki)[None, :], np.array([carpan_toplam]))[0]
                dp = (1 - temel.cdf(yeni, 0.0)) - (1 - temel.cdf(q_simdi, 0.0))
                t["yukselis_olasiligi"] = round(float(np.clip(t["yukselis_olasiligi"] + dp, 0.01, 0.99)), 3)
                fiyat = float(v["son_fiyat"])
                t["kantiller"] = {str(x): round(float(z), 2) for x, z in zip(temel.KANTILLER, yeni)}
                t["bantlar"] = temel.bant_olasiliklari(yeni)
                t["dagilim"] = bant_dagilimi(yeni, u)
                t["hedef_fiyat"] = {str(x): round(fiyat * (1 + z / 100), 2) for x, z in zip(temel.KANTILLER, yeni)}
            ozet["varliklar"][a][u] = {"secilen": secilen, "toplam": round(etki, 2), "denenen": len(sonuc)}
    return ozet


ARALIK_PENCERE = 26
ARALIK_HEDEF = 0.10
ARALIK_LAMBDALAR = (0.0, 2.0, 4.0, 6.0)
ARALIK_SINIR = (0.8, 1.8)
ARALIK_MIN_IYILESME = 0.005


def aralik_carpani(q, y, tarih, gun, lam):
    n = len(y)
    disari = (y < q[:, 0]) | (y > q[:, -1])
    musait = tarih + pd.Timedelta(days=gun)
    carpan = np.ones(n)
    for i in range(n):
        bilinen = np.flatnonzero(musait[:i] <= tarih[i])
        if len(bilinen) >= ARALIK_PENCERE:
            m = disari[bilinen[-ARALIK_PENCERE:]].mean()
            carpan[i] = float(np.clip(1 + lam * (m - ARALIK_HEDEF), *ARALIK_SINIR))
    return carpan


def olcekle(q, carpan):
    orta = q[:, [temel.KANTILLER.index(0.5)]]
    return orta + (q - orta) * carpan[:, None]


def aralik_uyarla(q, y, tarih, gun, secim, kilitli):
    tarih = pd.DatetimeIndex(tarih)
    sonuc = {}
    for lam in ARALIK_LAMBDALAR:
        c = aralik_carpani(q, y, tarih, gun, lam)
        q2 = olcekle(q, c)
        satir = {}
        for ad, m in (("secim", secim), ("kilitli", kilitli)):
            if m.sum() < 20:
                satir[ad] = None
                continue
            satir[ad] = {"pinball": temel.pinball(q2[m], y[m]), "kapsama90": temel.kapsama(q2[m], y[m], 0.05, 0.95), "kapsama50": temel.kapsama(q2[m], y[m], 0.25, 0.75)}
        idx = np.flatnonzero(secim)
        yarilar = []
        if len(idx) >= 40:
            orta = len(idx) // 2
            for parca in (idx[:orta], idx[orta:]):
                mm = np.zeros(len(y), dtype=bool)
                mm[parca] = True
                yarilar.append(temel.pinball(q2[mm], y[mm]))
        satir["yarilar"] = yarilar
        sonuc[lam] = satir
    taban = sonuc[0.0]
    en_iyi, iyilesme = 0.0, 0.0
    for lam, r in sonuc.items():
        if lam == 0.0 or not r["secim"] or not taban["secim"]:
            continue
        i = 1 - r["secim"]["pinball"] / taban["secim"]["pinball"]
        yari_ok = len(r["yarilar"]) == 2 and all(a <= b for a, b in zip(r["yarilar"], taban["yarilar"]))
        if i > max(iyilesme, ARALIK_MIN_IYILESME) and yari_ok:
            en_iyi, iyilesme = lam, i
    def yuvarla(r):
        return None if r is None else {k: round(float(v), 4) for k, v in r.items()}
    return {"lambda": en_iyi, "iyilesme_secim": round(iyilesme, 4), "taban": {k: yuvarla(taban[k]) for k in ("secim", "kilitli")}, "secilen": {k: yuvarla(sonuc[en_iyi][k]) for k in ("secim", "kilitli")},
            "kilitli_iyilesme": round(1 - sonuc[en_iyi]["kilitli"]["pinball"] / taban["kilitli"]["pinball"], 4) if sonuc[en_iyi]["kilitli"] and taban["kilitli"] else None}


def aralik_simdi(q, y, tarih, gun, lam, bugun):
    if lam == 0.0:
        return 1.0, None
    tarih = pd.DatetimeIndex(tarih)
    disari = (y < q[:, 0]) | (y > q[:, -1])
    bilinen = np.flatnonzero(tarih + pd.Timedelta(days=gun) <= bugun)
    if len(bilinen) < ARALIK_PENCERE:
        return 1.0, None
    m = float(disari[bilinen[-ARALIK_PENCERE:]].mean())
    return float(np.clip(1 + lam * (m - ARALIK_HEDEF), *ARALIK_SINIR)), m
