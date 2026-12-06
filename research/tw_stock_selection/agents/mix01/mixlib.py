#!/usr/bin/env python3
"""MIX-01 混和策略共用程式庫。一律 python3 -I -B。規則寫在 PREREG.txt。
- 只讀各題正式產出的 nav_main.csv.gz／trades_main.csv.gz、long_base_v3/base_daily_v3.csv.gz；不重跑任何原題引擎、不重新選格。
- 不寫檔（寫檔由 run.py 決定）；不連網、不呼叫 git、不 import 其他題的程式。
- 成績單口徑抄自 agents/new06/mlib.py（245 日年化、Sharpe×√245、0 利率）；DSR 公式抄自 agents/long_base_v3/longlib.dsr（SRV＝0.25）。
"""
import math
from pathlib import Path
from statistics import NormalDist
import numpy as np
import pandas as pd

AG = Path('/home/user/-/research/tw_stock_selection/agents')
ANN = 245
SRV = 0.25
T_START = pd.Timestamp('2007-12-31')
END = pd.Timestamp('2026-10-22')
TRAIN = ('2008-01', '2019-03'); VALID = ('2019-04', '2026-10'); FULL = ('2008-01', '2026-10')
TRAIN_END = pd.Timestamp('2019-03-31')
BEARS = {'2008': ('2008-01-01', '2008-12-31'), '2011': ('2011-01-01', '2011-12-31'), '2015': ('2015-01-01', '2015-12-31'),
         '2018': ('2018-01-01', '2018-12-31'), '2020上半': ('2020-01-01', '2020-06-30'), '2022': ('2022-01-01', '2022-12-31'),
         '2024-07～2025-04': ('2024-07-01', '2025-04-30')}
CAPITAL = 1e7

# ---------------------------------------------------------------- 成本假設（PREREG 第六節）
C_STOCK = 0.0060      # 股票型成分：每移動 1 元「已投入部分」的單邊成本（手續費 0.04%＋滑價 0.3%＋半跳動點約 0.1%＋賣出稅 0.3% 的買賣平均）
C_CB = 0.0065         # 可轉債成分（滑價 0.5%＋半跳動點＋賣出稅 0.1%）
C_E50 = 0.0020        # 0050（手續費 0.04%＋滑價 0.1%＋賣出稅 0.1% 的買賣平均，取整）
E50_BUY, E50_SELL = 0.0009, 0.0019   # 重建閒置 0050 用的 0050 進出成本（近似原題引擎）

# ---------------------------------------------------------------- 成分（SELECTION.txt 第二節）
# kind：e50＝閒置 0050 需拆；dep＝閒置定存已是本體＋定存；timing＝NEW-06 不拆
COMPS = {
    'S1_SWING01_E_M40':   dict(dir='swing01', col='E_M40', col2='E_M40_x2', e50col='0050', kind='e50', cell='E_M40', c=C_STOCK),
    'S2_SWING02_EI40X':   dict(dir='swing02', col='EI40X', col2='EI40X_x2', e50col='0050', kind='e50', cell='EI40X', c=C_STOCK,
                               official_alt='EI40X_cash', alt_kind='zero'),
    'N1_NEW01_P101_TP120': dict(dir='new01', col='nav_strict', col2='nav_x2', e50col='e50', kind='dep_inv', c=C_CB),
    'N3_NEW03_NDX_K5':    dict(dir='new03', col='NDX_K5', col2='NDX_K5_x2', e50col='0050', kind='e50', cell='NDX_K5', c=C_STOCK),
    'N4_NEW04_FIRST_H20': dict(dir='new04', col='FIRST_H20', col2='FIRST_H20_x2', e50col='e50', kind='e50', cell=None, c=C_STOCK,
                               official_alt='FIRST_H20_cash', alt_kind='zero'),
    'N5_NEW05_A_T20':     dict(dir='new05', col='sel_strict', col2='sel_x2', e50col='e50', kind='dep', cell=None, c=C_STOCK),
    'N6_NEW06_GAPUP':     dict(dir='new06', col='GAPUP', col2='GAPUP__x2', e50col='E50', kind='timing', wcol='GAPUP__w', c=C_E50),
    'N7_NEW07_MULTI_H120': dict(dir='new07', col='MULTI_H120', col2='MULTI_H120_x2', e50col='e50', kind='e50', cell=None, c=C_STOCK,
                                official_alt='MULTI_H120_cash', alt_kind='zero'),
    'N9_NEW09_FIRST_H20': dict(dir='new09', col='sel_strict', col2='sel_x2', e50col='e50', kind='e50', cell=None, c=C_STOCK,
                               official_alt='sel_idle_dep', alt_kind='dep'),
}
ORDER = list(COMPS)
# 原 FINDINGS 公布的平均股票（投入）部位（重建品質檢查；全期）
REPORTED_STOCKFRAC = {'S1_SWING01_E_M40': 0.585, 'S2_SWING02_EI40X': 0.575, 'N7_NEW07_MULTI_H120': 0.71, 'N9_NEW09_FIRST_H20': 0.146,
                      'N5_NEW05_A_T20': 0.110, 'N1_NEW01_P101_TP120': 0.706}
# 勘誤敏感度：分段年化差（百分點），PREREG 第八節
ERRATA_DELTA = {'N1_NEW01_P101_TP120': {'train': +0.08, 'valid': -0.37},
                'N5_NEW05_A_T20': {'train': -0.24, 'valid': -0.05},
                'N9_NEW09_FIRST_H20': {'train': 0.0, 'valid': +0.12}}
SURGE_FILE = AG / 'long_base_v3' / 'base_daily_v3.csv.gz'
REF_FILE = AG / 'new09' / 'nav_main.csv.gz'     # e50（判定用 0050 含息）、cash（一年期定存）


# ================================================================ 讀取
def _read_nav(path):
    d = pd.read_csv(path)
    dc = 'date' if 'date' in d.columns else d.columns[0]
    d[dc] = pd.to_datetime(d[dc]); return d.set_index(dc).sort_index()


def load_real():
    ref = _read_nav(REF_FILE)
    IDX = set()
    raw = {}
    for k, c in COMPS.items():
        d = _read_nav(AG / c['dir'] / 'nav_main.csv.gz'); raw[k] = d; IDX |= set(d.index)
    IDX |= set(ref.index)
    IDX = pd.DatetimeIndex(sorted(i for i in IDX if T_START <= i <= END))
    comps = {}
    for k, c in COMPS.items():
        d = raw[k]
        o = dict(start=max(d[c['col']].dropna().index[0], T_START))
        for nm, col in (('nav', c['col']), ('nav2', c['col2']), ('e50', c['e50col'])):
            s = d[col].dropna(); o[nm] = s.reindex(IDX).ffill()
            if d[c['col']].dropna().index[0] < T_START:     # NEW-01 起於 2007-12-28：取 2007-12-31 值為起點
                o[nm] = s.reindex(s.index.union(IDX)).ffill().reindex(IDX)
        if 'official_alt' in c:
            o['alt'] = d[c['official_alt']].dropna().reindex(IDX).ffill()
        if c['kind'] == 'dep_inv':
            o['invested'] = d['invested'].reindex(d.index.union(IDX)).ffill().reindex(IDX)
        if c['kind'] == 'timing':
            o['w'] = d[c['wcol']].reindex(IDX).ffill()
        if c['kind'] in ('e50', 'dep'):
            t = pd.read_csv(AG / c['dir'] / 'trades_main.csv.gz')
            if c.get('cell'):
                t = t[t['cell'] == c['cell']]
            o['trades'] = t[['ent_date', 'exit_date', 'cost', 'proceeds']].copy()
        comps[k] = o
    e50 = ref['e50'].reindex(IDX).ffill()
    dep = ref['cash'].reindex(IDX).ffill()
    sg = pd.read_csv(SURGE_FILE, parse_dates=['date']).set_index('date')['navC']
    sg = sg.reindex(sg.index.union(IDX)).bfill(limit=1).reindex(IDX).ffill()   # 2007-12-31 取 2008-01-02 值（當日報酬 0）
    return dict(IDX=IDX, comps=comps, e50=e50, dep=dep, surge=sg)


# ================================================================ 合成資料（乾跑專用；不讀任何真實檔）
def make_synth(seed=20261206):
    rng = np.random.default_rng(seed)
    IDX = pd.bdate_range('2007-12-31', '2026-10-22')
    T = len(IDX)
    r50 = rng.normal(0.0004, 0.013, T); r50[0] = 0
    e50 = pd.Series(1e7 * np.cumprod(1 + r50), IDX)
    rd = np.full(T, 0.012 / ANN); rd[0] = 0
    dep = pd.Series(1e7 * np.cumprod(1 + rd), IDX)
    sg = pd.Series(1e6 * np.cumprod(1 + 0.9 * r50 + rng.normal(0.0003, 0.008, T)), IDX)
    comps, truth = {}, {}
    for i, (k, c) in enumerate(COMPS.items()):
        start = pd.Timestamp('2014-04-30') if k.startswith('S') else T_START
        t0 = IDX.get_indexer([start])[0] if start in IDX else int(np.searchsorted(IDX, start))
        o = dict(start=IDX[t0])
        if c['kind'] == 'timing':
            w = np.zeros(T); cur = 0.0
            for t in range(T):
                if t % 21 == 1 and rng.random() < 0.3:
                    cur = 1.0 - cur
                w[t] = cur
            r = np.r_[0, w[:-1] * r50[1:] + (1 - w[:-1]) * rd[1:]]
            nav = pd.Series(1e7 * np.cumprod(1 + r), IDX)
            o.update(nav=nav, nav2=nav * (1 - 1e-6 * np.arange(T)), e50=e50, w=pd.Series(w, IDX))
            truth[k] = np.zeros(T); comps[k] = o; continue
        idle50 = c['kind'] == 'e50'
        ridx = r50 if idle50 else rd
        # 合成交易：最多 10 檔、持有 20～60 日、股票日報酬＝β×0050＋雜訊
        nav = np.full(T, np.nan); v50 = np.full(T, np.nan); cash = 1e7; pos = []; trades = []
        nav[t0] = 1e7; v50[t0] = 1e7; v = 1e7
        for t in range(t0 + 1, T):
            v *= (1 + ridx[t])
            sret = 0.8 * r50[t] + rng.normal(0.0002, 0.02, 10)
            for p in pos:
                p['val'] *= (1 + sret[p['slot']])
            flow = 0.0
            keep = []
            for p in pos:
                if t >= p['exit']:
                    pr = p['val'] * 0.995; flow += pr
                    trades.append(dict(ent_date=IDX[p['ent']].strftime('%Y-%m-%d'), exit_date=IDX[t].strftime('%Y-%m-%d'), cost=p['cost'], proceeds=pr))
                else:
                    keep.append(p)
            pos = keep
            tot = v + sum(p['val'] for p in pos)
            used = {p['slot'] for p in pos}
            for s in range(10):
                if s not in used and rng.random() < 0.05 and t < T - 2:
                    cst = tot / 10.0
                    flow -= cst
                    pos.append(dict(slot=s, ent=t, exit=t + int(rng.integers(20, 61)), cost=cst, val=cst * 0.996))
            if flow < 0:
                v -= (-flow) * (1 + (E50_SELL if idle50 else 0))
            else:
                v += flow * (1 - (E50_BUY if idle50 else 0))
            v50[t] = v
            nav[t] = v + sum(p['val'] for p in pos)
        for p in pos:   # 期末未平倉：同真實檔 open_end，以最後估值記在最後一日
            trades.append(dict(ent_date=IDX[p['ent']].strftime('%Y-%m-%d'), exit_date=IDX[-1].strftime('%Y-%m-%d'), cost=p['cost'], proceeds=p['val']))
        nav = pd.Series(nav, IDX); f = pd.Series(v50, IDX) / nav
        o.update(nav=nav, nav2=nav * (1 - 1e-6 * np.arange(T)), e50=e50, trades=pd.DataFrame(trades))
        if c['kind'] == 'dep_inv':
            o['invested'] = 1 - f
        if 'official_alt' in c:
            o['alt'] = nav   # 合成：只測流程
        truth[k] = f.to_numpy()
        comps[k] = o
    return dict(IDX=IDX, comps=comps, e50=e50, dep=dep, surge=sg), truth


# ================================================================ 拆分
def recon_idle(nav, idx_series, trades, idle50=True):
    """由交易明細重建閒置部位比例 f(t)（PREREG 第四節）。nav、idx_series 已對齊同一日曆。"""
    IDX = nav.index
    navv = nav.to_numpy(dtype=float); I = idx_series.to_numpy(dtype=float)
    T = len(IDX)
    ent = pd.to_datetime(trades['ent_date']); ex = pd.to_datetime(trades['exit_date'])
    pos_e = IDX.searchsorted(ent.values); pos_x = IDX.searchsorted(ex.fillna(pd.Timestamp('2100-01-01')).values)
    out_flow = np.zeros(T + 1); in_flow = np.zeros(T + 1); openc = np.zeros(T + 2)
    np.add.at(out_flow, np.minimum(pos_e, T), trades['cost'].to_numpy(dtype=float))
    np.add.at(in_flow, np.minimum(pos_x, T), trades['proceeds'].to_numpy(dtype=float))
    np.add.at(openc, np.minimum(pos_e, T), 1); np.add.at(openc, np.minimum(pos_x, T), -1)
    nopen = np.cumsum(openc)[:T]
    f = np.full(T, np.nan)
    t0 = int(np.flatnonzero(np.isfinite(navv))[0])
    v = navv[t0]; f[t0] = 1.0 if nopen[t0] == 0 else min(1.0, max(0.0, 1 - out_flow[t0] / navv[t0]))
    cb, cs = (E50_BUY, E50_SELL) if idle50 else (0.0, 0.0)
    for t in range(t0 + 1, T):
        R = I[t] / I[t - 1] if I[t - 1] > 0 else 1.0
        net = in_flow[t] - out_flow[t]
        net = net * (1 - cb) if net > 0 else net * (1 + cs)
        v = v * R + net * math.sqrt(R)
        if nopen[t] <= 0:
            v = navv[t]
        v = min(max(v, 0.0), navv[t])
        f[t] = v / navv[t]
    return pd.Series(f, IDX)


def bodies(D):
    """回傳 dict：body（嚴）、body2（×2）日報酬 DataFrame、F 閒置比例 DataFrame、diag。"""
    IDX = D['IDX']; rdep = D['dep'].pct_change().fillna(0.0)
    B, B2, F, diag = {}, {}, {}, {}
    for k, c in COMPS.items():
        o = D['comps'][k]
        r = o['nav'].pct_change(); r2 = o['nav2'].pct_change()
        live = IDX > o['start']
        if c['kind'] == 'e50':
            f = recon_idle(o['nav'], o['e50'], o['trades'], idle50=True)
            r50 = o['e50'].pct_change()
            fl = f.shift(1)
            rb = r - fl * (r50 - rdep); rb2 = r2 - fl * (r50 - rdep)
            if 'alt' in o:
                ra = o['alt'].pct_change()
                rz = r - fl * (r50 - (0.0 if c['alt_kind'] == 'zero' else rdep))
                diag[k] = dict(alt=c['official_alt'], alt_kind=c['alt_kind'], recon=rz.where(live), official=ra.where(live))
        elif c['kind'] == 'dep_inv':
            f = (1 - o['invested']).clip(0, 1); rb, rb2 = r, r2
        elif c['kind'] == 'dep':
            f = recon_idle(o['nav'], D['dep'], o['trades'], idle50=False); rb, rb2 = r, r2
        else:
            f = pd.Series(0.0, IDX); rb, rb2 = r, r2
        B[k] = rb.where(live); B2[k] = rb2.where(live); F[k] = f.where(IDX >= o['start'])
    return pd.DataFrame(B), pd.DataFrame(B2), pd.DataFrame(F), diag


def apply_errata(Bdf, IDX):
    """勘誤敏感度：把指定成分的訓練／驗證段年化加上 ERRATA_DELTA（分段常數日漂移，近似）。"""
    B = Bdf.copy()
    for k, dl in ERRATA_DELTA.items():
        if k not in B:
            continue
        for seg, (a, b) in (('train', TRAIN), ('valid', VALID)):
            d = dl[seg] / 100.0
            if d == 0:
                continue
            m = (IDX >= pd.Period(a, 'M').to_timestamp()) & (IDX <= pd.Period(b, 'M').to_timestamp(how='end'))
            r = B.loc[m, k]
            g = float((1 + r.fillna(0)).prod()); n = int(r.notna().sum())
            cagr = g ** (ANN / n) - 1
            adj = ((1 + cagr + d) / (1 + cagr)) ** (1 / ANN) - 1
            B.loc[m, k] = (1 + r) * (1 + adj) - 1
    return B


# ================================================================ 權重法（PREREG 第五節）
def train_window(R, cols):
    st = max(R[c].first_valid_index() for c in cols)
    X = R.loc[(R.index > st) & (R.index <= TRAIN_END), cols].dropna()
    return X


def w_equal(cols, R=None):
    return pd.Series(1.0 / len(cols), cols)


def w_invvol(cols, R):
    X = train_window(R, cols); s = X.std(ddof=1)
    w = 1 / s; return w / w.sum()


def w_erc(cols, R):
    from scipy.optimize import minimize
    X = train_window(R, cols); S = X.cov().to_numpy() * ANN; n = len(cols)
    def obj(y):
        return 0.5 * y @ S @ y - np.sum(np.log(y)) / n
    def grad(y):
        return S @ y - 1 / (n * y)
    y0 = 1 / np.sqrt(np.diag(S)); y0 = y0 / y0.sum()
    res = minimize(obj, y0, jac=grad, method='L-BFGS-B', bounds=[(1e-10, None)] * n, options=dict(maxiter=5000, ftol=1e-15, gtol=1e-12))
    w = res.x / res.x.sum()
    return pd.Series(w, cols)


def w_minvar(cols, R, cap=0.40):
    from scipy.optimize import minimize
    X = train_window(R, cols); S = X.cov().to_numpy() * ANN; n = len(cols)
    cap = max(cap, 1.0 / n)
    res = minimize(lambda w: w @ S @ w, np.full(n, 1 / n), jac=lambda w: 2 * S @ w, method='SLSQP',
                   bounds=[(0.0, cap)] * n, constraints=[dict(type='eq', fun=lambda w: w.sum() - 1)], options=dict(maxiter=1000, ftol=1e-14))
    w = np.clip(res.x, 0, cap); w = w / w.sum()
    return pd.Series(w, cols)


METHODS = {'W1_EW': (w_equal, None), 'W2_INVVOL': (w_invvol, None), 'W3_ERC': (w_erc, None), 'W4_MINVAR40': (w_minvar, None),
           'W5_EW_IDLE_GAPUP': (w_equal, 'gapup'), 'W6_EW_IDLE_0050': (w_equal, 'e50')}


def weight_table(method, cols, R, IDX, avail_start):
    """各可得集合（依成分起始日）的目標權重；回傳 {集合起始日: Series}。"""
    fn = METHODS[method][0]
    starts = sorted({avail_start[c] for c in cols})
    tab = {}
    for s in starts:
        cs = [c for c in cols if avail_start[c] <= s]
        tab[s] = fn(cs, R) if len(cs) > 1 else pd.Series(1.0, cs)
    return tab


# ================================================================ 組合模擬
def rebal_mask(IDX):
    m = pd.Series(IDX, IDX).groupby(IDX.to_period('M')).transform('max') == pd.Series(IDX, IDX)
    m = m.to_numpy().copy(); m[0] = True
    return m


def simulate(R, F, cols, wtab, cost_rate, avail_start, overlay=None, gap_w=None, r50=None, rdep=None, n6w=None, cmult=1.0, capital=CAPITAL):
    """月底收盤再平衡到目標權重，月內各子帳戶隨自身報酬漂移。overlay：None／'gapup'／'e50'（閒置合併後放 0050 的比例 g）。
    成本：再平衡 Σ|Δa_i|×(1−F_i)×c_i（NEW-06 的 c 乘上當日 0050 權重）；overlay 0050 部位變動 ×C_E50。×cmult。不槓桿、不放空。"""
    IDX = R.index; T = len(IDX); K = len(cols)
    Rv = R[cols].to_numpy(dtype=float); Fv = F[cols].fillna(0.0).to_numpy(dtype=float)
    Rv = np.where(np.isfinite(Rv), Rv, 0.0)
    cr = np.array([cost_rate[c] for c in cols], float)
    is6 = np.array([c.startswith('N6_') for c in cols])
    st = np.array([avail_start[c] for c in cols], dtype='datetime64[ns]')
    RB = rebal_mask(IDX)
    keys = sorted(wtab)
    if overlay == 'gapup':
        g = gap_w.fillna(0.0).to_numpy(dtype=float)
    elif overlay == 'e50':
        g = np.ones(T)
    else:
        g = np.zeros(T)
    ex = (r50.fillna(0.0).to_numpy() - rdep.fillna(0.0).to_numpy()) if overlay else np.zeros(T)
    n6 = n6w.fillna(0.0).to_numpy(dtype=float) if n6w is not None else np.zeros(T)
    nav = np.full(T, np.nan); nav[0] = capital
    A = np.zeros((T, K)); a = np.zeros(K)
    contrib = np.zeros((T, K)); reb_cost = np.zeros(T); ov_cost = np.zeros(T); H = np.zeros(T); turn = np.zeros(T)
    def target(t):
        d = IDX[t]
        k = [s for s in keys if s <= d][-1]
        w = wtab[k]
        out = np.zeros(K)
        for i, c in enumerate(cols):
            if c in w.index:
                out[i] = w[c]
        return out
    a = target(0); A[0] = a; H[0] = g[0] * float(a @ Fv[0])
    for t in range(1, T):
        reff = Rv[t] + g[t - 1] * Fv[t - 1] * ex[t]
        pr = float(a @ reff)
        contrib[t] = a * reff
        nav[t] = nav[t - 1] * (1 + pr)
        a = a * (1 + reff) / (1 + pr) if (1 + pr) > 0 else a
        Hn = g[t] * float(a @ Fv[t])
        if overlay:
            c_ov = C_E50 * cmult * abs(Hn - H[t - 1])
            ov_cost[t] = c_ov; nav[t] *= (1 - c_ov)
        H[t] = Hn
        if RB[t]:
            tg = target(t)
            ce = np.where(is6, C_E50 * n6[t], cr * (1 - Fv[t]))
            c_rb = cmult * float(np.abs(tg - a) @ ce)
            reb_cost[t] = c_rb; turn[t] = float(np.abs(tg - a).sum()); nav[t] *= (1 - c_rb); a = tg
            H[t] = g[t] * float(a @ Fv[t])
        A[t] = a
    assert np.all(A >= -1e-12) and np.all(A.sum(1) <= 1 + 1e-9), '權重違反不槓桿、不放空'
    return dict(nav=pd.Series(nav, IDX), A=pd.DataFrame(A, IDX, cols), contrib=pd.DataFrame(contrib, IDX, cols),
                reb_cost=pd.Series(reb_cost, IDX), turn=pd.Series(turn, IDX), ov_cost=pd.Series(ov_cost, IDX), H=pd.Series(H, IDX))


# ================================================================ 成績單
def dsr(sr_ann, n_obs, n_trials, skew=0.0, kurt=3.0, sr_var_ann=SRV):
    nd = NormalDist(); sr = sr_ann / math.sqrt(ANN)
    if n_trials <= 1:
        e_max = 0.0
    else:
        v = sr_var_ann / ANN; gm = 0.5772156649
        e_max = math.sqrt(v) * ((1 - gm) * nd.inv_cdf(1 - 1 / n_trials) + gm * nd.inv_cdf(1 - 1 / (n_trials * math.e)))
    den = math.sqrt(max(1e-12, 1 - skew * sr + (kurt - 1) / 4 * sr * sr))
    return float(nd.cdf((sr - e_max) * math.sqrt(n_obs - 1) / den))


def _bounds(idx, a, b):
    pa, pb = pd.Period(a, 'M'), pd.Period(b, 'M')
    w = idx[(idx >= pa.to_timestamp()) & (idx <= pb.to_timestamp(how='end'))]
    pre = idx[idx < w[0]]
    return (pre[-1] if len(pre) else w[0]), w[0], w[-1]


def win(nav, a, b, n_trials=1):
    nav = pd.Series(nav).dropna().astype(float)
    d0, w0, w1 = _bounds(nav.index, a, b)
    s = nav.loc[d0:w1]; r = s.pct_change().iloc[1:]; n = len(r)
    gg = float((1 + r).prod()); cagr = gg ** (ANN / n) - 1 if gg > 0 else -1.0
    dd = s / s.cummax() - 1; tr = dd.idxmin(); pk = s.loc[:tr].idxmax()
    sd = float(r.std(ddof=1)); sh = float(r.mean() / sd * math.sqrt(ANN)) if sd > 0 else float('nan')
    sk, ku = float(r.skew()), float(r.kurt() + 3)
    return dict(base=str(d0.date()), end=str(w1.date()), n_days=n, total_ret=gg - 1, CAGR=cagr, maxDD=float(dd.min()), dd_peak=str(pk.date()),
                dd_trough=str(tr.date()), sharpe=sh, vol=sd * math.sqrt(ANN), skew=sk, kurt=ku,
                dsr=dsr(sh, n, n_trials, sk, ku) if np.isfinite(sh) else float('nan'), n_trials=int(n_trials))


def bears(nav):
    nav = pd.Series(nav).dropna().astype(float); o = {}
    for k, w in BEARS.items():
        if nav.index[0] > pd.Timestamp(w[0]):
            o[k] = None; continue
        s = nav.loc[:w[1]]
        pre = s.loc[:pd.Timestamp(w[0]) - pd.Timedelta(days=1)]
        s = s.loc[w[0]:]
        if len(pre):
            s = pd.concat([pre.iloc[-1:], s])
        dd = s / s.cummax() - 1
        o[k] = dict(mdd=float(dd.min()), seg_ret=float(s.iloc[-1] / s.iloc[0] - 1))
    return o


def yearly(nav):
    nav = pd.Series(nav).dropna().astype(float); ye = nav.groupby(nav.index.year).last(); prev = nav.iloc[0]; out = {}
    for y, v in ye.items():
        out[int(y)] = float(v / prev - 1); prev = v
    return out


def judge(m, b, m2=None):
    """K1～K3（驗證段）；m、b 為 win() 結果；m2 為成本×2。"""
    k1 = m['sharpe'] > b['sharpe']; k2 = m['maxDD'] >= b['maxDD'] + 0.10; k3 = m['CAGR'] >= b['CAGR'] - 0.05
    out = dict(K1=bool(k1), K2=bool(k2), K3=bool(k3))
    if m2 is not None:
        out['K4'] = bool(m2['sharpe'] > b['sharpe'] and m2['maxDD'] >= b['maxDD'] + 0.10 and m2['CAGR'] >= b['CAGR'] - 0.05)
    return out


def period_mask(IDX, a, b):
    return (IDX >= pd.Period(a, 'M').to_timestamp()) & (IDX <= pd.Period(b, 'M').to_timestamp(how='end'))


def risk_contrib(A, R, cols, a, b):
    m = period_mask(R.index, a, b)
    w = A.loc[m, cols].mean().to_numpy(); X = R.loc[m, cols].fillna(0.0)
    S = X.cov().to_numpy(); tot = float(w @ S @ w)
    rc = w * (S @ w) / tot if tot > 0 else np.full(len(cols), np.nan)
    return {c: dict(avg_w=float(w[i]), risk_contrib=float(rc[i])) for i, c in enumerate(cols)}
