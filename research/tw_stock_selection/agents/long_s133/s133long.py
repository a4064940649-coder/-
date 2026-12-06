#!/usr/bin/env python3
"""LONG-S133 共用：S133 籌碼確認層（只取外資持股 FH、董監持股淨增減 DSNET 兩訊號的 16 格），搬到 longtool 長期引擎。
一律 python3 -I -B；只讀，不寫檔；不連網。規格見 PREREG.txt。

和原 s133lib.py 的關係：
  - nscore、chip_score、bad_mask、trial_id 四個函式逐字複製（run 程式啟動時用 ast 與 s133lib.py 原檔比對，不同就停）。
  - build_chips_long 的 FH、DSNET 兩段計算逐行照原 build_chips（同一套「公開日 < 訊號日」、45 天／60 天期限、連續 3 個資料月），
    只差：(1) 讀全部年檔（原 _read 只讀 2013 起的年檔；本題要 2008 起），(2) 訊號列取自長期引擎（make_signal_s10 位移 0～3），
    (3) 不算 PLEDGE／PDSELL（不在本題範圍）。
  - 三種用法改寫成 longtool 的 selector／size 掛勾（make_selector），規則與原 make_overlay 相同（見 PREREG 第三節）。
"""
import glob
from pathlib import Path
import numpy as np, pandas as pd
from scipy.special import ndtri

HERE = Path(__file__).resolve().parent
AG = HERE.parent
META = AG.parent / 'raw/ext_ownership/upstream_tsd/data/meta'

# 16 格（原 S133 GRID 中 FH、DSNET 兩訊號的部分，順序與原檔相同）
GRID = []
for sig, ths in (('FH', [('FH', 'le', -0.5), ('FH', 'le', -1.0), ('FH', 'le', -2.0)]),
                 ('DSNET', [('DSNET', 'le', -0.1), ('DSNET', 'le', -0.5), ('DSNET', 'le', -1.0)])):
    for th in ths:
        GRID.append(('excl', sig, th))
    for lam in (0.25, 0.5, 1.0):
        GRID.append(('rerank', sig, lam))
    for a in (0.25, 0.5):
        GRID.append(('tilt', sig, a))
assert len(GRID) == 16


def trial_id(mode, sig, param):
    if mode == 'excl':
        return f'excl|{sig}|{param[0]}{"<=" if param[1] == "le" else ">="}{param[2]:g}'
    return f'{mode}|{sig}|{param:g}'


# ---------------------------------------------------------------- 原檔逐字副本（ast 比對）
def nscore(x, mask):
    """橫斷面常態分數：mask 內非缺值的平均名次 → Φ⁻¹((r−0.5)/n)；其他（缺值）＝0；mask 外 nan。"""
    c = np.full(x.shape, np.nan)
    c[mask] = 0.0
    ok = mask & np.isfinite(x)
    n = int(ok.sum())
    if n >= 5:
        r = pd.Series(x[ok]).rank(method='average').to_numpy()
        c[ok] = ndtri((r - 0.5) / n)
    return c


def chip_score(v, sig, fin):
    if sig == 'FH':
        return nscore(v['FH'], fin)
    if sig == 'DSNET':
        return nscore(v['DSNET'], fin)
    if sig == 'PLEDGE':
        return 0.5 * nscore(-v['PLV'], fin) + 0.5 * nscore(-v['PCH'], fin)
    if sig == 'PDSELL':
        return nscore(-v['PDPCT90'], fin)
    raise ValueError(sig)


def bad_mask(v, param):
    col, op, th = param
    x = v[col]
    with np.errstate(invalid='ignore'):
        b = (x <= th) if op == 'le' else (x >= th)
    return b & np.isfinite(x)


# ---------------------------------------------------------------- combo_engine.xs_z 逐字副本（ast 比對）
def xs_z(v, mask, clip=None):
    """橫斷面 z 分數（只在 mask 內計算；mask 外與缺值回傳 nan）。clip＝None 不去極值（預設）：
    去極值會讓最高分的幾檔並列，而選股正好發生在最高分那一端（對帳 R3 實測 ±3 去極值會改變 SURGE 名單）。"""
    z = np.full(v.shape, np.nan)
    ok = mask & np.isfinite(v)
    if ok.sum() < 5:
        return z
    x = v[ok]; sd = x.std()
    if not sd > 0:
        z[ok] = 0.0; return z
    zz = (x - x.mean()) / sd
    z[ok] = np.clip(zz, -clip, clip) if clip else zz
    return z


# ---------------------------------------------------------------- 籌碼資料（嚴格 PIT：公開日 < 訊號日）
def _read_all(pattern, **kw):
    fs = sorted(glob.glob(str(META / pattern)))
    return pd.concat([pd.read_csv(f, dtype={'stock_id': str}, **kw) for f in fs], ignore_index=True), [Path(f).name for f in fs]


def load_raw_long():
    fh, f1 = _read_all('foreign_holding/foreign_holding_*.csv.gz', usecols=['date', 'market', 'stock_id', 'issued_shares', 'foreign_pct'])
    fh = fh[fh['market'] == 'twse'].copy(); fh['date'] = pd.to_datetime(fh['date'])
    i110, f2 = _read_all('insider_holding/irb110_*.csv.gz')
    i110 = i110[i110['market'] == 'sii'].copy()
    i110['published'] = pd.to_datetime(i110['published']); i110['ym'] = pd.PeriodIndex(i110['data_ym'], freq='M')
    return dict(fh=fh, i110=i110, files=dict(foreign_holding=f1, irb110=f2))


def build_chips_long(P, ks, raw):
    """回傳 {k: {'FH': N 向量, 'DSNET': N 向量}}。FH、DSNET 計算逐行同原 s133lib.build_chips。"""
    cols = pd.Index([str(c) for c in P.COLS])
    fh, i110 = raw['fh'], raw['i110']
    FP = fh.pivot_table(index='date', columns='stock_id', values='foreign_pct', aggfunc='last').reindex(columns=cols)
    fdates = FP.index
    i110 = i110.assign(net=i110['ds_increase'] - i110['ds_decrease'])
    NET = i110.pivot_table(index='ym', columns='stock_id', values='net', aggfunc='last').reindex(columns=cols)
    ISS = i110.pivot_table(index='ym', columns='stock_id', values='issued_shares', aggfunc='last').reindex(columns=cols)
    pub110 = i110.groupby('ym')['published'].max()
    out = {}; meta = {}
    for k in sorted(set(int(x) for x in ks)):
        D = pd.Timestamp(P.IDX[k])
        v = {}
        # S1 外資持股月變化
        j = int(np.searchsorted(fdates.values, D.to_datetime64(), side='left')) - 1      # 最近一個 < D 的月底
        fhv = np.full(len(cols), np.nan)
        e1s = None
        if j >= 1:
            e1, e0 = fdates[j], fdates[j - 1]
            e1s = str(e1.date())
            if (D - e1).days <= 45 and (e1.to_period('M') - e0.to_period('M')).n == 1:
                fhv = (FP.loc[e1] - FP.loc[e0]).to_numpy(float)
        v['FH'] = fhv
        # S2 董監淨增減（最新連續 3 個資料月）
        okm = pub110[pub110 < D]
        dn = np.full(len(cols), np.nan)
        ymS = pubS = None
        if len(okm):
            ym = okm.index.max()
            ymS, pubS = str(ym), str(okm.loc[ym].date())
            need = [ym - 2, ym - 1, ym]
            if (D - okm.loc[ym]).days <= 60 and all(x in NET.index for x in need):
                s3 = NET.loc[need].to_numpy(float)
                ok = np.isfinite(s3).all(axis=0)
                iss = ISS.loc[ym].to_numpy(float)
                dn = np.where(ok & (iss > 0), s3.sum(axis=0) / np.where(iss > 0, iss, np.nan) * 100, np.nan)
        v['DSNET'] = dn
        out[k] = v
        meta[k] = dict(date=str(D.date()), fh_e1=e1s, dsnet_ym=ymS, dsnet_pub=pubS)
    return out, meta


# ---------------------------------------------------------------- 三種用法 → longtool 掛勾
def make_selector(P, chips, mode, sig, param, rec):
    """回傳 longtool selector。rec：呼叫端給的空 dict（每次建訊號都新給一個），記錄 nflag、WM（tilt 的目標金額倍數）、每月名單。
    規則（原 make_overlay 逐條）：fin＝股池且 SURGE 有值；o_ma＝站上 60MA 依 SURGE 由高到低（longtool ctx.ranked_ma，stable 排序）。
      excl  ：pool＝o_ma 去掉被標記者後取前 10；tgt＝pool 中 RET20 > 10% 者（最多 10）。缺值不排除。
      rerank：top＝o_ma 前 20；新分數＝z(SURGE)＋λ×c；依新分數（同分以 SURGE）排、取前 10；tgt 同上；買進順序照新分數。
      tilt  ：名單＝原版；WM[(k, j)]＝m（1＋α×clip(c/2,−1,1)，再除以當月名單平均）。
    續抱集合不變（原版 o_ma 前 20 名，selector 只回傳 targets list 時 longtool 沿用原版 keep）。"""
    rec.setdefault('nflag', {}); rec.setdefault('WM', {}); rec.setdefault('tg', {})

    def sel(c):
        k = c.k; s = c.score; fin = c.eligible; o_ma = c.ranked_ma
        r20 = P.RET20[k]
        if mode == 'surge':
            pool = o_ma[:10]
        elif mode == 'tilt':
            pool = o_ma[:10]
        elif mode == 'excl':
            b = bad_mask(chips[k], param)
            rec['nflag'][k] = int(b[o_ma[:20]].sum())
            pool = o_ma[~b[o_ma]][:10]
        elif mode == 'rerank':
            top = o_ma[:20]
            zs = xs_z(s, fin)
            cc = chip_score(chips[k], sig, fin)
            ns = zs[top] + param * cc[top]
            order = top[np.lexsort((-s[top], -ns))]
            pool = order[:10]
        else:
            raise ValueError(mode)
        tgt = pool[r20[pool] > 0.10][:10]
        if mode == 'tilt' and len(tgt):
            cc = chip_score(chips[k], sig, fin)
            mm = 1.0 + param * np.clip(cc[tgt] / 2.0, -1.0, 1.0)
            mm = mm / mm.mean()
            for j, x in zip(tgt, mm):
                rec['WM'][(int(k), int(j))] = float(x)
        rec['tg'][int(k)] = [int(j) for j in tgt]
        if mode in ('surge', 'tilt'):
            assert [int(j) for j in tgt] == [int(j) for j in c.default_targets], '原版名單重算不符'
            return None
        return [int(j) for j in tgt]
    return sel


def make_size(WM):
    """tilt 的 size 掛勾：目標＝引擎自己的 u × m（m 只依訊號日 k 的資料；u 只當金額基準乘常數，符合 longtool README 第十節規則 6）。"""
    def size(c):
        return c.u * WM.get((c.t - 1, c.j), 1.0)
    return size
