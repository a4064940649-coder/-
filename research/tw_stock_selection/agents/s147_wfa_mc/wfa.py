#!/usr/bin/env python3
"""S147-A 滾動推進分析（規格 SPEC.txt A 節）。用法：python3 -I -B wfa.py"""
import sys, json, math
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / 'benchmark'))
import benchlib as bl                                      # noqa: E402

NAV = pd.read_csv(HERE / 'out' / 'cell_navs.csv.gz', index_col=0, parse_dates=True)
CELLS = list(NAV.columns)                                   # 順序＝(g, L, D) 由小到大
CUR = 'g10_L20_D10'
OFF = pd.read_csv('/home/user/-/xq_scripts/site/navs_official.csv.gz', index_col=0, parse_dates=True)
assert (OFF.index == NAV.index).all()
IDX = NAV.index
END = IDX[-1]
ye = {y: IDX[IDX.year == y][-1] for y in range(2015, 2027)}   # 各年最後交易日（2026＝10-22）
cagr = lambda s, a, b: float((s.loc[b] / s.loc[a]) ** (365.25 / (b - a).days) - 1)

BD = pd.read_csv(ROOT / 'benchmark' / 'out' / 'bench_daily.csv', index_col=0, parse_dates=True)
assert IDX.isin(BD.index).all()
RF = BD['rf']


def met(ret, base):
    """ret：樣本外逐日報酬（index＝基期之後的交易日）。"""
    m = bl.metrics(ret, RF, base)
    return dict(cagr=m['cagr'], sharpe=m['sharpe'], mdd=m['mdd_daily'], vol=m['vol'], yearly=m['yearly'])


def bvol_ret(base, sigma):
    Dd = bl.Data(start=base)
    out = bl.b_vol(Dd, sigma)
    r = out['ret'].iloc[1:]
    return r[r.index <= END], float(out['x'].loc[:END].mean())


def run(name, ntrain, expanding, first_test):
    wins = []; parts = {k: [] for k in ('wf', 'cur', 'med', 'best_hind')}
    for Y in range(first_test, 2027):
        y0 = 2016 if expanding else Y - ntrain
        a, b, c = ye[y0 - 1], ye[Y - 1], ye[Y]
        tr = {k: cagr(NAV[k], a, b) for k in CELLS}
        pick = max(CELLS, key=lambda k: (tr[k], -CELLS.index(k)))
        te = {k: float(NAV[k].loc[c] / NAV[k].loc[b] - 1) for k in CELLS}
        rk = 1 + sum(v > te[pick] for v in te.values())
        seg = lambda col: (NAV[col].loc[b:c] / NAV[col].loc[b:c].shift(1) - 1).iloc[1:]
        parts['wf'].append(seg(pick)); parts['cur'].append(seg(CUR))
        days = seg(pick).index
        # 45 格每年報酬中位數格（該年報酬排第 23 的格）的逐日報酬
        medk = sorted(CELLS, key=lambda k: te[k])[22]
        parts['med'].append(seg(medk))
        g, L, Dp = [int(x[1:]) for x in pick.split('_')]
        wins.append(dict(test_year=Y, train=f'{y0}–{Y-1}', pick=pick, gate=g, lookback=L, depth=Dp, is_cagr=tr[pick], is_cagr_current=tr[CUR],
                         is_rank_current=1 + sum(v > tr[CUR] for v in tr.values()), oos_ret=te[pick], oos_ret_current=te[CUR],
                         oos_ret_median45=float(np.median(list(te.values()))), oos_ret_best45=max(te.values()), oos_ret_worst45=min(te.values()),
                         oos_rank_of_pick=rk, oos_days=int(len(days)), median_cell=medk))
    base = ye[first_test - 1]
    R = {k: pd.concat(v) for k, v in parts.items() if v}
    o = dict(name=name, base=str(base.date()), end=str(END.date()), windows=wins)
    o['wf'] = met(R['wf'], base); o['fixed_current_s46'] = met(R['cur'], base); o['median45'] = met(R['med'], base)
    offr = (OFF['E0|W10_70'] / OFF['E0|W10_70'].shift(1) - 1).loc[R['wf'].index]
    o['fixed_current_official'] = met(offr, base)
    o['b0050'] = met(BD['B0050'].loc[R['wf'].index], base)
    o['e50_official_col'] = met((OFF['0050'] / OFF['0050'].shift(1) - 1).loc[R['wf'].index], base)
    # B-VOL：σ*＝固定現行格在第一個訓練窗的對數波動
    t_a, t_b = ye[(2016 if expanding else first_test - ntrain) - 1], base
    rc = (NAV[CUR] / NAV[CUR].shift(1) - 1).dropna()
    sig, nd = bl.sigma_star_from_returns(rc, t_a, t_b)
    br, xm = bvol_ret(base, sig)
    assert (br.index == R['wf'].index).all()
    o['bvol'] = dict(met(br, base), sigma_star=sig, sigma_train_days=nd, mean_exposure=xm,
                     sigma_0050_train=bl.sigma_0050(bl.Data(start=base), t_a, t_b))
    # 既有 BVOL20（基期 2007-12-31 的既有輸出，只取同期日報酬）
    o['bvol20_existing'] = met(BD['BVOL20'].loc[R['wf'].index], base)
    is_mean = float(np.mean([w['is_cagr'] for w in wins]))
    o['is_mean_cagr'] = is_mean
    o['wfe'] = o['wf']['cagr'] / is_mean
    o['is_mean_cagr_current'] = float(np.mean([w['is_cagr_current'] for w in wins]))
    o['wfe_fixed_current'] = o['fixed_current_s46']['cagr'] / o['is_mean_cagr_current']
    picks = [w['pick'] for w in wins]
    o['stability'] = dict(n_distinct=len(set(picks)), same_as_prev=sum(picks[i] == picks[i - 1] for i in range(1, len(picks))), n_switch_opportunities=len(picks) - 1,
                          n_pick_is_current=sum(p == CUR for p in picks), gates=[w['gate'] for w in wins], lookbacks=[w['lookback'] for w in wins],
                          depths=[w['depth'] for w in wins], mean_oos_rank=float(np.mean([w['oos_rank_of_pick'] for w in wins])),
                          n_pick_beats_current=sum(w['oos_ret'] > w['oos_ret_current'] for w in wins),
                          n_pick_beats_median=sum(w['oos_ret'] > w['oos_ret_median45'] for w in wins))
    o['per_window_ratio'] = [w['oos_ret'] / w['is_cagr'] for w in wins]
    return o


res = dict(spec_sha256=open(HERE / 'SPEC.sha256').read().split()[0],
           W3=run('訓練 3 年滾動', 3, False, 2019), W5=run('訓練 5 年滾動', 5, False, 2021), WX=run('擴張窗（最少 3 年）', 3, True, 2019))
# 合理性：固定現行格 2019 起年化應＝48.76%
res['sanity'] = dict(current_since2019=cagr(NAV[CUR], ye[2018], END), official_since2019=cagr(OFF['E0|W10_70'], ye[2018], END),
                     n_cells=len(CELLS))
(HERE / 'out' / 'wfa_results.json').write_text(json.dumps(res, ensure_ascii=False, indent=1))
p = lambda x: f'{x*100:.2f}%'
for k in ('W3', 'W5', 'WX'):
    o = res[k]
    print(f"\n== {k} {o['name']} 基期 {o['base']} IS平均 {p(o['is_mean_cagr'])} OOS {p(o['wf']['cagr'])} WFE {o['wfe']:.3f}")
    for nm in ('wf', 'fixed_current_s46', 'fixed_current_official', 'median45', 'b0050', 'e50_official_col', 'bvol', 'bvol20_existing'):
        m = o[nm]; print(f"  {nm:24s} 年化 {p(m['cagr'])} Sharpe {m['sharpe']:.2f} MDD {p(m['mdd'])} vol {p(m['vol'])}", {a: round(b, 4) for a, b in m.items() if a in ('sigma_star', 'mean_exposure', 'sigma_0050_train')})
    print('  固定現行 IS平均', p(o['is_mean_cagr_current']), 'WFE', round(o['wfe_fixed_current'], 3), o['stability'])
    for w in o['windows']:
        print(f"  {w['test_year']} 訓練{w['train']} 選 {w['pick']:12s} IS {p(w['is_cagr'])}（現行 IS {p(w['is_cagr_current'])} 排{w['is_rank_current']}） OOS {p(w['oos_ret'])} 現行 {p(w['oos_ret_current'])} 中位 {p(w['oos_ret_median45'])} 最好 {p(w['oos_ret_best45'])} 最差 {p(w['oos_ret_worst45'])} 名次 {w['oos_rank_of_pick']}/45")
print(res['sanity'])
