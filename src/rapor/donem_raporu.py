import argparse
import html
import json
from pathlib import Path

AYLAR = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"]

ADLAR = {
    "enf": ("Enflasyon (yıllık)", "%"),
    "enf_ivme": ("Enflasyon ivmesi (12 ay)", "puan"),
    "y10": ("10 yıllık faiz", "%"),
    "y10_deg": ("10 yıllık faiz değişimi (12 ay)", "puan"),
    "reel10": ("Reel 10 yıllık faiz", "%"),
    "sp_get12": ("S&P 500 12 aylık getiri", "%"),
    "sp_dd": ("S&P 500 zirveden uzaklık", "%"),
    "sp_vol": ("S&P 500 oynaklık", "%"),
    "altin_get12": ("Altın 12 aylık getiri", "%"),
    "altin_reel_sapma": ("Reel altının 10 yıllık ortalamadan sapması", "%"),
    "dolar_get12": ("Dolar 12 aylık değişim", "%"),
    "petrol_get12": ("Petrol 12 aylık değişim", "%"),
    "vix": ("VIX", "puan"),
    "vix_vekil": ("Risk iştahı (VIX; 1990 öncesi oynaklıktan türetilmiş)", "puan"),
    "sp_get3": ("S&P 500 3 aylık getiri", "%"),
    "y10_d3": ("10 yıllık faiz, son 3 ay değişimi", "puan"),
    "reel10_d3": ("Reel faiz, son 3 ay değişimi", "puan"),
    "enf_d3": ("Enflasyon, son 3 ay değişimi", "puan"),
    "vix_vekil_d3": ("Risk iştahı, son 3 ay değişimi", "puan"),
    "sp_dd_d3": ("Zirveden uzaklık, son 3 ay değişimi", "puan"),
}
GRUP_ADLARI = {"faiz": "Faiz", "enflasyon": "Enflasyon", "risk_istahi": "Risk iştahı", "hisse_trend": "Hisse trendi"}
SONRASI = [
    ("ileri_sp_3a", "S&P 3 ay", "%"),
    ("ileri_sp_12a", "S&P 12 ay", "%"),
    ("ileri_altin_3a", "Altın 3 ay", "%"),
    ("ileri_altin_12a", "Altın 12 ay", "%"),
    ("ileri_y10_12a", "10Y faiz 12 ay", "puan"),
    ("ileri_enf_12a", "Enflasyon 12 ay", "puan"),
]
VARLIK_ADI = {"sp": "S&P 500", "altin": "altın"}
CDN_ETIKETI = '<script src="https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.1/chart.umd.js"></script>'


def kucuk(ad):
    return ad if ad.startswith(("S&P", "VIX")) else ad[0].lower() + ad[1:]


def yuzde(p):
    return "%" + str(round(p * 100))


def ay_adi(ay):
    y, m = ay.split("-")
    return f"{AYLAR[int(m) - 1]} {y}"


def sayi(x, basamak=1, isaret=False):
    s = f"{x:+.{basamak}f}" if isaret else f"{x:.{basamak}f}"
    return s.replace(".", ",").replace("-", "−")


def deger_yaz(x, birim, isaret=False):
    if birim == "%":
        return ("+" if isaret and x > 0 else "") + "%" + sayi(x, 1).replace("+", "") if not (isaret and x < 0) else "−%" + sayi(abs(x), 1)
    return sayi(x, 2, isaret) + " " + birim


def ay_farki(a, b):
    ya, ma = map(int, a.split("-"))
    yb, mb = map(int, b.split("-"))
    return (ya - yb) * 12 + (ma - mb)


def cikarimlar(o):
    satirlar = []
    analoglar = o["analoglar"]
    n = len(analoglar)
    for varlik in ("sp", "altin"):
        for ufuk in ("3a", "12a"):
            degerler = [a["sonrasi"].get(f"ileri_{varlik}_{ufuk}") for a in analoglar if f"ileri_{varlik}_{ufuk}" in a["sonrasi"]]
            if not degerler:
                continue
            yuk = sum(1 for d in degerler if d > 0)
            ufuk_adi = "3 ayda" if ufuk == "3a" else "12 ayda"
            ad = VARLIK_ADI[varlik]
            aralik = max(degerler) - min(degerler)
            if yuk >= n - 1:
                satirlar.append(f"{ufuk_adi.capitalize()} benzer dönemlerin {yuk}/{n}'inde {ad} yükseldi.")
            elif yuk <= 1:
                satirlar.append(f"{ufuk_adi.capitalize()} benzer dönemlerin {n - yuk}/{n}'inde {ad} düştü.")
            else:
                satirlar.append(f"{ufuk_adi.capitalize()} {ad} için benzer dönemler karışık sonuç verdi ({yuk}/{n} yükseliş).")
            if 2 <= yuk <= n - 2 and aralik > 30:
                satirlar.append(f"{ufuk_adi.capitalize()} {ad} sonuçları çok dağınık ({deger_yaz(min(degerler), '%', True)} ile {deger_yaz(max(degerler), '%', True)} arası); bu ufukta analog sinyaline düşük ağırlık verilmeli.")
    sirali = sorted(o["senaryolar"].values(), key=lambda s: -s["olasilik_duzeltilmis"])
    satirlar.append(f"En olası 12 aylık senaryo: {sirali[0]['ad']} ({yuzde(sirali[0]['olasilik_duzeltilmis'])}); ikinci: {sirali[1]['ad']} ({yuzde(sirali[1]['olasilik_duzeltilmis'])}).")
    aykiri = [f for f, p in o["yuzdelik_bugun"].items() if p >= 85 or p <= 15]
    if aykiri:
        liste = ", ".join(f"{kucuk(ADLAR[f][0])} ({int(o['yuzdelik_bugun'][f])}. yüzdelik)" for f in aykiri)
        satirlar.append(f"Tarihsel olarak aykırı göstergeler: {liste}.")
    ilk = analoglar[0]["ay"]
    if ay_farki(o["bugun"], ilk) <= 36:
        tarihsel = ", ".join(ay_adi(a["ay"]) for a in analoglar[1:])
        satirlar.append(f"En yakın dönem yakın geçmiş ({ay_adi(ilk)}); bugün büyük ölçüde onun devamı. Asıl tarihsel benzerler: {tarihsel}.")
    for a in analoglar:
        d = a["sonrasi"].get("ileri_enf_12a")
        if d is not None and d >= 3:
            satirlar.append(f"Uyarı: {ay_adi(a['ay'])} döneminden sonraki 12 ayda enflasyon {sayi(d, 1, True)} puan değişti.")
    return satirlar


def rozet(etiket):
    sinif = {"çok benzer": "r1", "benzer": "r2", "farklı": "r3"}[etiket]
    return f'<span class="rozet {sinif}">{etiket}</span>'


def tablo_bugun(o):
    satir = []
    for f, v in o["ozellikler_bugun"].items():
        ad, birim = ADLAR[f]
        p = int(o["yuzdelik_bugun"][f])
        isaret = ' <span class="aykiri">aykırı</span>' if p >= 85 or p <= 15 else ""
        satir.append(f"<tr><td>{ad}</td><td class='s'>{deger_yaz(v, birim, f.endswith(('get12', 'deg', 'ivme')))}</td><td class='s'>{p}{isaret}</td></tr>")
    return "<table><thead><tr><th>Gösterge</th><th class='s'>Bugün</th><th class='s'>Tarihsel yüzdelik</th></tr></thead><tbody>" + "".join(satir) + "</tbody></table>"


def tablo_analog(o):
    gruplar = list(o["gruplar"].keys())
    bas = "".join(f"<th>{GRUP_ADLARI[g]}</th>" for g in gruplar)
    satir = []
    for a in o["analoglar"]:
        hucre = "".join(f"<td>{rozet(a['grup_etiketi'][g])}</td>" for g in gruplar)
        satir.append(f"<tr><td>{ay_adi(a['ay'])}</td><td class='s'>{sayi(a['mesafe'], 2)}</td>{hucre}</tr>")
    return f"<table><thead><tr><th>Dönem</th><th class='s'>Uzaklık</th>{bas}</tr></thead><tbody>" + "".join(satir) + "</tbody></table>"


def tablo_sonrasi(o):
    bas = "".join(f"<th class='s'>{ad}</th>" for _, ad, _ in SONRASI)
    satir = []
    for a in o["analoglar"]:
        hucre = "".join(f"<td class='s'>{deger_yaz(a['sonrasi'][k], b, True) if k in a['sonrasi'] else '–'}</td>" for k, _, b in SONRASI)
        satir.append(f"<tr><td>{ay_adi(a['ay'])}</td>{hucre}</tr>")
    oz = o["analog_ozeti"]
    ort = "".join(f"<td class='s'>{deger_yaz(oz[k.replace('ileri_', 'analog_') + '_ort'], b, True)}</td>" for k, _, b in SONRASI)
    oran = []
    for k, _, _ in SONRASI:
        anahtar = k.replace("ileri_", "analog_") + "_yukselis_orani"
        oran.append(f"<td class='s'>{round(oz[anahtar] * len(o['analoglar']))}/{len(o['analoglar'])}</td>" if anahtar in oz else "<td></td>")
    satir.append(f"<tr class='ozet'><td>Benzerlik ağırlıklı ortalama</td>{ort}</tr>")
    satir.append(f"<tr class='ozet'><td>Yükseliş oranı</td>{''.join(oran)}</tr>")
    return f"<table><thead><tr><th>Dönem</th>{bas}</tr></thead><tbody>" + "".join(satir) + "</tbody></table>"


def tablo_matris(o):
    k = o["analog_karsilastirma"]
    aylar = list(k["matris"].keys())
    def ad(a):
        return "Bugün" if a == o["bugun"] else ay_adi(a)

    bas = "".join(f"<th class='s'>{ad(a)}</th>" for a in aylar)
    satir = []
    for a in aylar:
        hucre = []
        for b in aylar:
            d = k["matris"][a][b]
            if a == b:
                hucre.append("<td class='s mut'>–</td>")
            else:
                sinif = "m1" if d < 0.5 else ("m2" if d < 0.75 else "m3")
                hucre.append(f"<td class='s {sinif}'>{sayi(d, 2)}</td>")
        satir.append(f"<tr><td>{ad(a)}</td>{''.join(hucre)}</tr>")
    return f"<table><thead><tr><th></th>{bas}</tr></thead><tbody>" + "".join(satir) + "</tbody></table>"


def karsilastirma_cumleleri(o):
    k = o["analog_karsilastirma"]
    a, b, d = k["en_yakin_cift"]
    c, e, f = k["en_farkli_cift"]
    ayiran = [kucuk(ADLAR[g][0]) for g in list(k["analoglar_arasi_yayilim"].keys())[:3]]
    return [
        f"Birbirine en çok benzeyen iki dönem: {ay_adi(a)} ve {ay_adi(b)} (uzaklık {sayi(d, 2)}).",
        f"Birbirinden en farklı iki dönem: {ay_adi(c)} ve {ay_adi(e)} (uzaklık {sayi(f, 2)}). İkisi de bugüne benziyor ama farklı yönlerden.",
        f"Benzer dönemleri birbirinden en çok ayıran göstergeler: {', '.join(ayiran)}. Bugünün hangi senaryoya gideceğini en çok bu göstergeler belirler.",
    ]


def gerekce(g, destek):
    ad = kucuk(ADLAR[g["gosterge"]][0])
    yon = "bu senaryonun dönemlerine" if destek else "diğer senaryoların dönemlerine"
    return f"Bugünkü {ad} {yon} daha yakın (z-skor: bugün {sayi(g['bugun_z'], 2)}, bu senaryo {sayi(g['senaryo_z'], 2)}, diğerleri {sayi(g['diger_z'], 2)})."


def senaryo_kartlari(o):
    kartlar = []
    sirali = sorted(o["senaryolar"].items(), key=lambda x: -x[1]["olasilik_duzeltilmis"])
    for anahtar, s in sirali:
        p = s["olasilik_duzeltilmis"]
        if s["donemler"]:
            donem = ", ".join(ay_adi(a) for a in s["donemler"])
            ts = s["tipik_sonuc"]
            sonuc = f"Tipik 12 ay sonrası: S&P {deger_yaz(ts['ileri_sp_12a'], '%', True)}, altın {deger_yaz(ts['ileri_altin_12a'], '%', True)}, enflasyon {sayi(ts['ileri_enf_12a'], 1, True)} puan."
        else:
            donem = "En benzer 10 dönem içinde hiç görülmedi; bu imkânsız demek değil, olasılık yumuşatılarak verildi."
            sonuc = ""
        gerek = "".join(f"<li class='artı'>{html.escape(gerekce(g, True))}</li>" for g in s["destekleyen"])
        gerek += "".join(f"<li class='eksi'>{html.escape(gerekce(g, False))}</li>" for g in s["zayiflatan"])
        kartlar.append(f"""<div class="sk"><div class="sb"><b>{html.escape(s['ad'])}</b><span class="pp">{yuzde(p)}</span></div>
<div class="bar"><i style="width:{round(p * 100)}%"></i></div>
<p class="kd">{html.escape(donem)}</p><p class="kd">{html.escape(sonuc)}</p><ul class="gr">{gerek}</ul></div>""")
    return "".join(kartlar)


def tablo_olasilik_analoglari(o):
    ad = {k: v["ad"] for k, v in o["senaryolar"].items()}
    satir = "".join(f"<tr><td>{ay_adi(a['ay'])}</td><td class='s'>{sayi(a['mesafe'], 2)}</td><td class='s'>{yuzde(a['agirlik'])}</td><td>{html.escape(ad[a['senaryo']])}</td><td class='s'>{deger_yaz(a['sp_12a'], '%', True)}</td><td class='s'>{deger_yaz(a['altin_12a'], '%', True)}</td></tr>" for a in o["olasilik_analoglari"])
    return "<table><thead><tr><th>Dönem</th><th class='s'>Uzaklık</th><th class='s'>Ağırlık</th><th>Sonraki 12 ayın senaryosu</th><th class='s'>S&P 12 ay</th><th class='s'>Altın 12 ay</th></tr></thead><tbody>" + satir + "</tbody></table>"


def sayfa(o, chartjs_etiketi):
    seri = o["bugune_uzaklik_tum_gecmis"]
    veri = {
        "etiket": list(seri.keys()),
        "deger": [round(v, 3) for v in seri.values()],
        "analog": {a["ay"]: ay_adi(a["ay"]) for a in o["analoglar"]},
    }
    bugun = ay_adi(o["bugun"])
    ilk = o["analoglar"][0]
    ozet_cumle = f"{bugun} itibarıyla bugüne en çok benzeyen dönem {ay_adi(ilk['ay'])} (uzaklık {sayi(ilk['mesafe'], 2)}). Eğri ne kadar aşağıdaysa o ay bugüne o kadar benzer."
    madde = "".join(f"<li>{html.escape(c)}</li>" for c in cikarimlar(o))
    return f"""<!doctype html>
<html lang="tr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Dönem Benzerliği {html.escape(bugun)}</title>
<style>
:root{{--bg:#fcfcfb;--ink:#0b0b0b;--ink2:#52514e;--mut:#898781;--grid:#e1e0d9;--line:#2a78d6;--mark:#eb6834;--b1:#e1f5ee;--t1:#085041;--b2:#faeeda;--t2:#633806;--b3:#fcebeb;--t3:#791f1f;--bd:rgba(11,11,11,.1)}}
@media (prefers-color-scheme:dark){{:root:not([data-theme=light]){{--bg:#1a1a19;--ink:#f0efec;--ink2:#c3c2b7;--mut:#898781;--grid:#2c2c2a;--line:#3987e5;--mark:#d95926;--b1:#085041;--t1:#e1f5ee;--b2:#633806;--t2:#faeeda;--b3:#791f1f;--t3:#fcebeb;--bd:rgba(255,255,255,.1)}}}}
body{{margin:0;background:var(--bg);color:var(--ink);font:16px/1.6 system-ui,-apple-system,"Segoe UI",sans-serif}}
main{{max-width:980px;margin:0 auto;padding:24px 16px 48px}}
h1{{font-size:24px;font-weight:600;margin:0 0 4px}} h2{{font-size:18px;font-weight:600;margin:32px 0 8px}}
p.alt{{color:var(--ink2);margin:0 0 16px}} .not{{font-size:13px;color:var(--mut)}}
.kart{{position:relative;height:340px}} .lej{{display:flex;gap:16px;font-size:13px;color:var(--ink2);margin:8px 0}}
.lej span{{display:inline-flex;align-items:center;gap:6px}} .cz{{width:14px;height:2px;background:var(--line)}} .nk{{width:10px;height:10px;border-radius:50%;background:var(--mark)}}
.sar{{overflow-x:auto}} table{{border-collapse:collapse;width:100%;font-size:14px;font-variant-numeric:tabular-nums}}
th,td{{padding:7px 10px;border-bottom:1px solid var(--grid);text-align:left;white-space:nowrap}} th{{color:var(--ink2);font-weight:500}} .s{{text-align:right}}
tr.ozet td{{font-weight:600}} .rozet{{font-size:12px;padding:2px 8px;border-radius:6px}}
.r1{{background:var(--b1);color:var(--t1)}} .r2{{background:var(--b2);color:var(--t2)}} .r3{{background:var(--b3);color:var(--t3)}}
.aykiri{{font-size:11px;color:var(--t3);background:var(--b3);padding:1px 6px;border-radius:6px;margin-left:4px}}
ul{{padding-left:20px}} li{{margin:6px 0}} h3{{font-size:16px;font-weight:600;margin:24px 0 8px}}
.mut{{color:var(--mut)}} .m1{{background:var(--b1);color:var(--t1)}} .m2{{background:var(--b2);color:var(--t2)}} .m3{{background:var(--b3);color:var(--t3)}}
.sg{{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px}}
.sk{{border:1px solid var(--bd);border-radius:12px;padding:14px 16px}} .sb{{display:flex;justify-content:space-between;align-items:baseline}}
.pp{{font-size:22px;font-weight:600;font-variant-numeric:tabular-nums}} .bar{{height:6px;background:var(--grid);border-radius:3px;margin:8px 0}}
.bar i{{display:block;height:100%;background:var(--line);border-radius:3px}} .kd{{font-size:14px;color:var(--ink2);margin:4px 0}}
.gr{{font-size:13px;padding-left:18px;margin:6px 0 0}} .gr li.artı::marker{{content:"+ ";color:var(--t1)}} .gr li.eksi::marker{{content:"− ";color:var(--t3)}}
</style></head><body><main>
<h1>Dönem benzerliği — {html.escape(bugun)}</h1>
<p class="alt">{html.escape(ozet_cumle)}</p>
<div class="lej"><span><i class="cz"></i>Bugüne uzaklık (düşük = benzer)</span><span><i class="nk"></i>En benzer {len(o['analoglar'])} dönem</span></div>
<div class="kart"><canvas id="uz" role="img" aria-label="Her geçmiş ayın bugüne uzaklığı ve en benzer dönemler"></canvas></div>
<p class="not">Uzaklık: göstergelerin z-skor farkı, gruplar eşit ağırlıklı. Aralarında en az 12 ay olan en yakın dönemler seçilir.</p>
<h2>Bugünün durumu</h2><div class="sar">{tablo_bugun(o)}</div>
<h2>En benzer dönemler ve hangi açılardan benzedikleri</h2><div class="sar">{tablo_analog(o)}</div>
<p class="not">Grup farkı: ortalama mutlak z farkı. 0,5'in altı çok benzer, 1'in altı benzer, üstü farklı.</p>
<h2>O dönemlerden sonra ne oldu?</h2><div class="sar">{tablo_sonrasi(o)}</div>
<h2>Benzer dönemlerin kendi aralarında karşılaştırması</h2><div class="sar">{tablo_matris(o)}</div>
<ul>{''.join(f'<li>{html.escape(c)}</li>' for c in karsilastirma_cumleleri(o))}</ul>
<h2>Senaryolar ve olasılıklar (12 ay)</h2>
<p class="alt">En benzer {len(o['olasilik_analoglari'])} dönem, sonraki 12 ayda ne olduğuna göre 4 senaryoya ayrıldı. Olasılık, o senaryodaki dönemlerin bugüne benzerlik ağırlıklarının toplamıdır. Bu {len(o['olasilik_analoglari'])} döneme göre 12 ayda S&P 500'ün yükselme olasılığı {yuzde(o['yukselis_olasiligi_12a']['sp'])}, altının {yuzde(o['yukselis_olasiligi_12a']['altin'])}. 3 ayda: S&P {yuzde(o['yukselis_olasiligi_3a']['sp'])}, altın {yuzde(o['yukselis_olasiligi_3a']['altin'])}.</p>
<div class="sg">{senaryo_kartlari(o)}</div>
<h3>Olasılık hesabına giren dönemler</h3><div class="sar">{tablo_olasilik_analoglari(o)}</div>
<h2>Çıkarımlar</h2><ul>{madde}</ul>
<p class="not">Bu rapor tarihsel bir çerçevedir, tahmin veya yatırım tavsiyesi değildir. Az sayıda benzer dönemden çıkan sonuçların belirsizliği yüksektir.</p>
</main>
{chartjs_etiketi}
<script>
const D={json.dumps(veri, ensure_ascii=False, separators=(",", ":"))};
const cs=getComputedStyle(document.documentElement),v=n=>cs.getPropertyValue(n).trim();
const P=D.etiket.map((e,i)=>D.analog[e]?D.deger[i]:null);
const yaz={{id:'yaz',afterDatasetsDraw(c){{const g=c.ctx,m=c.getDatasetMeta(1),a=c.chartArea;g.save();g.font='12px system-ui,sans-serif';g.fillStyle=v('--ink2');let sonX=-1e9,kat=0;m.data.forEach((p,i)=>{{if(P[i]==null)return;const t=D.analog[D.etiket[i]],w=g.measureText(t).width;kat=(p.x-sonX<w+8)?kat+1:0;sonX=p.x;let x=Math.min(Math.max(p.x,a.left+w/2),a.right-w/2);g.textAlign='center';g.fillText(t,x,p.y+20+kat*17)}});g.restore()}}}};
new Chart(document.getElementById('uz'),{{type:'line',data:{{labels:D.etiket,datasets:[{{data:D.deger,borderColor:v('--line'),borderWidth:1.5,pointRadius:0,tension:.2}},{{data:P,showLine:false,pointRadius:6,pointBackgroundColor:v('--mark'),pointBorderColor:v('--bg'),pointBorderWidth:2}}]}},plugins:[yaz],options:{{responsive:true,maintainAspectRatio:false,animation:false,interaction:{{mode:'index',intersect:false}},plugins:{{legend:{{display:false}},tooltip:{{filter:i=>i.datasetIndex===0,callbacks:{{label:i=>'Uzaklık: '+i.raw.toFixed(2).replace('.',',')}}}}}},scales:{{x:{{grid:{{display:false}},ticks:{{color:v('--mut'),maxRotation:0,autoSkip:true,maxTicksLimit:12,callback:function(x){{return this.getLabelForValue(x).slice(0,4)}}}}}},y:{{min:0,grid:{{color:v('--grid')}},ticks:{{color:v('--mut')}}}}}}}}}});
</script></body></html>"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("girdi")
    ap.add_argument("cikti")
    ap.add_argument("--chartjs", default=None)
    a = ap.parse_args()
    o = json.loads(Path(a.girdi).read_text(encoding="utf-8"))
    if a.chartjs:
        etiket = "<script>" + Path(a.chartjs).read_text(encoding="utf-8") + "</script>"
    else:
        etiket = CDN_ETIKETI
    Path(a.cikti).write_text(sayfa(o, etiket), encoding="utf-8")
    print("yazildi", a.cikti)


if __name__ == "__main__":
    main()
