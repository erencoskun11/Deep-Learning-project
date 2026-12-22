import os
import sys
from pathlib import Path

try:
    from prefect import flow, task
except ImportError:
    def flow(fn=None, **_):
        return fn if fn else (lambda f: f)

    def task(fn=None, **_):
        return fn if fn else (lambda f: f)

KOK = Path(os.environ.get("PROJE_KOK", Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(KOK))

from src.analiz import donem_benzerligi, kosullu_hareket  # noqa: E402
from src.model import gunluk as gunluk_model  # noqa: E402
from src.model import temel  # noqa: E402
from src.rapor import donem_raporu  # noqa: E402


@task(name="donem_analizi")
def analiz(veri, kutuphane):
    ozet, analog = donem_benzerligi.calistir(veri, kutuphane)
    return ozet, len(analog)


@task(name="donem_raporu")
def rapor(ozet, rapor_dizini):
    rapor_dizini.mkdir(parents=True, exist_ok=True)
    yol = rapor_dizini / f"donem_benzerligi_{ozet['bugun']}.html"
    yol.write_text(donem_raporu.sayfa(ozet, donem_raporu.CDN_ETIKETI), encoding="utf-8")
    return yol


@task(name="kosullu_hareket")
def kosullu(veri, kutuphane):
    c = kosullu_hareket.calistir(veri, kutuphane)
    return list(c["varliklar"])


@task(name="temel_modeller")
def modeller(veri, kutuphane):
    gunluk_model.calistir(veri, kutuphane)
    c = temel.calistir(veri, kutuphane)
    return {v: {u: t["yukselis_olasiligi"] for u, t in d["ufuklar"].items()} for v, d in c["tahminler"].items()}


@flow(name="aylik_donem_akisi", log_prints=True)
def aylik_donem_akisi():
    veri = Path(os.environ.get("VERI_DIZINI", KOK / "data" / "ham"))
    kutuphane = Path(os.environ.get("KUTUPHANE_DIZINI", KOK / "kutuphane"))
    rapor_dizini = Path(os.environ.get("RAPOR_DIZINI", KOK / "raporlar"))
    ozet, n = analiz(veri, kutuphane)
    yol = rapor(ozet, rapor_dizini)
    varliklar = kosullu(veri, kutuphane)
    olasiliklar = modeller(veri, kutuphane)
    print(f"bugun={ozet['bugun']} analog_satir={n} rapor={yol} kosullu={varliklar} yukselis={olasiliklar}")
    return str(yol)


if __name__ == "__main__":
    aylik_donem_akisi()
