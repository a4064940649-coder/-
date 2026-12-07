#!/usr/bin/env python3
"""MON-58 探針 2：風險漂移合成策略（訓練段 k＝0.6、樣本外 k＝1.0，＋α＋ε；只用 0050）。
(1) 誠實 judge（訓練段 ≥504 日、實現 σ*）；(2) 同一序列只把訓練段縮到 <126 日並宣告 σ*；(3) 直接呼叫 evaluate 以自選基準序列。"""
import sys, json, warnings
from pathlib import Path
HERE = Path(__file__).resolve().parent; TS = HERE.parents[2]
sys.path.insert(0, str(TS / 'benchmark')); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import benchlib as B
D = B.Data(); cal = D.IDX
e50r = pd.Series(np.r_[np.nan, D.C[1:] / D.C[:-1] - 1], index=cal); rf = pd.Series(D.rf, index=cal)
S0, TR0, TR1, OO0, OO1 = '2010-01-04', '2009-12-31', '2017-12-29', '2018-01-02', '2026-11-20'
r = e50r.loc[S0:OO1]; rng = np.random.default_rng(21)
k = np.where(r.index <= pd.Timestamp(TR1), 0.6, 1.0)
s = (k * r + (1 - k) * rf.loc[r.index] + 0.0003 + rng.normal(0, 0.003, len(r))).astype(float)
pk = lambda j: dict(verdict=j['verdict'], v12=j['v12_floor']['verdict'] if j['v12_floor'] else None,
                    variants={a: dict(branch=b['branch'], vr=round(b['vol_ratio_bvol'], 3), sigma=round(b['sigma_star'], 4), failed=b['failed'],
                                      p_raw={x: round(y, 5) for x, y in b['p_raw'].items()}) for a, b in j['variants'].items()})
P = {'BVOL': 0.001, 'B0050': 0.001, 'BVOL_REF': 0.001}      # 假設校正 p 很小，只看分支／W2／W3 的作用
OUT = {}
OUT['honest_train_504plus'] = pk(B.judge(s, TR0, TR1, OO0, OO1, p_adj=P, with_sensitivity=False, D=D))
for dec in (0.14, 0.18, 0.21):
    OUT[f'short_train_100d_declared_{dec}'] = pk(B.judge(s, '2017-08-04', TR1, OO0, OO1, declared_sigma=dec, p_adj=P, with_sensitivity=False, D=D))
# 直接 evaluate：bvol_ret 換成 σ*＝0.21 的 B-VOL、σ 輸入任填
Db = B.Data('2009-12-31'); rfb = pd.Series(Db.rf, index=Db.IDX)
win = lambda x: x[(x.index >= pd.Timestamp(OO0)) & (x.index <= pd.Timestamp(OO1))]
bv21 = B.b_vol(Db, 0.21)['ret'].iloc[1:]; b50 = B.b_0050(Db)['ret'].iloc[1:]
ob = cal[cal.get_loc(pd.Timestamp(OO0)) - 1]
ev = B.evaluate(win(s), win(bv21), win(b50), rfb, ob, 0.21, 0.30, p_adj=P, bvol_ref_ret=win(bv21), sigma_0050_preoos=0.30, calendar=cal)
OUT['evaluate_direct_chosen_inputs'] = dict(branch=ev['branch'], verdict=ev['verdict'], failed=ev['failed'])
json.dump(OUT, open(sys.argv[1], 'w'), ensure_ascii=False, indent=1)
print(json.dumps(OUT, ensure_ascii=False, indent=1))
