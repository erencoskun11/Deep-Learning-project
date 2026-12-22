# Kurulum ve sunucuya taşıma

## 1. Kendi bilgisayarında (Windows / macOS / Linux)

Gereksinim: Docker Desktop, en az 6 GB boş bellek, 10 GB disk.

```
docker compose up -d --build
docker compose restart grafana
```

İlk açılışta backend otomatik güncellemeyi başlatır (25–30 dakika): fiyatlar, likidite, haber geçmişi (Google News 91 gün, GDELT ton geçmişi 2017+), FinBERT modeli (~440 MB, `data/hf/` altına bir kez iner), modeller. Sonra 24 saatte bir kendiliğinden çalışır. Elle başlatmak için:

```
Invoke-RestMethod -Method Post http://localhost:8000/api/veri/guncelle      (PowerShell)
curl -X POST http://localhost:8000/api/veri/guncelle                          (Linux / macOS)
```

Durum: `http://localhost:8000/api/veri/durum`. Günlük kayıt: `docker compose logs -f backend`.

## 2. Linux sunucuya (VPS) taşıma

Önerilen: 4 çekirdek, 8 GB bellek, Ubuntu 24.04.

```
sudo apt update && sudo apt install -y docker.io docker-compose-v2 git
git clone <repo-adresi> bitirme_projesi && cd bitirme_projesi
cp .env.ornek .env            (varsa; şifreleri değiştir)
docker compose up -d --build
```

Yapılması gerekenler:

1. **Şifreler:** `docker-compose.yml` içindeki `POSTGRES_PASSWORD`, `GF_SECURITY_ADMIN_PASSWORD` varsayılan (`proje`, `admin`); sunucuda mutlaka değiştir.
2. **Dışa açılan kapılar:** yalnız 80/443 açık kalsın. PostgreSQL (5432), MLflow (5000), Prefect (4200) dışarı açılmasın: bu satırları `ports:` yerine `expose:` yap ya da `127.0.0.1:5432:5432` biçiminde yalnız yerel dinlet.
3. **HTTPS:** önüne Caddy koy (otomatik sertifika):
   ```
   alan-adi.com {
       reverse_proxy localhost:8000
   }
   grafana.alan-adi.com {
       reverse_proxy localhost:3000
   }
   ```
4. **Yeniden başlatma:** servisler `restart: unless-stopped`; sunucu açılınca Docker ile birlikte kalkar (`sudo systemctl enable docker`).
5. **Yedek:** her gece `kutuphane/` (tahmin defteri, iddialar, bulgular) ve `data/haber/` yedeklenmeli; `docker compose exec postgres pg_dump -U proje proje > yedek.sql`.
6. **Geliştirme ayarları:** `docker-compose.yml` backend komutundaki `--reload` sunucuda kaldırılmalı (kod değişmeyecekse gereksiz yük).

## 3. Sorun giderme

| Belirti | Neden / çözüm |
|---|---|
| FRED verileri gelmiyor (zaman aşımı) | Ağ FRED'i engelliyor; sistem 2 denemeden sonra atlar ve Yahoo, NY Fed, ABD Hazinesi yedeklerini kullanır. Eksik kalan: ABD M2, Fed projeksiyonları. |
| GDELT "Too Many Requests" | GDELT istek sınırı; üst üste 2–3 hata olunca o çalıştırmada atlanır, ertesi gün yeniden denenir. |
| FinBERT inmedi | `data/haber/_finbert.json` hata yazar; sistem kelime sözlüğüyle devam eder. Kapatmak için `FINBERT: "0"`. |
| Grafana panosu boş | İlk güncelleme bitmeden veri yoktur; `docker compose restart grafana` ile ayarlar yeniden okunur. |
| Bellek yetmiyor | `docker-compose.yml` içinde backend `memory` sınırı; FinBERT kapatılabilir, `DERIN_MODEL: "0"` LSTM'i kapatır. |
