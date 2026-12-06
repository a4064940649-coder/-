#!/usr/bin/env python3
"""LONG-S133B 共用：S133 籌碼確認層中「董監質押 PLEDGE」「內部人轉讓事前申報 PDSELL」兩訊號的 16 格，搬到 longtool 長期引擎。
一律 python3 -I -B；只讀，不寫檔；不連網。規格見 PREREG.txt。

和原 s133lib.py 的關係：
  - nscore、chip_score、bad_mask、trial_id 四個函式逐字複製（run 程式啟動時用 ast 與 s133lib.py 原檔比對，不同就停）。
  - build_chips_long 的 PLEDGE（PLV、PCH）、PDSELL（PD30、PD90、PDPCT90）計算逐行照原 build_chips（同一套「公開日 < 訊號日」、
    60 天期限、PCH＝3 個資料月前、申報只取市場交易類、PDPCT90 分母＝外資檔 k 之前最近月底的 issued_shares），只差：
    (1) 讀全部年檔（原 _read 只讀 2013 起的年檔；本題要 2008 起），(2) 訊號列取自長期引擎（make_signal_s10 位移 0～3），
    (3) 不算 FH／DSNET（已由 LONG-S133 做）。
  - 三種用法改寫成 longtool 的 selector／size 掛勾（make_selector），規則與原 make_overlay 相同（與 LONG-S133 s133long.make_selector 同一寫法）。
"""
import glob
from pathlib import Path
import numpy as np, pandas as pd
from scipy.special import ndtri

HERE = Path(__file__).resolve().parent
AG = HERE.parent
META = AG.parent / 'raw/ext_ownership/upstream_tsd/data/meta'
MKT_TRADE = {'general', 'block', 'afterhours', 'auction'}

# 16 格（原 S133 GRID 中 PLEDGE、PDSELL 兩訊號的部分，順序與原檔相同）
GRID = []
for sig, ths in (('PLEDGE', [('PLV', 'ge', 40.0), ('PLV', 'ge', 60.0), ('PCH', 'ge', 10.0)]),
                 ('PDSELL', [('PD30', 'ge', 1.0), ('PD90', 'ge', 1.0), ('PDPCT90', 'ge', 0.5)])):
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
    i130, f2 = _read_all('insider_holding/irb130_*.csv.gz')
    i130 = i130[i130['market'] == 'sii'].copy()
    i130['published'] = pd.to_datetime(i130['published']); i130['ym'] = pd.PeriodIndex(i130['data_ym'], freq='M')
    pdx, f3 = _read_all('insider_predeclare/insider_predeclare_*.csv.gz', usecols=['market', 'declare_date', 'stock_id', 'method', 'shares'])
    pdx = pdx[(pdx['market'] == 'sii') & pdx['method'].fillna('').str.split('+').apply(lambda s: all(x in MKT_TRADE for x in s))].copy()
    pdx['declare_date'] = pd.to_datetime(pdx['declare_date']); pdx['shares'] = pd.to_numeric(pdx['shares'], errors='coerce').fillna(0.0)
    return dict(fh=fh, i130=i130, pd=pdx, files=dict(foreign_holding=f1, irb130=f2, insider_predeclare=f3))


def build_chips_long(P, ks, raw):
    """回傳 {k: {'PLV','PCH','PD30','PD90','PDPCT90': N 向量}}。計算逐行同原 s133lib.build_chips 的 S3、S4 段（iss_f 取法同原 S1 段）。"""
    cols = pd.Index([str(c) for c in P.COLS])
    fh, i130, pdx = raw['fh'], raw['i130'], raw['pd']
    FI = fh.pivot_table(index='date', columns='stock_id', values='issued_shares', aggfunc='last').reindex(columns=cols)
    fdates = FI.index
    PLp = i130.pivot_table(index='ym', columns='stock_id', values='ds_pledged_pct', aggfunc='last').reindex(columns=cols)
    pub130 = i130.groupby('ym')['published'].max()
    pdx = pdx[pdx['stock_id'].isin(set(cols))]
    out = {}; meta = {}
    for k in sorted(set(int(x) for x in ks)):
        D = pd.Timestamp(P.IDX[k])
        v = {}
        # 分母用：外資檔 k 之前最近一個月底的發行股數（原 S1 段：j >= 1 即取 FI.loc[e1]，不受 45 天條件限制）
        j = int(np.searchsorted(fdates.values, D.to_datetime64(), side='left')) - 1      # 最近一個 < D 的月底
        iss_f = np.full(len(cols), np.nan)
        e1s = None
        if j >= 1:
            e1 = fdates[j]
            e1s = str(e1.date())
            iss_f = FI.loc[e1].to_numpy(float)
        # S3 質押水準與 3 個月變化
        okm = pub130[pub130 < D]
        plv = np.full(len(cols), np.nan); pch = np.full(len(cols), np.nan)
        ymS = pubS = None; pch_ok = False
        if len(okm):
            ym = okm.index.max()
            ymS, pubS = str(ym), str(okm.loc[ym].date())
            if (D - okm.loc[ym]).days <= 60:
                plv = PLp.loc[ym].to_numpy(float)
                if (ym - 3) in PLp.index:
                    pch = plv - PLp.loc[ym - 3].to_numpy(float)
                    pch_ok = bool(pub130.loc[ym - 3] < D)
        v['PLV'], v['PCH'] = plv, pch
        # S4 事前申報（市場交易類）
        lastpd = None
        for L, nm in ((30, 'PD30'), (90, 'PD90')):
            w = pdx[(pdx['declare_date'] < D) & (pdx['declare_date'] >= D - pd.Timedelta(days=L))]
            cnt = w.groupby('stock_id').size().reindex(cols).fillna(0.0).to_numpy(float)
            v[nm] = cnt
            if L == 90:
                lastpd = str(w['declare_date'].max().date()) if len(w) else None
                sh = w.groupby('stock_id')['shares'].sum().reindex(cols).fillna(0.0).to_numpy(float)
                v['PDPCT90'] = np.where(iss_f > 0, sh / np.where(iss_f > 0, iss_f, np.nan) * 100, np.where(sh > 0, np.nan, 0.0))
        out[k] = v
        meta[k] = dict(date=str(D.date()), fh_e1=e1s, pl_ym=ymS, pl_pub=pubS, pch_prev_pub_before=pch_ok, pd_last=lastpd)
    return out, meta


# ---------------------------------------------------------------- 三種用法 → longtool 掛勾（同 LONG-S133 s133long.make_selector）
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
