#!/usr/bin/env python3
"""S148 資料檢查（不算任何訊號策略報酬、不看任何未來報酬）：正式 E0 重建、dealer_hedge 涵蓋、各格每個換股日的股池大小／達門檻檔數／名單檔數、
名單與 SURGE 名單重疊、訊號間等級相關、訊號與「過去」20 日報酬的等級相關（同期關係，不是預測）、股池內非 4 碼代號數。python3 -I -B data_check.py"""
import sys, json
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import s148lib as L
from s148lib import s10lib, stlib
H = Path(__file__).resolve().parent
P, UA, UT, RT = L.load()
FU = L.HF(P)
out = dict(P0=[P.T, P.N, str(P.IDX[-1].date())], inst_rows_in_panel=FU.rows, first_row=str(P.IDX[0].date()))
S0 = s10lib.make_signal_s10(P, UT, RT, shift=0)
nav, lg, st = L.sim(P, S0, UT)
lastb = lambda d: P.IDX[P.IDX < pd.Timestamp(d)][-1]
out['E0'] = dict(since2019=stlib.cagr(nav, lastb('2019-01-01'), P.IDX[-1]), full=stlib.cagr(nav, P.IDX[P.t0], P.IDX[-1]), maxdd=stlib.maxdd(nav, P.IDX[P.t0], P.IDX[-1]),
                 n_closed=int((lg['why'] != 'open_end').sum()), n_all=int(len(lg)))
assert abs(out['E0']['since2019'] - L.TARGET['since2019']) < 1e-9 and out['E0']['n_closed'] == L.TARGET['n_closed']
surge = {x['k']: set(np.flatnonzero(S0['sig'][x['k']])) for x in S0['info']} if 'info' in S0 else {}
yr = pd.Series(FU.nz_per_day, index=P.IDX)
out['nonzero_hedge_names_per_day_by_year'] = {int(y): float(v) for y, v in yr.groupby(yr.index.year).median().items()}
out['first_day_with_hedge'] = str(yr[yr > 0].index[0].date())
cells = {}
for c in L.CELLS:
    for s in (0, 2):
        S = L.make_signal(P, UA, FU, RT, c, shift=s)
        df = pd.DataFrame([{k: v for k, v in x.items() if k in ('month', 'n_pool', 'n_ok', 'n_tgt')} for x in S['info']])
        tr = df[df['month'] <= '2021-11']; va = df[df['month'] >= '2021-12']
        d = dict(n_rebal=int(len(df)))
        for nm, z in (('train', tr), ('valid', va)):
            d[nm] = dict(pool_median=float(z['n_pool'].median()), pool_min=int(z['n_pool'].min()), ok_median=float(z['n_ok'].median()), ok_min=int(z['n_ok'].min()),
                         tgt_mean=float(z['n_tgt'].mean()), months_zero_tgt=int((z['n_tgt'] == 0).sum()), months_full_tgt=int((z['n_tgt'] == L.NPICK).sum()), n_months=int(len(z)))
        if s == 0:
            ov = sum(len(set(np.flatnonzero(S['sig'][x['k']])) & surge.get(x['k'], set())) for x in S['info'])
            d['overlap_with_surge_names'] = int(ov); d['total_names'] = int(df['n_tgt'].sum())
            tg = [set(x['targets']) for x in S['info']]
            d['name_turnover_mean'] = float(np.mean([1 - len(a & b) / max(len(b), 1) for a, b in zip(tg[:-1], tg[1:])]))
            d['tpex_share_of_names'] = float(np.mean([P.MKT[j] == 'tpex' if hasattr(P, 'MKT') else np.nan for x in S['info'] for j in np.flatnonzero(S['sig'][x['k']])])) if hasattr(P, 'MKT') else None
        cells[f'{c}|+{s}'] = d
out['cells'] = cells
out['surge_total_names'] = int(sum(len(v) for v in surge.values()))
rows = L.signal_rows(P, RT, 0)
cs, pr, non4 = [], [], 0
G = P.G
for i, (m, k) in enumerate(rows):
    F = FU.feats(k, 1)
    ok = UA[k] & F['ACT'] & np.all([np.isfinite(F[s]) for s in L.SIGNALS], axis=0)
    non4 += int(sum(not (len(str(P.COLS[j])) == 4 and str(P.COLS[j]).isdigit()) for j in np.flatnonzero(ok)))
    d = pd.DataFrame({s: F[s][ok] for s in L.SIGNALS})
    cs.append(d.rank().corr().to_numpy())
    e = k - 1
    past = (G[e] / G[e - 20] - 1)[ok]                        # 過去 20 日報酬（到資料截止列 e 為止；不是未來報酬）
    d['past20'] = past
    pr.append(d.rank().corr()['past20'].drop('past20').to_numpy())
cm = np.mean(cs, axis=0)
out['rank_corr_mean'] = {f'{a}-{b}': float(cm[i, j]) for i, a in enumerate(L.SIGNALS) for j, b in enumerate(L.SIGNALS) if i < j}
out['rank_corr_with_past20d_return_mean'] = dict(zip(L.SIGNALS, [float(x) for x in np.nanmean(pr, axis=0)]))
out['non4digit_codes_in_pool_total'] = non4
(H / 'data_check.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
print(json.dumps(out, ensure_ascii=False, indent=1, default=str)[:12000])
