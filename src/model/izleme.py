import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

KAYNAK_SAF = "saf_model"


def gun_metni(x):
    m = str(x)[:10]
    return m + "-01" if len(m) == 7 else m
KAYNAK_SISTEM = "sistem"
TABLOLAR = """CREATE TABLE IF NOT EXISTS tahmin_defteri (
    id BIGSERIAL PRIMARY KEY,
    tahmin_tarihi DATE NOT NULL,
    varlik TEXT NOT NULL,
    ufuk_gun INTEGER NOT NULL,
    hedef_tarih DATE NOT NULL,
    model_surumu TEXT NOT NULL,
    kaynak TEXT NOT NULL DEFAULT 'sistem',
    yukselis_olasiligi DOUBLE PRECISION,
    yatay_olasiligi DOUBLE PRECISION,
    dusus_olasiligi DOUBLE PRECISION,
    p05 DOUBLE PRECISION, p10 DOUBLE PRECISION, p25 DOUBLE PRECISION, p50 DOUBLE PRECISION,
    p75 DOUBLE PRECISION, p90 DOUBLE PRECISION, p95 DOUBLE PRECISION,
    beklenen_oynaklik DOUBLE PRECISION,
    ozellikler JSONB,
    shap JSONB,
    olusturma TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (tahmin_tarihi, varlik, ufuk_gun, model_surumu, kaynak)
);

CREATE TABLE IF NOT EXISTS tahmin_sonucu (
    tahmin_id BIGINT PRIMARY KEY REFERENCES tahmin_defteri(id),
    gerceklesen_getiri DOUBLE PRECISION NOT NULL,
    gerceklesen_yon TEXT NOT NULL,
    dogru_mu BOOLEAN NOT NULL,
    bant80_icinde BOOLEAN,
    hata_sinifi TEXT,
    hata_aciklamasi JSONB,
    degerlendirme TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS izleme_metrikleri (
    id BIGSERIAL PRIMARY KEY,
    zaman TIMESTAMPTZ NOT NULL DEFAULT now(),
    ad TEXT NOT NULL,
    varlik TEXT,
    ufuk_gun INTEGER,
    deger DOUBLE PRECISION NOT NULL,
    ayrinti JSONB
);

CREATE INDEX IF NOT EXISTS tahmin_defteri_hedef ON tahmin_defteri (hedef_tarih);
CREATE INDEX IF NOT EXISTS izleme_zaman ON izleme_metrikleri (zaman);"""


def baglan(url):
    import psycopg2

    return psycopg2.connect(url, connect_timeout=10)


def defter_satirlari(kutuphane):
    yol = Path(kutuphane) / "tahminler" / "tahmin_defteri_gunluk.csv"
    if not yol.exists():
        return pd.DataFrame()
    d = pd.read_csv(yol)
    return d


def metrikler(kutuphane, haber_dizini):
    sonuc = []
    yol = Path(kutuphane) / "bulgular" / "tahmin_gunluk.json"
    if yol.exists():
        c = json.loads(yol.read_text(encoding="utf-8"))
        canli = [r for r in c.get("canli_defter", []) if r.get("durum") == "sonuclandi"]
        for a in {r["varlik"] for r in canli}:
            k = [r for r in canli if r["varlik"] == a][-30:]
            if k:
                sonuc.append(("canli_yon_isabet", a, None, sum(r["yon_dogru"] for r in k) / len(k), {"n": len(k)}))
                sonuc.append(("canli_aralik_isabet", a, None, sum(r["aralikta"] for r in k) / len(k), {"n": len(k)}))
        for a, v in c.get("tahminler", {}).items():
            yas = (pd.Timestamp.now().normalize() - pd.Timestamp(v["son_tarih"])).days
            sonuc.append(("veri_yasi_gun", a, None, float(yas), None))
            for u, t in v.get("ufuklar", {}).items():
                sonuc.append(("yukselis_olasiligi", a, int(t["gun"]), float(t["yukselis_olasiligi"]), None))
                sonuc.append(("ortanca_tahmin", a, int(t["gun"]), float(t["kantiller"]["0.5"]), None))
                s = t.get("sinyaller") or {}
                sonuc.append(("secilen_sinyal_sayisi", a, int(t["gun"]), float(len(s.get("secilen") or [])), {"secilen": s.get("secilen")}))
                sonuc.append(("ek_bilgi_etkisi", a, int(t["gun"]), float(s.get("toplam") or 0.0), None))
                r = t.get("rejim") or {}
                if r:
                    sonuc.append(("son6_aralik_disi", a, int(t["gun"]), float(r.get("son_6_tahminde_aralik_disi", 0)), None))
    yol = Path(haber_dizini) / "_son_toplama.json"
    if yol.exists():
        h = json.loads(yol.read_text(encoding="utf-8"))
        sonuc.append(("haber_arsivi", None, None, float(h.get("toplam", 0)), None))
        sonuc.append(("haber_eklenen", None, None, float(h.get("eklenen", 0)), None))
    yol = Path(kutuphane) / "bulgular" / "likidite.json"
    if yol.exists():
        lik = json.loads(yol.read_text(encoding="utf-8"))
        for ad, g in (lik.get("gostergeler") or {}).items():
            sonuc.append((f"likidite_{ad}", None, None, float(g["son"]), {"yillik": g.get("yillik")}))
    return sonuc


def yaz(url, kutuphane, haber_dizini):
    if not url:
        return {"durum": "kapali"}
    d = defter_satirlari(kutuphane)
    con = baglan(url)
    eklenen = sonuclanan = 0
    try:
        with con, con.cursor() as cur:
            cur.execute(TABLOLAR)
            ids = {}
            for _, r in d.iterrows():
                gun = {1: 30, 3: 91, 6: 182, 12: 365}.get(int(r["ufuk_ay"]), int(r["ufuk_ay"]) * 30)
                for kaynak, q50, p in ((KAYNAK_SISTEM, r.get("q50"), r.get("yukselis_olasiligi")), (KAYNAK_SAF, r.get("q50_saf"), r.get("yukselis_saf"))):
                    if pd.isna(q50):
                        continue
                    cur.execute(
                        """INSERT INTO tahmin_defteri (tahmin_tarihi, varlik, ufuk_gun, hedef_tarih, model_surumu, kaynak, yukselis_olasiligi, p05, p50, p95)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                           ON CONFLICT (tahmin_tarihi, varlik, ufuk_gun, model_surumu, kaynak) DO UPDATE SET p50 = EXCLUDED.p50
                           RETURNING id""",
                        (gun_metni(r["veri_tarihi"]), r["varlik"], gun, gun_metni(r["hedef_tarih"]), str(r["surum"]), kaynak, None if pd.isna(p) else float(p),
                         float(r["q05"]) if kaynak == KAYNAK_SISTEM else None, float(q50), float(r["q95"]) if kaynak == KAYNAK_SISTEM else None))
                    ids[(gun_metni(r["veri_tarihi"]), r["varlik"], int(r["ufuk_ay"]), kaynak)] = cur.fetchone()[0]
                    eklenen += 1
            yol = Path(kutuphane) / "bulgular" / "tahmin_gunluk.json"
            if yol.exists():
                c = json.loads(yol.read_text(encoding="utf-8"))
                for s in c.get("canli_defter", []):
                    if s.get("durum") != "sonuclandi":
                        continue
                    for kaynak, q50, p in ((KAYNAK_SISTEM, s.get("q50"), s.get("yukselis_olasiligi")), (KAYNAK_SAF, s.get("q50_saf"), s.get("yukselis_saf"))):
                        i = ids.get((gun_metni(s["veri_tarihi"]), s["varlik"], int(s["ufuk_ay"]), kaynak))
                        if i is None or q50 is None:
                            continue
                        g = float(s["gercek"])
                        dogru = bool(((p if p is not None else 0.5) > 0.5) == (g > 0))
                        cur.execute(
                            """INSERT INTO tahmin_sonucu (tahmin_id, gerceklesen_getiri, gerceklesen_yon, dogru_mu, bant80_icinde, hata_aciklamasi)
                               VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT (tahmin_id) DO NOTHING""",
                            (i, g, "yukselis" if g > 0 else "dusus", dogru, bool(s.get("aralikta")) if kaynak == KAYNAK_SISTEM else None, json.dumps({"ortanca_hata": abs(float(q50) - g)})))
                        sonuclanan += 1
            zaman = datetime.now(timezone.utc)
            for ad, varlik, ufuk, deger, ayrinti in metrikler(kutuphane, haber_dizini):
                cur.execute("INSERT INTO izleme_metrikleri (zaman, ad, varlik, ufuk_gun, deger, ayrinti) VALUES (%s,%s,%s,%s,%s,%s)",
                            (zaman, ad, varlik, ufuk, float(deger), None if ayrinti is None else json.dumps(ayrinti)))
    finally:
        con.close()
    return {"durum": "ok", "defter": eklenen, "sonuc": sonuclanan}
