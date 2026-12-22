const TEMALAR = {koyu: "#1f1f1e", beyaz: "#ffffff", sari: "#f2c94c", eflatun: "#8f7ee6", deniz: "#2b7fb8"};
const DILLER = ["tr", "en"];
const SAYFALAR = [["/", "nav.ana"], ["/sayfa/piyasa", "nav.piyasa"], ["/sayfa/karsilastir", "nav.karsilastir"], ["/sayfa/tahmin", "nav.tahmin"], ["/sayfa/senaryo", "nav.senaryo"], ["/sayfa/donem", "nav.donem"], ["/sayfa/kosullu", "nav.kosullu"], ["/sayfa/gostergeler", "nav.gostergeler"], ["/sayfa/haber", "nav.haber"], ["/sayfa/iddialar", "nav.iddialar"], ["/sayfa/strateji", "nav.strateji"], ["/sayfa/portfoy", "nav.portfoy"], ["/sayfa/beklentiler", "nav.beklentiler"], ["/sayfa/ortam", "nav.ortam"], ["/sayfa/yapi", "nav.yapi"], ["/sayfa/siniflandirma", "nav.siniflandirma"], ["/sayfa/risk_modeli", "nav.risk_modeli"]];
let SOZLUK = {};
let DIL = "tr";

function oku(anahtar, varsayilan) { try { return localStorage.getItem(anahtar) || varsayilan; } catch (e) { return varsayilan; } }
function yaz(anahtar, deger) { try { localStorage.setItem(anahtar, deger); } catch (e) {} }

function t(anahtar, p) {
  let m = SOZLUK[anahtar];
  if (m == null) return anahtar;
  if (p) for (const k in p) m = m.split("{" + k + "}").join(p[k]);
  return m;
}

function ceviriUygula(kok) {
  (kok || document).querySelectorAll("[data-i18n]").forEach(e => { e.textContent = t(e.dataset.i18n); });
  (kok || document).querySelectorAll("[data-i18n-ph]").forEach(e => { e.placeholder = t(e.dataset.i18nPh); });
  (kok || document).querySelectorAll("[data-i18n-title]").forEach(e => { e.title = t(e.dataset.i18nTitle); });
  document.documentElement.lang = DIL;
  const b = document.querySelector("title[data-i18n]"); if (b) document.title = t(b.dataset.i18n);
}

async function dilYukle(ad) {
  DIL = DILLER.includes(ad) ? ad : "tr";
  SOZLUK = await (await fetch("/statik/dil/" + DIL + ".json")).json();
  yaz("dil", DIL);
  document.querySelectorAll(".dil button").forEach(b => b.classList.toggle("secili", b.dataset.dil === DIL));
  ceviriUygula();
  document.dispatchEvent(new CustomEvent("dildegisti"));
}

async function api(yol, secenekler) {
  const s = Object.assign({headers: {}}, secenekler || {});
  s.headers["Accept-Language"] = DIL;
  if (s.body && typeof s.body !== "string") { s.body = JSON.stringify(s.body); s.headers["Content-Type"] = "application/json"; }
  let r;
  try { r = await fetch(yol, s); } catch (e) { throw {kod: "hata.ag", mesaj: t("hata.ag"), durum: 0}; }
  const veri = await r.json().catch(() => ({}));
  if (!r.ok) throw (veri.hata || {kod: "hata.http", mesaj: r.statusText, durum: r.status, istek_id: r.headers.get("X-Istek-Id")});
  return veri;
}

function hataGoster(hedef, h) {
  const e = typeof hedef === "string" ? document.getElementById(hedef) : hedef;
  if (!e) return;
  const id = h.istek_id ? ` · ${t("hata.istek")}: ${h.istek_id}` : "";
  e.innerHTML = `<div class="hata"><b>${t("hata.baslik")}</b> ${h.mesaj || h.kod || ""}<span class="not">${h.kod ? " (" + h.kod + ")" : ""}${id}</span></div>`;
}

function temaUygula(ad) {
  document.documentElement.setAttribute("data-tema", ad);
  yaz("tema", ad);
  document.querySelectorAll(".tema button").forEach(b => b.classList.toggle("secili", b.dataset.tema === ad));
  document.dispatchEvent(new CustomEvent("temadegisti"));
}

document.documentElement.setAttribute("data-tema", oku("tema", matchMedia("(prefers-color-scheme: dark)").matches ? "koyu" : "beyaz"));

function ustBar() {
  const yol = location.pathname;
  const nav = SAYFALAR.map(([u, a]) => `<a href="${u}" class="${u === yol ? "aktif" : ""}" data-i18n="${a}"></a>`).join("");
  const temalar = Object.entries(TEMALAR).map(([k, r]) => `<button data-tema="${k}" title="${k}" aria-label="${k}" style="background:${r}"></button>`).join("");
  const diller = DILLER.map(d => `<button data-dil="${d}">${d.toUpperCase()}</button>`).join("");
  const h = document.createElement("header");
  h.innerHTML = `<div class="ust"><a class="marka" href="/" data-i18n="marka"></a><nav>${nav}</nav><div class="tema"><span data-i18n="tema"></span>${temalar}</div><div class="dil">${diller}</div></div>`;
  document.body.prepend(h);
  h.querySelectorAll(".tema button").forEach(b => b.onclick = () => temaUygula(b.dataset.tema));
  h.querySelectorAll(".dil button").forEach(b => b.onclick = () => dilYukle(b.dataset.dil));
  temaUygula(document.documentElement.getAttribute("data-tema"));
  const f = document.createElement("footer");
  f.setAttribute("data-i18n", "alt");
  document.body.append(f);
}

function css(n) { return getComputedStyle(document.documentElement).getPropertyValue(n).trim(); }
function yuzde(x, b = 0) { return x == null ? "–" : (Math.round(x * 100 * Math.pow(10, b)) / Math.pow(10, b)).toString().replace(".", DIL === "tr" ? "," : ".") + "%"; }
function sayi(x, b = 1) { return x == null ? "–" : x.toFixed(b).replace(".", DIL === "tr" ? "," : ".").replace("-", "−"); }
function isaretli(x, b = 1, son = "") { return x == null ? "–" : (x > 0 ? "+" : "") + sayi(x, b) + son; }

const VARLIK_RENGI = {nasdaq100: "--s1", btc: "--s2", sp500: "--s3", altin: "--s4", dolar: "--s5", y10: "--s6", petrol: "--s7", vix: "--s8"};
function varlikRengi(a) { return css(VARLIK_RENGI[a] || "--vurgu"); }
function fiyatBicim(x, b) {
  if (x == null) return "–";
  const ondalik = b != null ? b : (Math.abs(x) >= 1000 ? 0 : Math.abs(x) >= 10 ? 2 : 3);
  return x.toLocaleString(DIL === "tr" ? "tr-TR" : "en-US", {minimumFractionDigits: ondalik, maximumFractionDigits: ondalik});
}
function yuzdeIsaretli(x, b = 2) { return x == null ? "–" : (x > 0 ? "+" : x < 0 ? "−" : "") + Math.abs(x).toLocaleString(DIL === "tr" ? "tr-TR" : "en-US", {minimumFractionDigits: b, maximumFractionDigits: b}) + "%"; }
function puanIsaretli(x, b = 2) { return x == null ? "–" : (x > 0 ? "+" : x < 0 ? "−" : "") + Math.abs(x).toLocaleString(DIL === "tr" ? "tr-TR" : "en-US", {minimumFractionDigits: b, maximumFractionDigits: b}) + " " + t("birim.puan"); }
function yon(x) { return x == null || x === 0 ? "notr" : x > 0 ? "yukari" : "asagi"; }
function ok(x) { return x == null || x === 0 ? "" : x > 0 ? "▲" : "▼"; }
function degisimRozet(x, tur) { return `<span class="degisim ${yon(x)}">${ok(x)} ${tur === "oran" ? puanIsaretli(x) : yuzdeIsaretli(x)}</span>`; }
function degisimMetin(x, tur) { return `<span class="${yon(x)}">${tur === "oran" ? puanIsaretli(x) : yuzdeIsaretli(x)}</span>`; }
function cizSpark(c, veri, renk) {
  if (!c || !veri || veri.length < 2) return;
  const o = window.devicePixelRatio || 1, w = c.clientWidth, h = c.clientHeight;
  c.width = w * o; c.height = h * o;
  const g = c.getContext("2d"); g.scale(o, o);
  const mn = Math.min(...veri), mx = Math.max(...veri), r = mx - mn || 1;
  const x = i => i / (veri.length - 1) * w, y = v => h - 2 - (v - mn) / r * (h - 4);
  const dolgu = g.createLinearGradient(0, 0, 0, h); dolgu.addColorStop(0, renk + "40"); dolgu.addColorStop(1, renk + "00");
  g.beginPath(); veri.forEach((v, i) => i ? g.lineTo(x(i), y(v)) : g.moveTo(x(i), y(v)));
  g.strokeStyle = renk; g.lineWidth = 1.5; g.stroke();
  g.lineTo(w, h); g.lineTo(0, h); g.closePath(); g.fillStyle = dolgu; g.fill();
}
function egimDolgu(ctx, renk) {
  const {chart} = ctx; const {ctx: g, chartArea: a} = chart;
  if (!a) return renk + "22";
  const d = g.createLinearGradient(0, a.top, 0, a.bottom); d.addColorStop(0, renk + "55"); d.addColorStop(1, renk + "00"); return d;
}
const ARTI_IMLEC = {id: "artiImlec", afterDraw(ch) {
  const a = ch.tooltip && ch.tooltip.getActiveElements && ch.tooltip.getActiveElements();
  if (!a || !a.length) return;
  const x = a[0].element.x, g = ch.ctx, k = ch.chartArea;
  g.save(); g.beginPath(); g.moveTo(x, k.top); g.lineTo(x, k.bottom); g.lineWidth = 1; g.strokeStyle = css("--mut"); g.setLineDash([4, 4]); g.stroke(); g.restore();
}};
function grafikEksen(ekY) {
  return {x: {grid: {display: false}, border: {display: false}, ticks: {color: css("--mut"), maxRotation: 0, autoSkip: true, maxTicksLimit: 8}},
          y: Object.assign({position: "right", grid: {color: css("--grid")}, border: {display: false}, ticks: {color: css("--mut")}}, ekY || {})};
}
function ipucu() { return {backgroundColor: css("--kart"), titleColor: css("--ink"), bodyColor: css("--ink2"), borderColor: css("--bd"), borderWidth: 1, padding: 10, cornerRadius: 8, displayColors: true, boxPadding: 4}; }

const HAZIR = new Promise(res => {
  document.addEventListener("DOMContentLoaded", async () => {
    ustBar();
    const tarayici = (navigator.language || "tr").slice(0, 2);
    await dilYukle(oku("dil", DILLER.includes(tarayici) ? tarayici : "tr"));
    res();
  });
});
