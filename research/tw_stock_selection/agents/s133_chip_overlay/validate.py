#!/usr/bin/env python3
"""S133 驗證期（2022-01-01～2026-10-22）：只對 FROZEN 的兩個候選跑一次。python3 -I -B validate.py"""
import sys, json, time, hashlib
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import s133lib as L

h = lambda p: hashlib.sha256((HERE / p).read_bytes()).hexdigest()
assert h('PREREG.txt') == (HERE / 'PREREG.sha256').read_text().split()[0]
assert h('FROZEN.txt') == (HERE / 'FROZEN.sha256').read_text().split()[0]
froz = (HERE / 'FROZEN.txt').read_text()
for p in ('s133lib.py', 'train.py', 'train_results.json'):
    assert h(p) in froz, p                                   # 程式與訓練結果在凍結後沒改
CANDS = [('C1', 'rerank', 'DSNET', 0.5), ('C2', 'rerank', 'PLEDGE', 1.0)]
VS = '2022-01-01'
N_TRIALS = 4100 + 32
t0 = time.time()
ctx = L.setup(); P = ctx.P
chips = L.build_chips(ctx)


def run(mode, sig=None, param=None, shift=0, cost='strict'):
    Sg, WM = L.make_overlay(ctx, chips, mode, sig, param, shift=shift)
    nav, lg, st = L.simulate(ctx, Sg, WM, cost=cost)
    return Sg, nav, lg, st


tr = json.loads((HERE / 'train_results.json').read_text())
out = dict(n_trials=N_TRIALS, val_start=VS, models={})
navs = {}
for name, mode, sig, param in [('SURGE', 'surge', None, None)] + CANDS:
    d = {}
    Sg, nav, lg, st = run(mode, sig, param)
    navs[name] = nav
    d['val'] = L.perf(nav, lg, st, a=VS)
    d['full'] = L.perf(nav, lg, st)
    d['since2019'] = L.perf(nav, lg, st, a='2019-01-01')
    lgv = lg[lg['ent_date'] >= pd.Timestamp(VS)]
    d['val_avg_trade_ret'] = float(lgv['ret'].mean()) if len(lgv) else None
    d['val_win_rate'] = float((lgv['ret'] > 0).mean()) if len(lgv) else None
    d['val_avg_targets'] = float(np.mean([x['n_tgt'] for x in Sg['info'] if x['sig_date'] >= VS]))
    if name != 'SURGE':
        S0 = run('surge')[0]
        same = [len(set(a['targets']) & set(b['targets'])) / len(b['targets'])
                for a, b in zip(Sg['info'], S0['info']) if b['targets'] and b['sig_date'] >= VS]
        d['val_overlap_vs_surge'] = float(np.mean(same))
    for c in ('zero', 'strict_x2'):
        _, n_, l_, s_ = run(mode, sig, param, cost=c)
        d['val_cost_' + c] = L.perf(n_, l_, s_, a=VS)
    d['val_shift'] = {}
    for sh in (1, 2, 3):
        _, n_, l_, s_ = run(mode, sig, param, shift=sh)
        d['val_shift'][sh] = L.perf(n_, l_, s_, a=VS)
    out['models'][name] = d
    v = d['val']
    print(name, 'val CAGR %.2f%% Sharpe %.3f MDD %.2f%% trades %d' % (v['CAGR'] * 100, v['sharpe'], v['maxDD'] * 100, v['n_trades_closed']))

# 訓練期連續性：全期跑的淨值到 2021-12-30 的績效要等於 train_results
for name, mode, sig, param in CANDS:
    r = navs[name].pct_change().dropna().loc[:L.TRAIN_END]
    m = L.CE.metrics(r)
    tid = L.trial_id(mode, sig, param)
    out['models'][name]['train_check_diff_CAGR'] = float(m['CAGR'] - tr['trials'][tid]['0']['CAGR'])

# B2 同股票池等權
eq = L.eqw_pool_returns(ctx)
out['B2_eqw_pool'] = dict(val=L.CE.metrics(eq.loc[VS:]), full=L.CE.metrics(eq))
# 0050
e50 = pd.Series(np.asarray(P.E50, float), index=P.IDX).pct_change().dropna()
out['B0_0050'] = dict(val=L.CE.metrics(e50.loc[VS:]))

# B3(ii) 任意日起抱 245 日
rS = navs['SURGE'].loc[VS:]
for name, *_ in CANDS:
    rc = navs[name].loc[VS:]
    a = (rc.shift(-245) / rc - 1).dropna(); b = (rS.shift(-245) / rS - 1).dropna()
    out['models'][name]['B3_any_day_hold245'] = dict(n_start_days=int(len(a)), win_share=float((a > b).mean()),
                                                      median_diff_pp=float((a - b).median() * 100))
    # 位移路徑：候選 vs 原版
    w = []
    for sh in (1, 2, 3):
        c_ = out['models'][name]['val_shift'][sh]; s_ = out['models']['SURGE']['val_shift'][sh]
        w.append(dict(shift=sh, d_CAGR_pp=(c_['CAGR'] - s_['CAGR']) * 100, d_sharpe=c_['sharpe'] - s_['sharpe'], d_MDD_pp=(c_['maxDD'] - s_['maxDD']) * 100))
    out['models'][name]['shift_vs_surge'] = w

# DSR 與判定
S = out['models']['SURGE']['val']
for name, *_ in CANDS:
    v = out['models'][name]['val']
    dsr = L.CE.dsr(v['sharpe'], v['n_days'], N_TRIALS, v['skew'], v['kurt'], 0.25)
    dsr04 = L.CE.dsr(v['sharpe'], v['n_days'], N_TRIALS, v['skew'], v['kurt'], 0.04)
    ex = (navs[name].pct_change() - navs['SURGE'].pct_change()).dropna().loc[VS:]
    exm = L.CE.metrics(ex)
    c1 = (v['CAGR'] > S['CAGR']) or (v['sharpe'] > S['sharpe'])
    c2 = v['maxDD'] >= S['maxDD']
    c3 = dsr > 0.95
    out['models'][name]['verdict'] = dict(beat_CAGR_or_sharpe=bool(c1), mdd_not_worse=bool(c2), DSR_0p25=dsr, DSR_0p04_sensitivity=dsr04,
                                          DSR_pass=bool(c3), PASS=bool(c1 and c2 and c3),
                                          excess_vs_surge_daily=dict(ann_mean=float(ex.mean() * 245), ann_vol=float(ex.std() * np.sqrt(245)),
                                                                     IR=float(ex.mean() / ex.std() * np.sqrt(245)) if ex.std() > 0 else None))
    print(name, out['models'][name]['verdict'])
out['SURGE_val_DSR_0p25_reference'] = L.CE.dsr(S['sharpe'], S['n_days'], N_TRIALS, S['skew'], S['kurt'], 0.25)
(HERE / 'validate_results.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=float))
print('B2', out['B2_eqw_pool']['val']); print('0050', out['B0_0050']['val'])
print('done', round(time.time() - t0), 's')
