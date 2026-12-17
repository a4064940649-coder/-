#!/usr/bin/env python3
"""S146 資料檢查（不算任何訊號策略報酬）：正式 E0 重建、filing_dates 涵蓋、各格每個換股日的股池大小／達門檻檔數／名單檔數、
名單與 SURGE 名單重疊、訊號間等級相關。python3 -I -B data_check.py"""
import sys, json
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import s146lib as L
from s146lib import s10lib, stlib
H = Path(__file__).resolve().parent
P, UA, UT, RT = L.load()
FU = L.FT(P)
out = dict(P0=[P.T, P.N, str(P.IDX[-1].date())], filing_rows_in_panel=FU.n_rows, kq_range=[int(FU.ks[0]), int(FU.ks[-1])])
S0 = s10lib.make_signal_s10(P, UT, RT, shift=0)
nav, lg, st = L.sim(P, S0, UT)
lastb = lambda d: P.IDX[P.IDX < pd.Timestamp(d)][-1]
out['E0'] = dict(since2019=stlib.cagr(nav, lastb('2019-01-01'), P.IDX[-1]), full=stlib.cagr(nav, P.IDX[P.t0], P.IDX[-1]), maxdd=stlib.maxdd(nav, P.IDX[P.t0], P.IDX[-1]),
                 n_closed=int((lg['why'] != 'open_end').sum()), n_all=int(len(lg)))
assert abs(out['E0']['since2019'] - L.TARGET['since2019']) < 1e-9 and out['E0']['n_closed'] == L.TARGET['n_closed']
surge = {x['k']: set(np.flatnonzero(S0['sig'][x['k']])) for x in S0['info']} if 'info' in S0 else {}
out['filing_valid_share'] = float(FU.valid.sum() / FU.has.sum())
out['per_quarter_filed'] = {int(k): int(FU.has[:, i].sum()) for i, k in enumerate(FU.ks)}
cells = {}
for c in L.CELLS:
    for s in (0, 2):
        S = L.make_signal(P, UA, FU, RT, c, shift=s)
        df = pd.DataFrame([{k: v for k, v in x.items() if k in ('month', 'n_pool', 'n_ok', 'n_tgt')} for x in S['info']])
        tr = df[df['month'] <= '2021-11']; va = df[df['month'] >= '2021-12']
        d = dict(n_rebal=int(len(df)))
        for nm, z in (('train', tr), ('valid', va)):
            d[nm] = dict(pool_median=float(z['n_pool'].median()), pool_min=int(z['n_pool'].min()), ok_median=float(z['n_ok'].median()),
                         tgt_mean=float(z['n_tgt'].mean()), months_zero_tgt=int((z['n_tgt'] == 0).sum()), months_full_tgt=int((z['n_tgt'] == L.NPICK).sum()), n_months=int(len(z)))
        if s == 0:
            ov = sum(len(set(np.flatnonzero(S['sig'][x['k']])) & surge.get(x['k'], set())) for x in S['info'])
            d['overlap_with_surge_names'] = int(ov); d['total_names'] = int(df['n_tgt'].sum())
            by = df.assign(mm=df['month'].str[5:]).groupby('mm')['n_tgt'].mean().round(1).to_dict()
            d['tgt_mean_by_rev_month'] = by
        cells[f'{c}|+{s}'] = d
out['cells'] = cells
out['surge_total_names'] = int(sum(len(v) for v in surge.values()))
# 訊號間等級相關（M 池、C、位移 0，季度抽樣）
rows = L.signal_rows(P, RT, 0)
cs = []
kp = None
for i, (m, k) in enumerate(rows):
    F = FU.feats(k, 1, kp); kp = k
    if i % 3:
        continue
    ok = UA[k] & np.isfinite(F['ADV1']) & np.isfinite(F['ADV2']) & np.isfinite(F['EARLY'])
    d = pd.DataFrame({s: F[s][ok] for s in L.SIGNALS}).rank()
    cs.append(d.corr().to_numpy())
cm = np.mean(cs, axis=0)
out['rank_corr_mean'] = {f'{a}-{b}': float(cm[i, j]) for i, a in enumerate(L.SIGNALS) for j, b in enumerate(L.SIGNALS) if i < j}
(H / 'data_check.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
print(json.dumps({k: v for k, v in out.items() if k not in ('per_quarter_filed',)}, ensure_ascii=False, indent=1, default=str)[:9000])
