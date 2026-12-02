#!/usr/bin/env python3
"""S110 事後診斷（凍結與驗證之後；不影響判定、不選格）：G2 訓練期的多賺來自哪幾筆？
(1) 標準路徑（100 萬、位移 0）訓練窗：G2 與現行同一進場（j, ent_t）但出場不同的部位，逐筆報酬與損益差；
(2) 訓練期 20 條路徑：兩邊都整段禁買「延長持有損益差最大的前 1／3 檔」後的成對差中位數（看是否靠少數股票）；
(3) 分年（訓練＋驗證，全期連續標準路徑）G2 − 現行。輸出 diag_posthoc.json。用法：python3 -I -B diag_posthoc.py"""
import sys, json
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import s110lib as L
from s110lib import stlib
assert (HERE / 'results.json').exists(), '只在驗證之後跑'
P, U, RT = L.load()
lastb = lambda d: P.IDX[P.IDX < pd.Timestamp(d)][-1]
TA, TB = lastb('2016-02-01'), lastb('2022-01-01')
out = {}
S = L.signal(P, U, RT, 0)
nC, lC, _ = L.sim(P, S, U); nG, lG, _ = L.sim(P, S, U, cell='G2')
a = lC.set_index(['j', 'ent_t']); b = lG.set_index(['j', 'ent_t']); com = a.index.intersection(b.index)
d = pd.DataFrame({'code': a.loc[com, 'code'], 'ent': a.loc[com, 'ent_date'], 'exit_cur': a.loc[com, 'exit_date'], 'exit_g2': b.loc[com, 'exit_date'],
                  'ret_cur': a.loc[com, 'ret'], 'ret_g2': b.loc[com, 'ret'], 'pnl_cur': a.loc[com, 'pnl'], 'pnl_g2': b.loc[com, 'pnl']})
d = d[d['exit_cur'] != d['exit_g2']].copy(); d['ret_diff'] = d['ret_g2'] - d['ret_cur']
d = d.sort_values('ret_diff', ascending=False)
out['std_changed_positions'] = [dict(code=str(r.code), ent=str(r.ent.date()), exit_cur=str(r.exit_cur.date()), exit_g2=str(r.exit_g2.date()), ret_cur=round(float(r.ret_cur), 4),
                                     ret_g2=round(float(r.ret_g2), 4)) for r in d.itertuples()]
tr = d[(d['ent'] > TA) & (d['ent'] <= TB)]
out['std_train_changed'] = dict(n=int(len(tr)), n_better=int((tr['ret_diff'] > 0).sum()), mean_ret_diff=float(tr['ret_diff'].mean()), median_ret_diff=float(tr['ret_diff'].median()))
top = list(tr.groupby('code')['ret_diff'].sum().sort_values(ascending=False).index[:3])
out['top_contrib_codes_train'] = top
yr = lambda nav: (nav.groupby(nav.index.year).last() / nav.groupby(nav.index.year).last().shift(1) - 1).dropna()
out['yearly_std_G2_minus_cur_pp'] = {int(y): round(float(v) * 100, 2) for y, v in (yr(nG) - yr(nC)).items()}
res = {}
for nb in (0, 1, 3):
    codes = top[:nb]; js = [int(np.flatnonzero(P.COLS == c)[0]) for c in codes]
    blk = {j: [(0, P.T - 1)] for j in js}
    dd = []
    for s in L.SHIFTS:
        Ss = L.signal(P, U, RT, s)
        for cap in L.CAPS:
            c_ = stlib.cagr(L.sim(P, Ss, U, cap=cap, block=blk)[0], TA, TB); g_ = stlib.cagr(L.sim(P, Ss, U, cap=cap, block=blk, cell='G2')[0], TA, TB)
            dd.append((g_ - c_) * 100)
    dd = np.array(dd)
    res[f'ban_top{nb}'] = dict(codes=codes, median_pp=float(np.median(dd)), npos=int((dd > 0).sum()), min=float(dd.min()), max=float(dd.max()))
out['train_score_after_ban'] = res
(HERE / 'diag_posthoc.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
print(json.dumps({k: v for k, v in out.items() if k != 'std_changed_positions'}, ensure_ascii=False, indent=0))
print(out['std_changed_positions'][:12])
