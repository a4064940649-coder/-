#!/usr/bin/env python3
"""MON-26 獨立重算 LONG-S20（不 import s20long.py／run_long_s20.py）。python3 -I -B m1_rerun.py
只 import 引擎：longtool（panel、surge_rt、simulate_lt、COSTS）與其內 s10lib.make_signal_s10／variant_S。
特徵（D、B2 的 k_n、μ、σ、NPOS12）、規則套用、重新起跑、統計、選格、V1～V4、P3、空頭全部自己寫（pandas rolling，與研究員的 sliding window 不同寫法）。
輸出 m1_out.json、m1_log.txt（同資料夾）。"""
import sys, json, time, math, gc
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
A = HERE.parent; AG = A.parent
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T
from longtool import s10lib, K, COSTS
LOG = []
def log(*a):
    s = time.strftime('%H:%M:%S') + ' ' + ' '.join(str(x) for x in a); print(s, flush=True); LOG.append(s)

P, U = T.panel(); T._set_version('v3')
RT = T.surge_rt('B2')
log('panel', P.T, len(P.COLS))
# ---------------- 營收（自己讀原檔：同一來源 REV_CSV，上市優先去重）
rev_csv = K.S71.stlib.REV_CSV
r = pd.read_csv(rev_csv, dtype={'code': str}, parse_dates=['month'])
r['pri'] = (r['market'] != 'sii').astype(int)
r = r.sort_values(['month', 'code', 'pri']).drop_duplicates(['month', 'code'], keep='first')
R = r.pivot(index='month', columns='code', values='revenue_k_twd').sort_index()
R.index = pd.PeriodIndex(R.index, freq='M')
R = R.reindex(pd.period_range(R.index.min(), R.index.max(), freq='M')).reindex(columns=list(P.COLS))
R = R.where(R > 0)
log('revenue', str(R.index.min()), str(R.index.max()))
BRK = pd.Period('2013-01', 'M')

def jump(y, n):
    a = R.loc[pd.Period(f'{y}-01', 'M'):pd.Period(f'{y}-{n:02d}', 'M')].sum(min_count=n)
    b = R.loc[pd.Period(f'{y-1}-{13-n:02d}', 'M'):pd.Period(f'{y-1}-12', 'M')].sum(min_count=n)
    return np.log(a / b)

def kn(n):  # 只用 2008～2013 年第 n 個月以前的營收
    pri = pd.concat([jump(y, n) for y in range(2008, 2013)], axis=1)
    a = jump(2013, n) - pri.median(axis=1, skipna=True)
    a[pri.notna().sum(axis=1) < 3] = np.nan
    return np.exp(a.clip(lower=0))

def feats(D):
    # 第 1 版用 pandas rolling（線上演算法）：3443 2021-10 的 μ÷σ 恰好等於 MS67 門檻（原 S20 分位數就是它），rolling 浮點誤差把它判成「不到」。
    # 改成逐窗兩段式（先算平均再算離差平方和；同原 s20lib 的數學定義），自己用 numpy 寫。
    W = D.shift(1)                                   # 視窗 D(m-24..m-1)
    A = D.to_numpy(float); M, N = A.shape
    mu = np.full((M, N), np.nan); sd = np.full((M, N), np.nan)
    for i in range(24, M):
        w = A[i - 24:i]; f = np.isfinite(w).all(axis=0)
        m_ = w.mean(axis=0); s_ = np.sqrt(((w - m_) ** 2).sum(axis=0) / 23); sc_ = np.abs(w).mean(axis=0)
        ok_ = f & (s_ > 1e-9 * (sc_ + 1e-12))
        mu[i] = np.where(ok_, m_, np.nan); sd[i] = np.where(ok_, s_, np.nan)
    mu = pd.DataFrame(mu, index=D.index, columns=D.columns); sd = pd.DataFrame(sd, index=D.index, columns=D.columns)
    pos = (W > 0).astype(float).where(W.notna())
    npos = pos.rolling(12, min_periods=12).sum()
    return mu, sd, npos

Dm = R - R.shift(12); Dm[Dm.index.year == 2013] = np.nan
MUm, SGm, NPm = feats(Dm)
MU, SG, NP = MUm.copy(), SGm.copy(), NPm.copy()
KN = {}
for n in (1, 2, 3):
    k = kn(n); KN[n] = k
    kv = k.reindex(R.columns)
    Ra = R.copy(); pre = Ra.index < BRK
    Ra.loc[pre] = Ra.loc[pre].mul(kv.fillna(1.0), axis=1)
    D2 = Ra - Ra.shift(12)
    D2.loc[D2.index.year == 2013, kv.isna().to_numpy()] = np.nan
    a, b, c = feats(D2)
    rows = (R.index == pd.Period(f'2013-{n:02d}', 'M')) if n < 3 else (R.index >= pd.Period('2013-03', 'M'))
    MU.loc[rows] = a.loc[rows]; SG.loc[rows] = b.loc[rows]; NP.loc[rows] = c.loc[rows]
MS = MU / SG
FEAT = dict(MS=MS, MU=(MU > 0).astype(float).where(MU.notna()), NPOS12=NP)
log('features; k non-null', {n: int(KN[n].notna().sum()) for n in KN})
RULES = {'MS33': ('MS', '>=', -0.005505430893077396), 'MS50': ('MS', '>=', 0.23619318639113435), 'MS67': ('MS', '>=', 0.48267890943270125),
         'MU': ('MU', '>', 0.5), 'NP6': ('NPOS12', '>=', 6.0), 'NP8': ('NPOS12', '>=', 8.0), 'NP9': ('NPOS12', '>=', 9.0),
         'LOW': ('MS', '<', 0.23619318639113435)}
CAND = ['MS33', 'MS50', 'MS67', 'MU', 'NP6', 'NP8', 'NP9']
CELLS = ['CUR'] + CAND + ['LOW']

def keep(rid, m, c):
    f, op, th = RULES[rid]; v = FEAT[f].at[m, c]
    if not np.isfinite(v): return False
    return v >= th if op == '>=' else (v > th if op == '>' else v < th)

SG0 = {s: s10lib.make_signal_s10(P, U, RT, shift=s) for s in range(4)}
log('signals ready')
# 特徵摘要：F1（位移 0）留下比例
sg = SG0[0]; kf = {}
tr = [(pd.Period(x['month'], 'M'), c) for x in sg['info'] for c in x['targets'] if pd.Period(x['month'], 'M') <= pd.Period('2018-11', 'M')]
va = [(pd.Period(x['month'], 'M'), c) for x in sg['info'] for c in x['targets'] if pd.Period(x['month'], 'M') >= pd.Period('2018-12', 'M')]
nan_t = sum(1 for m, c in tr + va if not np.isfinite(FEAT['MS'].at[m, c]) or not np.isfinite(FEAT['NPOS12'].at[m, c]))
for rid in RULES:
    kf[rid] = dict(train=float(np.mean([keep(rid, m, c) for m, c in tr])), valid=float(np.mean([keep(rid, m, c) for m, c in va])))
log('F1 targets train', len(tr), 'valid', len(va), 'feature nan', nan_t, json.dumps(kf))

def build(cell, s, fresh):
    sg = SG0[s]
    S2, ekw = s10lib.variant_S(sg, 'E0'); assert not ekw
    if cell == 'CUR' and not fresh: return S2, 0
    sig = sg['sig'].copy(); rank = sg['rank'].copy(); nrem = 0
    for x in sg['info']:
        m = pd.Period(x['month'], 'M'); k = x['k']
        if fresh and m < pd.Period('2018-12', 'M'):
            sig[k, :] = False; rank[k, :] = np.nan; continue
        if cell != 'CUR':
            for c in x['targets']:
                if not keep(cell, m, c):
                    j = P.ci[c]; sig[k, j] = False; rank[k, j] = np.nan; nrem += 1
    S2 = dict(S2); S2['sig'] = sig; S2['rank'] = rank
    return S2, nrem

def sim(S2, cap, block=None):
    return T.simulate_lt(P, S2, U, cost=COSTS['strict'], capital=cap, cap_pct=0.05, sat_w=0.7, sizing='W10', lock=False, band=0.10, slots=10,
                         ndiv=None, idle='e50', H=None, min_frac=0.5, block=(block or {}))

SEGS = {'TR': ('2008-01', '2018-12'), 'VA': ('2019-01', '2026-10'), 'H1': ('2008-01', '2015-06'), 'H2': ('2015-07', '2018-12'),
        'V1': ('2019-01', '2023-12'), 'V2': ('2024-01', '2026-10'), 'FULL': ('2008-01', '2026-10'), 'D5': ('2010-03', '2018-12')}
BEARS = {'2008': ('2008-01-01', '2008-12-31'), '2011': ('2011-01-01', '2011-12-31'), '2015': ('2015-01-01', '2015-12-31'), '2018': ('2018-01-01', '2018-12-31'),
         '2020H1': ('2020-01-01', '2020-06-30'), '2022': ('2022-01-01', '2022-12-31'), '2024-07~2025-04': ('2024-07-01', '2025-04-30')}
def mdd(x): return float((x / np.maximum.accumulate(x) - 1).min())
def stats(nav):
    idx = nav.index; x = nav.to_numpy(float); o = {}
    for k, (a, b) in SEGS.items():
        st = pd.Period(a, 'M').start_time; en = pd.Period(b, 'M').end_time
        w = np.flatnonzero((idx >= st) & (idx <= en)); i0 = max(w[0] - 1, 0); i1 = w[-1]
        o[k] = dict(cagr=(x[i1] / x[i0]) ** (245 / (i1 - i0)) - 1, mdd=mdd(x[i0:i1 + 1]))
    for k, (a, b) in BEARS.items():
        w = np.flatnonzero((idx >= pd.Timestamp(a)) & (idx <= pd.Timestamp(b))); o['B' + k] = mdd(x[w[0]:w[-1] + 1])
    o['full_cal'] = (x[-1] / x[0]) ** (365.25 / (idx[-1] - idx[0]).days) - 1
    return o

REF = pd.read_csv(A / 'nav_paths_v3.csv.gz', index_col=0, parse_dates=True)
PATHS = [(s, c) for s in range(4) for c in (6e5, 8e5, 1e6, 1.5e6, 2e6)]
pk = lambda s, c: f'{int(c/1e4)}萬|+{s}'
OUT = {'cont': {}, 'fresh': {}}; MAXREL = {'cont': 0.0, 'fresh': 0.0}; LG = {}; NAVM = {}
for mode in ('cont', 'fresh'):
    if mode == 'fresh':
        S2, _ = build('CUR', 0, True); n, lg, _ = sim(S2, 1e6)
        g = float(n.loc[:'2018-12-31'].iloc[-1]) / 1e6
        assert len(lg) == 0 or pd.Timestamp(lg['ent_date'].min()) >= pd.Timestamp('2019-01-01')
        log('fresh scale', g, 'first entry', str(pd.Timestamp(lg['ent_date'].min()).date()))
        OUT['fresh_scale'] = g
    for cell in CELLS:
        OUT[mode][cell] = {}
        for s, cap in PATHS:
            S2, nrem = build(cell, s, mode == 'fresh')
            n, lg, _ = sim(S2, cap / g if mode == 'fresh' else cap)
            ref = REF[f'{mode}|{cell}|{pk(s, cap)}'].dropna()
            rel = float((n.round(2).reindex(ref.index) / ref - 1).abs().max())
            MAXREL[mode] = max(MAXREL[mode], rel)
            o = stats(n); o['n_trades'] = int(len(lg)); o['nrem'] = nrem
            OUT[mode][cell][pk(s, cap)] = o
            if (s, cap) == (0, 1e6): LG[f'{mode}|{cell}'] = lg; NAVM[f'{mode}|{cell}'] = n
        gc.collect(); log(mode, cell, 'done; maxrel so far', MAXREL[mode])
KEYS = [pk(s, c) for s, c in PATHS]
col = lambda mode, c, seg, key='cagr': np.array([OUT[mode][c][k][seg][key] if isinstance(OUT[mode][c][k][seg], dict) else OUT[mode][c][k][seg] for k in KEYS])
def summ(d): return dict(npos=int((d > 1e-9).sum()), med=float(np.median(d)), min=float(d.min()), max=float(d.max()))
RES = {'maxrel_vs_nav_paths': MAXREL, 'keep_frac': kf, 'F1_n': [len(tr), len(va)], 'F1_feature_nan': nan_t}
RES['train'] = {c: summ((col('cont', c, 'TR') - col('cont', 'CUR', 'TR')) * 100) for c in CAND + ['LOW']}
order = sorted(CAND, key=lambda c: (RES['train'][c]['med'], RES['train'][c]['npos'], kf[c]['train']), reverse=True)
FZ = order[0]; RES['order'] = order; RES['FZ'] = FZ
RES['T0'] = bool(RES['train'][FZ]['med'] >= 1 and RES['train'][FZ]['npos'] >= 14)
for seg in ('H1', 'H2', 'D5', 'VA', 'FULL', 'V1', 'V2'):
    RES['cont_pair_' + seg] = {c: summ((col('cont', c, seg) - col('cont', 'CUR', seg)) * 100) for c in CAND + ['LOW']}
RES['D5_order'] = sorted(CAND, key=lambda c: (RES['cont_pair_D5'][c]['med'], RES['cont_pair_D5'][c]['npos']), reverse=True)
RES['fresh_VA'] = {c: summ((col('fresh', c, 'VA') - col('fresh', 'CUR', 'VA')) * 100) for c in CAND + ['LOW']}
RES['fresh_med_VA'] = {c: float(np.median(col('fresh', c, 'VA'))) for c in CELLS}
RES['fresh_V1V2'] = {seg: {c: summ((col('fresh', c, seg) - col('fresh', 'CUR', seg)) * 100) for c in CAND + ['LOW']} for seg in ('V1', 'V2')}
RES['V4'] = {c: {b: summ((col('fresh', c, 'B' + b) - col('fresh', 'CUR', 'B' + b)) * 100) for b in ('2020H1', '2022', '2024-07~2025-04')} for c in CAND + ['LOW']}
RES['V4_diff_of_medians'] = {c: {b: float((np.median(col('fresh', c, 'B' + b)) - np.median(col('fresh', 'CUR', 'B' + b))) * 100) for b in ('2020H1', '2022', '2024-07~2025-04')} for c in ['NP6', 'MS33']}
RES['bears_cont'] = {c: {b: summ((col('cont', c, 'B' + b) - col('cont', 'CUR', 'B' + b)) * 100) for b in BEARS} for c in CAND + ['LOW']}
RES['bears_cont_CURmed'] = {b: float(np.median(col('cont', 'CUR', 'B' + b))) for b in BEARS}
def p3(mode, seg):
    med = {c: float(np.median(col(mode, c, seg))) for c in ['CUR'] + CAND}
    fm = float(np.median(list(med.values())))
    return dict(CUR=med['CUR'], fam=fm, P3=(med['CUR'] - fm) * 100, rank=1 + sum(v > med['CUR'] for k, v in med.items() if k != 'CUR'))
RES['P3'] = {s: p3('cont', s) for s in ('TR', 'VA', 'H1', 'H2', 'V1', 'V2', 'FULL', 'D5')}; RES['P3']['VA_fresh'] = p3('fresh', 'VA')
RES['main_path'] = {m: {c: {s: OUT[m][c][pk(0, 1e6)][s] for s in ('TR', 'VA', 'FULL', 'full_cal')} | dict(n_trades=OUT[m][c][pk(0, 1e6)]['n_trades'], fullmdd=OUT[m][c][pk(0, 1e6)]['FULL']['mdd']) for c in CELLS} for m in ('cont', 'fresh')}
# V3：自己挑最賺 5 筆（已平倉）
def top5(lg):
    x = lg[lg['why'] != 'open_end'].sort_values('pnl', ascending=False).head(5)
    return x
RES['V3'] = {}
for c in [FZ] + (['MS33'] if FZ != 'MS33' else []):
    blk = {}; names = []
    for lg in (LG[f'fresh|{c}'], LG['fresh|CUR']):
        for rr in top5(lg).itertuples():
            iv = (int(rr.ent_t), int(rr.exit_t))
            if iv not in blk.setdefault(int(rr.j), []): blk[int(rr.j)].append(iv)
            names.append((str(rr.code), str(pd.Timestamp(P.IDX[rr.ent_t]).date()), round(float(rr.pnl))))
    d = []
    for s, cap in PATHS:
        v = []
        for cell in ('CUR', c):
            S2, _ = build(cell, s, True); n, _, _ = sim(S2, cap / g, blk); v.append(stats(n)['VA']['cagr'])
        d.append((v[1] - v[0]) * 100)
    RES['V3'][c] = dict(union=sorted(set(P.COLS[j] for j in blk)), names=names, **summ(np.array(d)))
    log('V3', c, RES['V3'][c])
# 主路徑集中度（連續，NP6 vs CUR）＋逐年
def bycode(lg): return lg.groupby('code')['pnl'].sum()
for c in ('NP6', 'MS33', 'LOW'):
    a = bycode(LG[f'cont|{c}']); b = bycode(LG['cont|CUR'])
    d = a.reindex(a.index.union(b.index)).fillna(0) - b.reindex(a.index.union(b.index)).fillna(0)
    tot = float(NAVM[f'cont|{c}'].iloc[-1] - NAVM['cont|CUR'].iloc[-1])
    ds = d.sort_values()
    RES[f'conc_{c}'] = dict(total_nav_diff=tot, total_pnl_diff=float(d.sum()), top3=[(k, float(v)) for k, v in ds.head(3).items()],
                            top1_share=float(ds.iloc[0] / d.sum()), top3_share=float(ds.head(3).sum() / d.sum()))
    ya = NAVM[f'cont|{c}'].groupby(NAVM[f'cont|{c}'].index.year).last(); yb = NAVM['cont|CUR'].groupby(NAVM['cont|CUR'].index.year).last()
    ra = ya / ya.shift(1).fillna(1e6) - 1; rb = yb / yb.shift(1).fillna(1e6) - 1
    RES[f'yearly_diff_{c}'] = {int(y): float((ra[y] - rb[y]) * 100) for y in ra.index}
RES['top5_cont_CUR'] = [(str(r.code), round(float(r.pnl))) for r in top5(LG['cont|CUR']).itertuples()]
RES['top5_cont_NP6'] = [(str(r.code), round(float(r.pnl))) for r in top5(LG['cont|NP6']).itertuples()]
json.dump(RES, open(HERE / 'm1_out.json', 'w'), ensure_ascii=False, indent=1, default=str)
(HERE / 'm1_log.txt').write_text('\n'.join(LOG) + '\n')
log('written')
