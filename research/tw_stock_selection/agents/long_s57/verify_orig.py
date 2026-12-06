#!/usr/bin/env python3
"""LONG-S57 第 1 步：用 longtool 在原研究期間重現原 S57（寫 PREREG 之前跑；只看 2015-07 起，不碰 2008～2015 的結果）。
做法：把連續面板的起跑列 P.t0 暫時改成 2015-07-01（同 r76_r84_replicate 的重新起跑寫法），100 萬起跑、v3（2015-06-01 後＝10%，與正式引擎同）、
嚴成本、rule='B2'（V_BRIDGE），7 格 × 20 條路徑；指標照原 S57 run.py（2019 起年化＝日曆天口徑、全期＝2015-07 起、四段空頭、Calmar＝2019 起年化÷|全期 MDD|）。
輸出 verify_orig.json（只寫這一個檔）。python3 -I -B verify_orig.py"""
import sys, json, time, resource, gc
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import longs57lib as X                                          # noqa: E402
T = X.T
t00 = time.time()
P, U = T.panel()
M = X.mats()
T0_KEEP = P.t0
k15 = int(np.searchsorted(P.IDX.values, np.datetime64('2015-07-01'))); assert str(P.IDX[k15].date()) == '2015-07-01'
SEG4 = {'2018': ('2018-01-01', '2018-12-31'), '2020-03': ('2020-01-01', '2020-06-30'), '2022': ('2022-01-01', '2022-12-31'), '2024-07~2025-04': ('2024-07-01', '2025-04-30')}


def cagr(n, a, b):
    s = n.loc[a:b].dropna(); y = (s.index[-1] - s.index[0]).days / 365.25
    return float((s.iloc[-1] / s.iloc[0]) ** (1 / y) - 1)


def mdd(n, a=None, b=None):
    s = n.loc[a:b].dropna(); return float((s / s.cummax() - 1).min())


ORIG = json.loads((X.AG / 's57_intramonth_exit' / 'results.json').read_text())
out = dict(note='P.t0 暫改 2015-07-01 重新起跑；v3／嚴成本／B2；只看 2015-07 起', cells={})
try:
    P.t0 = k15
    D19 = P.IDX[P.IDX < pd.Timestamp('2019-01-01')][-1]; TB = P.IDX[-1]; F0 = P.IDX[k15]
    R = {}
    for c in X.CELLS:
        R[c] = {}
        for s in (0, 1, 2, 3):
            for cap in (6e5, 8e5, 1e6, 1.5e6, 2e6):
                r = T.run(version='v3', cost='strict', rule='B2', shift=s, capital=cap, **X.make_hooks(c))
                n = r.nav
                assert n.index[0] == F0
                ts = X.trade_stats(r)
                m = dict(since2019=cagr(n, D19, TB), maxdd_full=mdd(n), seg_dd={k: mdd(n, a, b) for k, (a, b) in SEG4.items()},
                         n_closed=ts['n_closed'], n_mid=ts['n_mid'], avg_hold=ts['avg_hold_closed'], hook_warn=ts['n_hook_warnings'])
                m['calmar'] = m['since2019'] / abs(m['maxdd_full'])
                R[c][f'{int(cap/1e4)}萬|+{s}'] = m
                del r; gc.collect()
        print(c, f'{time.time()-t00:.0f}s', flush=True)
finally:
    P.t0 = T0_KEEP
keys = list(R['CUR'])
for c in X.CELLS:
    o = ORIG['cells'][c]
    med = lambda f, RR=R[c]: float(np.median([RR[k][f] for k in keys]))
    e = dict(main=R[c]['100萬|+0'],
             orig_main={k: o['main'][k] for k in ('since2019', 'maxdd_full', 'calmar', 'n_closed', 'n_mid', 'avg_hold', 'seg_dd')},
             median=dict(since2019=med('since2019'), maxdd_full=med('maxdd_full'), calmar=med('calmar'), n_mid=med('n_mid')),
             orig_median=dict(since2019=o['path']['median'], maxdd_full=o['path']['maxdd_full_median'], calmar=o['path']['calmar_median'], n_mid=o['path']['n_mid_median']))
    e['main_diff'] = dict(since2019_pp=(e['main']['since2019'] - e['orig_main']['since2019']) * 100,
                          maxdd_pp=(e['main']['maxdd_full'] - e['orig_main']['maxdd_full']) * 100, calmar=e['main']['calmar'] - e['orig_main']['calmar'],
                          n_mid=e['main']['n_mid'] - e['orig_main']['n_mid'], n_closed=e['main']['n_closed'] - e['orig_main']['n_closed'])
    if c != 'CUR':
        dC = np.array([R[c][k]['calmar'] - R['CUR'][k]['calmar'] for k in keys])
        dR = np.array([(R[c][k]['since2019'] - R['CUR'][k]['since2019']) * 100 for k in keys])
        dD = np.array([(R[c][k]['maxdd_full'] - R['CUR'][k]['maxdd_full']) * 100 for k in keys])
        nC, mC = int((dC > 1e-12).sum()), float(np.median(dC)); mR = float(np.median(dR))
        lab = '較好' if (mC >= 0.10 and nC >= 15) else ('較差' if (mC <= -0.10 and nC <= 5) else '差不多')
        e['vs_cur_longtool'] = dict(calmar_median_diff=mC, calmar_n_pos=nC, label=lab, clear_better=bool(lab == '較好' and mR >= -3),
                                    since2019_median_pp=mR, maxdd_median_pp=float(np.median(dD)), maxdd_n_shallower=int((dD > 1e-9).sum()))
        v = o['vs_current']
        e['vs_cur_orig'] = dict(calmar_median_diff=v['calmar_median_diff'], calmar_n_pos=v['calmar_n_pos'], label=v['label'], clear_better=v['clear_better'],
                                since2019_median_pp=v['since2019_median_pp'], maxdd_median_pp=v['maxdd_full_median_pp'], maxdd_n_shallower=v['maxdd_n_shallower'])
    out['cells'][c] = e
out['paths'] = R
out['week_ok'] = M['week_ok']; out['diff_MA_vs_notF_MA60'] = M['diff_vs_notF_MA60']; out['diff_MA_vs_notF_MA60_from_t0'] = M['diff_vs_notF_MA60_from_t0']
out['runtime_s'] = round(time.time() - t00, 1); out['maxrss_mb'] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
(HERE / 'verify_orig.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
for c in X.CELLS:
    e = out['cells'][c]
    print(c, 'main', {k: round(v, 4) if isinstance(v, float) else v for k, v in e['main_diff'].items()},
          'med', round(e['median']['since2019'] * 100, 2), round(e['median']['maxdd_full'] * 100, 2), round(e['median']['calmar'], 3),
          'orig', round(e['orig_median']['since2019'] * 100, 2), round(e['orig_median']['maxdd_full'] * 100, 2), round(e['orig_median']['calmar'], 3))
    if c != 'CUR':
        print('   LT', e['vs_cur_longtool']); print('   OR', e['vs_cur_orig'])
print('done', out['runtime_s'], out['maxrss_mb'])
