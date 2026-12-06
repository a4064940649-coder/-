#!/usr/bin/env python3
"""MON-25：FINDINGS 引用數字逐項從 results.json 印出（D1）＋DSR N＝4,375 vs 4,382。python3 -I -B m6_findings.py > m6_out.txt"""
import sys, json, math
from pathlib import Path
import numpy as np, pandas as pd
H = Path(__file__).resolve().parent
r = json.loads((H.parent / 'results.json').read_text())
K1, K2 = r['K1'], r['K2']
p = lambda x: round(x * 100, 2)
ms = lambda d: f"{p(d['median'])}〔{p(d['min'])}～{p(d['max'])}〕{d['n_pos']}/20"
print('== K1 主口徑 20 條')
for w in ('TR', 'VA', 'FULL', 'S1_2008_2015H1', 'S2_2015H2_2018', 'X2008_2009_2018', 'D05_2010M03_2018'):
    m = K1['main']
    print(w, '短腿', ms(m['short'][w]['CAGR']), 'MDD', ms(m['short'][w]['maxDD']), '| w0.3 dC', ms(m['combo_w0.3'][w]['d_CAGR']), 'dM', ms(m['combo_w0.3'][w]['d_maxDD']),
          'dS', round(m['combo_w0.3'][w]['d_sharpe']['median'], 3), m['combo_w0.3'][w]['d_sharpe']['n_pos'], '| w0.5 dC', p(m['combo_w0.5'][w]['d_CAGR']['median']), 'dM', p(m['combo_w0.5'][w]['d_maxDD']['median']))
print('corr', {k: round(v['median'], 2) for k, v in K1['main']['corr_base'].items()})
print('七段 短腿段內', {k: ms(v['seg_ret']) for k, v in K1['main']['short_bears'].items()})
print('七段 w0.3 dM', {k: ms(v) for k, v in K1['main']['combo_w0.3']['bears_d_mdd'].items()})
for v in ('borrow0', 'borrow1', 'borrow3', 'borrow5', 'cost_x2', 'gross_zero', 'elig', 'uptick', 'elig_uptick', 'v2', 'mask'):
    m = K1[v]
    print(f'{v:12s}', [p(m['short'][w]['CAGR']['median']) for w in ('TR', 'VA', 'FULL')], '2008/2011段', p(m['short_bears']['2008']['seg_ret']['median']), p(m['short_bears']['2011']['seg_ret']['median']),
          'dC', p(m['combo_w0.3']['FULL']['d_CAGR']['median']), m['combo_w0.3']['FULL']['d_CAGR']['n_pos'], 'dM', p(m['combo_w0.3']['FULL']['d_maxDD']['median']),
          '2008段 dM', p(m['combo_w0.3']['bears_d_mdd']['2008']['median']), 'TR n+', m['short']['TR']['CAGR']['n_pos'])
mr = K1['main_path']['main_report']
print('== 主路徑')
for nm in ('short', 'combo_w03', 'combo_w05', 'base', 'e0050'):
    print(nm, {w: (p(mr[nm][w]['CAGR']), p(mr[nm][w]['CAGR_cal']), p(mr[nm][w]['maxDD']), round(mr[nm][w]['sharpe'], 3), round(mr[nm][w]['dsr'], 3)) for w in ('TR', 'VA', 'FULL')})
print('candidates', K1['main_path']['candidates'])
print('data05', K1['main_path']['data05'])
print('== K2')
for leg in ('long', 'short', 'dual'):
    print(leg, {w: ms(K2['main'][leg][w]['CAGR']) for w in ('TR', 'VA', 'FULL')})
print('combo', {w: (ms(K2['main']['combo'][w]['d_CAGR']), K2['main']['combo'][w]['d_sharpe']['n_pos'], p(K2['main']['combo'][w]['d_maxDD']['median'])) for w in ('TR', 'VA', 'FULL')})
print('VA dual range（20 條是否相同）', K2['main']['dual']['VA']['CAGR'])
for v in ('borrow1', 'borrow3', 'cost_x2', 'gross_zero'):
    print(v, {leg: p(K2[v][leg]['FULL']['CAGR']['median']) for leg in ('long', 'short', 'dual')})
yd = K2['main_path']['yearly_dual']; ys = K2['main_path']['yearly_short']
print('K2 逐年雙向', {k: p(v) for k, v in yd.items()}); print('K2 逐年空腿', {k: p(v) for k, v in ys.items()})
print('K2 B', K2['verdict']['numbers']['B_bear_dmdd_median'])
# DSR：N＝4,375 vs 4,382（同 longlib.dsr 公式，自己寫）
from statistics import NormalDist
nd = NormalDist()


def dsr(sr_ann, n, N, sk, ku, v=0.25, ann=245):
    sr = sr_ann / math.sqrt(ann); vv = v / ann; g = 0.5772156649
    em = math.sqrt(vv) * ((1 - g) * nd.inv_cdf(1 - 1 / N) + g * nd.inv_cdf(1 - 1 / (N * math.e)))
    return nd.cdf((sr - em) * math.sqrt(n - 1) / math.sqrt(max(1e-12, 1 - sk * sr + (ku - 1) / 4 * sr * sr)))


nm_ = pd.read_csv(H.parent / 'nav_main.csv.gz', index_col=0, parse_dates=True)
for nm, col in (('combo_w03', 'K1_combo_w0.3'), ('base', 'base_v3')):
    x = nm_[col]
    for w, (a0, b0) in {'TR': ('2008-01', '2018-12'), 'VA': ('2019-01', '2026-10'), 'FULL': ('2008-01', '2026-10')}.items():
        msk = (x.index >= pd.Period(a0, 'M').start_time) & (x.index <= pd.Period(b0, 'M').end_time)
        i0 = max(np.flatnonzero(msk)[0] - 1, 0); i1 = np.flatnonzero(msk)[-1]
        rr = x.iloc[i0:i1 + 1].pct_change().iloc[1:]
        sh = rr.mean() / rr.std(ddof=1) * math.sqrt(245); sk = float(rr.skew()); ku = float(rr.kurt() + 3)
        a_ = dsr(sh, len(rr), 4375, sk, ku); b_ = dsr(sh, len(rr), 4382, sk, ku)
        print(f'DSR {nm} {w} results {mr[nm][w]["dsr"]:.5f} 自算 N4375 {a_:.5f} N4382 {b_:.5f} 差 {abs(a_-b_):.6f}')
