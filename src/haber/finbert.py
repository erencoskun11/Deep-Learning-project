import json
import os
from pathlib import Path

import numpy as np
import pandas as pd

MODEL = os.environ.get("FINBERT_MODEL", "ProsusAI/finbert")
ONBELLEK = "finbert_onbellek.csv"
DURUM = "_finbert.json"
YIGIN = 32
AZAMI_UZUNLUK = 64
AZAMI_YENI = int(os.environ.get("FINBERT_AZAMI", "6000"))


def acik():
    return os.environ.get("FINBERT", "0") == "1"


def yukle_model(model_adi=MODEL):
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    tok = AutoTokenizer.from_pretrained(model_adi)
    model = AutoModelForSequenceClassification.from_pretrained(model_adi)
    model.eval()
    return tok, model


def etiket_sirasi(model):
    etiket = {int(k): str(v).lower() for k, v in model.config.id2label.items()}
    olumlu = next((i for i, v in etiket.items() if v.startswith("pos")), None)
    olumsuz = next((i for i, v in etiket.items() if v.startswith("neg")), None)
    if olumlu is None or olumsuz is None:
        raise ValueError(f"etiketler tanınmadı: {etiket}")
    return olumlu, olumsuz


def puanla_metinler(metinler, tok, model):
    import torch

    olumlu, olumsuz = etiket_sirasi(model)
    sonuc = []
    with torch.no_grad():
        for i in range(0, len(metinler), YIGIN):
            parca = [str(m)[:400] for m in metinler[i : i + YIGIN]]
            girdi = tok(parca, padding=True, truncation=True, max_length=AZAMI_UZUNLUK, return_tensors="pt")
            p = torch.softmax(model(**girdi).logits, dim=-1).numpy()
            sonuc.extend((p[:, olumlu] - p[:, olumsuz]).tolist())
    return np.array(sonuc)


def uygula(df, haber_dizini, tok_model=None):
    dizin = Path(haber_dizini)
    yol = dizin / ONBELLEK
    durum = {"model": MODEL, "durum": "kapali"}
    if df.empty or not acik():
        return df, durum
    eski = pd.read_csv(yol, dtype={"kimlik": str}) if yol.exists() else pd.DataFrame(columns=["kimlik", "net_finbert"])
    bilinen = dict(zip(eski["kimlik"], eski["net_finbert"]))
    eksik = df[~df["kimlik"].astype(str).isin(bilinen)].tail(AZAMI_YENI)
    try:
        if len(eksik):
            tok, model = tok_model or yukle_model()
            metin = (eksik["baslik"].fillna("") + ". " + eksik["ozet"].fillna("").str[:200]).tolist()
            puan = puanla_metinler(metin, tok, model)
            yeni = pd.DataFrame({"kimlik": eksik["kimlik"].astype(str).to_numpy(), "net_finbert": np.round(puan, 4)})
            eski = pd.concat([eski, yeni], ignore_index=True).drop_duplicates("kimlik", keep="last")
            eski.to_csv(yol, index=False)
            bilinen = dict(zip(eski["kimlik"], eski["net_finbert"]))
        out = df.copy()
        out["net_sozluk"] = out["net"]
        fb = out["kimlik"].astype(str).map(bilinen)
        out["net"] = fb.where(fb.notna(), out["net"]).astype(float)
        out["puanlayici"] = np.where(fb.notna(), "finbert", "sozluk")
        k = out[fb.notna()]
        uyum = float((np.sign(k["net"].round(1)) == np.sign(k["net_sozluk"].round(1))).mean()) if len(k) else None
        durum = {"model": MODEL, "durum": "ok", "puanlanan": int(fb.notna().sum()), "yeni": int(len(eksik)), "sozluk_uyumu": None if uyum is None else round(uyum, 3)}
    except Exception as e:
        out = df
        durum = {"model": MODEL, "durum": "hata", "hata": str(e)[:200]}
    (dizin / DURUM).write_text(json.dumps(durum, ensure_ascii=False), encoding="utf-8")
    return out, durum
