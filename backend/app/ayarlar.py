import os
from pathlib import Path

KOK = Path(os.environ.get("PROJE_KOK", Path(__file__).resolve().parents[2]))
VERI_DIZINI = Path(os.environ.get("VERI_DIZINI", KOK / "data" / "ham"))
HABER_DIZINI = Path(os.environ.get("HABER_DIZINI", KOK / "data" / "haber"))
KUTUPHANE_DIZINI = Path(os.environ.get("KUTUPHANE_DIZINI", KOK / "kutuphane"))
RAPOR_DIZINI = Path(os.environ.get("RAPOR_DIZINI", KOK / "raporlar"))
STATIK_DIZINI = Path(__file__).resolve().parent / "statik"
VERITABANI_URL = os.environ.get("VERITABANI_URL", "")
SURUM = "0.3.0"
