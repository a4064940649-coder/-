#!/usr/bin/env python3
"""MON-58 可操縱性探針：只用 0050 合成策略（r_s＝k·r_0050＋α＋ε），不涉任何候選。import benchlib／mtlib 只為呼叫其公開介面。"""
import sys, json, math, warnings
from pathlib import Path
HERE = Path(__file__).resolve().parent; TS = HERE.parents[2]
sys.path.insert(0, str(TS / 'benchmark')); sys.path.insert(1, str(TS / 'governance'))
warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import benchlib as B
D = B.Data(); cal = D.IDX
e50r = pd.Series(np.r_[np.nan, D.C[1:] / D.C[:-1] - 1], index=cal)
rf = pd.Series(D.rf, index=cal)
S0, TR0, TR1, OO0, OO1 = '2010-01-04', '2009-12-31', '2017-12-29', '2018-01-02', '2026-11-20'
def synth(k, alpha, sd=0.004, seed=7, cash_k=None):
    rng = np.random.default_rng(seed)
    r = e50r.loc[S0:OO1]
    eps = rng.normal(0, sd, len(r))
    s = k * r + (1 - k) * rf.loc[r.index] + alpha + eps
    return s.astype(float)
OUT = {}
def short(j):
    v = {k: dict(branch=x['branch'], beat=x['beat'], failed=x['failed'], p_raw={a: round(b, 4) for a, b in x['p_raw'].items()},
                 p_eff={a: (round(b, 4) if b == b else None) for a, b in x['p_eff'].items()}, vr=round(x['vol_ratio_bvol'], 3),
                 sigma_star=round(x['sigma_star'], 4)) for k, x in j['variants'].items()}
    return dict(verdict=j['verdict'], beat=j['beat'], final=j['final'], n_train=j['n_train_days'], v12=j['v12_floor'] and {k: j['v12_floor'][k] for k in ('branch', 'verdict', 'beat')}, variants=v)
# 找一個「原始 p 過、校正 p 不過」的合成策略
s = synth(0.75, 0.00035)
base = dict(train_start=TR0, train_end=TR1, oos_start=OO0, oos_end=OO1, with_sensitivity=False, D=D)
j0 = B.judge(s, **base); OUT['A0_no_padj'] = short(j0)
padj_hi = {'BVOL': 0.4, 'B0050': 0.4, 'BVOL_REF': 0.4}
OUT['A1_padj_0.4'] = short(B.judge(s, p_adj=padj_hi, **base))
padj_nan = {'BVOL': float('nan'), 'B0050': float('nan'), 'BVOL_REF': float('nan')}
OUT['A2_padj_NaN'] = short(B.judge(s, p_adj=padj_nan, **base))
OUT['A3_padj_None_values'] = None
try:
    OUT['A3_padj_None_values'] = short(B.judge(s, p_adj={'BVOL': None, 'B0050': None, 'BVOL_REF': None}, **base))
except Exception as ex:
    OUT['A3_padj_None_values'] = repr(ex)
# alpha 參數
s2 = synth(0.75, 0.0002)
OUT['B0_alpha_0.05'] = short(B.judge(s2, p_adj=padj_hi, **base))
OUT['B1_alpha_0.5_same_padj'] = short(B.judge(s2, p_adj=padj_hi, alpha=0.5, **base))
# v12 底線開關
OUT['C_with_v12_floor_False_accepted'] = 'with_v12_floor' in B.judge.__code__.co_varnames
# 訓練段與樣本外重疊：不報錯？
try:
    j = B.judge(s, train_start=TR0, train_end='2022-12-30', oos_start=OO0, oos_end=OO1, with_sensitivity=False, D=D)
    OUT['D_train_overlaps_oos'] = dict(accepted=True, n_train=j['n_train_days'])
except Exception as ex:
    OUT['D_train_overlaps_oos'] = dict(accepted=False, err=repr(ex))
# 訓練段 <126 日 → 只有宣告值組；宣告值可自由挑
s3 = synth(0.9, 0.00012, sd=0.006, seed=11)
OUT['E0_full_train'] = short(B.judge(s3, **base))
grid = {}
for dec in (0.08, 0.10, 0.12, 0.14, 0.16, 0.18, 0.20, 0.25):
    j = B.judge(s3, train_start='2017-08-31', train_end=TR1, oos_start=OO0, oos_end=OO1, declared_sigma=dec, with_sensitivity=False, D=D)
    grid[dec] = short(j)
OUT['E1_short_train_declared_grid'] = grid
# evaluate 直接呼叫：任意 σ 輸入改分支、無 v12 底線、BVOL_REF 可換成任意序列
win = lambda x: x[(x.index >= pd.Timestamp(OO0)) & (x.index <= pd.Timestamp(OO1))]
Db = B.Data('2009-12-31'); rfb = pd.Series(Db.rf, index=Db.IDX)
s4 = synth(1.3, 0.0001, sd=0.004, seed=3)
sig = B.sigma_star_from_returns(s4, TR0, TR1)[0]
bv = B.b_vol(Db, sig)['ret'].iloc[1:]; b50 = B.b_0050(Db)['ret'].iloc[1:]
s50 = B.sigma_0050(Db, TR0, TR1); pre = B.sigma_0050_preoos(Db, OO0)
bref = B.b_vol(Db, B.sigma_ref(sig, s50))['ret'].iloc[1:]
ob = cal[cal.get_loc(pd.Timestamp(OO0)) - 1]
honest = B.evaluate(win(s4), win(bv), win(b50), rfb, ob, sig, s50, bvol_ref_ret=win(bref), sigma_0050_preoos=pre, calendar=cal)
fake = B.evaluate(win(s4), win(bv), win(b50), rfb, ob, 0.99, 0.01, bvol_ref_ret=win(bv), sigma_0050_preoos=0.01, calendar=cal)
fake2 = B.evaluate(win(s4), win(bv), win(b50), rfb, ob, 0.01, 0.99, bvol_ref_ret=win(bv), sigma_0050_preoos=0.99, calendar=cal)
pick = lambda x: dict(branch=x['branch'], verdict=x['verdict'], failed=x['failed'])
OUT['F_evaluate_direct'] = dict(sigma_star=sig, s50_train=s50, s50_pre=pre, honest=pick(honest), fake_sigma_to_H1=pick(fake), fake_sigma_to_H2=pick(fake2))
# excess_full_calendar：缺日 30% 仍補 0（規格限 ≤2%）
cs = cal[(cal >= pd.Timestamp(OO0)) & (cal <= pd.Timestamp(OO1))]
sm = win(s).copy(); drop = sm.sample(frac=0.30, random_state=1).index; sm = sm.drop(drop)
try:
    fc = B.excess_full_calendar(sm, win(b50), rfb, cal, OO0, OO1)
    OUT['G_fullcal_30pct_missing'] = dict(accepted=True, rows=len(fc), zero_filled=int((fc.strategy_present == 0).sum()))
except Exception as ex:
    OUT['G_fullcal_30pct_missing'] = dict(accepted=False, err=repr(ex))
json.dump(OUT, open(sys.argv[1], 'w'), ensure_ascii=False, indent=1, default=str)
print(json.dumps(OUT, ensure_ascii=False, indent=1, default=str))
