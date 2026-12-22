import os

import numpy as np
import pandas as pd

from src.model import temel

SURUM = "lstm-1"
DIZI = 26
GIZLI = 32
DONEM = 60
YIGIN = 128
OGRENME = 3e-3
SABIR = 8
YENIDEN_EGITIM_AY = 24
TEST_EN_ERKEN = pd.Timestamp("2005-01-01")
MIN_EGITIM_ORNEGI = 300
IS_PARCACIGI = int(os.environ.get("DERIN_IS_PARCACIGI", "2"))


def kullanilabilir():
    if os.environ.get("DERIN_MODEL", "1") != "1":
        return False
    import tempfile

    os.environ.setdefault("TORCH_COMPILE_DEBUG_DIR", tempfile.gettempdir())
    try:
        import torch

        torch.optim.Adam([torch.zeros(1, requires_grad=True)])
    except Exception:
        return False
    return True


def diziler(X, sutunlar, ort, std, medyan):
    A = X[sutunlar].ffill().fillna(medyan).to_numpy(dtype=np.float32)
    A = (A - ort) / std
    A = np.nan_to_num(A, nan=0.0, posinf=0.0, neginf=0.0)
    n, f = A.shape
    dolgu = np.zeros((DIZI - 1, f), dtype=np.float32)
    A = np.vstack([dolgu, A])
    idx = np.arange(n)[:, None] + np.arange(DIZI)[None, :]
    return A[idx]


class Ag:
    def __init__(self, ozellik, cikis):
        import torch

        torch.manual_seed(7)
        self.torch = torch
        self.lstm = torch.nn.LSTM(ozellik, GIZLI, batch_first=True)
        self.bas = torch.nn.Sequential(torch.nn.Dropout(0.2), torch.nn.Linear(GIZLI, cikis))
        self.parametreler = list(self.lstm.parameters()) + list(self.bas.parameters())

    def ileri(self, x):
        h, _ = self.lstm(x)
        return self.bas(h[:, -1, :])

    def egitim_modu(self, acik):
        self.lstm.train(acik)
        self.bas.train(acik)


def pinball_kaybi(torch, tahmin, hedef, maske, kantiller):
    fark = hedef.unsqueeze(-1) - tahmin
    q = kantiller.view(1, 1, -1)
    kayip = torch.maximum(q * fark, (q - 1) * fark)
    m = maske.unsqueeze(-1).float()
    return (kayip * m).sum() / (m.sum() * tahmin.shape[-1]).clamp(min=1)


def egit(Xd, Z, M):
    import torch

    torch.set_num_threads(IS_PARCACIGI)
    n_u, n_q = Z.shape[1], len(temel.KANTILLER)
    ag = Ag(Xd.shape[2], n_u * n_q)
    opt = torch.optim.Adam(ag.parametreler, lr=OGRENME, weight_decay=1e-4)
    kq = torch.tensor(temel.KANTILLER, dtype=torch.float32)
    kes = int(len(Xd) * 0.85)
    xe, xv = torch.tensor(Xd[:kes]), torch.tensor(Xd[kes:])
    ze, zv = torch.tensor(np.nan_to_num(Z[:kes]), dtype=torch.float32), torch.tensor(np.nan_to_num(Z[kes:]), dtype=torch.float32)
    me, mv = torch.tensor(M[:kes]), torch.tensor(M[kes:])
    en_iyi, en_iyi_durum, bekle = float("inf"), None, 0
    uretec = np.random.default_rng(7)
    for _ in range(DONEM):
        ag.egitim_modu(True)
        sira = uretec.permutation(len(xe))
        for b in range(0, len(sira), YIGIN):
            i = sira[b : b + YIGIN]
            opt.zero_grad()
            kayip = pinball_kaybi(torch, ag.ileri(xe[i]).view(-1, n_u, n_q), ze[i], me[i], kq)
            kayip.backward()
            torch.nn.utils.clip_grad_norm_(ag.parametreler, 1.0)
            opt.step()
        ag.egitim_modu(False)
        with torch.no_grad():
            v = float(pinball_kaybi(torch, ag.ileri(xv).view(-1, n_u, n_q), zv, mv, kq)) if len(xv) else 0.0
        if v < en_iyi - 1e-4:
            en_iyi, bekle = v, 0
            en_iyi_durum = [p.detach().clone() for p in ag.parametreler]
        else:
            bekle += 1
            if bekle >= SABIR:
                break
    if en_iyi_durum:
        with torch.no_grad():
            for p, d in zip(ag.parametreler, en_iyi_durum):
                p.copy_(d)
    ag.egitim_modu(False)
    return ag


def tahmin_et(ag, Xd, n_u):
    torch = ag.torch
    with torch.no_grad():
        out = ag.ileri(torch.tensor(Xd)).view(-1, n_u, len(temel.KANTILLER)).numpy()
    return np.sort(out, axis=2)


def hazirla(X, hedefler_, ufuklar, olcek_fn):
    sutunlar = [c for c in X.columns if X[c].notna().mean() >= 0.8]
    olcekler = np.column_stack([olcek_fn(X, g) for g in ufuklar.values()])
    Y = np.column_stack([hedefler_[u].to_numpy() for u in ufuklar])
    return sutunlar, olcekler, Y


def bir_kesim(X, sutunlar, olcekler, Y, ufuklar, egitim_maske, test_idx, r):
    medyan = X.loc[egitim_maske, sutunlar].median()
    ort = X.loc[egitim_maske, sutunlar].ffill().fillna(medyan).mean().to_numpy(dtype=np.float32)
    std = X.loc[egitim_maske, sutunlar].ffill().fillna(medyan).std().replace(0, 1).fillna(1).to_numpy(dtype=np.float32)
    Xd_tum = diziler(X, sutunlar, ort, std, medyan)
    tarih = X.index
    ei = np.flatnonzero(egitim_maske)
    taban = np.nanmedian(olcekler[ei], axis=0)
    o = np.where(np.isnan(olcekler), taban, olcekler)
    o = np.maximum(o, 0.7 * taban)
    Z = Y / o
    M = np.zeros_like(Y, dtype=bool)
    for j, g in enumerate(ufuklar.values()):
        M[:, j] = (tarih + pd.Timedelta(days=g) <= r) & ~np.isnan(Y[:, j])
    secim = ei[M[ei].any(axis=1)]
    if len(secim) < MIN_EGITIM_ORNEGI:
        return None
    ag = egit(Xd_tum[secim], Z[secim], M[secim])
    qz = tahmin_et(ag, Xd_tum[test_idx], len(ufuklar))
    return qz * o[test_idx][:, :, None]


def ileri_yuruyen(X, hedefler_, ufuklar, olcek_fn):
    sutunlar, olcekler, Y = hazirla(X, hedefler_, ufuklar, olcek_fn)
    tarih = X.index
    baslangic = max(tarih[0] + pd.DateOffset(years=8), TEST_EN_ERKEN)
    noktalar = []
    r = baslangic
    while r <= tarih[-1]:
        noktalar.append(r)
        r = r + pd.DateOffset(months=YENIDEN_EGITIM_AY)
    Q = np.full((len(tarih), len(ufuklar), len(temel.KANTILLER)), np.nan)
    for i, r in enumerate(noktalar):
        son = noktalar[i + 1] if i + 1 < len(noktalar) else tarih[-1] + pd.Timedelta(days=1)
        test_idx = np.flatnonzero((tarih >= r) & (tarih < son))
        if len(test_idx) == 0:
            continue
        q = bir_kesim(X, sutunlar, olcekler, Y, ufuklar, tarih < r, test_idx, r)
        if q is not None:
            Q[test_idx] = q
    return Q


def son_tahmin(X, hedefler_, ufuklar, olcek_fn):
    sutunlar, olcekler, Y = hazirla(X, hedefler_, ufuklar, olcek_fn)
    r = X.index[-1] + pd.Timedelta(days=1)
    q = bir_kesim(X, sutunlar, olcekler, Y, ufuklar, np.ones(len(X), dtype=bool), np.array([len(X) - 1]), r)
    return None if q is None else q[0]
