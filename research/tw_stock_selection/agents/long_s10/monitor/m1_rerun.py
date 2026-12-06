#!/usr/bin/env python3
"""MON-22 稽核 LONG-S10：獨立重算（python3 -I -B m1_rerun.py）。
不 import 研究員程式（s10long.py／run_long_s10.py），也不 import 原 S10 的 make_signal_s10／variant_S。
只用引擎 longtool（panel、surge_rt、simulate_lt＝原引擎副本）、cslib.ins15_mask_row（15 日期限資料規則）。
訊號（L_MA、前 10 名＋RET20>10%、E0／R10／R15／R30／MA20／MANO／DMA60 的 X、RQ 名單）、60／20 日均線、RET20、分段統計、配對差、標籤、名次、P3、
七段空頭、集中度、禁買、DSR 全部自己寫。輸出 m1_out.json、m1_log.txt。
"""
import sys, json, math, time, resource
from pathlib import Path
from statistics import NormalDist
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
TOP = HERE.parent
AG = TOP.parent
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T                                            # noqa: E402

LOG = open(HERE / 'm1_log.txt', 'w')
T0 = time.time()


def log(*a):
    s = f'[{time.time() - T0:6.1f}s {round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)}MB] ' + ' '.join(str(x) for x in a)
    print(s, flush=True); LOG.write(s + '\n'); LOG.flush()


P, U = T.panel(); T._set_version('v3')
RT = T.surge_rt('B2')
G = P.G
ANN = 245
log('panel', P.T, P.N, P.IDX[P.t0].date(), P.IDX[-1].date())

# ---------------------------------------------------------------- 自己算均線、RET20，對面板核對（B3 前視）
ma60 = pd.DataFrame(G).rolling(60, min_periods=60).mean().to_numpy()
ma20 = pd.DataFrame(G).rolling(20, min_periods=20).mean().to_numpy()
with np.errstate(invalid='ignore'):
    F60 = G > ma60
    F20 = G > ma20
    R20 = np.full(G.shape, np.nan); R20[20:] = G[20:] / G[:-20] - 1
t0 = P.t0
chk = dict(F60_diff=int((F60[t0:] != P.F_MA60[t0:]).sum()),
           RET20_maxdiff=float(np.nanmax(np.abs(R20[t0:] - P.RET20[t0:]))) if hasattr(P, 'RET20') else None,
           RET20_nan_mismatch=int((np.isnan(R20[t0:]) != np.isnan(P.RET20[t0:])).sum()))
log('前視核對', chk)
traded = np.isfinite(P.C) & (P.C > 0)


# ---------------------------------------------------------------- 自寫訊號
def build_signal(shift):
    S, av = RT['S'], RT['av']
    sig = np.zeros((P.T, P.N), bool); rank = np.full((P.T, P.N), np.nan)
    X = {k: np.zeros((P.T, P.N), bool) for k in ('E0', 'R10', 'R15', 'R30', 'MA20', 'MANO')}
    info = []; RQ = {}
    for m in S.index:
        k0 = av[m]
        if k0 >= P.T or k0 < 61:
            continue
        s = S.loc[m].to_numpy()
        if int((U[k0] & np.isfinite(s)).sum()) < 50:
            continue
        k = k0 + shift
        if k >= P.T:
            continue
        s = T.cslib.ins15_mask_row(P, m, k, s)
        fin = U[k] & np.isfinite(s)
        okm = fin & F60[k]
        idx = np.flatnonzero(okm)
        lma = idx[np.argsort(-s[idx], kind='stable')]
        pool = lma[:10]
        tgt = pool[R20[k, pool] > 0.10][:10]
        sig[k, tgt] = True; rank[k, tgt] = s[tgt]; RQ[k] = set(int(j) for j in tgt)
        for key, n in (('E0', 20), ('R10', 10), ('R15', 15), ('R30', 30)):
            X[key][k, :] = True; X[key][k, lma[:n]] = False
        thr = s[lma[19]] if len(lma) >= 20 else -np.inf
        ss = np.where(np.isfinite(s), s, -np.inf)
        hi = fin & (ss >= thr)
        X['MANO'][k, :] = ~hi
        X['MA20'][k, :] = ~(hi & F20[k])
        info.append(dict(month=str(m), k=int(k), sig_date=str(P.IDX[k].date()), n_tgt=int(len(tgt)), targets=[str(P.COLS[j]) for j in tgt]))
    sr = np.zeros(P.T, bool); sr[[x['k'] for x in info]] = True
    X['DMA60'] = X['E0'] | (~F60 & traded)
    X['DMA60_lit'] = X['E0'] | ~F60
    return dict(sig=sig, rank=rank, info=info, RQ=RQ, sigrows=sr, SD=None, max_hold=None), X


EXITS = ['E0', 'R10', 'R15', 'R30', 'MA20', 'MANO', 'DMA60', 'TS15', 'TS25', 'TS15M', 'RQ6']
ENG = {'E0': ('E0', {}), 'R10': ('R10', {}), 'R15': ('R15', {}), 'R30': ('R30', {}), 'MA20': ('MA20', {}), 'MANO': ('MANO', {}),
       'DMA60': ('DMA60', {}), 'DMA60_lit': ('DMA60_lit', {}), 'TS15': ('E0', dict(trail=0.15, trail_daily=True)),
       'TS25': ('E0', dict(trail=0.25, trail_daily=True)), 'TS15M': ('E0', dict(trail=0.15, trail_daily=False)), 'RQ6': ('E0', dict(requal=6))}
CELLS = {'W10_70': 'W10', 'WN_70': 'WN'}
SHIFTS = [0, 1, 2, 3]; CAPS = [6e5, 8e5, 1e6, 1.5e6, 2e6]
PATHS = [(s, c) for s in SHIFTS for c in CAPS]
COST = {'strict': dict(T.COSTS['strict']), 'x125': dict(cmult=1.25, xslip=0.003, oddx=0.0), 'x2': dict(T.COSTS['strict_x2'])}
SIGS = {s: build_signal(s) for s in SHIFTS}
log('訊號', {s: len(SIGS[s][0]['info']) for s in SHIFTS})


def run(eid, cell, shift=0, cap=1e6, cost='strict', min_frac=0.5, block=None, version='v3'):
    T._set_version(version)
    S0, X = SIGS[shift]; xk, kw = ENG[eid]
    S = dict(S0); S['X'] = X[xk]
    nav, lg, st = T.simulate_lt(P, S, U, cost=COST[cost], capital=cap, cap_pct=0.05, sat_w=0.7, sizing=CELLS[cell], lock=False, band=0.10,
                                slots=10, ndiv=None, idle='e50', H=None, min_frac=min_frac, block=(block or {}), **kw)
    T._set_version('v3')
    return nav, lg, st


# ---------------------------------------------------------------- 自寫統計
IDX = P.IDX[t0:P.T]
SEGS = {'TR': ('2008-01', '2018-12'), 'VA': ('2019-01', '2026-10'), 'H1': ('2008-01', '2015-06'), 'H2': ('2015-07', '2018-12'),
        'V1': ('2019-01', '2023-12'), 'V2': ('2024-01', '2026-10'), 'FULL': ('2008-01', '2026-10'), 'D5': ('2010-03', '2018-12')}
BEARS = {'2008': ('2008-01-01', '2008-12-31'), '2011': ('2011-01-01', '2011-12-31'), '2015': ('2015-01-01', '2015-12-31'),
         '2018': ('2018-01-01', '2018-12-31'), '2020上半': ('2020-01-01', '2020-06-30'), '2022': ('2022-01-01', '2022-12-31'),
         '2024-07～2025-04': ('2024-07-01', '2025-04-30')}


def seg_bounds(a, b):
    first = pd.Period(a, 'M').start_time; last = pd.Period(b, 'M').end_time
    w = np.flatnonzero((IDX >= first) & (IDX <= last))
    return (w[0] - 1 if w[0] > 0 else w[0]), w[-1]


SB = {k: seg_bounds(*v) for k, v in SEGS.items()}
BB = {k: (np.flatnonzero(IDX >= pd.Timestamp(a))[0], np.flatnonzero(IDX <= pd.Timestamp(b))[-1]) for k, (a, b) in BEARS.items()}


def mdd(x):
    return float(np.min(x / np.maximum.accumulate(x) - 1))


def stats(nav):
    x = np.asarray(nav, float)
    o = {}
    for k, (i0, i1) in SB.items():
        o[k] = dict(cagr=(x[i1] / x[i0]) ** (ANN / (i1 - i0)) - 1, mdd=mdd(x[i0:i1 + 1]))
    o['bears'] = {k: mdd(x[i0:i1 + 1]) for k, (i0, i1) in BB.items()}
    return o


def dsr(nav, seg, n):
    i0, i1 = SB[seg]
    x = np.asarray(nav, float)[i0:i1 + 1]
    r = pd.Series(x[1:] / x[:-1] - 1)
    sr = r.mean() / r.std(ddof=1)
    sk = r.skew(); ku = r.kurt() + 3
    nd = NormalDist(); v = 0.25 / ANN; g = 0.5772156649
    em = math.sqrt(v) * ((1 - g) * nd.inv_cdf(1 - 1 / n) + g * nd.inv_cdf(1 - 1 / (n * math.e)))
    den = math.sqrt(max(1e-12, 1 - sk * sr + (ku - 1) / 4 * sr * sr))
    return nd.cdf((sr - em) * math.sqrt(len(r) - 1) / den)


def lab(d, eps=1e-9):
    npos = int((d > eps).sum()); med = float(np.median(d))
    l = '好' if (npos >= 15 and med >= 2) else ('差' if (npos <= 5 and med <= -2) else '差不多')
    return dict(npos=npos, med=med, label=l)


def blab(d, eps=1e-9):
    n = int((d > eps).sum()); med = float(np.median(d))
    l = '較淺' if (n >= 15 and med >= 1) else ('較深' if (n <= 5 and med <= -1) else '差不多')
    return dict(n=n, med=med, label=l)


# ---------------------------------------------------------------- 主口徑 11 出場＋DMA60_lit × 2 格 × 20 條
navfile = pd.read_csv(TOP / 'nav_paths_v3.csv.gz', index_col=0, parse_dates=True)
R = json.load(open(TOP / 'results.json'))
ST = {}; MAINLG = {}; MAINNAV = {}; navdiff = 0.0; ncmp = 0
base = pd.read_csv(AG / 'long_base_v3' / 'base_daily_v3.csv.gz', index_col=0, parse_dates=True)['navC']
for eid in EXITS + ['DMA60_lit']:
    for cell in CELLS:
        lst = []
        for (s, c) in PATHS:
            nav, lg, st = run(eid, cell, s, c)
            lst.append(stats(nav.to_numpy()))
            col = f'{eid}|{cell}|{int(c / 1e4)}萬|+{s}'
            if col in navfile.columns:
                navdiff = max(navdiff, float(np.abs(nav.round(2).to_numpy() - navfile[col].to_numpy()).max())); ncmp += 1
            if (s, c) == (0, 1e6):
                MAINLG[(eid, cell)] = lg; MAINNAV[(eid, cell)] = nav
        ST[(eid, cell)] = lst
    log('組', eid, '完成；目前與 nav 檔最大差（元）', navdiff, '比對欄數', ncmp)
A0 = float((MAINNAV[('E0', 'W10_70')].round(2) - base.round(2)).abs().max())
log('C1 E0×W10_70 主路徑對 base_daily_v3 最大差（元）', A0)


def col(eid, cell, seg, key='cagr', S=None):
    S = S or ST
    return np.array([x[seg][key] for x in S[(eid, cell)]])


OUT = dict(check_ma=chk, nav_vs_file_max_abs=navdiff, nav_cols_compared=ncmp, C1_base_max_abs=A0)
# 路徑中位數與配對差
med = {}; pairs = {}; dds = {}
maxd_lab = 0.0; lab_mis = []
for cell in CELLS:
    for seg in SEGS:
        for e in EXITS + ['DMA60_lit']:
            med[f'{e}|{cell}|{seg}'] = float(np.median(col(e, cell, seg)))
            if e == 'E0':
                continue
            d = (col(e, cell, seg) - col('E0', cell, seg)) * 100
            dd = (col(e, cell, seg, 'mdd') - col('E0', cell, seg, 'mdd')) * 100
            L = lab(d); Ld = blab(dd)
            pairs[f'{e}|{cell}|{seg}'] = L; dds[f'{e}|{cell}|{seg}'] = dict(n=int((dd > 1e-9).sum()), med=float(np.median(dd)))
            rk = R['labels']['v3'][e][cell][seg] if e != 'DMA60_lit' else R['labels_DMA60_lit'][cell][seg]
            maxd_lab = max(maxd_lab, abs(rk['ret']['med'] - L['med']), abs(rk['dd']['med'] - float(np.median(dd))))
            if rk['ret']['label'] != L['label'] or rk['ret']['npos'] != L['npos'] or rk['dd']['nshallow'] != int((dd > 1e-9).sum()):
                lab_mis.append(f'{e}|{cell}|{seg}')
OUT['labels_maxdiff_pp'] = maxd_lab; OUT['labels_mismatch'] = lab_mis
log('配對差對 results 最大差（pp）', maxd_lab, '標籤／條數不符', lab_mis)
# 路徑中位數對 results.paths
mx = 0.0
for k, v in med.items():
    e, cell, seg = k.split('|')
    mx = max(mx, abs(R['paths']['v3'][f'{e}|{cell}'][seg]['cagr_median'] - v) * 100)
OUT['path_median_maxdiff_pp'] = mx; log('路徑中位數對 results 最大差（pp）', mx)
# 主判定
good = lambda e, seg: all(pairs[f'{e}|{c}|{seg}']['label'] == '好' for c in CELLS)
NEW = [e for e in EXITS if e != 'E0']
cand_TR = [e for e in NEW if good(e, 'TR')]; cand_D5 = [e for e in NEW if good(e, 'D5')]
mano = '長期確認' if (good('MANO', 'TR') and good('MANO', 'VA')) else ('長期不確認：好處只在 2019 年後' if good('MANO', 'VA') else '長期不支持：建議撤銷「可選」')
OUT['verdict'] = dict(cand_TR=cand_TR, cand_D5=cand_D5, MANO=mano, TR_max_med={c: max((pairs[f'{e}|{c}|TR']['med'], e) for e in NEW) for c in CELLS})
log('判定', OUT['verdict'])
# 家族 P3 與名次
fam = {}
for cell in CELLS:
    for seg in ('TR', 'VA', 'FULL', 'D5', 'H1', 'H2', 'V1', 'V2'):
        m = {e: med[f'{e}|{cell}|{seg}'] for e in EXITS}
        md = {e: float(np.median(col(e, cell, seg, 'mdd'))) for e in EXITS}
        fm = float(np.median(list(m.values())))
        fam[f'{cell}|{seg}'] = dict(E0=m['E0'] * 100, fam_med=fm * 100, P3=(m['E0'] - fm) * 100, rank=1 + sum(1 for e in EXITS if e != 'E0' and m[e] > m['E0']),
                                    rank_mdd=1 + sum(1 for e in EXITS if e != 'E0' and md[e] > md['E0']), min=min(m, key=m.get), max=max(m, key=m.get))
OUT['family'] = fam
for k in ('W10_70|TR', 'W10_70|VA', 'WN_70|TR', 'WN_70|VA'):
    log('P3', k, {a: (round(b, 3) if isinstance(b, float) else b) for a, b in fam[k].items()})
# 七段空頭（新出場減 E0）
bears = {}
for cell in CELLS:
    for e in NEW + ['DMA60_lit']:
        for b in BEARS:
            v = np.array([x['bears'][b] for x in ST[(e, cell)]]); v0 = np.array([x['bears'][b] for x in ST[('E0', cell)]])
            bears[f'{e}|{cell}|{b}'] = blab((v - v0) * 100)
    for b in BEARS:
        bears[f'E0|{cell}|{b}|median'] = float(np.median([x['bears'][b] for x in ST[('E0', cell)]])) * 100
mxb = 0.0
for cell in CELLS:
    for e in NEW:
        for b in BEARS:
            mxb = max(mxb, abs(R['bears'][cell][e][b]['vsE0']['med'] - bears[f'{e}|{cell}|{b}']['med']))
OUT['bears'] = bears; OUT['bears_maxdiff_pp'] = mxb
log('七段 MANO W10', {b: (round(bears[f'MANO|W10_70|{b}']['med'], 2), bears[f'MANO|W10_70|{b}']['n']) for b in BEARS})
log('七段 MANO WN', {b: (round(bears[f'MANO|WN_70|{b}']['med'], 2), bears[f'MANO|WN_70|{b}']['n']) for b in BEARS})
log('七段對 results 最大差（pp）', mxb)
# DMA60 與 DMA60_lit 是否完全相同
same = {cell: all(np.array_equal(col('DMA60', cell, s), col('DMA60_lit', cell, s)) for s in SEGS) for cell in CELLS}
lgsame = {cell: MAINLG[('DMA60', cell)][['j', 'ent_t', 'exit_t', 'why']].equals(MAINLG[('DMA60_lit', cell)][['j', 'ent_t', 'exit_t', 'why']]) for cell in CELLS}
OUT['DMA60_vs_lit_identical_stats'] = same; OUT['DMA60_vs_lit_main_trades_identical'] = lgsame
log('DMA60 主口徑 vs 原字面', same, lgsame)
# S57 D_MA
s57 = pd.read_csv(AG / 'long_s57' / 'nav_main.csv.gz', usecols=['date', 'v3_strict|D_MA'], index_col=0, parse_dates=True)['v3_strict|D_MA']
OUT['DMA60_W10_vs_S57_DMA_cents'] = float((MAINNAV[('DMA60', 'W10_70')].round(2) - s57.round(2)).abs().max())
log('DMA60×W10_70 對 LONG-S57 D_MA 最大差（元）', OUT['DMA60_W10_vs_S57_DMA_cents'])

# ---------------------------------------------------------------- MANO 集中度、禁買、分段
conc = {}; blk = {}
for cell in CELLS:
    a = MAINLG[('MANO', cell)].groupby('code')['pnl'].sum(); b = MAINLG[('E0', cell)].groupby('code')['pnl'].sum()
    d = a.sub(b, fill_value=0.0); tot = float(d.sum()); ds = d.sort_values(ascending=False)
    conc[cell] = dict(total=tot, top=[(k, float(v)) for k, v in ds.head(5).items()], share_2408=float(d.get('2408', 0) / tot), share_top3=float(ds.head(3).sum() / tot))
    sb = {}
    for e in ('E0', 'MANO'):
        lg = MAINLG[(e, cell)]; x = lg[lg['why'] != 'open_end'].sort_values('pnl', ascending=False).head(5)
        bl = {}
        for r in x.itertuples():
            bl.setdefault(int(r.j), []).append((int(r.ent_t), int(r.exit_t)))
        n, _, _ = run(e, cell, block=bl); sb[e] = stats(n.to_numpy()); sb[e + '_codes'] = [str(c) for c in x['code']]
    blk[cell] = dict(codes_E0=sb['E0_codes'], codes_MANO=sb['MANO_codes'],
                     **{f'd_{s}': (sb['MANO'][s]['cagr'] - sb['E0'][s]['cagr']) * 100 for s in ('TR', 'VA', 'FULL')})
OUT['MANO_conc'] = conc; OUT['MANO_block5'] = blk
log('MANO 集中度', {c: (round(conc[c]['total'] / 1e4), round(conc[c]['share_2408'], 3), round(conc[c]['share_top3'], 3), conc[c]['top'][:3]) for c in CELLS})
log('MANO 禁買 5 筆後差（pp）', blk)
OUT['MANO_V1_V2'] = {f'{c}|{s}': pairs[f'MANO|{c}|{s}'] for c in CELLS for s in ('V1', 'V2')}
log('MANO V1/V2', OUT['MANO_V1_V2'])

# ---------------------------------------------------------------- DSR（主路徑）
D = {}
for e in ('E0', 'MANO', 'TS15M', 'MA20', 'DMA60', 'TS15'):
    for cell in CELLS:
        n = MAINNAV[(e, cell)].to_numpy()
        D[f'{e}|{cell}'] = {f'{seg}|N{N}': dsr(n, seg, N) for seg in ('VA', 'TR', 'FULL') for N in (4355, 4375, 4377, 2768)}
OUT['dsr'] = D
mxd = 0.0
for k, v in D.items():
    rr = R['reports'][k]['train_valid']
    mxd = max(mxd, abs(rr['驗證_2019-01～2026-10']['dsr'] - v['VA|N4375']), abs(rr['訓練_2008-01～2018-12']['dsr'] - v['TR|N4375']))
OUT['dsr_maxdiff'] = mxd
log('DSR VA N4375', {k: round(v['VA|N4375'], 4) for k, v in D.items()}, '對 results 最大差', mxd)
log('DSR VA N4355／N2768（E0 W10）', D['E0|W10_70']['VA|N4355'], D['E0|W10_70']['VA|N2768'])

# ---------------------------------------------------------------- MANO 與 E0 敏感度（x1.25、x2、v2、mf055）W10_70 驗證段
sens = {}
for nm, kw in (('x125', dict(cost='x125')), ('x2', dict(cost='x2')), ('v2', dict(version='v2')), ('mf055', dict(min_frac=0.55))):
    for cell in ('W10_70',):
        v = {}
        for e in ('E0', 'MANO'):
            v[e] = [stats(run(e, cell, s, c, **kw)[0].to_numpy()) for (s, c) in PATHS]
        for seg in ('TR', 'VA'):
            d = (np.array([x[seg]['cagr'] for x in v['MANO']]) - np.array([x[seg]['cagr'] for x in v['E0']])) * 100
            sens[f'{nm}|{cell}|{seg}'] = lab(d)
    log('敏感度', nm, {k: v for k, v in sens.items() if k.startswith(nm)})
OUT['MANO_sens'] = sens
json.dump(OUT, open(HERE / 'm1_out.json', 'w'), ensure_ascii=False, indent=1, default=str)
log('完成')
