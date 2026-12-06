#!/usr/bin/env python3
"""MON-47 第 2 步：K5 擾動測試自寫重現。σ＝0.1、0.2 各 NDRAW 次（預設 200；種子同 PREREG：default_rng([20261206, round(σ×1000), i])），
M1B 年增率加 N(0,σ)（等於每個資料月缺口加獨立誤差），重算 GAPUP 訊號，以自寫引擎重跑 5 個可選格＋自寫 NEW-06 引擎（C_GAP），
樣本外 K1～K3；與研究員 perturb.csv.gz 逐次比對。python3 -I -B mon47_perturb.py [NDRAW]"""
import sys, time
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mon47_lib as M  # noqa: E402

OUT = Path(__file__).resolve().parent
ND = int(sys.argv[1]) if len(sys.argv) > 1 else 200
t_ = time.time()
D = M.load(); F = M.frozen_scores(D); IDX = D['IDX']
sig = M.gap_signals(IDX, D['MONEY'])
t0 = int(np.where(IDX == M.T0)[0][0])
e50 = pd.Series(D['E50'][t0:] / D['E50'][t0] * M.CAP0, IDX[t0:]); sb = M.st(e50, *M.OOS)
oos0 = pd.Timestamp('2019-04-01')
cache = {}; rows = []
for sigma in (0.1, 0.2):
    for i in range(ND):
        rng = np.random.default_rng([20261206, int(round(sigma * 1000)), i])
        mn = D['MONEY'].copy(); mn['m1b_yoy'] = mn['m1b_yoy'] + rng.normal(0.0, sigma, len(mn))
        sg = M.gap_signals(IDX, mn); key = tuple(sorted(sg.items()))
        row = dict(sigma=sigma, draw=i, n_flip_all=sum(sg[x] != sig[x] for x in sig), n_flip_oos=sum(sg[x] != sig[x] and IDX[x] >= oos0 for x in sig))
        for n in M.HYB + ['C_GAP']:
            if (n, key) not in cache:
                nav = M.new06_gap(D, mn)[1] if n == 'C_GAP' else M.combo(D, F, M.CELLS[n], sg)['nav']
                cache[(n, key)] = M.st(nav, *M.OOS)
            s = cache[(n, key)]; k = M.kchk(s, sb)
            row.update({f'{n}_cagr': s['cagr'], f'{n}_mdd': s['mdd'], f'{n}_sharpe': s['sharpe'], f'{n}_K123': all(k.values()),
                        f'{n}_K1': k['K1'], f'{n}_K2': k['K2'], f'{n}_K3': k['K3']})
        rows.append(row)
        if i % 50 == 49:
            print(f'σ={sigma} {i+1} 次 {time.time()-t_:.0f} 秒', flush=True)
P = pd.DataFrame(rows); P.to_csv(OUT / 'perturb_mine.csv', index=False)
R = pd.read_csv(M.AG / 'mix03/perturb.csv.gz')
Rm = R[R['draw'] < ND]
cols = [c for c in P.columns if c not in ('sigma', 'draw')]
mx = {}
for c in cols:
    a = P[c].astype(float).to_numpy(); b = Rm[c].astype(float).to_numpy()
    mx[c] = float(np.nanmax(np.abs(a - b)))
print('逐次比對（自寫 vs 研究員 perturb.csv.gz，前', ND, '次）最大差：非 0 欄', {k: v for k, v in mx.items() if v > 1e-9} or '全部 0')
for sigma in (0.1, 0.2):
    x = P[P.sigma == sigma]; y = Rm[Rm.sigma == sigma]
    print(f'σ={sigma}（{len(x)} 次）翻轉執行月中位 全期 {x.n_flip_all.median()} 樣本外 {x.n_flip_oos.median()}')
    for n in M.HYB + ['C_GAP']:
        print(f'  {n}: K1–K3 同時成立 自寫 {x[n+"_K123"].mean():.3f}（研究員 {y[n+"_K123"].mean():.3f}）K1 {x[n+"_K1"].mean():.3f} K2 {x[n+"_K2"].mean():.3f} K3 {x[n+"_K3"].mean():.3f}；'
              f'Sharpe 中位 {x[n+"_sharpe"].median():.3f} P10 {x[n+"_sharpe"].quantile(.1):.3f}；MDD P10 {x[n+"_mdd"].quantile(.1):.4f}')
print(f'完成 {time.time()-t_:.0f} 秒')
