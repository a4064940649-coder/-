#!/usr/bin/env python3
"""MIX-01 乾跑檢查（只用合成資料）。python3 -I -B dryrun_checks.py
讀取真實檔的路徑被攔截：乾跑期間任何對 agents/ 底下（mix01 以外）檔案的讀取都會丟錯。"""
import sys, builtins, runpy
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
AGS = '/research/tw_stock_selection/'

_open, _rc = builtins.open, pd.read_csv
def _guard(p):
    s = str(p)
    if AGS in s and '/agents/mix01/' not in s:
        raise RuntimeError(f'乾跑讀到真實檔：{s}')
def g_open(p, *a, **k):
    _guard(p); return _open(p, *a, **k)
def g_rc(p, *a, **k):
    _guard(p); return _rc(p, *a, **k)
builtins.open = g_open; pd.read_csv = g_rc

import mixlib as M  # noqa: E402

ok = True
def chk(name, cond, info=''):
    global ok
    ok &= bool(cond)
    print(f'[{"OK" if cond else "NG"}] {name} {info}')

D, truth = M.make_synth()
IDX = D['IDX']
# 1 拆分：合成真值誤差（排除最後一日 open_end 結清）
D['r50'] = D['e50'].pct_change(); D['rdep'] = D['dep'].pct_change()
B, B2, F, diag = M.bodies(D)
for k in M.ORDER:
    if M.COMPS[k]['kind'] == 'timing':
        continue
    e = (F[k] - pd.Series(truth[k], IDX)).abs().iloc[:-1].dropna()
    chk(f'拆分誤差 {k}', e.mean() < 0.08, f'mean {e.mean():.4f} p95 {e.quantile(0.95):.4f}')
chk('閒置比例在 0～1', bool(((F.fillna(0.5) >= 0) & (F.fillna(0.5) <= 1)).all().all()))
# 2 權重
av = {k: D['comps'][k]['start'] for k in M.ORDER}
for m in M.METHODS:
    wt = M.weight_table(m, M.ORDER, B, IDX, av)
    for s, w in wt.items():
        chk(f'權重 {m} {s.date()} 和=1、≥0', abs(w.sum() - 1) < 1e-9 and (w >= -1e-12).all(), f'n={len(w)} max {w.max():.3f}')
        if m == 'W4_MINVAR40':
            chk(f'  最小變異上限 40%', w.max() <= 0.4 + 1e-9)
# 3 相同成分、零成本 → 組合淨值＝成分淨值
cols = ['a', 'b', 'c']
r = pd.Series(np.r_[0, np.random.default_rng(1).normal(0, 0.01, len(IDX) - 1)], IDX)
R = pd.DataFrame({c: r for c in cols}); Fz = pd.DataFrame(0.0, IDX, cols)
avs = {c: M.T_START for c in cols}
wt = M.weight_table('W1_EW', cols, R, IDX, avs)
s = M.simulate(R, Fz, cols, wt, {c: 0.0 for c in cols}, avs)
chk('相同成分零成本＝成分', np.allclose(s['nav'].to_numpy(), 1e7 * (1 + r).cumprod().to_numpy(), rtol=1e-10))
# 4 overlay g=0 ＝ 無 overlay；overlay e50 時 H≤閒置比例
s0 = M.simulate(B, F, M.ORDER, M.weight_table('W1_EW', M.ORDER, B, IDX, av), {k: 0.006 for k in M.ORDER}, av, n6w=D['comps']['N6_NEW06_GAPUP']['w'])
sg = M.simulate(B, F, M.ORDER, M.weight_table('W1_EW', M.ORDER, B, IDX, av), {k: 0.006 for k in M.ORDER}, av, overlay='gapup',
                gap_w=pd.Series(0.0, IDX), r50=D['r50'], rdep=D['rdep'], n6w=D['comps']['N6_NEW06_GAPUP']['w'])
chk('overlay g≡0 ＝ 無 overlay', np.allclose(s0['nav'].to_numpy(), sg['nav'].to_numpy(), rtol=1e-12))
se = M.simulate(B, F, M.ORDER, M.weight_table('W1_EW', M.ORDER, B, IDX, av), {k: 0.006 for k in M.ORDER}, av, overlay='e50',
                gap_w=pd.Series(0.0, IDX), r50=D['r50'], rdep=D['rdep'], n6w=D['comps']['N6_NEW06_GAPUP']['w'])
chk('overlay 0050 比例 ≤ 1、≥ 0', bool((se['H'] >= 0).all() and (se['H'] <= 1 + 1e-9).all()), f'平均 {se["H"].mean():.3f}')
chk('成本 ≥ 0', bool((se['reb_cost'] >= 0).all() and (se['ov_cost'] >= 0).all()))
# 5 再平衡日：每月最後一個交易日＋首日
rb = M.rebal_mask(IDX)
chk('再平衡日數', rb.sum() == len(pd.PeriodIndex(IDX, freq='M').unique()) + 0, f'{rb.sum()}')
# 6 勘誤漂移：分段年化差＝設定
BE = M.apply_errata(B, IDX)
for k, dl in M.ERRATA_DELTA.items():
    for seg, (a, b) in (('train', M.TRAIN), ('valid', M.VALID)):
        n0 = (1 + B[k].fillna(0)).cumprod(); n1 = (1 + BE[k].fillna(0)).cumprod()
        d = (M.win(n1, a, b)['CAGR'] - M.win(n0, a, b)['CAGR']) * 100
        chk(f'勘誤漂移 {k} {seg}', abs(d - dl[seg]) < 0.02, f'{d:+.3f} vs {dl[seg]:+.2f}')
# 7 判定函式
bm = dict(sharpe=1.0, maxDD=-0.34, CAGR=0.29)
chk('judge 全過', all(M.judge(dict(sharpe=1.1, maxDD=-0.24, CAGR=0.24), bm, dict(sharpe=1.05, maxDD=-0.23, CAGR=0.24)).values()))
chk('judge K2 邊界（淺 9.9 點不過）', not M.judge(dict(sharpe=1.1, maxDD=-0.241, CAGR=0.29), bm)['K2'])
chk('judge K3 邊界（少 5.1 點不過）', not M.judge(dict(sharpe=1.1, maxDD=-0.2, CAGR=0.239), bm)['K3'])
# 8 整支 run.py --dry 跑完（攔截仍在）
sys.argv = ['run.py', '--dry']
res = runpy.run_path(str(HERE / 'run.py'), run_name='__main__')
chk('run.py --dry 完成', True)
print('全部通過' if ok else '有檢查未過')
sys.exit(0 if ok else 1)
