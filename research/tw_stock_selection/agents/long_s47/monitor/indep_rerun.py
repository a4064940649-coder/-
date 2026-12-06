#!/usr/bin/env python3
"""MON-32 獨立重算（LONG-S47 C1／C2）。python3 -I -B indep_rerun.py
不 import run_long_s47.py；不用 longtool.run()／simulate_lt（longtool 的 ndiv／idle 字串替換版），也不用 longlib 算統計。
  面板＝longtool.panel()（只為載入同一份連續面板）、v3 漲跌停＝longtool._set_version('v3')、SURGE 排名＝longtool.surge_rt('B2')（與配置無關）。
  訊號＝s10lib.make_signal_s10（原檔）＋variant_S('E0')。
  引擎（第二套跑法，與 longtool 參數路徑不同）：
    ÷10、空位買 0050：s10lib.simulate_s10 原檔（sizing='W10'，只改 sat_w）。
    ÷8／÷12：s10lib.simulate_s10 原檔，sizing='WN'，把訊號 info 的 n_tgt 全部改成 d → 原引擎 div＝max(n_tgt, 5)＝d
              （ntgt 只在 div 那一行用到；買進只發生在訊號列次日，所以 ntgt.get(k) 一定有值）。完全不動引擎原始碼。
    空位留現金：本監控員依 PREREG 第三節文字自己寫的 e50_net 分支（exec s10lib 原始碼＋一處替換；不抄 longtool）：
              0050 只補到底倉簿記 B（差 ≥ 2 萬且現金 ≥ 2 萬才買、買 min(現金, 差)）；0050 超過 B ≥ 2 萬就賣回到 B；其餘留現金、利率 0。
  統計（245 日年化、段 MDD 含基底日、段內七段空頭、段 Calmar、相對 0050 最長落後）自寫。
輸出：monitor/indep_rerun.json"""
import sys, json, time, resource, inspect, math
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; S47 = HERE.parent; AG = S47.parent
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T
from longtool import K, COSTS
from s75lib import s10lib
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
t00 = time.time()
P, U = T.panel(); T._set_version('v3')
RT = T.surge_rt('B2')

# ---------------- 自寫留現金引擎（s10lib 原始碼 + 一處替換）
SRC = inspect.getsource(s10lib.simulate_s10)
A = """        elif cash >= sweep_min:
            f = max(minfee, cash * fee)"""
Bnew = """        elif MON_IDLE_CASH:
            d = B - v50
            if d >= sweep_min and cash >= sweep_min:          # 0050 低於底倉簿記：用現金補到 B
                amt = cash if cash < d else d
                f = max(minfee, amt * fee); got = (amt - f) / (1 + sl50)
                st['e50_cost'] += amt - got; st['e50_orders'] += 1; v50 += got; cash -= amt
            elif v50 - B >= sweep_min:                        # 0050 高於 B：賣回超出部分、錢留現金
                y = v50 - B; g = y * (1 - sl50); f = max(minfee, g * fee); net = g - f - g * TAX_ETF * cm
                st['e50_cost'] += y - net; st['e50_orders'] += 1; v50 -= y; cash += net
        elif cash >= sweep_min:
            f = max(minfee, cash * fee)"""
assert SRC.count(A) == 1
SRC2 = SRC.replace('def simulate_s10(', 'def sim_cash_mon(').replace(A, Bnew)
G = dict(s10lib.__dict__); G['MON_IDLE_CASH'] = True
exec(compile(SRC2, '<mon32 cash>', 'exec'), G)
sim_cash_mon = G['sim_cash_mon']

SIG = {}
def signal(shift):
    if shift not in SIG:
        sg = s10lib.make_signal_s10(P, U, RT, shift=shift)
        S2, ekw = s10lib.variant_S(sg, 'E0'); assert not ekw
        SIG.clear(); SIG[shift] = S2
    return SIG[shift]

def sim(sat, div, idle, shift=0, cap=1e6, cost='strict'):
    S2 = signal(shift)
    kw = dict(cost=COSTS[{'strict': 'strict', 'x2': 'strict_x2'}[cost]], capital=cap, cap_pct=0.05, sat_w=sat, lock=False, band=0.10, slots=10)
    if idle == 'cash':
        assert div == 10
        nav, lg, st = sim_cash_mon(P, S2, U, sizing='W10', **kw)
    elif div == 10:
        nav, lg, st = s10lib.simulate_s10(P, S2, U, sizing='W10', **kw)
    else:
        S3 = dict(S2); S3['info'] = [dict(x, n_tgt=int(div)) for x in S2['info']]
        nav, lg, st = s10lib.simulate_s10(P, S3, U, sizing='WN', **kw)
    return nav, lg, st

# ---------------- 自寫統計
def seg_slice(nav, a, b):
    idx = nav.index; pa, pb = pd.Period(a, 'M'), pd.Period(b, 'M')
    w = idx[(idx >= pa.to_timestamp()) & (idx <= pb.to_timestamp(how='end'))]
    pre = idx[idx < w[0]]; d0 = pre[-1] if len(pre) else w[0]
    return nav.loc[d0:w[-1]]
def seg(nav, a, b):
    s = seg_slice(nav, a, b); n = len(s) - 1
    cagr = float((s.iloc[-1] / s.iloc[0]) ** (245 / n) - 1)
    mdd = float((s / s.cummax() - 1).min())
    return dict(CAGR=cagr, maxDD=mdd, calmar=cagr / abs(mdd))
BEAR = {'2008': ('2008-01-01', '2008-12-31'), '2011': ('2011-01-01', '2011-12-31'), '2015': ('2015-01-01', '2015-12-31'), '2018': ('2018-01-01', '2018-12-31'),
        '2020上半': ('2020-01-01', '2020-06-30'), '2022': ('2022-01-01', '2022-12-31'), '2024-07～2025-04': ('2024-07-01', '2025-04-30')}
def bears(nav):
    return {k: float((nav.loc[a:b] / nav.loc[a:b].cummax() - 1).min()) for k, (a, b) in BEAR.items()}
def lag(nav, bench):
    rel = (nav / bench.reindex(nav.index)).to_numpy(); pk = -np.inf; run = 0; best = 0; bs = be = None; st = None
    for i, x in enumerate(rel):
        if x >= pk * (1 - 1e-12) and x >= pk:
            pk = x; run = 0
        elif x < pk * (1 - 1e-12):
            if run == 0: st = i - 1
            run += 1
            if run > best: best = run; bs, be = st, i
        else:
            run = 0
    return best, (str(nav.index[bs].date()) if bs is not None else None), (str(nav.index[be].date()) if be is not None else None)
SEG = {'train': ('2008-01', '2018-12'), 'valid': ('2019-01', '2026-10'), 'full': ('2008-01', '2026-10'),
       'V1_1901_2312': ('2019-01', '2023-12'), 'V2_2401_2610': ('2024-01', '2026-10')}
KEYS = [(c, s) for s in range(4) for c in (6e5, 8e5, 1e6, 1.5e6, 2e6)]
pk = lambda c, s: f'{int(c / 1e4)}萬|+{s}'

R = json.loads((S47 / 'results.json').read_text())
fam = pd.read_csv(S47 / 'navs_family.csv.gz', index_col=0, parse_dates=True)
base = pd.read_csv(AG / 'long_base_v3' / 'base_daily_v3.csv.gz', index_col=0, parse_dates=True)['navC']
E50 = pd.Series(P.E50, index=P.IDX).loc[P.IDX[P.t0]:]; E50 = E50 / E50.iloc[0] * 1e6
out = dict(method=__doc__)

CELLS = {'S70_D10': (0.7, 10, 'e50'), 'S100_D8': (1.0, 8, 'e50'), 'S70_D10_CASH': (0.7, 10, 'cash'), 'S50_D12': (0.5, 12, 'e50'), 'S80_D10': (0.8, 10, 'e50')}
PLAN = {'S70_D10': KEYS, 'S100_D8': KEYS, 'S70_D10_CASH': KEYS,
        'S50_D12': [(1e6, 0), (6e5, 1), (2e6, 3)], 'S80_D10': [(1e6, 0), (1.5e6, 2)]}
MY = {k: {} for k in CELLS}
cmp = {k: {} for k in CELLS}
for s in range(4):                       # 依位移排序，訊號每個位移只算一次
    for k, (sat, div, idle) in CELLS.items():
        for cap, ss in PLAN[k]:
            if ss != s:
                continue
            key = pk(cap, s)
            nav, lg, st = sim(sat, div, idle, s, cap)
            col = fam[f'{k}|{key}']
            m = {g: seg(nav, a, b) for g, (a, b) in SEG.items()}
            m['bears'] = bears(nav); lgf = lag(nav, E50)
            m['lag_full'] = lgf
            m['lag_train'] = lag(seg_slice(nav, *SEG['train']), seg_slice(E50, *SEG['train']))[0]
            m['lag_valid'] = lag(seg_slice(nav, *SEG['valid']), seg_slice(E50, *SEG['valid']))[0]
            MY[k][key] = m
            c = dict(n_diff_cents=int((nav.round(2).to_numpy() != col.to_numpy()).sum()), max_abs=float((nav - col).abs().max()), n_trades=int(len(lg)),
                     same_index=bool(nav.index.equals(col.index)))
            if k == 'S70_D10' and key == '100萬|+0':
                c['vs_base_v3_n_diff_cents'] = int((nav.round(2).to_numpy() != base.round(2).to_numpy()).sum())
                c['vs_base_v3_max_abs'] = float((nav - base).abs().max())
            rp = R['paths'][k][key]
            c['max_metric_diff_pp'] = max(abs(m[g][f] - rp[g][f]) * 100 for g in ('train', 'valid', 'full') for f in ('CAGR', 'maxDD'))
            c['max_calmar_diff'] = max(abs(m[g]['calmar'] - rp[g]['calmar']) for g in ('train', 'valid', 'full'))
            c['max_bear_diff_pp'] = max(abs(m['bears'][b] - rp['bears'][b]) * 100 for b in BEAR)
            c['lag_full_mine_vs_results'] = [lgf[0], rp['lag_full']['days'], lgf[1], rp['lag_full']['start'], lgf[2], rp['lag_full']['end']]
            c['lag_tv_mine_vs_results'] = [m['lag_train'], rp['train']['lag_days'], m['lag_valid'], rp['valid']['lag_days']]
            cmp[k][key] = c
            del nav, lg, st
        print(s, k, f'{time.time()-t00:.0f}s', rss(), 'MB', flush=True)
# x2 主路徑：S100_D8、CASH
x2 = {}
for k in ('S100_D8', 'S70_D10_CASH'):
    sat, div, idle = CELLS[k]
    nav, lg, st = sim(sat, div, idle, 0, 1e6, 'x2')
    col = fam[f'{k}|x2|100萬|+0']
    x2[k] = dict(n_diff_cents=int((nav.round(2).to_numpy() != col.to_numpy()).sum()), max_abs=float((nav - col).abs().max()),
                 cagr_mine={g: seg(nav, *SEG[g])['CAGR'] for g in ('train', 'valid', 'full')},
                 cagr_results={g: R['cells'][k]['costx2_main_path'][g]['CAGR'] for g in ('train', 'valid', 'full')})
    del nav, lg, st
out['x2_main'] = x2
# 20 條中位數與配對（S100_D8、CASH 對現行），自算
summ = {}
for k in ('S70_D10', 'S100_D8', 'S70_D10_CASH'):
    C = R['cells'][k]; d = {}
    for g in ('train', 'valid', 'full'):
        for f, rk in (('CAGR', 'path_median'), ('maxDD', 'maxdd_median'), ('calmar', 'calmar_median')):
            mine = float(np.median([MY[k][pk(c, s)][g][f] for c, s in KEYS]))
            d[f'{g}_{f}'] = dict(mine=mine, results=C[rk][g], diff=(mine - C[rk][g]) * (100 if f != 'calmar' else 1))
    for b in BEAR:
        mine = float(np.median([MY[k][pk(c, s)]['bears'][b] for c, s in KEYS]))
        d[f'bear_{b}'] = dict(mine=mine, results=C['bears_median'][b], diff_pp=(mine - C['bears_median'][b]) * 100)
    d['lag_full_median'] = dict(mine=float(np.median([MY[k][pk(c, s)]['lag_full'][0] for c, s in KEYS])), results=C['lag_days_median']['full'])
    d['lag_train_median'] = dict(mine=float(np.median([MY[k][pk(c, s)]['lag_train'] for c, s in KEYS])), results=C['lag_days_median']['train'])
    d['lag_valid_median'] = dict(mine=float(np.median([MY[k][pk(c, s)]['lag_valid'] for c, s in KEYS])), results=C['lag_days_median']['valid'])
    d['main_path'] = {g: MY[k]['100萬|+0'][g] for g in ('train', 'valid', 'full')}
    d['main_bears'] = MY[k]['100萬|+0']['bears']; d['main_lag_full'] = MY[k]['100萬|+0']['lag_full']
    if k != 'S70_D10':
        V = C['vs_current']; pv = {}
        for g in ('train', 'valid', 'V1_1901_2312', 'V2_2401_2610'):
            dd = np.array([MY[k][pk(c, s)][g]['CAGR'] - MY['S70_D10'][pk(c, s)][g]['CAGR'] for c, s in KEYS]) * 100
            dm = np.array([MY[k][pk(c, s)][g]['maxDD'] - MY['S70_D10'][pk(c, s)][g]['maxDD'] for c, s in KEYS]) * 100
            dc = np.array([MY[k][pk(c, s)][g]['calmar'] - MY['S70_D10'][pk(c, s)][g]['calmar'] for c, s in KEYS])
            pv[g] = dict(n_pos_mine=int((dd > 1e-9).sum()), n_pos_results=V[g]['n_pos'], median_pp_mine=float(np.median(dd)), median_pp_results=V[g]['median_pp'],
                         maxdd_med_mine=float(np.median(dm)), maxdd_med_results=V[g]['maxdd_median_pp'],
                         calmar_npos_mine=int((dc > 0).sum()), calmar_npos_results=V[g]['calmar_n_pos'], calmar_med_mine=float(np.median(dc)), calmar_med_results=V[g]['calmar_median'])
        d['vs_current'] = pv
    summ[k] = d
out['summary_20paths'] = summ
out['compare_paths'] = cmp
allc = [c for k in cmp for c in cmp[k].values()]
out['overall'] = dict(n_paths=len(allc), n_paths_cent_equal=int(sum(c['n_diff_cents'] == 0 for c in allc)), max_abs_yuan=max(c['max_abs'] for c in allc),
                      max_metric_diff_pp=max(c['max_metric_diff_pp'] for c in allc), max_bear_diff_pp=max(c['max_bear_diff_pp'] for c in allc),
                      runtime_s=round(time.time() - t00, 1), maxrss_mb=rss())
(HERE / 'indep_rerun.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=float))
print(json.dumps(out['overall'], ensure_ascii=False))
