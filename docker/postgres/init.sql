CREATE DATABASE prefect;

CREATE TABLE IF NOT EXISTS tahmin_defteri (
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
CREATE INDEX IF NOT EXISTS izleme_zaman ON izleme_metrikleri (zaman);
