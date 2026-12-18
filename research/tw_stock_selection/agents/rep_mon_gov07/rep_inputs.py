#!/usr/bin/env python3
"""REP-MON-GOV07 第一步：建立輸入序列（只讀既有淨值與 benchlib 基準；不跑策略回測；試驗數 +0）。
輸出 rep_inputs.npz 與 rep_inputs_params.json。python3 -B rep_inputs.py
獨立複核：未讀 agents/mon_gov07/ 的程式、未讀 governance/GOV07_reachability.py。"""
import sys, json, math
from pathlib import Path
import numpy as np, pandas as pd
from scipy import stats
H = Path(__file__).resolve().parent
ROOT = H.parents[1]
sys.path.insert(0, str(ROOT / 'benchmark'))
import benchlib as B

NAV = ROOT / 'agents/s75_continuous_2008_2026/v3_2026-11-25_limit7/nav_2008_2026_v3.csv.gz'
SIGMA_STAR = 0.2476
ANN_D = 245.54
nav = pd.read_csv(NAV, parse_dates=['date']).set_index('date')
D = B.Data(start='2008-01-02')
b0 = B.b_0050(D); bv = B.b_vol(D, SIGMA_STAR)
idx = nav.index[1:]
assert nav.index[0] == pd.Timestamp('2008-01-02')
assert idx.isin(b0.index).all(), '淨值日期不在 benchlib 日曆'
rf = pd.Series(D.rf, index=D.IDX).reindex(idx)
r0 = b0['ret'].reindex(idx); rv = bv['ret'].reindex(idx)
assert not (rf.isna().any() or r0.isna().any() or rv.isna().any())
# benchlib 日曆在此區間是否與淨值檔完全相同
cal = D.IDX[(D.IDX > nav.index[0]) & (D.IDX <= nav.index[-1])]
same_cal = bool(len(cal) == len(idx) and (cal == idx).all())
out = {'dates': idx.strftime('%Y-%m-%d').to_numpy(), 'rf': rf.to_numpy(), 'r0': r0.to_numpy(), 'rv': rv.to_numpy()}
P = {'n_days': int(len(idx)), 'first': str(idx[0].date()), 'last': str(idx[-1].date()), 'calendar_identical_to_benchlib': same_cal,
     'days_per_year_actual': len(idx) / ((idx[-1] - nav.index[0]).days / 365.25)}
seg = {'2008-2018': (idx <= '2018-12-31'), '2019-2026': (idx >= '2019-01-01'), 'full': np.ones(len(idx), bool)}
for ver in ['V_BRIDGE', 'V_MASK']:
    rs = nav[ver].pct_change().iloc[1:]
    out['rs_' + ver] = rs.to_numpy()
    h0 = B.log_vol(rs) / B.log_vol(r0); hv = B.log_vol(rs) / B.log_vol(rv)
    out['h_' + ver] = np.array([h0, hv])
    d0 = rs - r0; dv = rs - rv
    t0_ = (rs - rf) - h0 * (r0 - rf); tv_ = (rs - rf) - hv * (rv - rf)
    P[ver] = {'h0': h0, 'hV': hv, 'log_vol_full': B.log_vol(rs), 'seg': {}}
    for sn, m in seg.items():
        row = {}
        for nm, x in [('d0', d0), ('dV', dv), ('dt0', t0_), ('dtV', tv_)]:
            y = x[m].to_numpy()
            row[nm] = {'n': int(len(y)), 'ann_mean_pp': y.mean() * ANN_D * 100, 'te_pp': y.std(ddof=1) * math.sqrt(ANN_D) * 100,
                       'IR': y.mean() / y.std(ddof=1) * math.sqrt(ANN_D), 'skew': float(stats.skew(y)), 'kurt': float(stats.kurtosis(y, fisher=False)),
                       'ac1': float(np.corrcoef(y[1:], y[:-1])[0, 1]), 't_hac': B.hac_mean_t(y)[2]}
        # 策略本身在該段的 S1～S5 指標（benchlib.metrics；基期＝該段首日前一個交易日）
        rr = rs[m]; base = nav.index[nav.index.get_loc(rr.index[0]) - 1]
        mt = B.metrics(rr, rf[m], base)
        row['strategy_metrics'] = {k: mt[k] for k in ['cagr', 'vol', 'sharpe', 'mdd_daily', 'mdd_monthend', 'pos12_share', 'n_loss_years', 'worst_year', 'years']}
        mb = B.metrics(r0[m], rf[m], base)
        row['b0050_metrics'] = {k: mb[k] for k in ['cagr', 'vol', 'sharpe', 'mdd_monthend', 'pos12_share', 'n_loss_years', 'worst_year']}
        row['rf_ann_pp'] = float(rf[m].mean() * ANN_D * 100)
        P[ver]['seg'][sn] = row
np.savez_compressed(H / 'rep_inputs.npz', **out)
json.dump(P, open(H / 'rep_inputs_params.json', 'w'), ensure_ascii=False, indent=1)
for ver in ['V_BRIDGE', 'V_MASK']:
    print(ver, 'h', P[ver]['h0'], P[ver]['hV'])
    for sn in seg:
        s = P[ver]['seg'][sn]
        print(' ', sn, {k: (round(s[k]['ann_mean_pp'], 2), round(s[k]['te_pp'], 2), round(s[k]['IR'], 3)) for k in ['d0', 'dV', 'dt0', 'dtV']})
        print('    strat', {k: round(v, 4) for k, v in s['strategy_metrics'].items()})
print(P['n_days'], P['first'], P['last'], same_cal, P['days_per_year_actual'])
